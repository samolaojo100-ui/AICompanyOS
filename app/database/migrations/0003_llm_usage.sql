-- 0003_llm_usage.sql
-- LLM Gateway usage ledger. One row per generate() call (including
-- failed calls that fell back to another provider), so cost/usage is
-- auditable per task, department, and capability.

CREATE TABLE IF NOT EXISTS llm_usage (
    usage_id            TEXT PRIMARY KEY,
    task_id             TEXT,
    correlation_id      TEXT,
    department          TEXT NOT NULL,
    capability          TEXT NOT NULL,
    provider            TEXT NOT NULL,
    model               TEXT,
    success             INTEGER NOT NULL,  -- 0 or 1
    error                TEXT,
    prompt_chars        INTEGER,
    completion_chars    INTEGER,
    estimated_tokens    INTEGER,
    latency_ms          INTEGER,
    created_at          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_llm_usage_task_id ON llm_usage (task_id);
CREATE INDEX IF NOT EXISTS idx_llm_usage_department ON llm_usage (department);
CREATE INDEX IF NOT EXISTS idx_llm_usage_provider ON llm_usage (provider);
