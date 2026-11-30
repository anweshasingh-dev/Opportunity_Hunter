"""Wire the public-page reader and selected extraction provider."""

from opportunity_hunter.application.extraction import LiveExtractionService
from opportunity_hunter.infrastructure.config import LLMSettings
from opportunity_hunter.infrastructure.gemini import GeminiOpportunityExtractor
from opportunity_hunter.infrastructure.public_source import OfficialPageReader


def build_live_service(settings: LLMSettings) -> LiveExtractionService:
    return LiveExtractionService(OfficialPageReader(), GeminiOpportunityExtractor(settings))
