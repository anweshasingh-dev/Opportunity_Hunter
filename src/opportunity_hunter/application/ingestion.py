"""Reviewed, idempotent catalog import; transaction ownership stays with the caller."""

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
from uuid import uuid4

from pydantic import StrictBool

from opportunity_hunter.application.ports import (
    ActivityRepository, EvaluationRepository, OpportunityRepository, ProfileRepository,
)
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.common import DomainModel, Identifier, aware_datetime
from opportunity_hunter.domain.models.extraction import ExtractedOpportunity, LivePreview
from opportunity_hunter.domain.models.opportunity import (
    DeadlinePolicy, Opportunity, OpportunityType, SourceSnapshot,
)
from opportunity_hunter.domain.models.review import SourceReview
from opportunity_hunter.domain.services.eligibility import EligibilityEngine
from opportunity_hunter.domain.services.normalization import NORMALIZATION_VERSION, normalize_extraction


class ImportReviewError(ValueError):
    pass


class ImportDecision(DomainModel):
    confirmed: StrictBool
    category: OpportunityType
    primary_deadline_id: Identifier | None = None


@dataclass(frozen=True)
class ImportResult:
    opportunity: Opportunity
    changed: bool


def reviewed_opportunity(preview: LivePreview, decision: ImportDecision, *, now: datetime) -> Opportunity:
    aware_datetime(now)
    if not decision.confirmed:
        raise ImportReviewError("Review the official source and confirm the import first.")
    try:
        item = ExtractedOpportunity.model_validate_json(preview.extraction.opportunity.model_dump_json())
        source = SourceSnapshot.model_validate_json(preview.source.model_dump_json())
        item.verify_against(source.text)
    except ValueError:
        raise ImportReviewError("The preview evidence is invalid. Fetch a new preview before importing.") from None
    fields = normalize_extraction(item, source.url)
    selected = decision.primary_deadline_id
    if selected is not None and (
        fields.unresolved_deadlines or selected not in {deadline.id for deadline in fields.deadlines}
    ):
        raise ImportReviewError("Select a supported participation deadline, or leave availability unknown.")
    policy = (
        DeadlinePolicy.FIXED if selected else
        DeadlinePolicy.ROLLING if fields.rolling else DeadlinePolicy.UNSPECIFIED
    )
    identity = sha256(source.url.encode("utf-8")).hexdigest()[:24]
    review_identity = sha256(
        json.dumps({
            "retrieval_id": source.id, "url": source.url, "content_hash": source.content_hash,
            "extraction": item.model_dump(mode="json"), "decision": decision.model_dump(mode="json"),
            "provider": preview.extraction.provider, "model": preview.extraction.model,
            "prompt": preview.extraction.prompt_version, "normalization": NORMALIZATION_VERSION,
        }, sort_keys=True).encode("utf-8")
    ).hexdigest()[:32]
    return Opportunity(
        id=f"live-{identity}", title=item.title.value,
        provider=item.provider.value if item.provider else "Provider not stated",
        description=item.description.value, category=decision.category, is_synthetic=False,
        source=SourceSnapshot(
            id=f"review-{review_identity}", url=source.url, retrieved_at=source.retrieved_at,
            text=source.text,
        ),
        criteria=fields.criteria, eligibility_open_to_all=fields.open_to_all,
        unresolved_requirements=fields.unresolved_requirements,
        unresolved_deadlines=fields.unresolved_deadlines,
        deadline_policy=policy, deadlines=fields.deadlines, primary_deadline_id=selected,
        source_review=SourceReview(
            retrieval_id=source.id, reviewed_at=now, normalization_version=NORMALIZATION_VERSION,
            model_provider=preview.extraction.provider, model=preview.extraction.model,
            prompt_version=preview.extraction.prompt_version, suggested_category=item.category.value,
            title_quote=item.title.quote, provider_quote=item.provider.quote if item.provider else None,
            description_quote=item.description.quote,
            requirement_quotes=tuple(item.requirements), deadline_quotes=tuple(item.deadlines),
        ),
    )


class ReviewedImportService:
    def __init__(
        self, opportunities: OpportunityRepository, profiles: ProfileRepository,
        evaluations: EvaluationRepository, activity: ActivityRepository, *, approved_urls: frozenset[str],
    ) -> None:
        self.opportunities = opportunities
        self.profiles = profiles
        self.evaluations = evaluations
        self.activity = activity
        self.approved_urls = approved_urls

    def import_preview(
        self, profile_id: str, preview: LivePreview, decision: ImportDecision, *,
        as_of: datetime, now: datetime,
    ) -> ImportResult:
        if preview.source.url not in self.approved_urls:
            raise ImportReviewError("This preview is not from an approved official source.")
        candidate = reviewed_opportunity(preview, decision, now=now)
        profile = self.profiles.get(profile_id)
        if profile is None:
            raise ImportReviewError("The local profile is unavailable. Reload the workspace.")
        existing = self.opportunities.get(candidate.id)
        if existing is not None:
            if existing.source.id == candidate.source.id:
                return ImportResult(existing, changed=False)
            if existing.source.retrieved_at > candidate.source.retrieved_at:
                raise ImportReviewError("A newer source is already saved. Fetch and review the current page.")
        self.opportunities.save(candidate)
        evaluation = EligibilityEngine().evaluate(profile, candidate, as_of=as_of)
        self.evaluations.save(evaluation)
        self.activity.save(ActivityEvent(
            id=str(uuid4()), profile_id=profile_id, kind=ActivityKind.OPPORTUNITY_IMPORTED,
            title="Live opportunity imported",
            description=f"{candidate.title}\nSource: {candidate.source.url}\n"
                        f"Eligibility: {evaluation.status.value}; availability: {evaluation.availability.value}.",
            occurred_at=now,
        ))
        return ImportResult(candidate, changed=True)
