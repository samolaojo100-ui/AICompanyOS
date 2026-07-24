-- 0001_initial.sql
-- Sprint 1 schema: tasks, messages, agents, workflow_runs,
-- decision_records (ADRs), project_memory.
-- schema_migrations is created separately by the migration runner itself.

CREATE TABLE IF NOT EXISTS tasks (
    task_id           TEXT PRIMARY KEY,
    correlation_id    TEXT NOT NULL,
    workflow_name     TEXT NOT NULL,
    workflow_version  TEXT NOT NULL,
    current_stage     TEXT,
    status            TEXT NOT NULL,
    revision          INTEGER NOT NULL DEFAULT 1,
    payload           TEXT,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_correlation_id ON tasks (correlation_id);

CREATE TABLE IF NOT EXISTS messages (
    message_id        TEXT PRIMARY KEY,
    correlation_id    TEXT NOT NULL,
    task_id           TEXT NOT NULL,
    revision          INTEGER NOT NULL,
    protocol_version  TEXT NOT NULL,
    sender            TEXT NOT NULL,
    recipient         TEXT NOT NULL,
    type              TEXT NOT NULL,
    priority          TEXT NOT NULL,
    status            TEXT NOT NULL,
    depends_on        TEXT,
    payload           TEXT,
    timeout_seconds   INTEGER,
    created_at        TEXT NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks (task_id)
);

CREATE INDEX IF NOT EXISTS idx_messages_task_id ON messages (task_id);
CREATE INDEX IF NOT EXISTS idx_messages_correlation_id ON messages (correlation_id);

CREATE TABLE IF NOT EXISTS agents (
    agent_id          TEXT PRIMARY KEY,
    department        TEXT NOT NULL,
    capabilities      TEXT NOT NULL,
    priority          INTEGER NOT NULL DEFAULT 100,
    current_load      INTEGER NOT NULL DEFAULT 0,
    max_load          INTEGER NOT NULL DEFAULT 1,
    status            TEXT NOT NULL DEFAULT 'available',
    registered_at     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_agents_department ON agents (department);

CREATE TABLE IF NOT EXISTS workflow_runs (
    run_id            TEXT PRIMARY KEY,
    workflow_name     TEXT NOT NULL,
    workflow_version  TEXT NOT NULL,
    task_id           TEXT NOT NULL,
    status            TEXT NOT NULL,
    started_at        TEXT NOT NULL,
    completed_at      TEXT,
    FOREIGN KEY (task_id) REFERENCES tasks (task_id)
);

-- Decision Records (ADRs). Per spec, only the CTO may author/accept an ADR;
-- that ownership rule is enforced in application logic, not the schema.
CREATE TABLE IF NOT EXISTS decision_records (
    adr_id            TEXT PRIMARY KEY,
    title             TEXT NOT NULL,
    decision          TEXT NOT NULL,
    reason            TEXT NOT NULL,
    alternatives      TEXT,
    status            TEXT NOT NULL,
    author            TEXT NOT NULL,
    supersedes        TEXT,
    created_at        TEXT NOT NULL
);

-- Project memory index. Markdown files are the source of truth for
-- narrative content (Document 07 hybrid memory model); this table is the
-- queryable index pointing at them, not a duplicate copy of their content.
CREATE TABLE IF NOT EXISTS project_memory (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id        TEXT NOT NULL,
    category          TEXT NOT NULL,
    content_ref       TEXT NOT NULL,
    created_at        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_project_memory_project_id ON project_memory (project_id);
