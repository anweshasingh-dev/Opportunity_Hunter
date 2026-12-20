-- Keep existing approved reminder payloads and hashes untouched.
CREATE TABLE workspace_timezones (
    profile_id TEXT PRIMARY KEY REFERENCES profiles(id),
    timezone TEXT NOT NULL
);

CREATE TABLE reminder_worker_runs (
    id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL CHECK(status IN ('running', 'completed', 'failed')),
    payload TEXT NOT NULL
);
CREATE INDEX reminder_worker_runs_recent ON reminder_worker_runs(started_at DESC);
