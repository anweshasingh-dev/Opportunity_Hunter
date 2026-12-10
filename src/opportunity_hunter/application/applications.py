"""Application workspace creation and explicit checklist updates."""

from dataclasses import dataclass
from datetime import datetime
from uuid import NAMESPACE_URL, uuid4, uuid5

from opportunity_hunter.application.ports import (
    ActivityRepository,
    ApplicationWorkspaceRepository,
    OpportunityRepository,
    ProfileRepository,
    SavedMatchRepository,
)
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.application import (
    ApplicationWorkspace,
    ChecklistItem,
    ChecklistItemKind,
    ChecklistItemState,
)
from opportunity_hunter.domain.models.common import aware_datetime
from opportunity_hunter.domain.models.eligibility import CheckStatus
from opportunity_hunter.domain.models.opportunity import DeadlinePolicy, Opportunity
from opportunity_hunter.domain.models.profile import (
    ProfileField,
    UserProfile,
    VerificationState,
)
from opportunity_hunter.domain.services.eligibility import EligibilityEngine


@dataclass(frozen=True)
class StartApplicationResult:
    workspace: ApplicationWorkspace
    created: bool


class ApplicationService:
    def __init__(
        self,
        profiles: ProfileRepository,
        opportunities: OpportunityRepository,
        saved: SavedMatchRepository,
        workspaces: ApplicationWorkspaceRepository,
        activity: ActivityRepository,
    ) -> None:
        self.profiles = profiles
        self.opportunities = opportunities
        self.saved = saved
        self.workspaces = workspaces
        self.activity = activity

    def start(
        self, profile_id: str, opportunity_id: str, *, as_of: datetime, now: datetime,
    ) -> StartApplicationResult:
        aware_datetime(as_of)
        aware_datetime(now)
        existing = self.workspaces.get_for_opportunity(profile_id, opportunity_id)
        if existing is not None:
            return StartApplicationResult(self.synchronize(
                profile_id, existing.id, as_of=as_of, now=now,
            ), created=False)
        profile = self.profiles.get(profile_id)
        if profile is None:
            raise LookupError(f"Profile not found: {profile_id}")
        opportunity = self.opportunities.get(opportunity_id)
        if opportunity is None:
            raise LookupError(f"Opportunity not found: {opportunity_id}")
        if opportunity_id not in self.saved.list_ids(profile_id):
            raise ValueError("Save this opportunity before starting an application.")
        workspace_id = str(uuid5(NAMESPACE_URL, f"application:{profile_id}:{opportunity_id}"))
        workspace = ApplicationWorkspace(
            id=workspace_id,
            profile_id=profile.id,
            profile_version=profile.version,
            opportunity_id=opportunity.id,
            snapshot_id=opportunity.source.id,
            created_at=now,
            updated_at=now,
            checklist=build_checklist(workspace_id, profile, opportunity, as_of=as_of),
        )
        self.workspaces.save(workspace)
        self.activity.save(ActivityEvent(
            id=str(uuid4()),
            profile_id=profile_id,
            kind=ActivityKind.APPLICATION_STARTED,
            title="Application started",
            description=opportunity.title,
            occurred_at=now,
        ))
        return StartApplicationResult(workspace, created=True)

    def update_states(
        self, profile_id: str, workspace_id: str,
        states: dict[str, ChecklistItemState], *, as_of: datetime, now: datetime,
    ) -> ApplicationWorkspace:
        aware_datetime(as_of)
        aware_datetime(now)
        workspace = self.workspaces.get(workspace_id)
        if workspace is None or workspace.profile_id != profile_id:
            raise LookupError(f"Application workspace not found: {workspace_id}")
        profile = self.profiles.get(profile_id)
        if profile is None:
            raise LookupError(f"Profile not found: {profile_id}")
        known_ids = {item.id for item in workspace.checklist}
        unknown = set(states) - known_ids
        if unknown:
            raise ValueError("The checklist contains an unknown item.")
        changed = False
        resolved_profile_fact = False
        checklist: list[ChecklistItem] = []
        for item in workspace.checklist:
            state = states.get(item.id, item.state)
            if item.missing_profile_field is not None and state != ChecklistItemState.MISSING:
                fact = profile.fact_for(item.missing_profile_field)
                if (
                    fact is None
                    or fact.verification != VerificationState.VERIFIED
                    or fact.verified_at is None
                    or fact.verified_at > as_of
                ):
                    raise ValueError("Update the missing profile fact before changing this item.")
                item = ChecklistItem.model_validate({
                    **item.model_dump(),
                    "description": (
                        f"The {item.missing_profile_field.value.replace('_', ' ')} profile fact "
                        "is now verified. Confirm it satisfies this requirement."
                    ),
                    "missing_profile_field": None,
                })
                resolved_profile_fact = True
            changed = changed or state != item.state
            checklist.append(ChecklistItem.model_validate({
                **item.model_dump(), "state": state,
            }))
        if not changed:
            return workspace
        updated = ApplicationWorkspace.model_validate({
            **workspace.model_dump(),
            "checklist": tuple(checklist),
            "updated_at": now,
            "profile_version": profile.version if resolved_profile_fact else workspace.profile_version,
        })
        self.workspaces.save(updated)
        self.activity.save(ActivityEvent(
            id=str(uuid4()),
            profile_id=profile_id,
            kind=ActivityKind.CHECKLIST_UPDATED,
            title="Application checklist updated",
            description=f"Updated checklist for {workspace.opportunity_id}.",
            occurred_at=now,
        ))
        return updated



    def synchronize(
        self, profile_id: str, workspace_id: str, *, as_of: datetime, now: datetime,
    ) -> ApplicationWorkspace:
        """Refresh a changed source while preserving only unchanged checklist progress."""
        workspace = self.workspaces.get(workspace_id)
        if workspace is None or workspace.profile_id != profile_id:
            raise LookupError("The application workspace is unavailable.")
        opportunity = self.opportunities.get(workspace.opportunity_id)
        profile = self.profiles.get(profile_id)
        if opportunity is None or profile is None:
            raise LookupError("The application source or profile is unavailable.")
        if workspace.snapshot_id == opportunity.source.id:
            return workspace
        previous_source = self.opportunities.get_snapshot(workspace.snapshot_id)
        old_items = {item.id: item for item in workspace.checklist}
        items = []
        for item in build_checklist(workspace.id, profile, opportunity, as_of=as_of):
            old = old_items.get(item.id)
            if old is not None and old.model_dump(exclude={"state"}) == item.model_dump(exclude={"state"}):
                item = item.model_copy(update={"state": old.state})
            items.append(item)
        updated = ApplicationWorkspace.model_validate({
            **workspace.model_dump(), "snapshot_id": opportunity.source.id,
            "profile_version": profile.version, "checklist": tuple(items), "updated_at": now,
        })
        self.workspaces.save(updated)
        old_deadline = previous_source.primary_deadline if previous_source else None
        new_deadline = opportunity.primary_deadline
        self.activity.save(ActivityEvent(
            id=str(uuid4()), profile_id=profile_id, kind=ActivityKind.CHECKLIST_UPDATED,
            title="Application source changed",
            description=(
                f"Updated checklist for {opportunity.title}. "
                f"Previous primary deadline: {old_deadline.at.isoformat() if old_deadline else 'unknown'}. "
                f"Current primary deadline: {new_deadline.at.isoformat() if new_deadline else 'unknown'}. "
                "Changed tasks need review; unchanged task progress was preserved."
            ), occurred_at=now,
        ))
        return updated


def build_checklist(
    workspace_id: str, profile: UserProfile, opportunity: Opportunity, *, as_of: datetime,
) -> tuple[ChecklistItem, ...]:
    """Build a stable checklist solely from the stored source and profile evaluation."""
    evaluation = EligibilityEngine().evaluate(profile, opportunity, as_of=as_of)
    items: list[ChecklistItem] = []

    def add(
        key: str,
        *,
        kind: ChecklistItemKind,
        label: str,
        description: str,
        state: ChecklistItemState,
        source_excerpt: str | None = None,
        missing_profile_field: ProfileField | None = None,
        due_at: datetime | None = None,
    ) -> None:
        items.append(ChecklistItem(
            id=str(uuid5(NAMESPACE_URL, f"{workspace_id}:{key}")),
            kind=kind,
            label=label,
            description=description,
            state=state,
            source_excerpt=source_excerpt,
            missing_profile_field=missing_profile_field,
            due_at=due_at,
        ))

    for result in evaluation.results:
        criterion = next(item for item in opportunity.criteria if item.id == result.criterion_id)
        add(
            f"requirement:{result.criterion_id}",
            kind=ChecklistItemKind.REQUIREMENT,
            label=criterion.label,
            description=result.reason,
            state=(ChecklistItemState.READY if result.status == CheckStatus.PASS
                   else ChecklistItemState.MISSING),
            source_excerpt=result.source_excerpt,
            missing_profile_field=(result.field if result.status == CheckStatus.UNKNOWN else None),
        )
    for index, quote in enumerate(opportunity.unresolved_requirements):
        add(
            f"unresolved-requirement:{index}",
            kind=ChecklistItemKind.UNRESOLVED_REQUIREMENT,
            label=f"Review unresolved requirement {index + 1}",
            description="Confirm this requirement against the official source before applying.",
            state=ChecklistItemState.MISSING,
            source_excerpt=quote,
        )
    if not evaluation.results and not opportunity.unresolved_requirements:
        is_open = opportunity.eligibility_open_to_all
        add(
            "requirements-summary",
            kind=ChecklistItemKind.REQUIREMENT,
            label="Review open-to-all eligibility" if is_open else "Confirm eligibility requirements",
            description=("The source explicitly permits all applicants."
                         if is_open else "The source does not provide enough eligibility rules."),
            state=ChecklistItemState.READY if is_open else ChecklistItemState.MISSING,
            source_excerpt=opportunity.source.text,
        )
    for deadline in opportunity.deadlines:
        add(
            f"deadline:{deadline.id}",
            kind=ChecklistItemKind.DEADLINE,
            label=deadline.label,
            description=f"Plan for the {deadline.kind.value.replace('_', ' ')} deadline.",
            state=ChecklistItemState.READY,
            due_at=deadline.at,
        )
    for index, quote in enumerate(opportunity.unresolved_deadlines):
        add(
            f"unresolved-deadline:{index}",
            kind=ChecklistItemKind.UNRESOLVED_DEADLINE,
            label=f"Confirm unresolved deadline {index + 1}",
            description="Verify this date on the official source before applying.",
            state=ChecklistItemState.MISSING,
            source_excerpt=quote,
        )
    if not opportunity.deadlines and not opportunity.unresolved_deadlines:
        rolling = opportunity.deadline_policy == DeadlinePolicy.ROLLING
        add(
            "deadline-summary",
            kind=ChecklistItemKind.DEADLINE,
            label="Plan around the rolling application window" if rolling else "Confirm the application deadline",
            description=("Applications are accepted on a rolling basis."
                         if rolling else "No application deadline is recorded in the source."),
            state=ChecklistItemState.READY if rolling else ChecklistItemState.MISSING,
        )
    return tuple(items)
