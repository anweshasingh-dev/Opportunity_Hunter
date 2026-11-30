"""User-visible, persisted activity without model reasoning or secret payloads."""

from datetime import datetime
from enum import StrEnum

from pydantic import field_validator

from opportunity_hunter.domain.models.common import DomainModel, Identifier, NonEmptyText, aware_datetime


class ActivityKind(StrEnum):
    PROFILE_UPDATED = "profile_updated"
    MATCH_SAVED = "match_saved"
    MATCH_REMOVED = "match_removed"
    ELIGIBILITY_CHECKED = "eligibility_checked"
    AGENT_RUN = "agent_run"
    OPPORTUNITY_IMPORTED = "opportunity_imported"


class ActivityEvent(DomainModel):
    id: Identifier
    profile_id: Identifier
    kind: ActivityKind
    title: NonEmptyText
    description: NonEmptyText
    occurred_at: datetime

    _validate_timestamp = field_validator("occurred_at")(aware_datetime)
