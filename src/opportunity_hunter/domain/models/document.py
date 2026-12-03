"""Validated document text and evidence-bearing profile proposals."""

from datetime import datetime
from hashlib import sha256
from typing import Self

from pydantic import Field, field_validator, model_validator

from opportunity_hunter.domain.models.common import DomainModel, Identifier, NonEmptyText, aware_datetime
from opportunity_hunter.domain.models.profile import (
    FactValue,
    ProfileField,
    validate_fact_value,
)


class DocumentPage(DomainModel):
    page_number: int = Field(ge=1, strict=True)
    text: NonEmptyText
    ocr_used: bool = False


class DocumentText(DomainModel):
    """Extracted text only; the original upload is never persisted."""

    file_name: NonEmptyText
    media_type: NonEmptyText
    size_bytes: int = Field(ge=1, strict=True)
    content_hash: NonEmptyText
    pages: tuple[DocumentPage, ...]
    ocr_used: bool = False
    extracted_at: datetime

    _validate_timestamp = field_validator("extracted_at")(aware_datetime)

    @model_validator(mode="after")
    def validate_document(self) -> Self:
        if not self.pages:
            raise ValueError("a document requires at least one text page")
        if len({page.page_number for page in self.pages}) != len(self.pages):
            raise ValueError("document page numbers must be unique")
        if self.ocr_used != any(page.ocr_used for page in self.pages):
            raise ValueError("document OCR state must match its pages")
        if len(self.full_text.encode("utf-8")) > 200_000:
            raise ValueError("extracted document text exceeds the supported size")
        return self

    @property
    def full_text(self) -> str:
        return "\n\n".join(page.text for page in self.pages)

    def page_for(self, page_number: int) -> DocumentPage | None:
        return next((page for page in self.pages if page.page_number == page_number), None)

    @classmethod
    def build(
        cls, *, file_name: str, media_type: str, size_bytes: int, content_hash: str,
        pages: tuple[DocumentPage, ...], extracted_at: datetime,
    ) -> "DocumentText":
        return cls(
            file_name=file_name,
            media_type=media_type,
            size_bytes=size_bytes,
            content_hash=content_hash,
            pages=pages,
            ocr_used=any(page.ocr_used for page in pages),
            extracted_at=extracted_at,
        )


class ProposedProfileField(DomainModel):
    """A proposal is not a saved fact until the user explicitly confirms it."""

    field: ProfileField
    proposed_value: FactValue
    quote: NonEmptyText
    page_number: int = Field(ge=1, strict=True)
    method: NonEmptyText

    @model_validator(mode="after")
    def validate_value(self) -> Self:
        validate_fact_value(self.field, self.proposed_value)
        return self


class DocumentExtraction(DomainModel):
    document: DocumentText
    proposals: tuple[ProposedProfileField, ...]

    @model_validator(mode="after")
    def validate_evidence(self) -> Self:
        fields = [item.field for item in self.proposals]
        if len(set(fields)) != len(fields):
            raise ValueError("each profile field may be proposed only once")
        expected_hash = sha256(self.document.full_text.encode("utf-8")).hexdigest()
        if not expected_hash:
            raise ValueError("document text hash is required")
        for proposal in self.proposals:
            page = self.document.page_for(proposal.page_number)
            if page is None:
                raise ValueError("proposal page must exist in the document")
            if not quote_supported(proposal.quote, page.text):
                raise ValueError(
                    f"proposal for {proposal.field.value} is not supported by page {page.page_number}"
                )
        return self

    def proposal_for(self, field: ProfileField) -> ProposedProfileField | None:
        return next((item for item in self.proposals if item.field == field), None)


class DocumentFieldConfirmation(DomainModel):
    """The exact value and quote the user chose to save."""

    field: ProfileField
    value: FactValue
    quote: NonEmptyText
    page_number: int = Field(ge=1, strict=True)

    @model_validator(mode="after")
    def validate_value(self) -> Self:
        validate_fact_value(self.field, self.value)
        return self


def normalize_evidence_text(value: str) -> str:
    return " ".join(value.split())


def quote_supported(quote: str, source_text: str) -> bool:
    """Require literal support after whitespace normalization only."""
    return normalize_evidence_text(quote) in normalize_evidence_text(source_text)


def document_identifier(content_hash: str) -> Identifier:
    return f"document:{content_hash[:24]}"
