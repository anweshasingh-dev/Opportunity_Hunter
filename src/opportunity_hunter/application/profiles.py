"""Versioned profile editing with explicit verification of changed facts."""

from collections.abc import Mapping
from datetime import datetime, timezone
from uuid import uuid4

from opportunity_hunter.application.ports import ActivityRepository, ProfileRepository
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.profile import (
    EvidenceType, FactValue, ProfileFact, ProfileField, UserProfile, VerificationState,
)


class ProfileService:
    def __init__(self, profiles: ProfileRepository, activity: ActivityRepository) -> None:
        self.profiles = profiles
        self.activity = activity

    def update(
        self, profile_id: str, *, expected_version: int, display_name: str,
        goals: tuple[str, ...], values: Mapping[ProfileField, FactValue | None],
        confirm_changed_facts: bool, as_of: datetime,
    ) -> UserProfile:
        current = self.profiles.get(profile_id)
        if current is None:
            raise LookupError(f"Profile not found: {profile_id}")
        if current.version != expected_version:
            raise ValueError("This profile changed in another session. Reload the saved profile before saving.")
        facts = {fact.field: fact for fact in current.facts}
        for field, value in values.items():
            existing = facts.get(field)
            if value is None:
                facts.pop(field, None)
                continue
            # Existing evidence remains intact when its value is unchanged.
            if existing and existing.value == value:
                if not confirm_changed_facts or existing.verification == VerificationState.VERIFIED:
                    continue
            facts[field] = ProfileFact(
                id=existing.id if existing else str(uuid4()), field=field, value=value,
                evidence_type=EvidenceType.SYNTHETIC if current.is_synthetic else EvidenceType.USER_CONFIRMATION,
                evidence_ref=f"profile-editor:{profile_id}:v{current.version + 1}:{field.value}",
                verification=VerificationState.VERIFIED if confirm_changed_facts else VerificationState.UNVERIFIED,
                verified_at=as_of if confirm_changed_facts else None,
            )
        candidate = UserProfile(
            id=current.id, display_name=display_name, version=current.version,
            is_synthetic=current.is_synthetic, goals=goals, facts=tuple(facts.values()),
        )
        if candidate == current:
            return current
        updated = UserProfile.model_validate(
            {**candidate.model_dump(), "version": current.version + 1}
        )
        self.profiles.save(updated)
        self.activity.save(ActivityEvent(
            id=str(uuid4()), profile_id=profile_id, kind=ActivityKind.PROFILE_UPDATED,
            title="Profile updated",
            description=f"Saved profile version {updated.version}. Previous evidence remains in history.",
            occurred_at=datetime.now(timezone.utc),
        ))
        return updated
