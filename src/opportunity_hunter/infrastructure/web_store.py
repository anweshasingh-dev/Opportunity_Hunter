"""Composition boundary: UI calls this facade, never SQL or repository implementations."""

import os
from dataclasses import dataclass
from typing import ClassVar
from datetime import datetime, timezone
from pathlib import Path

from opportunity_hunter.application.catalog import CatalogService, OpportunityMatch
from opportunity_hunter.application.applications import ApplicationService, StartApplicationResult
from opportunity_hunter.application.drafting import (
    DraftingError,
    DraftingService,
    deterministic_proposal,
)
from opportunity_hunter.application.discovery_agent import (
    AgentLimits,
    AgentRunFailure,
    AgentTrace,
    DiscoveryAgent,
    persist_trace,
)
from opportunity_hunter.application.profiles import ProfileService
from opportunity_hunter.application.ingestion import (
    ImportDecision, ImportResult, ImportReviewError, ReviewedImportService,
)
from opportunity_hunter.domain.models.extraction import LivePreview
from opportunity_hunter.infrastructure.source_registry import source_allowed
from opportunity_hunter.application.live_discovery import LiveDiscoveryCoordinator, LiveDiscoveryResult
from opportunity_hunter.domain.models.discovery import DiscoveryCandidate, DiscoveryRequest
from opportunity_hunter.infrastructure.persistence.discovery_repository import SQLiteDiscoveryRepository
from opportunity_hunter.infrastructure.persistence.errors import DuplicateOpportunityError, SnapshotConflictError
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.application import ApplicationWorkspace, ChecklistItemState
from opportunity_hunter.domain.models.draft import ApplicationDraft, DraftFact
from opportunity_hunter.domain.models.profile import FactValue, ProfileField, UserProfile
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
from opportunity_hunter.infrastructure.persistence.saved_match_repository import SQLiteSavedMatchRepository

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


class WebStore:
    schema_version: ClassVar[int] = 6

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
            SQLiteActivityRepository(connection),
        )

    def load(self, *, as_of: datetime) -> Workspace:
        with self.database.transaction() as connection:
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
            return SQLiteApplicationWorkspaceRepository(connection).list(DEMO_PROFILE_ID)

    def application(self, workspace_id: str) -> ApplicationWorkspace | None:
        with self.database.transaction() as connection:
            workspace = SQLiteApplicationWorkspaceRepository(connection).get(workspace_id)
            return workspace if workspace and workspace.profile_id == DEMO_PROFILE_ID else None

    def update_application_checklist(
        self, workspace_id: str, states: dict[str, ChecklistItemState], *, as_of: datetime,
    ) -> ApplicationWorkspace:
        with self.database.transaction() as connection:
            return ApplicationService(
                SQLiteProfileRepository(connection),
                SQLiteOpportunityRepository(connection),
                SQLiteSavedMatchRepository(connection),
                SQLiteApplicationWorkspaceRepository(connection),
                SQLiteActivityRepository(connection),
            ).update_states(
                DEMO_PROFILE_ID, workspace_id, states, as_of=as_of,
                now=datetime.now(timezone.utc),
            )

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
