"""Deterministic .eml/pasted-email parsing and evidence-backed extraction.

The first version does not connect to Gmail. It reads a message the user
explicitly supplies, keeps the original text as the reviewable source, and
proposes only fields whose supporting text is quoted literally.
"""

from __future__ import annotations

import re
from datetime import datetime
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser

from opportunity_hunter.domain.models.common import canonical_url
from opportunity_hunter.domain.models.email_import import (
    EmailEvidence,
    EmailOpportunityDraft,
    EmailSource,
)
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.domain.services.normalization import (
    is_rolling_quote,
    parse_deadline_quote,
)

MAX_EML_BYTES = 5 * 1024 * 1024
MAX_BODY_CHARS = 100_000
MAX_HEADER_CHARS = 1_000
MAX_DESCRIPTION_CHARS = 600
MAX_REQUIREMENT_QUOTES = 8

URL_PATTERN = re.compile(r"https?://[^\s<>\"'\]]+", re.IGNORECASE)
SUBJECT_PREFIX = re.compile(r"^\s*(?:(?:re|fw|fwd)\s*:\s*)+", re.IGNORECASE)
REQUIREMENT_HINT = re.compile(
    r"\b(must|required?|requirements?|eligible|eligibility|applicants?|open to|"
    r"at least|minimum|only .{0,40}(?:can|may)|need to|qualif(?:y|ies|ication)|"
    r"provide|submit)\b",
    re.IGNORECASE,
)
DEADLINE_HINT = re.compile(
    r"\b(deadline|due|closes?|closing|apply by|applications? (?:close|end)|submission)\b",
    re.IGNORECASE,
)
DATE_HINT = re.compile(
    r"\b(20\d{2}|19\d{2}|january|february|march|april|may|june|july|august|"
    r"september|october|november|december)\b",
    re.IGNORECASE,
)
GREETING = re.compile(r"^(hi|hello|dear|hey)\b", re.IGNORECASE)
SIGN_OFF = re.compile(
    r"^(best|regards|kind regards|thanks|thank you|sincerely|cheers|warmly)\b",
    re.IGNORECASE,
)
NOISE = re.compile(
    r"(unsubscribe|view (?:this email )?in (?:your )?browser|privacy policy|"
    r"you (?:are )?receiv(?:ed|ing) this email|sent to .+ because)",
    re.IGNORECASE,
)
CATEGORY_HINTS: tuple[tuple[OpportunityType, tuple[str, ...]], ...] = (
    (OpportunityType.SCHOLARSHIP, ("scholarship", "scholarships", "bursary", "tuition award")),
    (OpportunityType.HACKATHON, ("hackathon", "hackathons", "hack day")),
    (OpportunityType.INTERNSHIP, ("internship", "internships", "intern")),
    (OpportunityType.RESEARCH_CONFERENCE, ("conference", "conferences", "symposium", "workshop paper")),
    (OpportunityType.FELLOWSHIP, ("fellowship", "fellowships")),
    (OpportunityType.GRANT, ("grant", "grants", "funding call")),
    (OpportunityType.COMPETITION, ("competition", "competitions", "challenge", "contest")),
    (OpportunityType.JOB, ("job", "jobs", "vacancy", "vacancies", "position")),
    (OpportunityType.LEARNING, ("course", "courses", "training", "bootcamp", "learning opportunity")),
)


class EmailParseError(ValueError):
    """A safe, user-facing failure while reading a supplied email."""


class _HtmlText(HTMLParser):
    BLOCK_TAGS = {
        "address", "article", "aside", "blockquote", "br", "div", "footer", "h1",
        "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "ol", "p",
        "pre", "section", "table", "td", "th", "tr", "ul",
    }
    SKIP_TAGS = {"head", "script", "style", "title"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP_TAGS:
            self._skipping += 1
            return
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP_TAGS:
            if self._skipping:
                self._skipping -= 1
            return
        if tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self.parts.append(data)

    @property
    def text(self) -> str:
        return _clean_body("".join(self.parts))


def _clean_body(value: str) -> str:
    text = value.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    lines: list[str] = []
    blank_run = 0
    for raw in text.split("\n"):
        line = re.sub(r"[ \t\f\v]+", " ", raw).strip()
        if not line:
            blank_run += 1
            if blank_run <= 2:
                lines.append("")
            continue
        blank_run = 0
        lines.append(line)
    return "\n".join(lines).strip()


def _links(text: str, extra: tuple[str, ...] = ()) -> tuple[str, ...]:
    found: list[str] = []
    for raw in (*extra, *URL_PATTERN.findall(text)):
        candidate = raw.strip().rstrip(".,;:!?)]}\"'")
        try:
            normalized = canonical_url(candidate)
        except ValueError:
            continue
        if normalized not in found:
            found.append(normalized)
    return tuple(found)


def _source(
    *, subject: str, sender: str, received_at: datetime, body: str,
    extra_links: tuple[str, ...] = (),
) -> EmailSource:
    subject = " ".join(subject.split())
    sender = " ".join(sender.split())
    if not subject:
        raise EmailParseError("The email subject is required.")
    if not sender:
        raise EmailParseError("The email sender is required.")
    if len(subject) > MAX_HEADER_CHARS or len(sender) > MAX_HEADER_CHARS:
        raise EmailParseError("The email subject or sender is too long to review safely.")
    body = _clean_body(body)
    if not body:
        raise EmailParseError("The email has no readable text body.")
    if len(body) > MAX_BODY_CHARS:
        raise EmailParseError(
            "The email body is too large to review safely. Supply a shorter message or "
            "paste only the relevant text."
        )
    return EmailSource(
        subject=subject,
        sender=sender,
        received_at=received_at,
        body=body,
        links=_links(body, extra_links),
    )


def parse_eml(data: bytes, *, file_name: str = "message.eml") -> EmailSource:
    """Read one user-selected .eml file without retaining the original bytes."""
    if not file_name.lower().endswith(".eml"):
        raise EmailParseError("Choose a file with the .eml extension.")
    if not data:
        raise EmailParseError("The selected .eml file is empty.")
    if len(data) > MAX_EML_BYTES:
        raise EmailParseError("The .eml file is larger than the supported 5 MB limit.")
    try:
        message = BytesParser(policy=policy.default).parsebytes(data)
    except Exception:
        raise EmailParseError("The selected file could not be read as an email message.") from None
    subject = str(message.get("Subject") or "").strip()
    sender = str(message.get("From") or "").strip()
    raw_date = str(message.get("Date") or "").strip()
    if not raw_date:
        raise EmailParseError(
            "This email has no Date header. Paste the email instead and provide when you received it."
        )
    try:
        received_at = parsedate_to_datetime(raw_date)
    except (TypeError, ValueError):
        raise EmailParseError("The email Date header is not a valid timestamp.") from None
    if received_at.tzinfo is None or received_at.utcoffset() is None:
        raise EmailParseError(
            "The email Date header has no timezone. Paste the email instead and provide a "
            "timestamp with an explicit offset."
        )
    try:
        part = message.get_body(preferencelist=("plain", "html"))
        if part is None and not message.is_multipart():
            part = message
        if part is None:
            raise EmailParseError("The email has no readable text body.")
        content = part.get_content()
    except EmailParseError:
        raise
    except Exception:
        raise EmailParseError("The email body could not be decoded safely.") from None
    extra_links: tuple[str, ...] = ()
    if part.get_content_type() == "text/html":
        html = _HtmlText()
        html.feed(content if isinstance(content, str) else str(content))
        html.close()
        body = html.text
        extra_links = tuple(html.links)
    else:
        body = content if isinstance(content, str) else (
            content.decode("utf-8", errors="replace") if isinstance(content, bytes) else str(content)
        )
    return _source(
        subject=subject, sender=sender, received_at=received_at, body=body,
        extra_links=extra_links,
    )


def source_from_paste(
    *, subject: str, sender: str, received_at: datetime, body: str,
) -> EmailSource:
    """Build the same reviewed source model for pasted email content."""
    if received_at.tzinfo is None or received_at.utcoffset() is None:
        raise EmailParseError("The received timestamp must include an explicit timezone offset.")
    return _source(subject=subject, sender=sender, received_at=received_at, body=body)


def _units(body: str) -> tuple[str, ...]:
    """Keep literal sentences from lines and paragraphs, preserving order."""
    units: list[str] = []
    for line in body.splitlines():
        text = " ".join(line.split())
        if not text:
            continue
        if text not in units:
            units.append(text)
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            sentence = " ".join(sentence.split()).strip()
            if sentence and sentence not in units:
                units.append(sentence)
    return tuple(units)


def _title(subject: str) -> str:
    stripped = SUBJECT_PREFIX.sub("", subject).strip()
    return stripped or subject


def _provider(sender: str) -> str:
    name, address = parseaddr(sender)
    return (name or address or sender).strip()


def _description(body: str, subject: str) -> tuple[str, str]:
    paragraphs: list[str] = []
    for block in re.split(r"\n\s*\n", body):
        text = " ".join(block.split())
        if text:
            paragraphs.append(text)
    for text in paragraphs:
        if len(text) < 40 or GREETING.match(text) or SIGN_OFF.match(text):
            continue
        if URL_PATTERN.fullmatch(text) or NOISE.search(text):
            continue
        value = text[:MAX_DESCRIPTION_CHARS]
        if len(text) > MAX_DESCRIPTION_CHARS and " " in value:
            value = value.rsplit(" ", 1)[0]
        return value, value
    for text in paragraphs:
        value = text[:MAX_DESCRIPTION_CHARS]
        if len(text) > MAX_DESCRIPTION_CHARS and " " in value:
            value = value.rsplit(" ", 1)[0]
        return value, value
    return subject, f"Subject: {subject}"


def _category(subject: str, body: str) -> tuple[OpportunityType | None, str | None]:
    lines = [f"Subject: {subject}", *body.splitlines()]
    haystack = f"{subject}\n{body}".casefold()
    for category, keywords in CATEGORY_HINTS:
        for keyword in keywords:
            if not re.search(rf"\b{re.escape(keyword)}\b", haystack):
                continue
            quote = next(
                (line.strip() for line in lines if keyword in line.casefold()), None,
            )
            return category, quote
    return None, None


def _deadline(units: tuple[str, ...]) -> str | None:
    for unit in units:
        if len(unit) > 800:
            continue
        if parse_deadline_quote(unit) is not None or is_rolling_quote(unit):
            return unit
    for unit in units:
        if len(unit) > 600:
            continue
        if DEADLINE_HINT.search(unit) and DATE_HINT.search(unit):
            return unit
    return None


def _requirements(units: tuple[str, ...], deadline_quote: str | None) -> tuple[str, ...]:
    quotes: list[str] = []
    for unit in units:
        if unit == deadline_quote or len(unit) < 10 or len(unit) > 600:
            continue
        if is_rolling_quote(unit) or URL_PATTERN.fullmatch(unit):
            continue
        if NOISE.search(unit) or GREETING.match(unit) or SIGN_OFF.match(unit):
            continue
        if not REQUIREMENT_HINT.search(unit):
            continue
        if unit not in quotes:
            quotes.append(unit)
        if len(quotes) >= MAX_REQUIREMENT_QUOTES:
            break
    return tuple(quotes)


def propose_email_opportunity(source: EmailSource) -> EmailOpportunityDraft:
    """Propose one reviewed opportunity draft; no field is persisted here."""
    title = _title(source.subject)
    provider = _provider(source.sender)
    description, description_quote = _description(source.body, source.subject)
    category, category_quote = _category(source.subject, source.body)
    units = _units(source.body)
    deadline_quote = _deadline(units)
    requirement_quotes = _requirements(units, deadline_quote)
    source_url = source.links[0] if source.links else None

    evidence: list[EmailEvidence] = [
        EmailEvidence(field="title", quote=f"Subject: {source.subject}"),
        EmailEvidence(field="provider", quote=f"From: {source.sender}"),
        EmailEvidence(field="description", quote=description_quote),
    ]
    if category_quote is not None:
        evidence.append(EmailEvidence(field="category", quote=category_quote))
    if source_url is not None:
        raw_line = next(
            (line.strip() for line in source.body.splitlines() if source_url in _links(line)),
            source_url,
        )
        evidence.append(EmailEvidence(field="source_url", quote=raw_line))
    if deadline_quote is not None:
        evidence.append(EmailEvidence(field="deadline", quote=deadline_quote))
    for index, quote in enumerate(requirement_quotes, start=1):
        evidence.append(EmailEvidence(field=f"requirement_{index}", quote=quote))

    return EmailOpportunityDraft(
        source=source,
        title=title,
        provider=provider,
        category=category,
        description=description,
        source_url=source_url,
        deadline_quote=deadline_quote,
        requirement_quotes=requirement_quotes,
        evidence=tuple(evidence),
    )
