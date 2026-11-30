"""Review provenance stored with each imported source snapshot."""

from datetime import datetime

from pydantic import field_validator

from opportunity_hunter.domain.models.common import DomainModel, Identifier, NonEmptyText, aware_datetime


class SourceReview(DomainModel):
    retrieval_id: Identifier
    reviewed_at: datetime
    normalization_version: NonEmptyText
    model_provider: NonEmptyText
    model: NonEmptyText
    prompt_version: NonEmptyText
    suggested_category: NonEmptyText
    title_quote: NonEmptyText
    provider_quote: NonEmptyText | None
    description_quote: NonEmptyText
    requirement_quotes: tuple[NonEmptyText, ...]
    deadline_quotes: tuple[NonEmptyText, ...]

    _validate_timestamp = field_validator("reviewed_at")(aware_datetime)
