"""Conversions for elapsed-time scheduling, independent of display timezones."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones
from opportunity_hunter.domain.models.common import aware_datetime

DEFAULT_TIMEZONE = "Asia/Kolkata"
DISPLAY_TIMEZONES = tuple(sorted(available_timezones() | {"UTC", DEFAULT_TIMEZONE}))
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)

def utc_datetime(value: datetime) -> datetime:
    return aware_datetime(value).astimezone(timezone.utc)

def utc_now() -> datetime:
    return datetime.now(timezone.utc)

def instant_microseconds(value: datetime) -> int:
    delta = utc_datetime(value) - _EPOCH
    return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds

def stored_instant(value: str | None) -> int | None:
    if not isinstance(value, str):
        return None
    try:
        return instant_microseconds(datetime.fromisoformat(value))
    except (ValueError, OverflowError):
        return None

def validate_timezone(name: str) -> str:
    try:
        if not isinstance(name, str) or name not in DISPLAY_TIMEZONES:
            raise ValueError
        ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("Choose a supported IANA display timezone.") from None
    return name
