CREATE TABLE profile_preferences (
    profile_id TEXT PRIMARY KEY REFERENCES profiles(id),
    version INTEGER NOT NULL CHECK (version > 0),
    updated_at TEXT NOT NULL,
    payload TEXT NOT NULL
);
