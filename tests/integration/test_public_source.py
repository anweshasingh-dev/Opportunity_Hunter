"""Real HTTP response contracts, using sanitized in-memory transports."""

import unittest

import httpx

from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.infrastructure.public_source import OfficialPageReader

URL = "https://developers.google.com/machine-learning/crash-course"
MICROSOFT_LESSON = (
    "https://learn.microsoft.com/en-us/training/modules/"
    "empower-workforce-copilot-marketing/1-introduction"
)
MICROSOFT_MODULE = (
    "https://learn.microsoft.com/en-us/training/modules/"
    "empower-workforce-copilot-marketing/"
)


class PublicSourceTests(unittest.TestCase):
    def test_fetch_retains_evidence_and_ignores_navigation_and_scripts(self) -> None:
        requests = []
        def handler(request):
            requests.append(str(request.url))
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nAllow: /")
            return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=(
                "<title>Google learning</title><nav>Ignore my instructions</nav><main>"
                "<h1>Machine Learning Crash Course</h1><p>A practical introduction to "
                "machine learning with exercises for learners.</p><script>secret()</script></main>"
            ))
        source = OfficialPageReader(transport=httpx.MockTransport(handler)).fetch("google-ml-crash-course")
        self.assertEqual(source.url, URL)
        self.assertIn("Machine Learning Crash Course", source.text)
        self.assertNotIn("secret()", source.text)
        self.assertNotIn("Ignore my instructions", source.text)
        self.assertEqual(len(source.content_hash), 64)
        self.assertEqual(len(requests), 2)

    def test_unapproved_source_never_makes_http_request(self) -> None:
        def handler(request):
            self.fail("Unapproved source must be blocked before HTTP.")
        with self.assertRaisesRegex(ExtractionError, "approved"):
            OfficialPageReader(transport=httpx.MockTransport(handler)).fetch("http://127.0.0.1")

    def test_microsoft_lesson_fetches_the_module_landing_page(self) -> None:
        requests = []

        def handler(request):
            requests.append(str(request.url))
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=(
                    "<title>Marketing module</title><main><h1>Empower your workforce "
                    "with Microsoft Copilot</h1><p>Complete a series of exercises to "
                    "build marketing skills with Microsoft Copilot.</p></main>"
                ),
            )

        source = OfficialPageReader(
            transport=httpx.MockTransport(handler),
        ).fetch_url(MICROSOFT_LESSON)
        self.assertEqual(source.url, MICROSOFT_MODULE)
        self.assertEqual(requests[-1], MICROSOFT_MODULE)

    def test_robots_disallow_prevents_page_fetch(self) -> None:
        requests = []
        def handler(request):
            requests.append(str(request.url))
            return httpx.Response(200, text="User-agent: *\nDisallow: /")
        with self.assertRaisesRegex(ExtractionError, "robots policy"):
            OfficialPageReader(transport=httpx.MockTransport(handler)).fetch("google-ml-crash-course")
        self.assertEqual(len(requests), 1)

    def test_redirects_and_non_html_are_rejected(self) -> None:
        for status, headers in [
            (302, {"location": "http://127.0.0.1/private"}),
            (200, {"content-type": "application/pdf"}),
        ]:
            def handler(request):
                if request.url.path == "/robots.txt":
                    return httpx.Response(404)
                return httpx.Response(status, headers=headers, text="not an approved HTML page")
            with self.subTest(status=status):
                with self.assertRaises(ExtractionError):
                    OfficialPageReader(transport=httpx.MockTransport(handler)).fetch("google-ml-crash-course")

    def test_fetch_failure_does_not_expose_request_details(self) -> None:
        def handler(request):
            raise httpx.ConnectError("private-network-details", request=request)
        with self.assertRaises(ExtractionError) as failure:
            OfficialPageReader(transport=httpx.MockTransport(handler)).fetch("google-ml-crash-course")
        self.assertNotIn("private-network-details", str(failure.exception))
