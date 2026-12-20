"""Approval-gated reminder proposals with an exact, tamper-evident payload."""

from datetime import datetime
from enum import StrEnum
from hashlib import sha256
import json
from typing import Self

from pydantic import Field, StrictBool, field_validator, model_validator

from opportunity_hunter.domain.services.timekeeping import utc_datetime
from opportunity_hunter.domain.models.common import (
    DomainModel,
    Identifier,
    NonEmptyText,
    aware_datetime,
)


class ReminderStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"


def reminder_payload_hash(
    *, profile_id: str, workspace_id: str, opportunity_id: str, deadline_id: str,
    deadline_at: datetime, subject: str, message: str,
    remind_at: datetime | None = None,
    source_snapshot_id: str | None = None,
) -> str:
    payload = {
        "profile_id": profile_id,
        "workspace_id": workspace_id,
        "opportunity_id": opportunity_id,
        "deadline_id": deadline_id,
        "deadline_at": deadline_at.isoformat(),
        "subject": subject,
        "message": message,
    }
    # Keep old persisted proposals valid while binding every newly scheduled
    # proposal to its exact delivery time.
    if source_snapshot_id is not None:
        payload["source_snapshot_id"] = source_snapshot_id
    if remind_at is not None:
        payload["remind_at"] = remind_at.isoformat()
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def reminder_idempotency_key(workspace_id: str, deadline_id: str, payload_hash: str) -> str:
    return f"reminder:{workspace_id}:{deadline_id}:{payload_hash[:16]}"


class ReminderProposal(DomainModel):
    """A local proposal until a human approves this exact payload."""

    id: Identifier
    profile_id: Identifier
    workspace_id: Identifier
    opportunity_id: Identifier
    deadline_id: Identifier
    deadline_label: NonEmptyText
    source_snapshot_id: Identifier | None = None
    deadline_at: datetime
    subject: NonEmptyText
    message: NonEmptyText
    payload_hash: NonEmptyText
    idempotency_key: NonEmptyText
    status: ReminderStatus
    created_at: datetime
    reviewed_at: datetime | None = None
    delivery_requested: StrictBool = False
    delivery_attempts: int = Field(default=0, ge=0, strict=True)
    delivery_attempted_at: datetime | None = None
    delivered_at: datetime | None = None
    delivery_error: NonEmptyText | None = None
    remind_at: datetime | None = None
    automatic_delivery: StrictBool = False
    delivery_claimed: StrictBool = False
    invalidation_reason: NonEmptyText | None = None

    @field_validator(
        "deadline_at", "created_at", "reviewed_at", "delivery_attempted_at", "delivered_at",
        "remind_at",
    )
    @classmethod
    def validate_timestamps(cls, value: datetime | None) -> datetime | None:
        return aware_datetime(value) if value is not None else None

    @model_validator(mode="after")
    def validate_proposal(self) -> Self:
        expected_hash = reminder_payload_hash(
            profile_id=self.profile_id,
            workspace_id=self.workspace_id,
            opportunity_id=self.opportunity_id,
            deadline_id=self.deadline_id,
            deadline_at=self.deadline_at,
            subject=self.subject,
            message=self.message,
            remind_at=self.remind_at, source_snapshot_id=self.source_snapshot_id,
        )
        if self.payload_hash != expected_hash:
            raise ValueError("the reminder payload hash does not match the exact message")
        if self.idempotency_key != reminder_idempotency_key(
            self.workspace_id, self.deadline_id, self.payload_hash,
        ):
            raise ValueError("the reminder idempotency key does not match its payload")
        if utc_datetime(self.deadline_at) <= utc_datetime(self.created_at):
            raise ValueError("a reminder proposal must be created before its deadline")
        if self.remind_at is not None and utc_datetime(self.remind_at) >= utc_datetime(self.deadline_at):
            raise ValueError("the reminder time must be before the deadline")
        if self.reviewed_at is not None and utc_datetime(self.reviewed_at) < utc_datetime(self.created_at):
            raise ValueError("review time cannot precede proposal creation")
        if self.status == ReminderStatus.PROPOSED:
            if self.reviewed_at is not None:
                raise ValueError("a proposed reminder has not been reviewed")
            if (
                self.delivery_requested or self.delivery_attempts
                or self.delivery_attempted_at is not None
                or self.delivered_at is not None or self.delivery_error is not None
            ):
                raise ValueError("a proposed reminder cannot have delivery history")
            if self.automatic_delivery:
                raise ValueError("a proposed reminder cannot be armed for delivery")
        if self.status == ReminderStatus.DENIED:
            if self.reviewed_at is None:
                raise ValueError("a denied reminder requires a review time")
            if (
                self.delivery_requested or self.delivery_attempts
                or self.delivery_attempted_at is not None
                or self.delivered_at is not None or self.delivery_error is not None
            ):
                raise ValueError("a denied reminder cannot have delivery history")
        if self.status == ReminderStatus.APPROVED and self.reviewed_at is None:
            raise ValueError("an approved reminder requires a review time")
        if self.delivery_claimed and (
            self.status != ReminderStatus.APPROVED or self.delivered_at is not None or self.automatic_delivery
        ):
            raise ValueError("only an approved, undelivered and disarmed reminder can be claimed")
        if self.automatic_delivery:
            if self.status != ReminderStatus.APPROVED or self.remind_at is None:
                raise ValueError("automatic delivery requires an approved scheduled reminder")
            if self.delivery_attempts or self.delivered_at is not None:
                raise ValueError("an attempted reminder cannot remain armed for delivery")
        if (self.delivery_attempts > 0) != (self.delivery_attempted_at is not None):
            raise ValueError("delivery attempts and their timestamp must agree")
        if self.delivery_error is not None and not self.delivery_requested:
            raise ValueError("delivery errors require an explicit delivery request")
        if self.delivered_at is not None:
            if self.status != ReminderStatus.APPROVED:
                raise ValueError("only an approved reminder can be marked delivered")
            if not self.delivery_requested or self.delivery_attempted_at is None:
                raise ValueError("delivery requires an explicit request and attempt timestamp")
            if self.delivery_error is not None:
                raise ValueError("a delivered reminder cannot also have a delivery error")
            if utc_datetime(self.delivered_at) < utc_datetime(self.delivery_attempted_at):
                raise ValueError("delivery time cannot precede its attempt")
        if self.status == ReminderStatus.EXPIRED and self.delivered_at is not None:
            raise ValueError("a delivered reminder cannot be expired")
        return self
