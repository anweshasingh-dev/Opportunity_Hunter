"""Fixed-endpoint Olostep search wire contracts, using only mocked HTTP."""

import unittest

import httpx
from pydantic import SecretStr

from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.domain.models.discovery import SearchQuery
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.infrastructure.olostep import OlostepSearch
from tests.support_discovery import GOOGLE


class OlostepTests(unittest.TestCase):
    def query(self):
        return SearchQuery(category=OpportunityType.LEARNING, text="Python course", domains=("developers.google.com",))

    def test_authorization_domain_filter_and_link_contract(self):
        requests = []
        def handler(request):
            import json
            requests.append(request)
            self.assertEqual(str(request.url), "https://api.olostep.com/v1/searches")
            self.assertEqual(request.headers["authorization"], "Bearer test-search-secret")
            data = json.loads(request.content)
            self.assertEqual(data["include_domains"], ["developers.google.com"])
            self.assertEqual(data["limit"], 3)
            return httpx.Response(200, json={"result":{"links":[{"url":GOOGLE,"title":"Course"}]}})
        results = OlostepSearch(SecretStr("test-search-secret"),transport=httpx.MockTransport(handler)).search(
            self.query(),limit=3,timeout_seconds=10,
        )
        self.assertEqual(results[0].url, GOOGLE)
        self.assertEqual(len(requests), 1)

    def test_errors_and_malformed_outputs_are_sanitized_without_retries(self):
        for response in [
            httpx.Response(401,text="test-search-secret"),
            httpx.Response(429,text="test-search-secret"),
            httpx.Response(500,text="test-search-secret"),
            httpx.Response(200,json={"unexpected":"test-search-secret"}),
        ]:
            calls = []
            def handler(request):
                calls.append(request)
                return response
            with self.subTest(status=response.status_code), self.assertRaises(ExtractionError) as failure:
                OlostepSearch(SecretStr("test-search-secret"),transport=httpx.MockTransport(handler)).search(
                    self.query(),limit=3,timeout_seconds=10,
                )
            self.assertNotIn("test-search-secret", str(failure.exception))
            self.assertEqual(len(calls), 1)
