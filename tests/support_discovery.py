"""In-memory public-page and model tools; no credentials or network are used."""

from datetime import datetime, timezone

from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.application.live_discovery import LiveDiscoveryCoordinator
from opportunity_hunter.domain.models.extraction import EvidenceValue, ExtractedOpportunity, ModelExtraction
from opportunity_hunter.domain.models.opportunity import OpportunityType, SourceSnapshot
from opportunity_hunter.infrastructure.source_registry import SOURCES, canonical_source_url, source_allowed

NOW = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
GOOGLE = "https://developers.google.com/machine-learning/crash-course"
MICROSOFT = "https://learn.microsoft.com/en-us/training/paths/tensorflow-fundamentals/"


class FakeReader:
    def __init__(self, failures=()) -> None:
        self.calls = []
        self.failures = set(failures)
        self.suffix = ""

    def fetch_url(self, url, *, timeout_seconds=20):
        self.calls.append(url)
        if url in self.failures:
            raise ExtractionError("The official source is unavailable.")
        return SourceSnapshot(
            id="fetch-" + str(len(self.calls)), url=url, retrieved_at=NOW,
            text="Google\nPython course\nLearn Python with exercises.\nRequires Python." + self.suffix,
        )


class FakeExtractor:
    def __init__(self, *, bound=0.006, fail=False, invalid=False, category=None) -> None:
        self.bound, self.fail, self.invalid, self.category = bound, fail, invalid, category
        self.calls = []
        self.expected_categories = []

    def estimate_max_cost(self, source, *, expected_category=None):
        return self.bound

    def extract(self, source, *, expected_category=None, timeout_seconds=None):
        self.calls.append(source.url)
        self.expected_categories.append(expected_category)
        if self.fail:
            raise ExtractionError("The model quota is exhausted.")
        return ModelExtraction(
            opportunity=ExtractedOpportunity(
                title=EvidenceValue(value="Python course", quote="Python course"),
                provider=EvidenceValue(value="Google", quote="Google"),
                category=self.category or expected_category or OpportunityType.LEARNING,
                description=EvidenceValue(value="Learn Python with exercises.", quote="Learn Python with exercises."),
                requirements=["Invented evidence"] if self.invalid else ["Requires Python."], deadlines=[],
            ),
            provider="test", model="test-model", prompt_version="test-v1",
            input_tokens=100, output_tokens=20, estimated_cost_usd=0.001,
        )


def fake_coordinator(*, reader=None, extractor=None, search=None, clock=None):
    arguments = {}
    if clock is not None:
        arguments["clock"] = clock
    return LiveDiscoveryCoordinator(
        reader or FakeReader(), extractor or FakeExtractor(), search=search,
        source_urls={
            category: tuple(item.seed_url for item in SOURCES if item.category == category)
            for category in {item.category for item in SOURCES}
        },
        allowed=source_allowed, canonicalize=canonical_source_url, now=lambda: NOW, **arguments,
    )
