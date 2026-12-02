CREATE TABLE application_workspaces (
    id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    profile_version INTEGER NOT NULL CHECK (profile_version > 0),
    opportunity_id TEXT NOT NULL,
    snapshot_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (profile_id, opportunity_id),
    FOREIGN KEY (profile_id, profile_version)
        REFERENCES profile_versions(profile_id, version),
    FOREIGN KEY (opportunity_id, snapshot_id)
        REFERENCES source_snapshots(opportunity_id, id)
);

CREATE TABLE checklist_items (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES application_workspaces(id) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK (position >= 0),
    state TEXT NOT NULL CHECK (state IN ('missing', 'ready', 'completed')),
    payload TEXT NOT NULL,
    UNIQUE (workspace_id, position)
);

CREATE INDEX application_workspaces_profile
    ON application_workspaces(profile_id, updated_at);
CREATE INDEX checklist_items_workspace
    ON checklist_items(workspace_id, position);
