CREATE TABLE activity_events (
    id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL REFERENCES profiles(id),
    occurred_at TEXT NOT NULL,
    payload TEXT NOT NULL
);

CREATE INDEX activity_profile_time ON activity_events(profile_id, occurred_at DESC);
