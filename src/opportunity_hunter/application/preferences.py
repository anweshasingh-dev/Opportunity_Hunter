"""Explicit confirmation and versioning for special-note preferences."""

from datetime import datetime
from uuid import uuid4

from opportunity_hunter.application.ports import (
    ActivityRepository,
    PreferenceRepository,
    ProfileRepository,
)
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.common import aware_datetime
from opportunity_hunter.domain.models.opportunity import CommunicationLoad, OpportunityType
from opportunity_hunter.domain.models.preferences import (
    UserPreferences,
    WorkModePreference,
)

from opportunity_hunter.domain.services.preferences import PreferenceParser


class PreferenceService:
    def __init__(
        self, profiles: ProfileRepository, preferences: PreferenceRepository,
        activity: ActivityRepository,
    ) -> None:
        self.profiles = profiles
        self.preferences = preferences
        self.activity = activity

    def save(
        self,
        profile_id: str,
        *,
        expected_version: int,
        raw_notes: str,
        priority_categories: tuple[OpportunityType, ...],
        work_mode: WorkModePreference,
        min_hours_per_week: int | None,
        max_hours_per_week: int | None,
        meeting_load: CommunicationLoad,
        confirmed: bool,
        now: datetime,
    ) -> UserPreferences:
        aware_datetime(now)
        if not confirmed:
            raise ValueError("Review and confirm these preferences before saving them.")
        if not raw_notes.strip():
            raise ValueError("Add the special notes that these preferences came from.")
        if self.profiles.get(profile_id) is None:
            raise LookupError(f"Profile not found: {profile_id}")
        current = self.preferences.get(profile_id)
        current_version = current.version if current else 0
        if expected_version != current_version:
            raise ValueError(
                "These preferences changed in another session. Reload them before saving."
            )
        saved = UserPreferences(
            profile_id=profile_id,
            version=current_version + 1,
            raw_notes=raw_notes,
            priority_categories=priority_categories,
            work_mode=work_mode,
            min_hours_per_week=min_hours_per_week,
            max_hours_per_week=max_hours_per_week,
            meeting_load=meeting_load,
            confirmed_at=now,
            updated_at=now,
        )
        self.preferences.save(saved)
        self.activity.save(ActivityEvent(
            id=str(uuid4()),
            profile_id=profile_id,
            kind=ActivityKind.PREFERENCES_SAVED,
            title="Special notes saved",
            description=(
                f"Saved confirmed preference version {saved.version}. "
                "Preferences are shown separately and do not change eligibility."
            ),
            occurred_at=now,
        ))
        return saved
