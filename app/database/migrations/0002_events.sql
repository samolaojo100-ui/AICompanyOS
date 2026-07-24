-- 0002_events.sql
-- Event log: append-only record of every WorkflowEvent (Document 06 Layer 3
-- / app/workflow/engine.py WorkflowEvent). Distinct from the `messages`
-- table: messages are inter-department communication; events are the
-- standardized, analyzable vocabulary of "what happened" used for
-- dashboards, metrics, and debugging.

CREATE TABLE IF NOT EXISTS events (
    event_id        TEXT PRIMARY KEY,
    task_id         TEXT NOT NULL,
    correlation_id  TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    stage           TEXT,
    revision        INTEGER,
    details         TEXT,
    created_at      TEXT NOT NULL,
    FOREIGN KEY (task_id) REFERENCES tasks (task_id)
);

CREATE INDEX IF NOT EXISTS idx_events_task_id ON events (task_id);
CREATE INDEX IF NOT EXISTS idx_events_correlation_id ON events (correlation_id);
CREATE INDEX IF NOT EXISTS idx_events_event_type ON events (event_type);
