"""Read and validate synthetic fixtures before opening a write transaction."""

from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter

from opportunity_hunter.application.ports import OpportunityRepository, ProfileRepository
from opportunity_hunter.domain.models.opportunity import Opportunity
from opportunity_hunter.domain.models.profile import UserProfile


@dataclass(frozen=True)
class FixtureSet:
    profile: UserProfile
    opportunities: tuple[Opportunity, ...]

    @classmethod
    def load(cls, directory: str | Path) -> "FixtureSet":
        directory = Path(directory)
        profile = UserProfile.model_validate_json(
            (directory / "profiles" / "student_demo.json").read_text(encoding="utf-8")
        )
        opportunities = TypeAdapter(tuple[Opportunity, ...]).validate_json(
            (directory / "opportunities" / "demo_opportunities.json").read_text(encoding="utf-8")
        )
        if not profile.is_synthetic or not all(item.is_synthetic for item in opportunities):
            raise ValueError("demo fixtures must be explicitly marked synthetic")
        ids = [item.id for item in opportunities]
        urls = [item.source.url for item in opportunities]
        snapshots = [item.source.id for item in opportunities]
        if len(set(ids)) != len(ids) or len(set(urls)) != len(urls):
            raise ValueError("fixtures contain duplicate opportunity IDs or source URLs")
        if len(set(snapshots)) != len(snapshots):
            raise ValueError("fixtures contain duplicate snapshot IDs")
        return cls(profile=profile, opportunities=opportunities)

    def seed(self, profiles: ProfileRepository, opportunities: OpportunityRepository) -> None:
        """Seed stable IDs; re-running the demo cannot revert newer user records."""
        if profiles.get(self.profile.id) is None:
            profiles.save(self.profile)
        for opportunity in self.opportunities:
            if opportunities.get(opportunity.id) is None:
                opportunities.save(opportunity)


@dataclass(frozen=True)
class FixtureOpportunitySource:
    """Trusted, validated discovery input for the deterministic offline agent."""

    directory: Path

    @property
    def name(self) -> str:
        return "trusted fixtures"

    def load(self) -> tuple[Opportunity, ...]:
        return FixtureSet.load(self.directory).opportunities
