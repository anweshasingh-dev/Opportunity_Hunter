"""Budgeting, profile-informed queries, source filtering and recoverable tool failures."""

import unittest
from unittest.mock import Mock

from opportunity_hunter.application.discovery_plan import plan_queries
from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.domain.models.discovery import DiscoveryLimits, DiscoveryRequest, SearchHit
from opportunity_hunter.domain.models.opportunity import OpportunityType as Kind
from opportunity_hunter.infrastructure.source_registry import canonical_source_url, source_allowed
from tests.support import fixtures, profile_with
from tests.support_discovery import FakeExtractor, FakeReader, GOOGLE, MICROSOFT, NOW, fake_coordinator


class LiveDiscoveryTests(unittest.TestCase):
    def request(self, **limits):
        return DiscoveryRequest(categories=(Kind.LEARNING,), limits=DiscoveryLimits(**limits))

    def test_scan_stages_multiple_sources_without_catalog_mutation(self):
        result = fake_coordinator().run(fixtures().profile, self.request(), known={}, as_of=NOW)
        self.assertEqual(result.trace.run.status.value, "succeeded")
        self.assertEqual(len(result.candidates), 2)
        self.assertEqual({item.preview.source.url for item in result.candidates}, {GOOGLE, MICROSOFT})
        self.assertTrue(all(item.status == "pending" for item in result.candidates))

    def test_web_results_are_filtered_deduplicated_and_canonicalized(self):
        reader, extractor = FakeReader(), FakeExtractor()
        search = Mock()
        search.search.return_value = (
            SearchHit(url=GOOGLE + "?utm_source=test#section"),
            SearchHit(url=GOOGLE),
            SearchHit(url="http://127.0.0.1/private"),
            SearchHit(url="https://developers.google.com.evil.test/machine-learning/course"),
        )
        request = DiscoveryRequest(categories=(Kind.LEARNING,), mode="web_search")
        result = fake_coordinator(reader=reader, extractor=extractor, search=search).run(
            fixtures().profile, request, known={}, as_of=NOW,
        )
        self.assertEqual(len(result.candidates), 1)
        self.assertEqual(reader.calls, [GOOGLE])
        self.assertEqual(extractor.calls, [GOOGLE])
        search.search.assert_called_once()

    def test_search_failure_selects_seed_tool_and_keeps_candidates(self):
        search = Mock()
        search.search.side_effect = ExtractionError("Search is unavailable.")
        request = DiscoveryRequest(categories=(Kind.LEARNING,), mode="web_search")
        result = fake_coordinator(search=search).run(fixtures().profile, request, known={}, as_of=NOW)
        self.assertEqual(result.trace.run.status.value, "partial")
        self.assertEqual(len(result.candidates), 2)
        self.assertTrue(any(step.tool_name == "approved_sources.select" for step in result.trace.steps))

    def test_one_failed_source_does_not_discard_other_candidates(self):
        result = fake_coordinator(reader=FakeReader(failures=(GOOGLE,))).run(
            fixtures().profile, self.request(), known={}, as_of=NOW,
        )
        self.assertEqual(result.trace.run.status.value, "partial")
        self.assertEqual(len(result.candidates), 1)
        self.assertEqual(result.candidates[0].preview.source.url, MICROSOFT)

    def test_known_urls_do_not_consume_fresh_page_limit(self):
        reader, extractor = FakeReader(), FakeExtractor()
        hash_value = reader.fetch_url(GOOGLE).content_hash
        reader.calls.clear()
        result = fake_coordinator(reader=reader, extractor=extractor).run(
            fixtures().profile, self.request(max_pages=1), known={GOOGLE: {hash_value}}, as_of=NOW,
        )
        self.assertEqual(reader.calls, [MICROSOFT])
        self.assertEqual(extractor.calls, [MICROSOFT])
        self.assertEqual(len(result.candidates), 1)

    def test_refresh_known_fetches_but_does_not_extract_unchanged_page(self):
        reader, extractor = FakeReader(), FakeExtractor()
        hash_value = reader.fetch_url(GOOGLE).content_hash
        reader.calls.clear()
        request = DiscoveryRequest(
            categories=(Kind.LEARNING,), refresh_known=True,
            limits=DiscoveryLimits(max_pages=1),
        )
        result = fake_coordinator(reader=reader, extractor=extractor).run(
            fixtures().profile, request,
            known={GOOGLE + "/": {hash_value}, MICROSOFT: {hash_value}}, as_of=NOW,
        )
        self.assertEqual(reader.calls, [GOOGLE])
        self.assertFalse(extractor.calls)
        self.assertFalse(result.candidates)

    def test_cost_reservations_stop_before_another_generation(self):
        extractor = FakeExtractor(bound=0.02)
        result = fake_coordinator(extractor=extractor).run(
            fixtures().profile, self.request(max_cost_usd=0.03), known={}, as_of=NOW,
        )
        self.assertEqual(result.trace.run.status.value, "stopped")
        self.assertEqual(len(extractor.calls), 1)
        self.assertEqual(len(result.candidates), 1)

    def test_failed_and_invalid_model_outputs_are_not_queued(self):
        for extractor in [FakeExtractor(fail=True), FakeExtractor(invalid=True)]:
            with self.subTest(fail=extractor.fail):
                result = fake_coordinator(extractor=extractor).run(
                    fixtures().profile, self.request(), known={}, as_of=NOW,
                )
                self.assertEqual(result.trace.run.status.value, "failed")
                self.assertFalse(result.candidates)

    def test_verification_trace_names_safe_evidence_failure_code(self):
        result = fake_coordinator(extractor=FakeExtractor(invalid=True)).run(
            fixtures().profile, self.request(max_pages=1), known={}, as_of=NOW,
        )
        failure = next(step for step in result.trace.steps if step.error)
        self.assertEqual(
            failure.error,
            "Evidence verification failed (requirement_quote_not_in_source): "
            "an extracted requirement was not found in the fetched page.",
        )

    def test_category_must_match_the_query_not_just_any_selected_category(self):
        extractor = FakeExtractor(category=Kind.JOB)
        request = DiscoveryRequest(
            categories=(Kind.LEARNING, Kind.JOB),
            limits=DiscoveryLimits(max_pages=1),
        )
        result = fake_coordinator(extractor=extractor).run(
            fixtures().profile, request, known={}, as_of=NOW,
        )
        self.assertFalse(result.candidates)
        self.assertEqual(extractor.expected_categories, [Kind.LEARNING])
        failure = next(step for step in result.trace.steps if step.error)
        self.assertEqual(
            failure.error,
            "Category verification failed: searched for learning, but the page was "
            "classified as job.",
        )

    def test_time_limit_prevents_tools_and_profile_names_never_enter_queries(self):
        values = iter([0.0, 100.0, 100.0, 100.0])
        reader = FakeReader()
        result = fake_coordinator(reader=reader, clock=lambda: next(values, 100.0)).run(
            fixtures().profile, self.request(max_seconds=10), known={}, as_of=NOW,
        )
        self.assertEqual(result.trace.run.status.value, "stopped")
        self.assertFalse(reader.calls)
        profile = profile_with(fixtures().profile, display_name="DO_NOT_SEND_THIS_NAME")
        queries = plan_queries(profile, (Kind.LEARNING,), source_urls={Kind.LEARNING:(GOOGLE,)}, as_of=NOW)
        self.assertNotIn(profile.display_name, queries[0].text)
        self.assertIn("Python", queries[0].text)

    def test_url_policy_blocks_path_and_host_confusion(self):
        for url in [
            "https://developers.google.com@evil.test/machine-learning/course",
            "https://developers.google.com:444/machine-learning/course",
            "https://developers.google.com/machine-learning/../private",
            "https://developers.google.com/machine-learning/%252e%252e/private",
            "https://developers.google.com/machine-learning/course?redirect=http://127.0.0.1",
            "https://127.0.0.1/machine-learning/course",
            "https://developers.google.com/machine-learning/%00private",
            "https://developers.google.com/machine-learning/%23fragment",
            "https://developers.google.com/machine-learning/%3fquery",
        ]:
            with self.subTest(url=url):
                self.assertFalse(source_allowed(url))
        self.assertEqual(canonical_source_url(GOOGLE + "?utm_campaign=x#part"), GOOGLE)

    def test_microsoft_lesson_urls_canonicalize_to_the_module_landing_page(self):
        lesson = (
            "https://learn.microsoft.com/en-us/training/modules/"
            "empower-workforce-copilot-marketing/1-introduction"
        )
        module = (
            "https://learn.microsoft.com/en-us/training/modules/"
            "empower-workforce-copilot-marketing/"
        )
        self.assertEqual(canonical_source_url(lesson), module)
        self.assertTrue(source_allowed(lesson, (Kind.LEARNING,)))

    def test_directory_slash_variants_share_one_canonical_opportunity_url(self):
        url = "https://careers.cern/programmes/short-term-internship"
        self.assertEqual(canonical_source_url(url), url)
        self.assertEqual(canonical_source_url(url + "/"), url)

    def test_unverified_keywords_are_excluded_and_search_calls_are_capped(self):
        from opportunity_hunter.domain.models.profile import (
            EvidenceType, ProfileFact, ProfileField, VerificationState,
        )
        profile = fixtures().profile
        unchecked = ProfileFact(
            id="unchecked", field=ProfileField.SKILLS, value=("DO_NOT_SEND_UNVERIFIED",),
            evidence_type=EvidenceType.USER_CONFIRMATION, evidence_ref="test",
            verification=VerificationState.UNVERIFIED,
        )
        profile = profile_with(profile, facts=tuple(
            unchecked if fact.field == ProfileField.SKILLS else fact for fact in profile.facts
        ))
        query = plan_queries(profile,(Kind.LEARNING,),source_urls={Kind.LEARNING:(GOOGLE,)},as_of=NOW)[0]
        self.assertNotIn("DO_NOT_SEND_UNVERIFIED",query.text)
        search = Mock()
        search.search.return_value = ()
        request = DiscoveryRequest(categories=(Kind.LEARNING,Kind.INTERNSHIP),mode="web_search",
                                   limits=DiscoveryLimits(max_search_calls=1,max_pages=1))
        fake_coordinator(search=search).run(profile,request,known={},as_of=NOW)
        self.assertEqual(search.search.call_count,1)

    def test_nonfinite_model_reservation_cannot_trigger_a_request(self):
        extractor = FakeExtractor(bound=float("nan"))
        result = fake_coordinator(extractor=extractor).run(
            fixtures().profile,self.request(),known={},as_of=NOW,
        )
        self.assertFalse(extractor.calls)
        self.assertEqual(result.trace.run.status.value,"stopped")
