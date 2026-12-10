"""Composition boundary: UI calls this facade, never SQL or repository implementations."""

import os
from uuid import uuid4
from dataclasses import dataclass
from typing import ClassVar
from datetime import datetime, timedelta, timezone
from pathlib import Path

from opportunity_hunter.application.calendar_files import (
    CalendarFile,
    CalendarFileError,
    build_calendar_file,
)
from opportunity_hunter.application.catalog import CatalogService, OpportunityMatch
from opportunity_hunter.application.applications import ApplicationService, StartApplicationResult
from opportunity_hunter.application.drafting import (
    DraftingError,
    DraftingService,
    deterministic_proposal,
)
from opportunity_hunter.application.email_imports import EmailImportError, EmailImportService
from opportunity_hunter.application.discovery_agent import (
    AgentLimits,
    AgentRunFailure,
    AgentTrace,
    DiscoveryAgent,
    persist_trace,
)
from opportunity_hunter.application.profiles import ProfileService
from opportunity_hunter.application.preferences import PreferenceService
from opportunity_hunter.application.reminders import (
    ReminderDeliveryResult,
    ReminderError,
    ReminderService,
    reminder_webhook_payload,
)
from opportunity_hunter.application.ingestion import (
    ImportDecision, ImportResult, ImportReviewError, ReviewedImportService,
)
from opportunity_hunter.domain.models.extraction import LivePreview
from opportunity_hunter.domain.models.document import (
    DocumentBundleConfirmation,
    DocumentExtraction,
    DocumentFieldConfirmation,
    DocumentProfileBundle,
    DocumentText,
)
from opportunity_hunter.domain.models.email_import import (
    EmailImportDecision,
    EmailImportResult,
    EmailOpportunityDraft,
    EmailSource,
)
from opportunity_hunter.infrastructure.documents import DocumentExtractionError, extract_document
from opportunity_hunter.infrastructure.email_import import (
    parse_eml,
    propose_email_opportunity,
    source_from_paste,
)
from opportunity_hunter.infrastructure.source_registry import source_allowed
from opportunity_hunter.application.live_discovery import LiveDiscoveryCoordinator, LiveDiscoveryResult
from opportunity_hunter.domain.models.discovery import DiscoveryCandidate, DiscoveryRequest
from opportunity_hunter.infrastructure.persistence.discovery_repository import SQLiteDiscoveryRepository
from opportunity_hunter.infrastructure.persistence.errors import DuplicateOpportunityError, SnapshotConflictError
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.application import ApplicationWorkspace, ChecklistItemState
from opportunity_hunter.domain.models.draft import ApplicationDraft, DraftFact
from opportunity_hunter.domain.models.profile import FactValue, ProfileField, UserProfile
from opportunity_hunter.domain.models.preferences import UserPreferences, WorkModePreference
from opportunity_hunter.domain.models.reminder import ReminderProposal, ReminderStatus
from opportunity_hunter.domain.models.opportunity import CommunicationLoad, OpportunityType
from opportunity_hunter.infrastructure.fixtures import FixtureOpportunitySource, FixtureSet
from opportunity_hunter.infrastructure.persistence.agent_repository import SQLiteAgentRunRepository
from opportunity_hunter.infrastructure.persistence.application_repository import (
    SQLiteApplicationWorkspaceRepository,
)
from opportunity_hunter.infrastructure.persistence.draft_repository import (
    SQLiteApplicationDraftRepository,
)
from opportunity_hunter.infrastructure.persistence.activity_repository import SQLiteActivityRepository
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.evaluation_repository import SQLiteEvaluationRepository
from opportunity_hunter.infrastructure.persistence.opportunity_repository import SQLiteOpportunityRepository
from opportunity_hunter.infrastructure.persistence.profile_repository import SQLiteProfileRepository
from opportunity_hunter.infrastructure.persistence.preference_repository import SQLitePreferenceRepository
from opportunity_hunter.infrastructure.persistence.reminder_repository import SQLiteReminderRepository
from opportunity_hunter.infrastructure.persistence.saved_match_repository import SQLiteSavedMatchRepository
from opportunity_hunter.infrastructure.n8n import (
    N8NConfigurationError,
    N8NDeliveryError,
    N8NSettings,
    N8NWebhookSender,
)

DEMO_PROFILE_ID = "student-demo"


@dataclass(frozen=True)
class WebSettings:
    database_path: Path
    fixture_path: Path
    agent_max_steps: int = 5
    agent_max_tool_calls: int = 4
    agent_max_seconds: float = 5.0

    @classmethod
    def from_environment(cls) -> "WebSettings":
        return cls(
            database_path=Path(os.environ.get("OPPORTUNITY_HUNTER_DB", "data/web_demo.db")),
            fixture_path=Path(os.environ.get("OPPORTUNITY_HUNTER_FIXTURES", "fixtures")),
        )


@dataclass(frozen=True)
class Workspace:
    profile: UserProfile
    matches: tuple[OpportunityMatch, ...]
    activity: tuple[ActivityEvent, ...]
    agent_runs: tuple[AgentTrace, ...]
    preferences: UserPreferences | None = None


class WebStore:
    schema_version: ClassVar[int] = 10

    def __init__(self, settings: WebSettings) -> None:
        self.settings = settings
        self.database = Database(settings.database_path)

    def initialize(self) -> None:
        fixtures = FixtureSet.load(self.settings.fixture_path)
        self.database.initialize()
        with self.database.transaction() as connection:
            fixtures.seed(SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection))

    @staticmethod
    def _catalog(connection) -> CatalogService:
        return CatalogService(
            SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection),
            SQLiteEvaluationRepository(connection), SQLiteSavedMatchRepository(connection),
            SQLiteActivityRepository(connection), SQLitePreferenceRepository(connection),
        )

    def _synchronize_applications(self, connection, *, as_of: datetime) -> None:
        service = ApplicationService(
            SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection),
            SQLiteSavedMatchRepository(connection), SQLiteApplicationWorkspaceRepository(connection),
            SQLiteActivityRepository(connection),
        )
        now = datetime.now(timezone.utc)
        for workspace in SQLiteApplicationWorkspaceRepository(connection).list(DEMO_PROFILE_ID):
            service.synchronize(DEMO_PROFILE_ID, workspace.id, as_of=as_of, now=now)
            self._reminders(connection).invalidate_stale(DEMO_PROFILE_ID, workspace.id, now=now)

    def load(self, *, as_of: datetime) -> Workspace:
        with self.database.transaction() as connection:
            self._synchronize_applications(connection, as_of=as_of)
            catalog = self._catalog(connection)
            run_repository = SQLiteAgentRunRepository(connection)
            runs = run_repository.list(DEMO_PROFILE_ID)
            return Workspace(
                profile=catalog.profile(DEMO_PROFILE_ID),
                matches=catalog.browse(DEMO_PROFILE_ID, as_of=as_of),
                activity=catalog.activity.list(DEMO_PROFILE_ID),
                agent_runs=tuple(
                    AgentTrace(run=run, steps=run_repository.list_steps(run.id))
                    for run in runs
                ),
                preferences=SQLitePreferenceRepository(connection).get(DEMO_PROFILE_ID),
            )

    def refresh_catalog(self, *, as_of: datetime) -> AgentTrace:
        limits = AgentLimits(
            max_steps=self.settings.agent_max_steps,
            max_tool_calls=self.settings.agent_max_tool_calls,
            max_seconds=float(self.settings.agent_max_seconds),
        )
        try:
            with self.database.transaction() as connection:
                trace = DiscoveryAgent(
                    profile_id=DEMO_PROFILE_ID,
                    source=FixtureOpportunitySource(self.settings.fixture_path),
                    profiles=SQLiteProfileRepository(connection),
                    opportunities=SQLiteOpportunityRepository(connection),
                    runs=SQLiteAgentRunRepository(connection),
                    activity=SQLiteActivityRepository(connection),
                    limits=limits,
                ).run(as_of=as_of)
                return trace
        except AgentRunFailure as failure:
            with self.database.transaction() as connection:
                persist_trace(SQLiteAgentRunRepository(connection), failure.trace)
                SQLiteActivityRepository(connection).save(ActivityEvent(
                    id=failure.trace.run.id,
                    profile_id=DEMO_PROFILE_ID,
                    kind=ActivityKind.AGENT_RUN,
                    title="Discovery agent stopped safely",
                    description=failure.trace.run.summary,
                    occurred_at=failure.trace.run.finished_at,
                ))
            return failure.trace

    def import_preview(
        self, preview: LivePreview, decision: ImportDecision, *, as_of: datetime,
    ) -> ImportResult:
        try:
            with self.database.transaction() as connection:
                connection.execute("BEGIN IMMEDIATE")
                result = ReviewedImportService(
                    SQLiteOpportunityRepository(connection), SQLiteProfileRepository(connection),
                    SQLiteEvaluationRepository(connection), SQLiteActivityRepository(connection),
                    approved_urls=frozenset({preview.source.url}) if source_allowed(preview.source.url) else frozenset(),
                ).import_preview(
                    DEMO_PROFILE_ID, preview, decision, as_of=as_of, now=datetime.now(timezone.utc),
                )
                SQLiteDiscoveryRepository(connection).mark_imported(
                    preview.source.url, preview.source.content_hash,
                )
                self._synchronize_applications(connection, as_of=as_of)
                return result
        except (DuplicateOpportunityError, SnapshotConflictError):
            raise ImportReviewError(
                "The catalog already contains a conflicting source record. Fetch a new preview."
            ) from None

    def set_saved(self, opportunity_id: str, *, saved: bool) -> None:
        with self.database.transaction() as connection:
            self._catalog(connection).set_saved(DEMO_PROFILE_ID, opportunity_id, saved=saved)

    def start_application(
        self, opportunity_id: str, *, as_of: datetime,
    ) -> StartApplicationResult:
        with self.database.transaction() as connection:
            return ApplicationService(
                SQLiteProfileRepository(connection),
                SQLiteOpportunityRepository(connection),
                SQLiteSavedMatchRepository(connection),
                SQLiteApplicationWorkspaceRepository(connection),
                SQLiteActivityRepository(connection),
            ).start(
                DEMO_PROFILE_ID, opportunity_id, as_of=as_of,
                now=datetime.now(timezone.utc),
            )

    def applications(self) -> tuple[ApplicationWorkspace, ...]:
        with self.database.transaction() as connection:
            self._synchronize_applications(connection, as_of=datetime.now(timezone.utc))
            return SQLiteApplicationWorkspaceRepository(connection).list(DEMO_PROFILE_ID)

    def application(self, workspace_id: str) -> ApplicationWorkspace | None:
        with self.database.transaction() as connection:
            self._synchronize_applications(connection, as_of=datetime.now(timezone.utc))
            workspace = SQLiteApplicationWorkspaceRepository(connection).get(workspace_id)
            return workspace if workspace and workspace.profile_id == DEMO_PROFILE_ID else None

    def update_application_checklist(
        self, workspace_id: str, states: dict[str, ChecklistItemState], *, as_of: datetime,
    ) -> ApplicationWorkspace:
        with self.database.transaction() as connection:
            updated = ApplicationService(
                SQLiteProfileRepository(connection),
                SQLiteOpportunityRepository(connection),
                SQLiteSavedMatchRepository(connection),
                SQLiteApplicationWorkspaceRepository(connection),
                SQLiteActivityRepository(connection),
            ).update_states(
                DEMO_PROFILE_ID, workspace_id, states, as_of=as_of,
                now=datetime.now(timezone.utc),
            )
            self._reminders(connection).invalidate_stale(
                DEMO_PROFILE_ID, workspace_id, now=datetime.now(timezone.utc),
            )
            return updated

    @staticmethod
    def _drafting(connection) -> DraftingService:
        return DraftingService(
            SQLiteProfileRepository(connection),
            SQLiteOpportunityRepository(connection),
            SQLiteApplicationWorkspaceRepository(connection),
            SQLiteApplicationDraftRepository(connection),
            SQLiteActivityRepository(connection),
        )

    def draft_facts(self, workspace_id: str, *, as_of: datetime) -> tuple[DraftFact, ...]:
        with self.database.transaction() as connection:
            return self._drafting(connection).prepare(
                DEMO_PROFILE_ID, workspace_id, as_of=as_of,
            ).facts

    def application_drafts(self, workspace_id: str) -> tuple[ApplicationDraft, ...]:
        with self.database.transaction() as connection:
            workspace = SQLiteApplicationWorkspaceRepository(connection).get(workspace_id)
            if workspace is None or workspace.profile_id != DEMO_PROFILE_ID:
                return ()
            return SQLiteApplicationDraftRepository(connection).list(workspace_id)

    def generate_application_draft(
        self, workspace_id: str, *, as_of: datetime, use_model: bool = False,
    ) -> ApplicationDraft:
        # Prepare a minimal immutable request, then close the database before any model call.
        with self.database.transaction() as connection:
            request = self._drafting(connection).prepare(
                DEMO_PROFILE_ID, workspace_id, as_of=as_of,
            )
        proposal = deterministic_proposal(request)
        if use_model:
            try:
                from opportunity_hunter.infrastructure.config import ConfigurationError, LLMSettings
                from opportunity_hunter.infrastructure.drafting import GeminiDraftingAdapter

                proposal = GeminiDraftingAdapter(LLMSettings.from_environment()).generate(request)
            except (ConfigurationError, DraftingError) as error:
                proposal = deterministic_proposal(
                    request, note=f"Model unavailable: {error} A safe local fallback was used.",
                )
        with self.database.transaction() as connection:
            return self._drafting(connection).create(
                request, proposal, as_of=as_of, now=datetime.now(timezone.utc),
            )

    def revise_application_draft(
        self, workspace_id: str, selections: dict[str, tuple[str, ...]], *, as_of: datetime,
        edits: dict[str, str] | None = None,
    ) -> ApplicationDraft:
        with self.database.transaction() as connection:
            return self._drafting(connection).revise(
                DEMO_PROFILE_ID, workspace_id, selections,
                as_of=as_of, now=datetime.now(timezone.utc), edits=edits,
            )

    def approve_application_draft(
        self, draft_id: str, *, as_of: datetime, reviewed_edits: bool = False,
    ) -> ApplicationDraft:
        with self.database.transaction() as connection:
            return self._drafting(connection).approve(
                DEMO_PROFILE_ID, draft_id,
                as_of=as_of, now=datetime.now(timezone.utc), reviewed_edits=reviewed_edits,
            )

    @staticmethod
    def _reminders(connection) -> ReminderService:
        return ReminderService(
            SQLiteApplicationWorkspaceRepository(connection),
            SQLiteOpportunityRepository(connection),
            SQLiteReminderRepository(connection),
            SQLiteActivityRepository(connection),
        )

    def calendar_file(self, opportunity_id: str) -> CalendarFile:
        with self.database.transaction() as connection:
            opportunity = SQLiteOpportunityRepository(connection).get(opportunity_id)
        if opportunity is None:
            raise LookupError(f"Opportunity not found: {opportunity_id}")
        return build_calendar_file(opportunity)

    def reminder_proposals(
        self, workspace_id: str, *, now: datetime,
    ) -> tuple[ReminderProposal, ...]:
        with self.database.transaction() as connection:
            return self._reminders(connection).list_for_workspace(
                DEMO_PROFILE_ID, workspace_id, now=now,
            )

    def propose_reminder(
        self, workspace_id: str, deadline_id: str, *, now: datetime,
        lead_time: timedelta = timedelta(days=3),
    ) -> ReminderProposal:
        with self.database.transaction() as connection:
            return self._reminders(connection).propose(
                DEMO_PROFILE_ID, workspace_id, deadline_id, now=now,
                lead_time=lead_time,
            )

    def approve_reminder(
        self, proposal_id: str, *, now: datetime, automatic_delivery: bool = False,
    ) -> ReminderProposal:
        with self.database.transaction() as connection:
            return self._reminders(connection).review(
                DEMO_PROFILE_ID, proposal_id, approved=True, now=now,
                automatic_delivery=automatic_delivery,
            )

    def deny_reminder(self, proposal_id: str, *, now: datetime) -> ReminderProposal:
        with self.database.transaction() as connection:
            return self._reminders(connection).review(
                DEMO_PROFILE_ID, proposal_id, approved=False, now=now,
            )

    def recover_reminder_claim(
        self, proposal_id: str, *, now: datetime, reviewed_not_accepted: bool,
    ) -> ReminderProposal:
        """Release an interrupted sender only after explicit review; consume its uncertain attempt."""
        if not reviewed_not_accepted:
            raise ReminderError("Confirm the sender stopped and n8n did not accept this payload before recovery.")
        with self.database.transaction() as connection:
            connection.execute("BEGIN IMMEDIATE")
            repository = SQLiteReminderRepository(connection)
            proposal = repository.get(proposal_id)
            if (
                proposal is None or proposal.profile_id != DEMO_PROFILE_ID
                or not proposal.delivery_claimed or proposal.status != ReminderStatus.APPROVED
                or proposal.delivered_at is not None
            ):
                raise ReminderError("There is no interrupted approved delivery claim to recover.")
            reason = self._reminders(connection).stale_reason(proposal)
            if proposal.deadline_at <= now:
                reason = "The deadline passed before recovery."
            recovered = ReminderProposal.model_validate({
                **proposal.model_dump(), "delivery_claimed": False, "automatic_delivery": False,
                "delivery_requested": True, "delivery_attempts": proposal.delivery_attempts + 1,
                "delivery_attempted_at": now,
                "delivery_error": "Interrupted sender reviewed: n8n did not accept the payload.",
                "status": ReminderStatus.EXPIRED if reason else ReminderStatus.APPROVED,
                "invalidation_reason": reason,
            })
            repository.save(recovered)
            SQLiteActivityRepository(connection).save(ActivityEvent(
                id=str(uuid4()), profile_id=DEMO_PROFILE_ID,
                kind=ActivityKind.REMINDER_DELIVERY_FAILED, title="Interrupted reminder delivery recovered",
                description="The sender was stopped and its n8n execution checked. The uncertain attempt was counted.",
                occurred_at=now,
            ))
            return recovered

    def retry_reminder_delivery(
        self, proposal_id: str, *, now: datetime,
    ) -> ReminderDeliveryResult:
        with self.database.transaction() as connection:
            proposal = SQLiteReminderRepository(connection).get(proposal_id)
        if proposal is None or proposal.profile_id != DEMO_PROFILE_ID:
            raise ReminderError("The reminder proposal is unavailable.")
        if proposal.status != ReminderStatus.APPROVED:
            raise ReminderError("Only an approved reminder can be delivered.")
        if proposal.delivered_at is not None:
            return ReminderDeliveryResult(proposal)
        return self._deliver_reminder(proposal, now=now)

    def _deliver_reminder(
        self, proposal: ReminderProposal, *, now: datetime,
    ) -> ReminderDeliveryResult:
        # Commit the atomic claim before the network call; all send paths share the lease.
        with self.database.transaction() as connection:
            service = self._reminders(connection)
            service.invalidate_stale(DEMO_PROFILE_ID, proposal.workspace_id, now=now)
            current = SQLiteReminderRepository(connection).get(proposal.id)
            claimed = (
                SQLiteReminderRepository(connection).claim_delivery(proposal.id, now=now)
                if current is not None and service.stale_reason(current) is None else None
            )
        if claimed is None:
            raise ReminderError(
                "Delivery is unavailable: the reminder is outdated, expired, already claimed, "
                "or its initial attempt and one retry have been used."
            )
        proposal = claimed
        try:
            settings = N8NSettings.from_environment()
            N8NWebhookSender(settings).send(
                payload=reminder_webhook_payload(proposal),
                idempotency_key=proposal.idempotency_key,
                now=now,
            )
        except (N8NConfigurationError, N8NDeliveryError) as error:
            delivery_error = str(error)
        else:
            delivery_error = None
        with self.database.transaction() as connection:
            updated = self._reminders(connection).record_delivery(
                DEMO_PROFILE_ID, proposal.id, delivered=delivery_error is None,
                error=delivery_error, now=now,
            )
        return ReminderDeliveryResult(updated, delivery_error)

    def n8n_webhook_status(self) -> tuple[bool, str]:
        try:
            settings = N8NSettings.from_environment()
        except N8NConfigurationError as error:
            return False, str(error)
        if not settings.webhook_url:
            return False, (
                "n8n delivery is not configured. Approvals are stored locally and nothing is sent."
            )
        if not settings.secret_configured:
            return False, (
                "N8N_WEBHOOK_SECRET is missing or a placeholder. "
                "Approvals are stored locally and nothing is sent."
            )
        return True, (
            "Signed n8n delivery is configured. Approved reminders can be sent now or armed "
            "for the one-shot reminder worker."
        )

    def record_checks(self, *, as_of: datetime) -> int:
        with self.database.transaction() as connection:
            return self._catalog(connection).record_checks(DEMO_PROFILE_ID, as_of=as_of)

    def update_profile(
        self, *, expected_version: int, display_name: str, goals: tuple[str, ...],
        values: dict[ProfileField, FactValue | None], confirm_changed_facts: bool,
        as_of: datetime,
    ) -> UserProfile:
        with self.database.transaction() as connection:
            service = ProfileService(
                SQLiteProfileRepository(connection), SQLiteActivityRepository(connection)
            )
            return service.update(
                DEMO_PROFILE_ID, expected_version=expected_version, display_name=display_name,
                goals=goals, values=values, confirm_changed_facts=confirm_changed_facts,
                as_of=as_of,
            )

    def save_preferences(
        self, *, expected_version: int, raw_notes: str,
        priority_categories: tuple[OpportunityType, ...],
        work_mode: WorkModePreference, min_hours_per_week: int | None,
        max_hours_per_week: int | None, meeting_load: CommunicationLoad,
        confirmed: bool, now: datetime,
    ) -> UserPreferences:
        with self.database.transaction() as connection:
            return PreferenceService(
                SQLiteProfileRepository(connection), SQLitePreferenceRepository(connection),
                SQLiteActivityRepository(connection),
            ).save(
                DEMO_PROFILE_ID, expected_version=expected_version, raw_notes=raw_notes,
                priority_categories=priority_categories, work_mode=work_mode,
                min_hours_per_week=min_hours_per_week,
                max_hours_per_week=max_hours_per_week, meeting_load=meeting_load,
                confirmed=confirmed, now=now,
            )

    @staticmethod
    def extract_document(
        *, file_name: str, data: bytes, media_type: str,
    ) -> DocumentText:
        return extract_document(file_name=file_name, data=data, media_type=media_type)

    @staticmethod
    def propose_document_fields(document: DocumentText) -> DocumentExtraction:
        from opportunity_hunter.infrastructure.documents import propose_profile_fields

        return propose_profile_fields(document)

    def apply_document_fields(
        self, *, expected_version: int, document: DocumentText,
        confirmations: tuple[DocumentFieldConfirmation, ...], confirmed: bool,
        as_of: datetime, now: datetime,
    ) -> UserProfile:
        with self.database.transaction() as connection:
            return ProfileService(
                SQLiteProfileRepository(connection), SQLiteActivityRepository(connection),
            ).apply_document_fields(
                DEMO_PROFILE_ID, expected_version=expected_version, document=document,
                confirmations=confirmations, confirmed=confirmed, as_of=as_of, now=now,
            )

    @staticmethod
    def propose_document_bundle(documents: tuple[DocumentText, ...]) -> DocumentProfileBundle:
        from opportunity_hunter.infrastructure.document_llm import propose_document_bundle

        return propose_document_bundle(documents)

    def apply_document_bundle_and_preferences(
        self,
        *,
        expected_profile_version: int,
        documents: tuple[DocumentText, ...],
        confirmations: tuple[DocumentBundleConfirmation, ...],
        display_name: str | None,
        goals: tuple[str, ...] | None,
        save_preferences: bool,
        expected_preferences_version: int,
        raw_notes: str,
        priority_categories: tuple[OpportunityType, ...],
        work_mode: WorkModePreference,
        min_hours_per_week: int | None,
        max_hours_per_week: int | None,
        meeting_load: CommunicationLoad,
        confirmed: bool,
        as_of: datetime,
        now: datetime,
    ) -> tuple[UserProfile, UserPreferences | None]:
        if not confirmed:
            raise ValueError("Confirm that you reviewed the generated details before saving.")
        with self.database.transaction() as connection:
            profile_repo = SQLiteProfileRepository(connection)
            activity_repo = SQLiteActivityRepository(connection)
            updated_profile = ProfileService(profile_repo, activity_repo).apply_document_bundle(
                DEMO_PROFILE_ID,
                expected_version=expected_profile_version,
                documents=documents,
                confirmations=confirmations,
                display_name=display_name,
                goals=goals,
                confirmed=confirmed,
                as_of=as_of,
                now=now,
            )
            updated_preferences: UserPreferences | None = None
            if save_preferences:
                updated_preferences = PreferenceService(
                    profile_repo, SQLitePreferenceRepository(connection), activity_repo,
                ).save(
                    DEMO_PROFILE_ID,
                    expected_version=expected_preferences_version,
                    raw_notes=raw_notes,
                    priority_categories=priority_categories,
                    work_mode=work_mode,
                    min_hours_per_week=min_hours_per_week,
                    max_hours_per_week=max_hours_per_week,
                    meeting_load=meeting_load,
                    confirmed=confirmed,
                    now=now,
                )
            return updated_profile, updated_preferences

    @staticmethod
    def parse_email_file(data: bytes, *, file_name: str) -> EmailSource:
        return parse_eml(data, file_name=file_name)

    @staticmethod
    def email_source_from_paste(
        *, subject: str, sender: str, received_at: datetime, body: str,
    ) -> EmailSource:
        return source_from_paste(
            subject=subject, sender=sender, received_at=received_at, body=body,
        )

    @staticmethod
    def propose_email_opportunity(source: EmailSource) -> EmailOpportunityDraft:
        return propose_email_opportunity(source)

    @staticmethod
    def verify_email_source(source: EmailSource, url: str):
        from opportunity_hunter.domain.models.document import quote_supported
        from opportunity_hunter.infrastructure.public_source import OfficialPageReader

        if not quote_supported(url, source.evidence_text) or not source_allowed(url):
            raise EmailImportError("Choose an email link within the approved official source scopes.")
        return OfficialPageReader().fetch_url(url)

    def import_email(
        self, source: EmailSource, decision: EmailImportDecision, *,
        as_of: datetime, now: datetime, verified_source=None,
    ) -> EmailImportResult:
        if verified_source is None or not source_allowed(verified_source.url):
            raise EmailImportError("Fetch and review an approved official source before importing.")
        try:
            with self.database.transaction() as connection:
                connection.execute("BEGIN IMMEDIATE")
                return EmailImportService(
                    SQLiteOpportunityRepository(connection),
                    SQLiteProfileRepository(connection),
                    SQLiteEvaluationRepository(connection),
                    SQLiteActivityRepository(connection),
                ).import_email(
                    DEMO_PROFILE_ID, source, decision, as_of=as_of, now=now, verified_source=verified_source,
                )
        except (DuplicateOpportunityError, SnapshotConflictError):
            raise EmailImportError(
                "The catalog already contains a conflicting record for this link. "
                "Review the existing listing in Discover."
            ) from None

    def run_live_discovery(
        self, request: DiscoveryRequest, coordinator: LiveDiscoveryCoordinator,
    ) -> LiveDiscoveryResult:
        # No database transaction is held while any network/model call runs.
        with self.database.transaction() as connection:
            profile = SQLiteProfileRepository(connection).get(DEMO_PROFILE_ID)
            if profile is None:
                raise ValueError("The local profile is unavailable.")
            known = SQLiteDiscoveryRepository(connection).known()
            for item in SQLiteOpportunityRepository(connection).list():
                known.setdefault(item.source.url, set()).add(item.source.content_hash)
        result = coordinator.run(profile, request, known=known, as_of=datetime.now(timezone.utc))
        with self.database.transaction() as connection:
            persist_trace(SQLiteAgentRunRepository(connection), result.trace)
            queue = SQLiteDiscoveryRepository(connection)
            for candidate in result.candidates:
                queue.save(candidate)
            SQLiteActivityRepository(connection).save(ActivityEvent(
                id=result.trace.run.id, profile_id=DEMO_PROFILE_ID, kind=ActivityKind.AGENT_RUN,
                title="Live discovery finished", description=result.trace.run.summary,
                occurred_at=result.trace.run.finished_at,
            ))
        return result

    def discovery_candidates(self) -> tuple[DiscoveryCandidate, ...]:
        with self.database.transaction() as connection:
            return SQLiteDiscoveryRepository(connection).list()

    def dismiss_discovery_candidate(self, candidate_id: str) -> None:
        with self.database.transaction() as connection:
            SQLiteDiscoveryRepository(connection).dismiss(candidate_id)
