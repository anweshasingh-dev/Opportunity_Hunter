"""Versioned profile editing with explicit verification of changed facts."""

from collections.abc import Mapping
from datetime import datetime, timezone
from uuid import uuid4

from opportunity_hunter.application.ports import ActivityRepository, ProfileRepository
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.common import aware_datetime
from opportunity_hunter.domain.models.document import (
    DocumentBundleConfirmation,
    DocumentFieldConfirmation,
    DocumentText,
    quote_supported,
)
from opportunity_hunter.domain.services.document_evidence import document_value_supported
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

    def apply_document_fields(
        self, profile_id: str, *, expected_version: int, document: DocumentText,
        confirmations: tuple[DocumentFieldConfirmation, ...], confirmed: bool,
        as_of: datetime, now: datetime,
    ) -> UserProfile:
        """Persist only the user's explicit, quote-supported document choices."""
        if not confirmations:
            raise ValueError("Select at least one extracted field to save.")
        bundle_confirmations = tuple(
            DocumentBundleConfirmation(
                file_name=document.file_name,
                content_hash=document.content_hash,
                field=item.field,
                value=item.value,
                quote=item.quote,
                page_number=item.page_number,
            )
            for item in confirmations
        )
        return self.apply_document_bundle(
            profile_id,
            expected_version=expected_version,
            documents=(document,),
            confirmations=bundle_confirmations,
            confirmed=confirmed,
            as_of=as_of,
            now=now,
        )

    def apply_document_bundle(
        self, profile_id: str, *, expected_version: int,
        documents: tuple[DocumentText, ...],
        confirmations: tuple[DocumentBundleConfirmation, ...] = (),
        display_name: str | None = None,
        goals: tuple[str, ...] | None = None,
        confirmed: bool, as_of: datetime, now: datetime,
    ) -> UserProfile:
        """Persist reviewed display name, goals and quote-supported facts from uploaded documents."""
        aware_datetime(as_of)
        aware_datetime(now)
        if not confirmed:
            raise ValueError("Confirm the selected document fields before saving them.")
        if not documents:
            raise ValueError("At least one extracted document is required.")
        if len({item.field for item in confirmations}) != len(confirmations):
            raise ValueError("each document field may be saved only once")

        current = self.profiles.get(profile_id)
        if current is None:
            raise LookupError(f"Profile not found: {profile_id}")
        if current.version != expected_version:
            raise ValueError(
                "This profile changed in another session. Reload it before saving document fields."
            )

        by_doc = {(doc.file_name, doc.content_hash): doc for doc in documents}
        facts = {fact.field: fact for fact in current.facts}
        changed = False

        for confirmation in confirmations:
            document = by_doc.get((confirmation.file_name, confirmation.content_hash))
            if document is None:
                raise ValueError(f"Missing extracted source for {confirmation.field.value}.")
            page = document.page_for(confirmation.page_number)
            if page is None or not quote_supported(confirmation.quote, page.text):
                raise ValueError(
                    f"The document does not support the proposed {confirmation.field.value} value."
                )
            if not document_value_supported(confirmation.field, confirmation.value, confirmation.quote):
                raise ValueError(
                    f"The quote does not explicitly support the selected {confirmation.field.value} value. "
                    "Use the value stated in the quote, or enter and confirm it manually in Profile."
                )
            existing = facts.get(confirmation.field)
            if existing and existing.value == confirmation.value:
                if (
                    existing.verification == VerificationState.VERIFIED
                    and existing.evidence_type == EvidenceType.DOCUMENT
                    and existing.evidence_quote == confirmation.quote
                    and existing.evidence_page == confirmation.page_number
                    and existing.evidence_file == document.file_name
                ):
                    continue
                facts[confirmation.field] = ProfileFact(
                    id=existing.id, field=confirmation.field, value=confirmation.value,
                    evidence_type=EvidenceType.DOCUMENT,
                    evidence_quote=confirmation.quote,
                    evidence_page=confirmation.page_number,
                    evidence_file=document.file_name,
                    evidence_ref=(
                        f"document:{document.content_hash[:24]}:"
                        f"p{confirmation.page_number}:{confirmation.field.value}"
                    ),
                    verification=VerificationState.VERIFIED, verified_at=as_of,
                )
                changed = True
                continue
            facts[confirmation.field] = ProfileFact(
                id=existing.id if existing else str(uuid4()),
                field=confirmation.field, value=confirmation.value,
                evidence_type=EvidenceType.DOCUMENT,
                evidence_quote=confirmation.quote,
                evidence_page=confirmation.page_number,
                evidence_file=document.file_name,
                evidence_ref=(
                    f"document:{document.content_hash[:24]}:"
                    f"p{confirmation.page_number}:{confirmation.field.value}"
                ),
                verification=VerificationState.VERIFIED, verified_at=as_of,
            )
            changed = True

        next_name = display_name.strip() if display_name and display_name.strip() else current.display_name
        next_goals = goals if goals is not None else current.goals
        if next_name != current.display_name or next_goals != current.goals:
            changed = True

        candidate = UserProfile(
            id=current.id, display_name=next_name, version=current.version,
            is_synthetic=current.is_synthetic, goals=next_goals,
            facts=tuple(facts.values()),
        )
        if not changed or candidate == current:
            return current
        updated = UserProfile.model_validate(
            {**candidate.model_dump(), "version": current.version + 1}
        )
        self.profiles.save(updated)
        file_names = ", ".join(dict.fromkeys(doc.file_name for doc in documents))
        self.activity.save(ActivityEvent(
            id=str(uuid4()), profile_id=profile_id,
            kind=ActivityKind.PROFILE_DOCUMENT_IMPORTED,
            title="Profile updated from document",
            description=(
                f"Saved profile version {updated.version} from {file_names}; "
                f"{len(confirmations)} reviewed field(s) were explicitly confirmed. "
                "The uploaded file was not stored."
            ),
            occurred_at=now,
        ))
        return updated
