"""Evidence-bearing extraction previews; these are not eligibility decisions."""

from dataclasses import dataclass
from typing import Annotated

from pydantic import Field, StringConstraints

from opportunity_hunter.domain.models.common import DomainModel
from opportunity_hunter.domain.models.opportunity import OpportunityType, SourceSnapshot

Quote = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]


class EvidenceValue(DomainModel):
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
    quote: Quote


class ExtractedOpportunity(DomainModel):
    title: EvidenceValue
    provider: EvidenceValue | None
    category: OpportunityType
    description: EvidenceValue
    requirements: Annotated[list[Quote], Field(max_length=12)]
    deadlines: Annotated[list[Quote], Field(max_length=8)]

    def verify_against(self, source: str) -> None:
        """Check literal evidence, not model confidence or claimed verification."""
        normalized_source = " ".join(source.split())
        values = [self.title, self.description]
        if self.provider is not None:
            values.append(self.provider)
        for item in values:
            quote = " ".join(item.quote.split())
            if quote not in normalized_source or " ".join(item.value.split()) not in quote:
                raise ValueError("extracted value is not supported by its source quote")
        for quote in [*self.requirements, *self.deadlines]:
            if " ".join(quote.split()) not in normalized_source:
                raise ValueError("extracted requirement or deadline is absent from the source")


@dataclass(frozen=True)
class ModelExtraction:
    opportunity: ExtractedOpportunity
    provider: str
    model: str
    prompt_version: str
    input_tokens: int | None
    output_tokens: int | None
    estimated_cost_usd: float | None


@dataclass(frozen=True)
class LivePreview:
    source: SourceSnapshot
    extraction: ModelExtraction
