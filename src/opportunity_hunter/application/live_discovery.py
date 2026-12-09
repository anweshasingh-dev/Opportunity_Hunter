"""One coordinator selects search or seeds, fetches bounded pages and stages evidence."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from time import monotonic
from typing import Protocol

from opportunity_hunter.application.discovery_agent import AgentTrace
from opportunity_hunter.application.discovery_plan import plan_queries
from opportunity_hunter.application.discovery_trace import DiscoveryStopped, DiscoveryTrace
from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.domain.models.agent import AgentDatum, AgentPhase
from opportunity_hunter.domain.models.discovery import (
    DiscoveryCandidate, DiscoveryRequest, SearchHit, SearchQuery,
)
from opportunity_hunter.domain.models.extraction import (
    EvidenceVerificationError, LivePreview, ModelExtraction,
)
from opportunity_hunter.domain.models.opportunity import OpportunityType, SourceSnapshot
from opportunity_hunter.domain.models.profile import UserProfile


class SearchTool(Protocol):
    def search(self, query: SearchQuery, *, limit: int, timeout_seconds: float) -> tuple[SearchHit, ...]: ...


class PageTool(Protocol):
    def fetch_url(self, url: str, *, timeout_seconds: float = 20) -> SourceSnapshot: ...


class BudgetedExtractor(Protocol):
    def estimate_max_cost(
        self, source: SourceSnapshot, *, expected_category: OpportunityType | None = None,
    ) -> float: ...
    def extract(
        self, source: SourceSnapshot, *, expected_category: OpportunityType | None = None,
        timeout_seconds: float | None = None,
    ) -> ModelExtraction: ...


@dataclass(frozen=True)
class LiveDiscoveryResult:
    trace: AgentTrace
    candidates: tuple[DiscoveryCandidate, ...]


class LiveDiscoveryCoordinator:
    def __init__(
        self, reader: PageTool, extractor: BudgetedExtractor, *, search: SearchTool | None,
        source_urls: dict[OpportunityType, tuple[str, ...]],
        allowed: Callable[[str, tuple[OpportunityType, ...] | None], bool],
        canonicalize: Callable[[str], str],
        now: Callable[[], datetime] | None = None, clock: Callable[[], float] = monotonic,
    ) -> None:
        self.reader, self.extractor, self.search = reader, extractor, search
        self.source_urls, self.allowed, self.canonicalize = source_urls, allowed, canonicalize
        self.now, self.clock = now or (lambda: datetime.now(timezone.utc)), clock

    def _targets(
        self, queries: tuple[SearchQuery, ...], trace: DiscoveryTrace,
    ) -> list[tuple[OpportunityType, str]]:
        groups = []
        search_calls = 0
        for query in queries:
            trace.guard()
            urls: list[str] = []
            if trace.request.mode == "web_search":
                if self.search is not None and search_calls < trace.request.limits.max_search_calls:
                    search_calls += 1
                    search = self.search
                    try:
                        hits = trace.call(
                            AgentPhase.ACT, "olostep.search",
                            (AgentDatum(key="query", value=query.text),
                             AgentDatum(key="domains", value=query.domains)),
                            lambda: search.search(
                                query, limit=trace.request.limits.max_results_per_query,
                                timeout_seconds=trace.remaining,
                            ),
                            lambda result: (AgentDatum(key="links_returned", value=len(result)),),
                        )
                        urls = [
                            self.canonicalize(hit.url) for hit in hits
                            if self.allowed(hit.url, (query.category,))
                        ]
                        trace.record(AgentPhase.VERIFY, outputs=(
                            AgentDatum(key="approved_links", value=len(urls)),
                            AgentDatum(key="rejected_links", value=len(hits) - len(urls)),
                        ))
                    except ExtractionError:
                        pass
                else:
                    trace.record(AgentPhase.PLAN, error="Web search was unavailable or its call budget was exhausted.")
            if not urls:
                urls = list(self.source_urls.get(query.category, ()))
                trace.calls += 1
                trace.record(AgentPhase.PLAN, tool="approved_sources.select",
                             outputs=(AgentDatum(key="category", value=query.category.value),
                                      AgentDatum(key="seed_pages", value=len(urls))))
            urls = [self.canonicalize(url) for url in urls]
            groups.append((query.category, list(dict.fromkeys(urls))))
        targets = []
        seen: set[str] = set()
        for index in range(max((len(urls) for _, urls in groups), default=0)):
            for category, urls in groups:
                if index < len(urls) and urls[index] not in seen:
                    seen.add(urls[index])
                    targets.append((category, urls[index]))
        return targets

    def run(
        self, profile: UserProfile, request: DiscoveryRequest, *,
        known: dict[str, set[str]], as_of: datetime,
    ) -> LiveDiscoveryResult:
        trace = DiscoveryTrace(profile.id, request, now=self.now, clock=self.clock)
        candidates: list[DiscoveryCandidate] = []
        trace.record(AgentPhase.OBSERVE, outputs=(
            AgentDatum(key="profile_version", value=profile.version),
            AgentDatum(key="categories", value=tuple(item.value for item in request.categories)),
        ))
        queries = plan_queries(profile, request.categories, source_urls=self.source_urls, as_of=as_of)
        trace.record(AgentPhase.PLAN, outputs=(
            AgentDatum(key="queries", value=tuple(query.text for query in queries)),
            AgentDatum(key="mode", value=request.mode),
        ))
        try:
            targets = self._targets(queries, trace)
            canonical_known: dict[str, set[str]] = {}
            for known_url, hashes in known.items():
                try:
                    canonical = self.canonicalize(known_url)
                except ValueError:
                    continue
                canonical_known.setdefault(canonical, set()).update(hashes)
            fresh_targets = [target for target in targets if target[1] not in canonical_known]
            known_targets = [target for target in targets if target[1] in canonical_known]
            if request.refresh_known:
                targets = [*fresh_targets, *known_targets]
            else:
                targets = fresh_targets
                if known_targets:
                    trace.record(AgentPhase.PLAN, outputs=(
                        AgentDatum(key="known_urls_skipped", value=len(known_targets)),
                    ))
            for category, url in targets[:request.limits.max_pages]:
                trace.guard()
                try:
                    source = trace.call(
                        AgentPhase.ACT, "official_page.fetch", (AgentDatum(key="url", value=url),),
                        lambda: self.reader.fetch_url(url, timeout_seconds=min(20.0, trace.remaining)),
                        lambda item: (AgentDatum(key="source_hash", value=item.content_hash),),
                    )
                    if source.url != url:
                        raise ExtractionError("The fetched source did not match the approved target.")
                    if source.content_hash in canonical_known.get(url, set()):
                        trace.record(AgentPhase.VERIFY, outputs=(
                            AgentDatum(key="unchanged_source_skipped", value=url),
                        ))
                        continue
                    bound = self.extractor.estimate_max_cost(
                        source, expected_category=category,
                    )
                    trace.reserve(bound)
                    try:
                        extraction = trace.call(
                            AgentPhase.ACT, "gemini.extract", (AgentDatum(key="url", value=url),),
                            lambda: self.extractor.extract(
                                source, expected_category=category,
                                timeout_seconds=trace.remaining,
                            ),
                            lambda item: (AgentDatum(key="model", value=item.model),),
                        )
                    except ExtractionError:
                        trace.estimated_cost += bound
                        continue
                    cost = extraction.estimated_cost_usd
                    trace.estimated_cost += cost if cost is not None and 0 <= cost <= bound else bound
                    try:
                        extraction.opportunity.verify_against(source.text)
                    except EvidenceVerificationError as error:
                        raise ExtractionError(
                            f"Evidence verification failed ({error.code}): {error}."
                        ) from None
                    actual_category = extraction.opportunity.category
                    if actual_category != category:
                        raise ExtractionError(
                            "Category verification failed: searched for "
                            f"{category.value}, but the page was classified as "
                            f"{actual_category.value}."
                        )
                    trace.record(AgentPhase.VERIFY, outputs=(AgentDatum(key="accepted_source", value=url),))
                    candidate_id = sha256((url + source.content_hash).encode("utf-8")).hexdigest()[:32]
                    candidates.append(DiscoveryCandidate(
                        id=f"candidate-{candidate_id}", run_id=trace.id, query_category=category,
                        preview=LivePreview(source, extraction), created_at=self.now(),
                    ))
                except ExtractionError as error:
                    trace.record(AgentPhase.VERIFY, error=str(error))
                    continue
        except DiscoveryStopped:
            pass
        except Exception:
            trace.record(AgentPhase.VERIFY, error="The discovery run stopped safely after an unexpected tool failure.")
        return LiveDiscoveryResult(trace.finish(len(candidates)), tuple(candidates))
