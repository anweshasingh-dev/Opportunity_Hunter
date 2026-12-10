"""Dispatch due, approved reminder emails once and exit."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from opportunity_hunter.infrastructure.reminder_dispatch import dispatch_due_reminders
from opportunity_hunter.infrastructure.n8n import N8NConfigurationError, N8NSettings
from opportunity_hunter.infrastructure.persistence.database import Database


def _timestamp(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("use an ISO 8601 timestamp") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone")
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(os.environ.get("OPPORTUNITY_HUNTER_DB", "data/web_demo.db")),
    )
    parser.add_argument("--now", type=_timestamp, default=None)
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--json", action="store_true")
    arguments = parser.parse_args(argv)
    now = arguments.now or datetime.now(timezone.utc)
    try:
        report = dispatch_due_reminders(
            Database(arguments.db),
            N8NSettings.from_environment(),
            now=now,
            limit=arguments.limit,
        )
    except (N8NConfigurationError, OSError, ValueError) as error:
        parser.exit(2, f"Error: {error}\n")
    output = {
        "checked_at": now.isoformat(),
        "database": str(arguments.db),
        "claimed": report.claimed,
        "delivered": report.delivered,  # Backward-compatible count of webhook acceptances.
        "accepted_by_n8n": report.delivered,
        "downstream_delivery": "unconfirmed",
        "failed": report.failed,
        "failures": report.failure_messages,
    }
    if arguments.json:
        print(json.dumps(output, indent=2))
    else:
        print(
            f"Reminder dispatch: {report.delivered} accepted by n8n (downstream unconfirmed), "
            f"{report.failed} failed, {report.claimed} claimed."
        )
        for failure in report.failure_messages:
            print(f"- {failure}")
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
