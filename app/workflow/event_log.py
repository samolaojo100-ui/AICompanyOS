"""
Event Log.

Append-only persistence for the Layer 3 event catalog (Document 06 /
app/workflow/engine.py:WorkflowEvent). This is what makes cycle time,
approval latency, and rejection rate (Document 07 Section 7 metrics)
computable later without inventing a separate tracking system — they're
all queries over this table plus `tasks`.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Any

from app.utils.time_utils import utc_now_iso
from app.workflow.engine import WorkflowEvent


@dataclass(frozen=True)
class EventRecord:
    event_id: str
    task_id: str
    correlation_id: str
    event_type: WorkflowEvent
    stage: str | None
    revision: int | None
    details: dict[str, Any]
    created_at: str


class EventLog:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def record(
        self,
        *,
        task_id: str,
        correlation_id: str,
        event_type: WorkflowEvent,
        stage: str | None = None,
        revision: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> EventRecord:
        record = EventRecord(
            event_id=str(uuid.uuid4()),
            task_id=task_id,
            correlation_id=correlation_id,
            event_type=event_type,
            stage=stage,
            revision=revision,
            details=details or {},
            created_at=utc_now_iso(),
        )
        self._conn.execute(
            """
            INSERT INTO events
                (event_id, task_id, correlation_id, event_type, stage,
                 revision, details, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.event_id,
                record.task_id,
                record.correlation_id,
                record.event_type.value,
                record.stage,
                record.revision,
                json.dumps(record.details),
                record.created_at,
            ),
        )
        self._conn.commit()
        return record

    def for_task(self, task_id: str) -> list[EventRecord]:
        rows = self._conn.execute(
            """
            SELECT event_id, task_id, correlation_id, event_type, stage,
                   revision, details, created_at
            FROM events
            WHERE task_id = ?
            ORDER BY created_at ASC
            """,
            (task_id,),
        ).fetchall()
        return [self._row_to_record(row) for row in rows]

    @staticmethod
    def _row_to_record(row: sqlite3.Row | tuple) -> EventRecord:
        (
            event_id,
            task_id,
            correlation_id,
            event_type,
            stage,
            revision,
            details,
            created_at,
        ) = row
        return EventRecord(
            event_id=event_id,
            task_id=task_id,
            correlation_id=correlation_id,
            event_type=WorkflowEvent(event_type),
            stage=stage,
            revision=revision,
            details=json.loads(details) if details else {},
            created_at=created_at,
        )
