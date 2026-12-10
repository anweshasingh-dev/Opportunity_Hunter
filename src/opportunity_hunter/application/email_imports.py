"""Reviewed email import with duplicate prevention and local evidence."""

from datetime import datetime
from hashlib import sha256
from uuid import uuid4

from opportunity_hunter.application.ports import (
    ActivityRepository,
    EvaluationRepository,
    OpportunityRepository,
    ProfileRepository,
)
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.common import aware_datetime
from opportunity_hunter.domain.models.document import quote_supported
from opportunity_hunter.domain.models.email_import import (
    EmailImportDecision,
    EmailImportResult,
    EmailSource,
)
from opportunity_hunter.domain.models.opportunity import (
    DeadlinePolicy,
    Opportunity,
    SourceKind,
    SourceSnapshot,
)
from opportunity_hunter.domain.services.eligibility import EligibilityEngine
from opportunity_hunter.domain.services.normalization import normalize_quotes


class EmailImportError(ValueError):
    """A safe, user-facing failure while importing a reviewed email."""


def reviewed_email_opportunity(
    source: EmailSource, decision: EmailImportDecision, *, now: datetime,
    verified_source: SourceSnapshot | None = None,
) -> Opportunity:
    """Build the exact reviewed listing; no non-source field is invented."""
    aware_datetime(now)
    if not decision.confirmed:
        raise EmailImportError("Review the email and confirm the import first.")
    if not quote_supported(decision.source_url, source.evidence_text):
        raise EmailImportError("The official link must come from the supplied email.")
    for quote in decision.requirement_quotes:
        if not quote_supported(quote, source.evidence_text):
            raise EmailImportError("A selected requirement is not supported by the email text.")
    if decision.deadline_quote is not None and not quote_supported(
        decision.deadline_quote, source.evidence_text,
    ):
        raise EmailImportError("The selected deadline is not supported by the email text.")

    if verified_source is None or verified_source.kind != SourceKind.OFFICIAL_PAGE:
        raise EmailImportError("Fetch and review the official source before importing an email.")
    if verified_source.url != decision.source_url:
        raise EmailImportError("The checked official source does not match the selected link.")
    claims = (
        decision.title, decision.provider, decision.description,
        *decision.requirement_quotes, *((decision.deadline_quote,) if decision.deadline_quote else ()),
    )
    if any(not quote_supported(claim, verified_source.text) for claim in claims):
        raise EmailImportError(
            "The reviewed email conflicts with the checked official page. "
            "Use exact page wording for title, provider and description; omit conflicting quotes "
            "and review all official requirements before confirming."
        )

    deadline_quotes = (decision.deadline_quote,) if decision.deadline_quote else ()
    fields = normalize_quotes(
        decision.requirement_quotes, deadline_quotes, decision.source_url,
    )
    primary_deadline = fields.deadlines[0] if fields.deadlines else None
    policy = (
        DeadlinePolicy.FIXED if primary_deadline is not None
        else DeadlinePolicy.ROLLING if fields.rolling
        else DeadlinePolicy.UNSPECIFIED
    )
    identity = sha256(decision.source_url.encode("utf-8")).hexdigest()[:24]
    import_note = (
        f"Imported from a reviewed email received {source.received_at.date().isoformat()}. "
        "The email claims were checked against the stored official-page snapshot. "
        "Literal support does not prove completeness; review the official requirements before applying."
    )
    return Opportunity(
        id=f"email-{identity}",
        title=decision.title,
        provider=decision.provider,
        description=decision.description,
        category=decision.category,
        is_synthetic=False,
        source=SourceSnapshot(
            id=f"email-retrieval-{source.content_hash[:24]}",
            url=decision.source_url,
            retrieved_at=source.received_at,
            text=source.evidence_text,
            kind=SourceKind.EMAIL,
            label=source.subject,
        ),
        verified_official_source=verified_source,
        criteria=fields.criteria,
        eligibility_open_to_all=fields.open_to_all,
        unresolved_requirements=fields.unresolved_requirements,
        unresolved_deadlines=fields.unresolved_deadlines,
        deadline_policy=policy,
        deadlines=fields.deadlines,
        primary_deadline_id=primary_deadline.id if primary_deadline is not None else None,
        import_note=import_note,
    )


class EmailImportService:
    def __init__(
        self,
        opportunities: OpportunityRepository,
        profiles: ProfileRepository,
        evaluations: EvaluationRepository,
        activity: ActivityRepository,
    ) -> None:
        self.opportunities = opportunities
        self.profiles = profiles
        self.evaluations = evaluations
        self.activity = activity

    def import_email(
        self, profile_id: str, source: EmailSource, decision: EmailImportDecision, *,
        as_of: datetime, now: datetime, verified_source: SourceSnapshot | None = None,
    ) -> EmailImportResult:
        aware_datetime(as_of)
        aware_datetime(now)
        profile = self.profiles.get(profile_id)
        if profile is None:
            raise EmailImportError("The local profile is unavailable. Reload the workspace.")
        candidate = reviewed_email_opportunity(source, decision, now=now, verified_source=verified_source)
        assert verified_source is not None  # Enforced by reviewed_email_opportunity.
        existing = self.opportunities.get_by_url(candidate.source.url)
        if existing is not None:
            if existing.source.kind != SourceKind.EMAIL:
                raise EmailImportError(
                    "This link already belongs to a listing imported from an official page. "
                    "Open that listing in Discover instead of creating an email duplicate."
                )
            verified_update = False
            if existing.source.content_hash == candidate.source.content_hash:
                old_check = existing.verified_official_source
                if old_check is not None and old_check.content_hash == verified_source.content_hash:
                    # Re-fetching unchanged evidence is a no-op, despite a new retrieval ID/time.
                    candidate = candidate.model_copy(update={
                        "source": existing.source, "verified_official_source": old_check,
                    })
                elif old_check is None or verified_source.retrieved_at > old_check.retrieved_at:
                    candidate = candidate.model_copy(update={
                        "source": SourceSnapshot.model_validate({
                            **candidate.source.model_dump(),
                            "id": f"email-retrieval-{source.content_hash[:24]}-verified-{verified_source.content_hash[:12]}",
                        }),
                    })
                    verified_update = True
                else:
                    raise EmailImportError("A newer official-source check is already saved for this email.")
            if existing.source.id == candidate.source.id:
                if existing == candidate:
                    return EmailImportResult(
                        opportunity_id=existing.id, created=False, changed=False,
                    )
                raise EmailImportError(
                    "This email is already imported with different reviewed details. "
                    "Open the existing listing, or use a different official link for a new record."
                )
            if existing.source.retrieved_at >= candidate.source.retrieved_at and not verified_update:
                raise EmailImportError(
                    "A newer or equally recent email update for this link is already saved."
                )
        self.opportunities.save(candidate)
        evaluation = EligibilityEngine().evaluate(profile, candidate, as_of=as_of)
        self.evaluations.save(evaluation)
        created = existing is None
        self.activity.save(ActivityEvent(
            id=str(uuid4()),
            profile_id=profile_id,
            kind=ActivityKind.EMAIL_IMPORTED,
            title="Email opportunity imported" if created else "Email opportunity updated",
            description=(
                f"{candidate.title}\nEmail: {source.subject}\nLinked source: {candidate.source.url}\n"
                f"Eligibility: {evaluation.status.value}; availability: {evaluation.availability.value}."
            ),
            occurred_at=now,
        ))
        return EmailImportResult(
            opportunity_id=candidate.id, created=created, changed=True,
        )
