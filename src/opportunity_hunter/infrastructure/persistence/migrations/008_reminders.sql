CREATE TABLE reminder_proposals (
    id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL REFERENCES profiles(id),
    workspace_id TEXT NOT NULL REFERENCES application_workspaces(id) ON DELETE CASCADE,
    opportunity_id TEXT NOT NULL,
    deadline_id TEXT NOT NULL,
    deadline_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('proposed', 'approved', 'denied', 'expired')),
    idempotency_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    payload TEXT NOT NULL
);

CREATE INDEX reminder_proposals_workspace
    ON reminder_proposals(workspace_id, deadline_at, created_at);
CREATE INDEX reminder_proposals_profile
    ON reminder_proposals(profile_id, created_at DESC);
