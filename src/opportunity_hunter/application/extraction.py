"""Fetch, extract and verify one public source without changing the catalog."""

from typing import Protocol

from opportunity_hunter.domain.models.extraction import LivePreview, ModelExtraction
from opportunity_hunter.domain.models.opportunity import SourceSnapshot


class ExtractionError(RuntimeError):
    """Safe, actionable text; never include raw SDK errors or model output."""


class SourceReader(Protocol):
    def fetch(self, source_id: str) -> SourceSnapshot: ...


class OpportunityExtractor(Protocol):
    def extract(self, source: SourceSnapshot) -> ModelExtraction: ...


class LiveExtractionService:
    def __init__(self, reader: SourceReader, extractor: OpportunityExtractor) -> None:
        self.reader = reader
        self.extractor = extractor

    def preview(self, source_id: str) -> LivePreview:
        source = self.reader.fetch(source_id)
        extraction = self.extractor.extract(source)
        try:
            extraction.opportunity.verify_against(source.text)
        except ValueError:
            raise ExtractionError(
                "The model returned unsupported evidence. Nothing was added to your catalog. "
                "Check the official page or try again later."
            ) from None
        return LivePreview(source=source, extraction=extraction)
