-- Protect scheduled and manual delivery with the same durable claim.
ALTER TABLE reminder_proposals ADD COLUMN delivery_claimed INTEGER NOT NULL DEFAULT 0
    CHECK (delivery_claimed IN (0, 1));
