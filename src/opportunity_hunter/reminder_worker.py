"""Inspect reminder scheduling or dispatch due approved legacy-demo reminders once."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
from opportunity_hunter.domain.services.timekeeping import utc_datetime, utc_now
from opportunity_hunter.infrastructure.reminder_dispatch import dispatch_due_reminders
from opportunity_hunter.infrastructure.reminder_status import read_worker_status
from opportunity_hunter.infrastructure.n8n import N8NConfigurationError, N8NSettings
from opportunity_hunter.infrastructure.persistence.database import Database

def _timestamp(value: str) -> datetime:
    try:
        return utc_datetime(datetime.fromisoformat(value))
    except ValueError as error:
        raise argparse.ArgumentTypeError("use an ISO 8601 timestamp with an explicit timezone") from error

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path,
        default=Path(os.environ.get("OPPORTUNITY_HUNTER_DB", "data/web_demo.db")))
    parser.add_argument("--now", type=_timestamp, default=None,
        help="Simulated timestamp for --dry-run only; never used for real delivery.")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--status", action="store_true", help="Read-only heartbeat and schedule inspection.")
    parser.add_argument("--dry-run", action="store_true", help="Inspect due counts without claims or network calls.")
    parser.add_argument("--json", action="store_true")
    arguments = parser.parse_args(argv)
    if not 1 <= arguments.limit <= 200:
        parser.error("--limit must be between 1 and 200")
    if arguments.now is not None and not arguments.dry_run:
        parser.error("--now requires --dry-run; simulated time cannot trigger delivery")
    database = Database(arguments.db)
    try:
        if arguments.status or arguments.dry_run:
            checked_at = arguments.now or utc_now()
            status = read_worker_status(database, now=checked_at)
            output = {"checked_at": checked_at.isoformat(), "database": str(arguments.db),
                "dry_run": arguments.dry_run, "simulated_time": arguments.now is not None,
                **status.as_dict(now=checked_at)}
            print(json.dumps(output, indent=2))
            return 0
        report = dispatch_due_reminders(database, N8NSettings.from_environment(), limit=arguments.limit)
    except (N8NConfigurationError, OSError, ValueError, sqlite3.Error) as error:
        parser.exit(2, f"Error: {error}\n")
    output = {"checked_at": report.checked_at.isoformat() if report.checked_at else None,
        "finished_at": report.finished_at.isoformat() if report.finished_at else None,
        "database": str(arguments.db), "claimed": report.claimed,
        "delivered": report.delivered, "accepted_by_n8n": report.delivered,
        "downstream_delivery": "unconfirmed", "failed": report.failed,
        "failures": report.failure_messages, "expired": report.expired, "skipped": report.skipped,
        "late_count": report.late_count, "max_dispatch_delay_seconds": report.max_dispatch_delay_seconds}
    if arguments.json:
        print(json.dumps(output, indent=2))
    else:
        print(f"Reminder dispatch: {report.delivered} accepted by n8n (downstream unconfirmed), "
              f"{report.failed} failed, {report.claimed} claimed, {report.expired} expired. "
              f"Maximum dispatch delay: {report.max_dispatch_delay_seconds:.1f}s.")
        for failure in report.failure_messages:
            print(f"- {failure}")
    return 1 if report.failed else 0

if __name__ == "__main__":
    raise SystemExit(main())
