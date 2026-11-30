"""Sanitized public-source samples for reviewed-import scenarios."""

from datetime import datetime, timezone
from uuid import uuid4

from opportunity_hunter.domain.models.extraction import (
    EvidenceValue, ExtractedOpportunity, LivePreview, ModelExtraction,
)
from opportunity_hunter.domain.models.opportunity import OpportunityType, SourceSnapshot


def import_preview(
    *, requirements: tuple[str, ...] = (), deadlines: tuple[str, ...] = (),
    retrieved_at: datetime | None = None,
) -> LivePreview:
    item = ExtractedOpportunity(
        title=EvidenceValue(value="Machine Learning Crash Course", quote="Machine Learning Crash Course"),
        provider=EvidenceValue(value="Google", quote="Google"),
        description=EvidenceValue(
            value="Learn machine learning with exercises.", quote="Learn machine learning with exercises.",
        ),
        category=OpportunityType.LEARNING, requirements=list(requirements), deadlines=list(deadlines),
    )
    return LivePreview(
        source=SourceSnapshot(
            id=str(uuid4()), url="https://developers.google.com/machine-learning/crash-course",
            retrieved_at=retrieved_at or datetime(2026, 11, 28, 12, tzinfo=timezone.utc),
            text="\n".join([
                item.title.quote, "Google", item.description.quote, *requirements, *deadlines,
            ]),
        ),
        extraction=ModelExtraction(
            opportunity=item, provider="gemini", model="gemini-3.5-flash-lite",
            prompt_version="test-v1", input_tokens=100, output_tokens=50, estimated_cost_usd=0.000155,
        ),
    )
