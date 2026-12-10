"""Verified-fact drafting with deterministic rendering and claim enforcement."""

from datetime import datetime
from uuid import NAMESPACE_URL, uuid4, uuid5

from opportunity_hunter.application.ports import (
    ActivityRepository,
    ApplicationDraftRepository,
    ApplicationWorkspaceRepository,
    OpportunityRepository,
    ProfileRepository,
)
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.application import ChecklistItemKind
from opportunity_hunter.domain.models.common import aware_datetime
from opportunity_hunter.domain.models.draft import (
    ApplicationDraft,
    DraftFact,
    DraftProposal,
    DraftRequest,
    DraftRequirement,
    DraftSection,
    DraftSelection,
    DraftStatus,
)
from opportunity_hunter.domain.models.profile import FactValue, VerificationState


class DraftingError(ValueError):
    """A safe, user-facing drafting failure."""


def display_fact_value(value: FactValue) -> str:
    if isinstance(value, tuple):
        return ", ".join(value)
    if type(value) is bool:
        return "yes" if value else "no"
    return str(value)


def deterministic_proposal(request: DraftRequest, *, note: str | None = None) -> DraftProposal:
    """Select only the verified fact whose field directly supports each requirement."""
    selections: list[DraftSelection] = []
    for requirement in request.requirements:
        fact_ids = tuple(
            fact.id for fact in request.facts
            if requirement.profile_field is not None and fact.field == requirement.profile_field
        )
        selections.append(DraftSelection(requirement_id=requirement.id, fact_ids=fact_ids))
    return DraftProposal(
        provider="deterministic",
        model="verified-fact-template",
        prompt_version="verified-draft-v1",
        selections=tuple(selections),
        note=note or "Created locally without a model.",
    )


class DraftingService:
    def __init__(
        self,
        profiles: ProfileRepository,
        opportunities: OpportunityRepository,
        workspaces: ApplicationWorkspaceRepository,
        drafts: ApplicationDraftRepository,
        activity: ActivityRepository,
    ) -> None:
        self.profiles = profiles
        self.opportunities = opportunities
        self.workspaces = workspaces
        self.drafts = drafts
        self.activity = activity

    def prepare(
        self, profile_id: str, workspace_id: str, *, as_of: datetime,
    ) -> DraftRequest:
        aware_datetime(as_of)
        workspace = self.workspaces.get(workspace_id)
        if workspace is None or workspace.profile_id != profile_id:
            raise LookupError(f"Application workspace not found: {workspace_id}")
        profile = self.profiles.get(profile_id)
        if profile is None:
            raise LookupError(f"Profile not found: {profile_id}")
        latest_source = self.opportunities.get(workspace.opportunity_id)
        if latest_source is None or latest_source.source.id != workspace.snapshot_id:
            raise DraftingError("The source changed. Refresh Applications before preparing or approving a draft.")
        opportunity = self.opportunities.get_snapshot(workspace.snapshot_id)
        if opportunity is None or opportunity.id != workspace.opportunity_id:
            raise DraftingError("The application source snapshot is unavailable.")
        facts = tuple(
            DraftFact(
                id=fact.id,
                field=fact.field,
                value=fact.value,
                evidence_type=fact.evidence_type,
                evidence_ref=fact.evidence_ref,
            )
            for fact in profile.facts
            if fact.verification == VerificationState.VERIFIED
            and fact.verified_at is not None
            and fact.verified_at <= as_of
        )
        criterion_fields = {
            str(uuid5(NAMESPACE_URL, f"{workspace.id}:requirement:{criterion.id}")): criterion.field
            for criterion in opportunity.criteria
        }
        requirements = tuple(
            DraftRequirement(
                id=item.id,
                label=item.label,
                source_excerpt=item.source_excerpt,
                profile_field=criterion_fields.get(item.id),
            )
            for item in workspace.checklist
            if item.kind in {
                ChecklistItemKind.REQUIREMENT,
                ChecklistItemKind.UNRESOLVED_REQUIREMENT,
            }
        )
        return DraftRequest(
            workspace_id=workspace.id,
            profile_id=profile.id,
            profile_version=profile.version,
            opportunity_id=opportunity.id,
            opportunity_title=opportunity.title,
            snapshot_id=workspace.snapshot_id,
            facts=facts,
            requirements=requirements,
        )

    def create(
        self, request: DraftRequest, proposal: DraftProposal, *, as_of: datetime, now: datetime,
        edits: dict[str, str] | None = None,
    ) -> ApplicationDraft:
        aware_datetime(now)
        current = self.prepare(request.profile_id, request.workspace_id, as_of=as_of)
        if current != request:
            raise DraftingError("The profile or application changed. Create a fresh draft.")
        latest = self.drafts.latest(request.workspace_id)
        revision = latest.revision + 1 if latest is not None else 1
        draft_id = str(uuid4())
        sections = self._render_sections(draft_id, request, proposal)
        if edits:
            revised_sections: list[DraftSection] = []
            for section in sections:
                new_text = edits.get(section.requirement_ids[0], section.text).strip()
                if not new_text:
                    raise DraftingError("Draft text cannot be empty. Add text before saving.")
                revised_sections.append(section.model_copy(update={
                    "text": new_text,
                    "user_edited": new_text != section.text,
                    "supported": section.supported and " ".join(new_text.split()) == " ".join(section.text.split()),
                    "warning": (
                        "Free-form wording cannot be verified from citation IDs. Restore the evidence template "
                        "before approval; your edited draft can still be saved."
                        if " ".join(new_text.split()) != " ".join(section.text.split()) else section.warning
                    ),
                }))
            sections = tuple(revised_sections)
        draft = ApplicationDraft(
            id=draft_id,
            workspace_id=request.workspace_id,
            profile_id=request.profile_id,
            profile_version=request.profile_version,
            opportunity_id=request.opportunity_id,
            snapshot_id=request.snapshot_id,
            revision=revision,
            provider=proposal.provider,
            model=proposal.model,
            prompt_version=proposal.prompt_version,
            note=proposal.note,
            created_at=now,
            sections=sections,
        )
        self.drafts.save(draft)
        self.activity.save(ActivityEvent(
            id=str(uuid4()),
            profile_id=request.profile_id,
            kind=ActivityKind.DRAFT_CREATED if revision == 1 else ActivityKind.DRAFT_REVISED,
            title="Verified draft created" if revision == 1 else "Application draft revised",
            description=(
                f"Draft revision {revision} for {request.opportunity_title}; "
                f"{sum(item.supported for item in sections)} of {len(sections)} sections supported."
            ),
            occurred_at=now,
        ))
        return draft

    def revise(
        self, profile_id: str, workspace_id: str,
        selections: dict[str, tuple[str, ...]], *, as_of: datetime, now: datetime,
        edits: dict[str, str] | None = None,
    ) -> ApplicationDraft:
        request = self.prepare(profile_id, workspace_id, as_of=as_of)
        known_requirements = {item.id for item in request.requirements}
        if set(selections) - known_requirements:
            raise DraftingError("The draft contains an unknown requirement.")
        if set(edits or {}) - known_requirements:
            raise DraftingError("The draft contains text for an unknown requirement.")
        proposal = DraftProposal(
            provider="local-review",
            model="verified-selection-editor",
            prompt_version="verified-draft-v1",
            selections=tuple(
                DraftSelection(requirement_id=item.id, fact_ids=selections.get(item.id, ()))
                for item in request.requirements
            ),
            note="Revised locally from explicit verified-fact selections.",
        )
        draft = self.create(request, proposal, as_of=as_of, now=now, edits=edits)
        return draft

    def approve(
        self, profile_id: str, draft_id: str, *, as_of: datetime, now: datetime,
        reviewed_edits: bool = False,
    ) -> ApplicationDraft:
        aware_datetime(now)
        draft = self.drafts.get(draft_id)
        if draft is None or draft.profile_id != profile_id:
            raise LookupError(f"Application draft not found: {draft_id}")
        latest = self.drafts.latest(draft.workspace_id)
        if latest is None or latest.id != draft.id:
            raise DraftingError("Only the latest draft revision can be approved.")
        request = self.prepare(profile_id, draft.workspace_id, as_of=as_of)
        if request.profile_version != draft.profile_version or request.snapshot_id != draft.snapshot_id:
            raise DraftingError("The profile or source changed. Create a fresh draft before approval.")
        available_ids = {fact.id for fact in request.facts}
        if any(set(section.fact_ids) - available_ids for section in draft.sections):
            raise DraftingError("A cited fact is no longer verified for this date. Create a fresh draft.")
        # Re-render citations to check legacy drafts too; review alone cannot verify arbitrary prose.
        canonical = self._render_sections(draft.id, request, DraftProposal(
            provider="local-validation", model="verified-fact-template", prompt_version="verified-draft-v1",
            selections=tuple(DraftSelection(
                requirement_id=section.requirement_ids[0], fact_ids=section.fact_ids,
            ) for section in draft.sections),
        ))
        if any(
            not expected.supported or " ".join(expected.text.split()) != " ".join(actual.text.split())
            for actual, expected in zip(draft.sections, canonical, strict=True)
        ):
            raise DraftingError(
                "This draft contains unsupported wording. Restore the verified-fact template before approval."
            )
        if not draft.is_fully_supported:
            raise DraftingError("Resolve every unsupported section before approving this draft.")
        if any(section.user_edited for section in draft.sections) and not reviewed_edits:
            raise DraftingError("Review your edited wording and confirm it is accurate before approval.")
        if draft.status == DraftStatus.APPROVED:
            return draft
        approved = ApplicationDraft.model_validate({
            **draft.model_dump(), "status": DraftStatus.APPROVED, "approved_at": now,
        })
        self.drafts.save(approved)
        self.activity.save(ActivityEvent(
            id=str(uuid4()), profile_id=profile_id, kind=ActivityKind.DRAFT_APPROVED,
            title="Application draft approved",
            description=f"Approved revision {draft.revision}; no application was submitted.",
            occurred_at=now,
        ))
        return approved

    @staticmethod
    def _render_sections(
        draft_id: str, request: DraftRequest, proposal: DraftProposal,
    ) -> tuple[DraftSection, ...]:
        facts = {item.id: item for item in request.facts}
        proposed: dict[str, list[str]] = {}
        for selection in proposal.selections:
            proposed.setdefault(selection.requirement_id, []).extend(selection.fact_ids)
        sections: list[DraftSection] = []
        for requirement in request.requirements:
            selected = tuple(dict.fromkeys(proposed.get(requirement.id, ())))
            unknown = tuple(item for item in selected if item not in facts)
            known = tuple(facts[item] for item in selected if item in facts)
            mismatched = tuple(
                fact for fact in known
                if requirement.profile_field is not None and fact.field != requirement.profile_field
            )
            supported = requirement.profile_field is not None and bool(known) and not unknown and not mismatched
            if supported:
                evidence = "; ".join(
                    f"{fact.field.value.replace('_', ' ')}: {display_fact_value(fact.value)}"
                    for fact in known
                )
                text = f"For {requirement.label}, my profile says: {evidence}."
                warning = None
                fact_ids = tuple(fact.id for fact in known)
            else:
                text = "[Add a directly relevant verified profile fact before using this section.]"
                if unknown:
                    warning = "The generator cited a fact that is not in the verified allowlist."
                elif mismatched:
                    warning = "The selected fact does not support this requirement."
                else:
                    warning = "No directly relevant verified profile fact is available."
                fact_ids = ()
            sections.append(DraftSection(
                id=str(uuid5(NAMESPACE_URL, f"{draft_id}:{requirement.id}")),
                heading=requirement.label,
                text=text,
                fact_ids=fact_ids,
                requirement_ids=(requirement.id,),
                supported=supported,
                warning=warning,
            ))
        return tuple(sections)
