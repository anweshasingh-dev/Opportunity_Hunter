"""Fetch a curated official page with robots, redirect, size and time limits."""

from datetime import datetime, timezone
from html.parser import HTMLParser
from time import monotonic
from urllib.robotparser import RobotFileParser
from uuid import uuid4

import httpx

from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.domain.models.opportunity import SourceSnapshot

from opportunity_hunter.infrastructure.source_registry import (
    APPROVED_SOURCES, canonical_source_url, source_allowed,
)
from urllib.parse import urlsplit

USER_AGENT = "OpportunityHunter/0.1"
MAX_RESPONSE_BYTES = 1_000_000


class _PageText(HTMLParser):
    IGNORED = {"script", "style", "nav", "footer", "header", "aside", "noscript"}
    BLOCKS = {"p", "div", "section", "h1", "h2", "h3", "h4", "li", "br", "article"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ignored = 0
        self.in_main = 0
        self.in_title = False
        self.parts: list[str] = []
        self.main: list[str] = []
        self.title: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in self.IGNORED:
            self.ignored += 1
        if tag == "main":
            self.in_main += 1
        if tag == "title":
            self.in_title = True
        if tag in self.BLOCKS and not self.ignored:
            self._append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.IGNORED:
            self.ignored = max(0, self.ignored - 1)
        if tag == "main":
            self.in_main = max(0, self.in_main - 1)
        if tag == "title":
            self.in_title = False
        if tag in self.BLOCKS and not self.ignored:
            self._append("\n")

    def _append(self, text: str) -> None:
        self.parts.append(text)
        if self.in_main:
            self.main.append(text)

    def handle_data(self, data: str) -> None:
        if not self.ignored:
            self._append(data)
            if self.in_title:
                self.title.append(data)

    def text(self) -> str:
        body = "".join(self.main or self.parts)
        lines = [" ".join(line.split()) for line in body.splitlines()]
        return "\n".join([" ".join(self.title).strip(), *[line for line in lines if line]]).strip()


class OfficialPageReader:
    def __init__(self, *, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    @staticmethod
    def _read(client: httpx.Client, url: str, *, deadline: float) -> tuple[int, str, bytes]:
        with client.stream("GET", url) as response:
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > MAX_RESPONSE_BYTES or monotonic() > deadline:
                    raise ExtractionError("The official page exceeded the fetch size or time limit.")
                chunks.append(chunk)
            return response.status_code, response.headers.get("content-type", ""), b"".join(chunks)

    def fetch(self, source_id: str) -> SourceSnapshot:
        source = APPROVED_SOURCES.get(source_id)
        if source is None:
            raise ExtractionError("Choose one of the approved official pages.")
        return self.fetch_url(source[1])

    def fetch_url(self, url: str, *, timeout_seconds: float = 20) -> SourceSnapshot:
        if not source_allowed(url):
            raise ExtractionError("The URL is outside the approved official source scopes.")
        url = canonical_source_url(url)
        origin = "https://" + (urlsplit(url).hostname or "")
        if timeout_seconds <= 0:
            raise ExtractionError("The source fetch time budget is exhausted.")
        deadline = monotonic() + min(20.0, timeout_seconds)
        try:
            with httpx.Client(
                timeout=min(10.0, max(0.1, timeout_seconds)), follow_redirects=False, trust_env=False,
                headers={"User-Agent": USER_AGENT}, transport=self.transport,
            ) as client:
                status, _, body = self._read(
                    client, origin + "/robots.txt", deadline=deadline,
                )
                if status == 200:
                    robots = RobotFileParser()
                    robots.parse(body.decode("utf-8", errors="replace").splitlines())
                    if not robots.can_fetch(USER_AGENT, url):
                        raise ExtractionError("The official site's robots policy does not permit this fetch.")
                elif status not in {404, 410}:
                    raise ExtractionError("The site's robots policy could not be checked. Try again later.")
                status, content_type, body = self._read(client, url, deadline=deadline)
                if status != 200:
                    raise ExtractionError(
                        "The official page is unavailable or redirected. No redirect was followed."
                    )
                if not content_type.lower().startswith(("text/html", "text/plain")):
                    raise ExtractionError("This preview supports public HTML or text pages only.")
                text = body.decode("utf-8", errors="replace")
                if content_type.lower().startswith("text/html"):
                    parser = _PageText()
                    parser.feed(text)
                    text = parser.text()
                if len(text.strip()) < 80:
                    raise ExtractionError("The page did not contain enough readable opportunity information.")
        except httpx.HTTPError:
            raise ExtractionError(
                "Could not fetch the official page. Check your connection and try again later."
            ) from None
        return SourceSnapshot(
            id=str(uuid4()), url=url, retrieved_at=datetime.now(timezone.utc), text=text,
        )
