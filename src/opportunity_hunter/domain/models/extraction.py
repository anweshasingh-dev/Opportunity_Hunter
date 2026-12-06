"""Evidence-bearing extraction previews; these are not eligibility decisions."""

from dataclasses import dataclass
from typing import Annotated

from pydantic import Field, StringConstraints

from opportunity_hunter.domain.models.common import DomainModel
from opportunity_hunter.domain.models.opportunity import OpportunityType, SourceSnapshot

Quote = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]


class EvidenceVerificationError(ValueError):
    """A safe validation reason that never includes source or model text."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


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
        values = [("title", self.title), ("description", self.description)]
        if self.provider is not None:
            values.append(("provider", self.provider))
        for field, item in values:
            quote = " ".join(item.quote.split())
            if quote not in normalized_source:
                raise EvidenceVerificationError(
                    f"{field}_quote_not_in_source",
                    f"the extracted {field} quote was not found in the fetched page",
                )
            if " ".join(item.value.split()) not in quote:
                raise EvidenceVerificationError(
                    f"{field}_value_not_in_quote",
                    f"the extracted {field} was not supported by its source quote",
                )
        for quote in self.requirements:
            if " ".join(quote.split()) not in normalized_source:
                raise EvidenceVerificationError(
                    "requirement_quote_not_in_source",
                    "an extracted requirement was not found in the fetched page",
                )
        for quote in self.deadlines:
            if " ".join(quote.split()) not in normalized_source:
                raise EvidenceVerificationError(
                    "deadline_quote_not_in_source",
                    "an extracted deadline was not found in the fetched page",
                )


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
