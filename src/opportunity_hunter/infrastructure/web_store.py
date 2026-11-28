"""Composition boundary: UI calls this facade, never SQL or repository implementations."""

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from opportunity_hunter.application.catalog import CatalogService, OpportunityMatch
from opportunity_hunter.application.profiles import ProfileService
from opportunity_hunter.domain.models.activity import ActivityEvent
from opportunity_hunter.domain.models.profile import FactValue, ProfileField, UserProfile
from opportunity_hunter.infrastructure.fixtures import FixtureSet
from opportunity_hunter.infrastructure.persistence.activity_repository import SQLiteActivityRepository
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.evaluation_repository import SQLiteEvaluationRepository
from opportunity_hunter.infrastructure.persistence.opportunity_repository import SQLiteOpportunityRepository
from opportunity_hunter.infrastructure.persistence.profile_repository import SQLiteProfileRepository
from opportunity_hunter.infrastructure.persistence.saved_match_repository import SQLiteSavedMatchRepository

DEMO_PROFILE_ID = "student-demo"


@dataclass(frozen=True)
class WebSettings:
    database_path: Path
    fixture_path: Path

    @classmethod
    def from_environment(cls) -> "WebSettings":
        return cls(
            database_path=Path(os.environ.get("OPPORTUNITY_HUNTER_DB", "data/web_demo.db")),
            fixture_path=Path(os.environ.get("OPPORTUNITY_HUNTER_FIXTURES", "fixtures")),
        )


@dataclass(frozen=True)
class Workspace:
    profile: UserProfile
    matches: tuple[OpportunityMatch, ...]
    activity: tuple[ActivityEvent, ...]


class WebStore:
    def __init__(self, settings: WebSettings) -> None:
        self.settings = settings
        self.database = Database(settings.database_path)

    def initialize(self) -> None:
        fixtures = FixtureSet.load(self.settings.fixture_path)
        self.database.initialize()
        with self.database.transaction() as connection:
            fixtures.seed(SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection))

    @staticmethod
    def _catalog(connection) -> CatalogService:
        return CatalogService(
            SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection),
            SQLiteEvaluationRepository(connection), SQLiteSavedMatchRepository(connection),
            SQLiteActivityRepository(connection),
        )

    def load(self, *, as_of: datetime) -> Workspace:
        with self.database.transaction() as connection:
            catalog = self._catalog(connection)
            return Workspace(
                profile=catalog.profile(DEMO_PROFILE_ID),
                matches=catalog.browse(DEMO_PROFILE_ID, as_of=as_of),
                activity=catalog.activity.list(DEMO_PROFILE_ID),
            )

    def set_saved(self, opportunity_id: str, *, saved: bool) -> None:
        with self.database.transaction() as connection:
            self._catalog(connection).set_saved(DEMO_PROFILE_ID, opportunity_id, saved=saved)

    def record_checks(self, *, as_of: datetime) -> int:
        with self.database.transaction() as connection:
            return self._catalog(connection).record_checks(DEMO_PROFILE_ID, as_of=as_of)

    def update_profile(
        self, *, expected_version: int, display_name: str, goals: tuple[str, ...],
        values: dict[ProfileField, FactValue | None], confirm_changed_facts: bool,
        as_of: datetime,
    ) -> UserProfile:
        with self.database.transaction() as connection:
            service = ProfileService(
                SQLiteProfileRepository(connection), SQLiteActivityRepository(connection)
            )
            return service.update(
                DEMO_PROFILE_ID, expected_version=expected_version, display_name=display_name,
                goals=goals, values=values, confirm_changed_facts=confirm_changed_facts,
                as_of=as_of,
            )
