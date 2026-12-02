CREATE TABLE discovery_candidates (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES agent_runs(id),
    source_url TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'imported', 'dismissed')),
    created_at TEXT NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE (source_url, content_hash)
);

CREATE INDEX discovery_pending ON discovery_candidates(status, created_at DESC);
