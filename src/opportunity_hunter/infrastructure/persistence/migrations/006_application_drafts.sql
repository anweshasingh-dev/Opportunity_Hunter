CREATE TABLE application_drafts (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES application_workspaces(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL CHECK (revision > 0),
    status TEXT NOT NULL CHECK (status IN ('draft', 'approved')),
    created_at TEXT NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE (workspace_id, revision)
);

CREATE INDEX application_drafts_workspace
    ON application_drafts(workspace_id, revision DESC);
