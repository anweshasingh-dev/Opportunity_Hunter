"""Shared fixture loading and validated model changes for tests."""

import json
from pathlib import Path

from opportunity_hunter.domain.models.opportunity import Opportunity
from opportunity_hunter.domain.models.profile import UserProfile
from opportunity_hunter.infrastructure.fixtures import FixtureSet

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = PROJECT_ROOT / "fixtures"


def fixtures() -> FixtureSet:
    return FixtureSet.load(FIXTURE_PATH)


def opportunity_with(opportunity: Opportunity, **updates: object) -> Opportunity:
    payload = opportunity.model_dump(mode="json")
    payload.update(updates)
    return Opportunity.model_validate(payload)


def profile_with(profile: UserProfile, **updates: object) -> UserProfile:
    payload = profile.model_dump(mode="json")
    payload.update(updates)
    return UserProfile.model_validate(payload)


def expectations() -> dict:
    return json.loads((FIXTURE_PATH / "expected_evaluations.json").read_text(encoding="utf-8"))
