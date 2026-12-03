"""Email import review models with explicit source evidence."""

from datetime import datetime
from hashlib import sha256
from typing import Self

from pydantic import StrictBool, field_validator, model_validator

from opportunity_hunter.domain.models.common import (
    DomainModel,
    Identifier,
    NonEmptyText,
    aware_datetime,
    canonical_url,
)
from opportunity_hunter.domain.models.document import quote_supported
from opportunity_hunter.domain.models.opportunity import OpportunityType


class EmailSource(DomainModel):
    subject: NonEmptyText
    sender: NonEmptyText
    received_at: datetime
    body: NonEmptyText
    links: tuple[NonEmptyText, ...] = ()

    @field_validator("received_at")
    @classmethod
    def validate_received_at(cls, value: datetime) -> datetime:
        return aware_datetime(value)

    @property
    def evidence_text(self) -> str:
        parts = [f"Subject: {self.subject}", f"From: {self.sender}", "", self.body]
        if self.links:
            parts.extend(("", "Links:", *(f"- {link}" for link in self.links)))
        return "\n".join(parts)

    @property
    def content_hash(self) -> str:
        return sha256(self.evidence_text.encode("utf-8")).hexdigest()


class EmailEvidence(DomainModel):
    field: NonEmptyText
    quote: NonEmptyText


class EmailOpportunityDraft(DomainModel):
    source: EmailSource
    title: NonEmptyText
    provider: NonEmptyText
    category: OpportunityType | None = None
    description: NonEmptyText
    source_url: NonEmptyText | None = None
    deadline_quote: NonEmptyText | None = None
    requirement_quotes: tuple[NonEmptyText, ...] = ()
    evidence: tuple[EmailEvidence, ...]

    @model_validator(mode="after")
    def validate_evidence(self) -> Self:
        if self.source_url is not None:
            canonical_url(self.source_url)
        if len(set(self.requirement_quotes)) != len(self.requirement_quotes):
            raise ValueError("email requirement quotes must be unique")
        if not self.evidence:
            raise ValueError("an email draft requires supporting evidence")
        for item in self.evidence:
            if not quote_supported(item.quote, self.source.evidence_text):
                raise ValueError(
                    f"email evidence for {item.field} does not appear in the email source"
                )
        if self.deadline_quote is not None and not quote_supported(
            self.deadline_quote, self.source.evidence_text,
        ):
            raise ValueError("email deadline quote does not appear in the source")
        for quote in self.requirement_quotes:
            if not quote_supported(quote, self.source.evidence_text):
                raise ValueError("email requirement quote does not appear in the source")
        return self


class EmailImportDecision(DomainModel):
    confirmed: StrictBool
    title: NonEmptyText
    provider: NonEmptyText
    category: OpportunityType
    description: NonEmptyText
    source_url: NonEmptyText
    deadline_quote: NonEmptyText | None = None
    requirement_quotes: tuple[NonEmptyText, ...] = ()

    _validate_url = field_validator("source_url")(canonical_url)

    @model_validator(mode="after")
    def validate_quotes(self) -> Self:
        if len(set(self.requirement_quotes)) != len(self.requirement_quotes):
            raise ValueError("requirement quotes must be unique")
        return self


class EmailImportResult(DomainModel):
    opportunity_id: Identifier
    created: StrictBool
    changed: StrictBool
