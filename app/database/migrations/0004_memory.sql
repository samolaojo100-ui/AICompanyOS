-- 0004_memory.sql
-- Memory System: three tables per the Sprint 4 spec.
--
-- memories  — per-task, per-department summaries of completed work.
-- decisions — discrete decisions a department made while doing that work.
-- knowledge — standalone facts/reference material not tied to any one task.
--
-- All three use TEXT uuid primary keys, consistent with every other table
-- in this schema (tasks, messages, events, llm_usage).

CREATE TABLE IF NOT EXISTS memories (
    id           TEXT PRIMARY KEY,
    task_id      TEXT,
    department   TEXT NOT NULL,
    summary      TEXT NOT NULL,
    importance   INTEGER NOT NULL DEFAULT 3,
    tags         TEXT,
    created_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memories_task_id ON memories (task_id);
CREATE INDEX IF NOT EXISTS idx_memories_department ON memories (department);
CREATE INDEX IF NOT EXISTS idx_memories_created_at ON memories (created_at);

CREATE TABLE IF NOT EXISTS decisions (
    id           TEXT PRIMARY KEY,
    task_id      TEXT,
    decision     TEXT NOT NULL,
    reason       TEXT NOT NULL,
    department   TEXT NOT NULL,
    created_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_decisions_task_id ON decisions (task_id);
CREATE INDEX IF NOT EXISTS idx_decisions_department ON decisions (department);

CREATE TABLE IF NOT EXISTS knowledge (
    id           TEXT PRIMARY KEY,
    topic        TEXT NOT NULL,
    content      TEXT NOT NULL,
    source       TEXT,
    created_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_knowledge_topic ON knowledge (topic);
