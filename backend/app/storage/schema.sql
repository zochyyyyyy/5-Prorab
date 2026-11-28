-- Every timestamp is ISO 8601 with offset (Europe/Bratislava). JSON columns hold contract-shaped data.

CREATE TABLE IF NOT EXISTS sources (
    id             TEXT PRIMARY KEY,
    type           TEXT NOT NULL,
    name           TEXT NOT NULL,
    real           INTEGER NOT NULL,
    url            TEXT NOT NULL,
    course_code    TEXT,
    status         TEXT NOT NULL DEFAULT 'ok',
    last_synced_at TEXT,
    error          TEXT,
    created_at     TEXT NOT NULL
);

-- One row per fetched page (course sites) or per source document.
CREATE TABLE IF NOT EXISTS documents (
    source_id     TEXT NOT NULL REFERENCES sources (id) ON DELETE CASCADE,
    url           TEXT NOT NULL,
    title         TEXT NOT NULL DEFAULT '',
    text          TEXT NOT NULL,
    content_hash  TEXT NOT NULL,
    links         TEXT NOT NULL DEFAULT '[]',
    relevant      INTEGER NOT NULL DEFAULT 0,
    depth         INTEGER NOT NULL DEFAULT 0,
    week          INTEGER,                   -- teaching week of the page's menu entry
    section       TEXT NOT NULL DEFAULT '',  -- menu section ("Cvičenia", "Zadania", ...)
    etag          TEXT,
    last_modified TEXT,
    fetched_at    TEXT NOT NULL,
    checked_at    TEXT NOT NULL,
    PRIMARY KEY (source_id, url)
);

-- AI extraction result of one document version; reused while content_hash stays the same.
CREATE TABLE IF NOT EXISTS extractions (
    source_id    TEXT NOT NULL REFERENCES sources (id) ON DELETE CASCADE,
    url          TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    items        TEXT NOT NULL,
    extracted_at TEXT NOT NULL,
    PRIMARY KEY (source_id, url)
);

CREATE TABLE IF NOT EXISTS tasks (
    id            TEXT PRIMARY KEY,
    identity      TEXT NOT NULL UNIQUE,
    source_ids    TEXT NOT NULL DEFAULT '[]',
    data          TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'proposed',
    overrides     TEXT NOT NULL DEFAULT '{}',
    resolution    TEXT,
    missing_syncs INTEGER NOT NULL DEFAULT 0,
    removed_at    TEXT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS changes (
    seq         INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id     TEXT NOT NULL,
    course_code TEXT NOT NULL DEFAULT '',
    kind        TEXT NOT NULL,
    field       TEXT NOT NULL DEFAULT '',
    old_value   TEXT,
    new_value   TEXT,
    source_id   TEXT NOT NULL DEFAULT '',
    detected_at TEXT NOT NULL,
    seen        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS changes_task ON changes (task_id);

CREATE TABLE IF NOT EXISTS syncs (
    seq         INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    result      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
