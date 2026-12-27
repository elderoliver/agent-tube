"""SQLite connection handling, schema initialization and migrations."""
from __future__ import annotations

import sqlite3
from typing import Iterator

from app.config import DATABASE_PATH, ensure_dirs
from app.utils import utc_now_iso

# Each migration is an idempotent SQL script applied in strict version order.
_MIGRATION_001 = """
CREATE TABLE IF NOT EXISTS tblProject (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT    NOT NULL,
    source_file         TEXT,
    folder_path         TEXT    NOT NULL,
    original_file_name  TEXT,
    file_size           INTEGER,
    poster_path         TEXT,
    step                INTEGER NOT NULL DEFAULT 0,
    status              TEXT    NOT NULL DEFAULT 'CREATED',
    agent_id            INTEGER,
    group_template_id   INTEGER,
    video_prompt        TEXT,
    audio_prompt        TEXT,
    cut_duration        INTEGER NOT NULL DEFAULT 6,
    output_width        INTEGER,
    output_height       INTEGER,
    keep_audio          INTEGER NOT NULL DEFAULT 1,
    export_fps          INTEGER NOT NULL DEFAULT 24,
    export_codec        TEXT    NOT NULL DEFAULT 'libx264',
    export_audio_codec  TEXT    NOT NULL DEFAULT 'aac',
    export_bitrate      TEXT,
    duration            REAL,
    width               INTEGER,
    height              INTEGER,
    fps                 REAL,
    has_audio           INTEGER NOT NULL DEFAULT 0,
    created_at          TEXT    NOT NULL,
    updated_at          TEXT    NOT NULL
    -- Note: FK constraints to tblAgent(id) and tblGroupTemplate(id) are added in
    -- Steps 2 and 3 once those tables exist (foreign_keys=ON requires the parent
    -- tables to be present before rows can be inserted).
);

CREATE INDEX IF NOT EXISTS idx_project_step ON tblProject (step);
CREATE INDEX IF NOT EXISTS idx_project_status ON tblProject (status);
"""

_MIGRATION_002 = """
CREATE TABLE IF NOT EXISTS tblAgent (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    api_vendor  TEXT    NOT NULL CHECK(api_vendor IN ('openai','deepseek')),
    model       TEXT    NOT NULL,
    prompt      TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_name ON tblAgent (name);
CREATE INDEX IF NOT EXISTS idx_agent_vendor ON tblAgent (api_vendor);

-- Rebuild tblProject to add the deferred foreign key
-- agent_id -> tblAgent(id) ON DELETE SET NULL.
DROP TABLE IF EXISTS tblProject_new;
CREATE TABLE tblProject_new (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT    NOT NULL,
    source_file         TEXT,
    folder_path         TEXT    NOT NULL,
    original_file_name  TEXT,
    file_size           INTEGER,
    poster_path         TEXT,
    step                INTEGER NOT NULL DEFAULT 0,
    status              TEXT    NOT NULL DEFAULT 'CREATED',
    agent_id            INTEGER REFERENCES tblAgent(id) ON DELETE SET NULL,
    group_template_id   INTEGER,
    video_prompt        TEXT,
    audio_prompt        TEXT,
    cut_duration        INTEGER NOT NULL DEFAULT 6,
    output_width        INTEGER,
    output_height       INTEGER,
    keep_audio          INTEGER NOT NULL DEFAULT 1,
    export_fps          INTEGER NOT NULL DEFAULT 24,
    export_codec        TEXT    NOT NULL DEFAULT 'libx264',
    export_audio_codec  TEXT    NOT NULL DEFAULT 'aac',
    export_bitrate      TEXT,
    duration            REAL,
    width               INTEGER,
    height              INTEGER,
    fps                 REAL,
    has_audio           INTEGER NOT NULL DEFAULT 0,
    created_at          TEXT    NOT NULL,
    updated_at          TEXT    NOT NULL
);

INSERT INTO tblProject_new (
    id, name, source_file, folder_path, original_file_name, file_size,
    poster_path, step, status, agent_id, group_template_id, video_prompt,
    audio_prompt, cut_duration, output_width, output_height, keep_audio,
    export_fps, export_codec, export_audio_codec, export_bitrate, duration,
    width, height, fps, has_audio, created_at, updated_at
)
SELECT
    id, name, source_file, folder_path, original_file_name, file_size,
    poster_path, step, status, agent_id, group_template_id, video_prompt,
    audio_prompt, cut_duration, output_width, output_height, keep_audio,
    export_fps, export_codec, export_audio_codec, export_bitrate, duration,
    width, height, fps, has_audio, created_at, updated_at
FROM tblProject;

DROP TABLE tblProject;
ALTER TABLE tblProject_new RENAME TO tblProject;

CREATE INDEX IF NOT EXISTS idx_project_step ON tblProject (step);
CREATE INDEX IF NOT EXISTS idx_project_status ON tblProject (status);
"""

_MIGRATION_003 = """
CREATE TABLE IF NOT EXISTS tblGroupTemplate (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    description TEXT,
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_group_name ON tblGroupTemplate (name);

CREATE TABLE IF NOT EXISTS tblGroupTemplateItem (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    group_template_id  INTEGER NOT NULL REFERENCES tblGroupTemplate(id) ON DELETE CASCADE,
    template_id        INTEGER NOT NULL,
    sort_order         INTEGER NOT NULL DEFAULT 0,
    created_at         TEXT    NOT NULL,
    UNIQUE(group_template_id, template_id)
    -- Note: the FK template_id -> tblTemplate(id) ON DELETE CASCADE is added in
    -- Step 4 once tblTemplate exists (via table rebuild).
);

CREATE INDEX IF NOT EXISTS idx_group_item_group ON tblGroupTemplateItem (group_template_id);

-- Rebuild tblProject to add the deferred foreign key
-- group_template_id -> tblGroupTemplate(id) ON DELETE SET NULL.
DROP TABLE IF EXISTS tblProject_new;
CREATE TABLE tblProject_new (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT    NOT NULL,
    source_file         TEXT,
    folder_path         TEXT    NOT NULL,
    original_file_name  TEXT,
    file_size           INTEGER,
    poster_path         TEXT,
    step                INTEGER NOT NULL DEFAULT 0,
    status              TEXT    NOT NULL DEFAULT 'CREATED',
    agent_id            INTEGER REFERENCES tblAgent(id) ON DELETE SET NULL,
    group_template_id   INTEGER REFERENCES tblGroupTemplate(id) ON DELETE SET NULL,
    video_prompt        TEXT,
    audio_prompt        TEXT,
    cut_duration        INTEGER NOT NULL DEFAULT 6,
    output_width        INTEGER,
    output_height       INTEGER,
    keep_audio          INTEGER NOT NULL DEFAULT 1,
    export_fps          INTEGER NOT NULL DEFAULT 24,
    export_codec        TEXT    NOT NULL DEFAULT 'libx264',
    export_audio_codec  TEXT    NOT NULL DEFAULT 'aac',
    export_bitrate      TEXT,
    duration            REAL,
    width               INTEGER,
    height              INTEGER,
    fps                 REAL,
    has_audio           INTEGER NOT NULL DEFAULT 0,
    created_at          TEXT    NOT NULL,
    updated_at          TEXT    NOT NULL
);

INSERT INTO tblProject_new (
    id, name, source_file, folder_path, original_file_name, file_size,
    poster_path, step, status, agent_id, group_template_id, video_prompt,
    audio_prompt, cut_duration, output_width, output_height, keep_audio,
    export_fps, export_codec, export_audio_codec, export_bitrate, duration,
    width, height, fps, has_audio, created_at, updated_at
)
SELECT
    id, name, source_file, folder_path, original_file_name, file_size,
    poster_path, step, status, agent_id, group_template_id, video_prompt,
    audio_prompt, cut_duration, output_width, output_height, keep_audio,
    export_fps, export_codec, export_audio_codec, export_bitrate, duration,
    width, height, fps, has_audio, created_at, updated_at
FROM tblProject;

DROP TABLE tblProject;
ALTER TABLE tblProject_new RENAME TO tblProject;

CREATE INDEX IF NOT EXISTS idx_project_step ON tblProject (step);
CREATE INDEX IF NOT EXISTS idx_project_status ON tblProject (status);
"""

_MIGRATION_004 = """
CREATE TABLE IF NOT EXISTS tblTemplate (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id   INTEGER REFERENCES tblProject(id) ON DELETE CASCADE,
    name         TEXT    NOT NULL,
    type         INTEGER NOT NULL CHECK(type IN (1, 2)),
    duration     REAL,
    prompt       TEXT    NOT NULL DEFAULT '',
    transparency INTEGER NOT NULL DEFAULT 100 CHECK(transparency BETWEEN 0 AND 100),
    size_x       INTEGER,
    size_y       INTEGER,
    keep_audio   INTEGER NOT NULL DEFAULT 1,
    keep_video   INTEGER NOT NULL DEFAULT 1,
    created_at   TEXT    NOT NULL,
    updated_at   TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_template_type ON tblTemplate (type);
CREATE INDEX IF NOT EXISTS idx_template_project ON tblTemplate (project_id);

CREATE TABLE IF NOT EXISTS tblTemplateResource (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    template_id INTEGER NOT NULL REFERENCES tblTemplate(id) ON DELETE CASCADE,
    type        TEXT    NOT NULL CHECK(type IN ('IMAGE','VIDEO','AUDIO','PROMPT_VIDEO','PROMPT_AUDIO')),
    prompt      TEXT,
    file_path   TEXT,
    size_x      INTEGER,
    size_y      INTEGER,
    position_x  REAL,
    position_y  REAL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_resource_template ON tblTemplateResource (template_id);

-- Rebuild tblGroupTemplateItem to add the deferred FK
-- template_id -> tblTemplate(id) ON DELETE CASCADE. Orphan rows (template ids
-- that never existed) are dropped.
DROP TABLE IF EXISTS tblGroupTemplateItem_new;
CREATE TABLE tblGroupTemplateItem_new (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    group_template_id  INTEGER NOT NULL REFERENCES tblGroupTemplate(id) ON DELETE CASCADE,
    template_id        INTEGER NOT NULL REFERENCES tblTemplate(id) ON DELETE CASCADE,
    sort_order         INTEGER NOT NULL DEFAULT 0,
    created_at         TEXT    NOT NULL,
    UNIQUE(group_template_id, template_id)
);

INSERT INTO tblGroupTemplateItem_new (id, group_template_id, template_id, sort_order, created_at)
SELECT id, group_template_id, template_id, sort_order, created_at
FROM tblGroupTemplateItem
WHERE EXISTS (SELECT 1 FROM tblTemplate t WHERE t.id = tblGroupTemplateItem.template_id);

DROP TABLE tblGroupTemplateItem;
ALTER TABLE tblGroupTemplateItem_new RENAME TO tblGroupTemplateItem;

CREATE INDEX IF NOT EXISTS idx_group_item_group ON tblGroupTemplateItem (group_template_id);
"""

_MIGRATION_005 = """
CREATE TABLE IF NOT EXISTS tblTemplateEffects (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    template_id   INTEGER NOT NULL REFERENCES tblTemplate(id) ON DELETE CASCADE,
    effect_name   TEXT    NOT NULL,
    parameter_1   TEXT,
    parameter_2   TEXT,
    parameter_3   TEXT,
    parameter_4   TEXT,
    created_at    TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_template_effects_template ON tblTemplateEffects (template_id);

CREATE TABLE IF NOT EXISTS tblResourceEffects (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    template_resource_id INTEGER NOT NULL REFERENCES tblTemplateResource(id) ON DELETE CASCADE,
    effect_name          TEXT    NOT NULL,
    parameter_1          TEXT,
    parameter_2          TEXT,
    parameter_3          TEXT,
    parameter_4          TEXT,
    created_at           TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_resource_effects_resource ON tblResourceEffects (template_resource_id);
"""

_MIGRATION_006 = """
CREATE TABLE IF NOT EXISTS tblProjectTemplate (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES tblProject(id) ON DELETE CASCADE,
    template_id INTEGER NOT NULL REFERENCES tblTemplate(id) ON DELETE CASCADE,
    phase       INTEGER NOT NULL,
    approved    INTEGER NOT NULL DEFAULT 0,
    removed     INTEGER NOT NULL DEFAULT 0,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL,
    UNIQUE(project_id, template_id)
);

CREATE INDEX IF NOT EXISTS idx_project_template_project ON tblProjectTemplate (project_id);
"""

_MIGRATION_007 = """
-- Remove deprecated process-setting and upload-metadata columns from tblProject.
ALTER TABLE tblProject DROP COLUMN video_prompt;
ALTER TABLE tblProject DROP COLUMN audio_prompt;
ALTER TABLE tblProject DROP COLUMN cut_duration;
ALTER TABLE tblProject DROP COLUMN has_audio;
"""

_MIGRATION_008 = """
CREATE TABLE IF NOT EXISTS tblJob (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES tblProject(id) ON DELETE CASCADE,
    job_type    TEXT    NOT NULL CHECK(job_type IN (
                    'PRE_EDIT_ANALYSIS', 'PRE_EDIT_RENDER', 'EDIT_ANALYSIS', 'EDIT_RENDER'
                )),
    status      TEXT    NOT NULL DEFAULT 'PENDING' CHECK(status IN (
                    'PENDING', 'RUNNING', 'SUCCESS', 'ERROR'
                )),
    progress    INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
    message     TEXT,
    error       TEXT,
    started_at  TEXT,
    finished_at TEXT,
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_job_project ON tblJob (project_id);
CREATE INDEX IF NOT EXISTS idx_job_type_status ON tblJob (job_type, status);
"""

_MIGRATION_009 = """
-- Templates no longer distinguish pre-editing from editing, so drop the
-- template type and its index.
DROP INDEX IF EXISTS idx_template_type;
ALTER TABLE tblTemplate DROP COLUMN type;

-- The project template phase was a copy of tblTemplate.type; there is no
-- separate pre-editing/editing phase anymore.
ALTER TABLE tblProjectTemplate DROP COLUMN phase;
"""

_MIGRATION_010 = """
-- Template option fields become nullable so a template can leave them unset
-- (the editing agent then decides). duration, prompt, size_x and size_y are
-- already nullable.
--
-- The rebuild below is wrapped in a single transaction so a failure halfway
-- through never leaves orphan ``*_new`` columns behind.
BEGIN;

-- keep_audio: drop NOT NULL DEFAULT 1, preserving existing 0/1 values.
ALTER TABLE tblTemplate ADD COLUMN keep_audio_new INTEGER;
UPDATE tblTemplate SET keep_audio_new = keep_audio;
ALTER TABLE tblTemplate DROP COLUMN keep_audio;
ALTER TABLE tblTemplate RENAME COLUMN keep_audio_new TO keep_audio;

-- keep_video is replaced by its inverse cut_video (1 = cut, 0 = keep, NULL =
-- not set). Existing rows are converted so the meaning is preserved.
ALTER TABLE tblTemplate ADD COLUMN cut_video INTEGER;
UPDATE tblTemplate
SET cut_video = CASE
    WHEN keep_video IS NULL THEN NULL
    WHEN keep_video = 0 THEN 1
    ELSE 0
END;
ALTER TABLE tblTemplate DROP COLUMN keep_video;

-- tblTemplateResource: sort_order becomes nullable (unset resources are listed
-- last). prompt, file_path, size_x, size_y, position_x and position_y are
-- already nullable.
ALTER TABLE tblTemplateResource ADD COLUMN sort_order_new INTEGER;
UPDATE tblTemplateResource SET sort_order_new = sort_order;
ALTER TABLE tblTemplateResource DROP COLUMN sort_order;
ALTER TABLE tblTemplateResource RENAME COLUMN sort_order_new TO sort_order;

COMMIT;
"""

_MIGRATION_011 = """
-- Allow the PROMPT_IMAGE resource type. SQLite cannot alter a CHECK constraint,
-- so rebuild tblTemplateResource with the widened type list and re-point
-- tblResourceEffects at the rebuilt table. Foreign keys are disabled for the
-- rebuild and re-enabled afterwards (they cannot be toggled inside a
-- transaction, and this script runs as its own executescript block).

PRAGMA foreign_keys = OFF;

CREATE TABLE tblTemplateResource_new (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    template_id INTEGER NOT NULL REFERENCES tblTemplate(id) ON DELETE CASCADE,
    type        TEXT    NOT NULL CHECK(type IN ('IMAGE','VIDEO','AUDIO','PROMPT_IMAGE','PROMPT_VIDEO','PROMPT_AUDIO')),
    prompt      TEXT,
    file_path   TEXT,
    size_x      INTEGER,
    size_y      INTEGER,
    position_x  REAL,
    position_y  REAL,
    sort_order  INTEGER,
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

INSERT INTO tblTemplateResource_new
    (id, template_id, type, prompt, file_path, size_x, size_y, position_x, position_y, sort_order, created_at, updated_at)
SELECT
    id, template_id, type, prompt, file_path, size_x, size_y, position_x, position_y, sort_order, created_at, updated_at
FROM tblTemplateResource;

DROP TABLE tblTemplateResource;
ALTER TABLE tblTemplateResource_new RENAME TO tblTemplateResource;

CREATE INDEX IF NOT EXISTS idx_resource_template ON tblTemplateResource (template_id);

-- Rebuild tblResourceEffects so its foreign key references the rebuilt table.
CREATE TABLE tblResourceEffects_new (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    template_resource_id INTEGER NOT NULL REFERENCES tblTemplateResource(id) ON DELETE CASCADE,
    effect_name          TEXT    NOT NULL,
    parameter_1          TEXT,
    parameter_2          TEXT,
    parameter_3          TEXT,
    parameter_4          TEXT,
    created_at           TEXT    NOT NULL
);

INSERT INTO tblResourceEffects_new
    (id, template_resource_id, effect_name, parameter_1, parameter_2, parameter_3, parameter_4, created_at)
SELECT
    id, template_resource_id, effect_name, parameter_1, parameter_2, parameter_3, parameter_4, created_at
FROM tblResourceEffects;

DROP TABLE tblResourceEffects;
ALTER TABLE tblResourceEffects_new RENAME TO tblResourceEffects;

CREATE INDEX IF NOT EXISTS idx_resource_effects_resource ON tblResourceEffects (template_resource_id);

PRAGMA foreign_keys = ON;
"""

_MIGRATION_012 = """
-- Resources carry the timestamp where they start appearing in the video (set
-- by the editing agent, MM:SS / HH:MM:SS text; NULL when not set).
ALTER TABLE tblTemplateResource ADD COLUMN time_ini TEXT;
"""

_MIGRATION_013 = """
-- Agents carry the reasoning effort requested from the provider (low / medium /
-- high / ...). An empty string means "use the provider default".
ALTER TABLE tblAgent ADD COLUMN effort TEXT NOT NULL DEFAULT '';
"""

MIGRATIONS: list[tuple[int, str]] = [
    (1, _MIGRATION_001),
    (2, _MIGRATION_002),
    (3, _MIGRATION_003),
    (4, _MIGRATION_004),
    (5, _MIGRATION_005),
    (6, _MIGRATION_006),
    (7, _MIGRATION_007),
    (8, _MIGRATION_008),
    (9, _MIGRATION_009),
    (10, _MIGRATION_010),
    (11, _MIGRATION_011),
    (12, _MIGRATION_012),
    (13, _MIGRATION_013),
]


def connect() -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys enabled.

    Background workers open their own connection through this helper.

    ``check_same_thread=False`` is required because FastAPI runs sync
    dependencies and sync endpoints in anyio's worker thread pool, which may
    hand the same request different threads: the connection opened by
    ``get_db`` can be used by the endpoint and closed by the dependency's
    ``__exit__`` on other threads than the one that created it. Each
    connection is still used sequentially by a single request/worker, so
    cross-thread access is safe.
    """
    ensure_dirs()
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _connect() -> sqlite3.Connection:
    """Backwards-compatible internal alias of :func:`connect`."""
    return connect()


def init_db() -> None:
    """Create the database and apply every pending migration idempotently."""
    conn = _connect()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_version (
                version    INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL
            )
            """
        )
        applied = {
            row["version"] for row in conn.execute("SELECT version FROM schema_version")
        }
        for version, script in MIGRATIONS:
            if version in applied:
                continue
            conn.executescript(script)
            conn.execute(
                "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
                (version, utc_now_iso()),
            )
        conn.commit()
    finally:
        conn.close()


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI dependency yielding a request-scoped connection."""
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def check_connection() -> bool:
    """Return True when the database is reachable."""
    try:
        conn = _connect()
        try:
            conn.execute("SELECT 1")
            return True
        finally:
            conn.close()
    except Exception:
        return False
