"""Wire the public-page reader and selected extraction provider."""

from opportunity_hunter.application.extraction import LiveExtractionService
from opportunity_hunter.infrastructure.config import LLMSettings, DiscoverySettings
from opportunity_hunter.application.live_discovery import LiveDiscoveryCoordinator
from opportunity_hunter.infrastructure.gemini import GeminiOpportunityExtractor
from opportunity_hunter.infrastructure.public_source import OfficialPageReader


def build_live_service(settings: LLMSettings) -> LiveExtractionService:
    return LiveExtractionService(OfficialPageReader(), GeminiOpportunityExtractor(settings))

def build_live_coordinator(settings: LLMSettings, discovery: DiscoverySettings) -> LiveDiscoveryCoordinator:
    from opportunity_hunter.application.live_discovery import LiveDiscoveryCoordinator
    from opportunity_hunter.infrastructure.olostep import OlostepSearch
    from opportunity_hunter.infrastructure.source_registry import (
        SOURCES, canonical_source_url, source_allowed,
    )
    source_urls = {
        category: tuple(source.seed_url for source in SOURCES if source.category == category)
        for category in {source.category for source in SOURCES}
    }
    return LiveDiscoveryCoordinator(
        OfficialPageReader(), GeminiOpportunityExtractor(settings),
        search=OlostepSearch(discovery.api_key) if discovery.key_configured else None,
        source_urls=source_urls, allowed=source_allowed, canonicalize=canonical_source_url,
    )
