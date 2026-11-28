"""Small local runner for the data and eligibility milestone."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from opportunity_hunter.application.matching import MatchingService
from opportunity_hunter.domain.models.eligibility import AvailabilityStatus, EligibilityStatus
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.infrastructure.fixtures import FixtureSet
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.evaluation_repository import SQLiteEvaluationRepository
from opportunity_hunter.infrastructure.persistence.opportunity_repository import SQLiteOpportunityRepository
from opportunity_hunter.infrastructure.persistence.profile_repository import SQLiteProfileRepository
from opportunity_hunter.infrastructure.persistence.saved_match_repository import SQLiteSavedMatchRepository

DEMO_AS_OF = datetime(2026, 11, 28, 15, 0, tzinfo=timezone.utc)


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
    parser.add_argument("--db", type=Path, default=Path("data/opportunity_hunter.db"))
    parser.add_argument("--fixtures", type=Path, default=Path("fixtures"))
    parser.add_argument("--category", choices=[item.value for item in OpportunityType])
    parser.add_argument("--as-of", type=_timestamp, default=DEMO_AS_OF)
    parser.add_argument("--json", action="store_true", help="print full evaluation records")
    arguments = parser.parse_args(argv)
    try:
        fixtures = FixtureSet.load(arguments.fixtures)
        database = Database(arguments.db)
        database.initialize()
        with database.transaction() as connection:
            profiles = SQLiteProfileRepository(connection)
            opportunities = SQLiteOpportunityRepository(connection)
            evaluations = SQLiteEvaluationRepository(connection)
            saved_matches = SQLiteSavedMatchRepository(connection)
            fixtures.seed(profiles, opportunities)
            service = MatchingService(profiles, opportunities, evaluations)
            category = OpportunityType(arguments.category) if arguments.category else None
            records = [
                service.evaluate(fixtures.profile.id, item.id, as_of=arguments.as_of)
                for item in opportunities.list(category)
            ]
            # Demonstrate persistence using eligible, open records only.
            for record in records:
                if record.status == EligibilityStatus.ELIGIBLE and record.availability in {
                    AvailabilityStatus.OPEN, AvailabilityStatus.ROLLING
                }:
                    saved_matches.save(
                        record.profile_id, record.opportunity_id, saved_at=arguments.as_of
                    )
            saved_count = len(saved_matches.list_ids(fixtures.profile.id))
        if arguments.json:
            print(json.dumps(
                {"synthetic": True, "as_of": arguments.as_of.isoformat(),
                 "database": str(arguments.db),
                 "evaluations": [item.model_dump(mode="json") for item in records],
                 "saved_matches": saved_count},
                indent=2,
            ))
        else:
            print("SYNTHETIC DEMO - fictional listings; example.org URLs are placeholders.")
            print(f"Evaluation clock: {arguments.as_of.isoformat()}")
            print(f"{'Opportunity':<36} {'Eligibility':<12} Availability")
            for record in records:
                print(f"{record.opportunity_id:<36} {record.status.value:<12} {record.availability.value}")
            print(f"Saved bookmarks: {saved_count}; SQLite database: {arguments.db}")
        return 0
    except (ValueError, OSError, LookupError) as error:
        parser.exit(2, f"Error: {error}\n")
