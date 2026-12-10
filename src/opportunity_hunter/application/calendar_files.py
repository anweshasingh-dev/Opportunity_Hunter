"""Deterministic .ics files for reviewed, fixed application deadlines."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re

from opportunity_hunter.domain.models.opportunity import DeadlinePolicy, Opportunity

CALENDAR_PRODUCT_ID = "-//Opportunity Hunter//Deadline Calendar//EN"
EVENT_DURATION = timedelta(minutes=30)


class CalendarFileError(ValueError):
    """A deadline cannot be represented without inventing a date or timezone."""


@dataclass(frozen=True)
class CalendarFile:
    file_name: str
    content: str
    event_uid: str


def _utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _escape_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def _fold(line: str) -> list[str]:
    """Fold a content line at 75 UTF-8 octets per RFC 5545."""
    if len(line.encode("utf-8")) <= 75:
        return [line]
    chunks: list[str] = []
    current = ""
    for character in line:
        candidate = current + character
        if len(candidate.encode("utf-8")) > 74:
            chunks.append(current)
            current = character
        else:
            current = candidate
    chunks.append(current)
    return [chunks[0], *(f" {chunk}" for chunk in chunks[1:])]


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", value).strip("-._")
    return (cleaned or "application")[:60]


def build_calendar_file(opportunity: Opportunity) -> CalendarFile:
    """Create a download-only event; this does not write to any calendar."""
    if opportunity.source.kind == "email" and opportunity.verified_official_source is None:
        raise CalendarFileError("Verify this email listing against its official source before exporting a deadline.")
    deadline = opportunity.primary_deadline
    if opportunity.deadline_policy != DeadlinePolicy.FIXED or deadline is None:
        raise CalendarFileError(
            "A calendar file requires one reviewed, fixed application deadline. "
            "Rolling or unknown availability cannot be turned into an event."
        )
    digest = sha256(f"{opportunity.id}:{deadline.id}".encode("utf-8")).hexdigest()[:32]
    event_uid = f"{digest}@opportunity-hunter.local"
    ends_at = deadline.at + EVENT_DURATION
    summary = f"Application deadline: {opportunity.title}"
    description = "\n".join((
        f"{deadline.label}: {deadline.at.isoformat()}",
        f"Provider: {opportunity.provider}",
        f"Source: {opportunity.source.url}",
        "Prepared from reviewed source text. Verify the deadline and requirements at the source "
        "before relying on this calendar file.",
    ))
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{CALENDAR_PRODUCT_ID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{event_uid}",
        f"DTSTAMP:{_utc(opportunity.source.retrieved_at)}",
        f"DTSTART:{_utc(deadline.at)}",
        f"DTEND:{_utc(ends_at)}",
        f"SUMMARY:{_escape_text(summary)}",
        f"DESCRIPTION:{_escape_text(description)}",
        f"URL:{opportunity.source.url}",
        "STATUS:CONFIRMED",
        "SEQUENCE:0",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    content = "\r\n".join(
        folded for line in lines for folded in _fold(line)
    ) + "\r\n"
    return CalendarFile(
        file_name=f"{_slug(opportunity.title)}-{deadline.id}.ics",
        content=content,
        event_uid=event_uid,
    )
