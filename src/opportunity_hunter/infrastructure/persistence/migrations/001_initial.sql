CREATE TABLE profiles (
    id TEXT PRIMARY KEY,
    version INTEGER NOT NULL CHECK (version > 0),
    payload TEXT NOT NULL
);

CREATE TABLE profile_versions (
    profile_id TEXT NOT NULL REFERENCES profiles(id),
    version INTEGER NOT NULL CHECK (version > 0),
    payload TEXT NOT NULL,
    PRIMARY KEY (profile_id, version)
);

CREATE TABLE opportunities (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    canonical_url TEXT NOT NULL UNIQUE,
    payload TEXT NOT NULL
);

CREATE TABLE source_snapshots (
    id TEXT PRIMARY KEY,
    opportunity_id TEXT NOT NULL REFERENCES opportunities(id),
    source_url TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE (opportunity_id, id)
);

CREATE TABLE eligibility_criteria (
    opportunity_id TEXT NOT NULL REFERENCES opportunities(id),
    id TEXT NOT NULL,
    position INTEGER NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (opportunity_id, id)
);

CREATE TABLE evaluations (
    id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    profile_version INTEGER NOT NULL,
    opportunity_id TEXT NOT NULL,
    snapshot_id TEXT NOT NULL,
    evaluated_at TEXT NOT NULL,
    payload TEXT NOT NULL,
    FOREIGN KEY (profile_id, profile_version)
        REFERENCES profile_versions(profile_id, version),
    FOREIGN KEY (opportunity_id, snapshot_id)
        REFERENCES source_snapshots(opportunity_id, id)
);

CREATE TABLE saved_matches (
    profile_id TEXT NOT NULL REFERENCES profiles(id),
    opportunity_id TEXT NOT NULL REFERENCES opportunities(id),
    saved_at TEXT NOT NULL,
    PRIMARY KEY (profile_id, opportunity_id)
);

CREATE INDEX opportunities_category ON opportunities(category);
CREATE INDEX evaluations_profile ON evaluations(profile_id, evaluated_at);
