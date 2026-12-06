ALTER TABLE reminder_proposals ADD COLUMN remind_at TEXT;
ALTER TABLE reminder_proposals ADD COLUMN automatic_delivery INTEGER NOT NULL DEFAULT 0
    CHECK (automatic_delivery IN (0, 1));
ALTER TABLE reminder_proposals ADD COLUMN delivery_attempts INTEGER NOT NULL DEFAULT 0
    CHECK (delivery_attempts >= 0);

CREATE INDEX reminder_proposals_due
    ON reminder_proposals(automatic_delivery, remind_at, deadline_at)
    WHERE automatic_delivery = 1;
