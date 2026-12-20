"""User-visible, persisted activity without model reasoning or secret payloads."""

from datetime import datetime
from enum import StrEnum

from pydantic import field_validator

from opportunity_hunter.domain.models.common import DomainModel, Identifier, NonEmptyText, aware_datetime


class ActivityKind(StrEnum):
    AI_SHARING_APPROVED = "ai_sharing_approved"
    PROFILE_UPDATED = "profile_updated"
    MATCH_SAVED = "match_saved"
    MATCH_REMOVED = "match_removed"
    ELIGIBILITY_CHECKED = "eligibility_checked"
    AGENT_RUN = "agent_run"
    OPPORTUNITY_IMPORTED = "opportunity_imported"
    APPLICATION_STARTED = "application_started"
    CHECKLIST_UPDATED = "checklist_updated"
    DRAFT_CREATED = "draft_created"
    DRAFT_REVISED = "draft_revised"
    DRAFT_APPROVED = "draft_approved"
    PROFILE_DOCUMENT_IMPORTED = "profile_document_imported"
    PREFERENCES_SAVED = "preferences_saved"
    EMAIL_IMPORTED = "email_imported"
    CALENDAR_FILE_CREATED = "calendar_file_created"
    REMINDER_PROPOSED = "reminder_proposed"
    REMINDER_APPROVED = "reminder_approved"
    REMINDER_DENIED = "reminder_denied"
    REMINDER_DELIVERED = "reminder_delivered"
    REMINDER_DELIVERY_FAILED = "reminder_delivery_failed"


class ActivityEvent(DomainModel):
    id: Identifier
    profile_id: Identifier
    kind: ActivityKind
    title: NonEmptyText
    description: NonEmptyText
    occurred_at: datetime

    _validate_timestamp = field_validator("occurred_at")(aware_datetime)
