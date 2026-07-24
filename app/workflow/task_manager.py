"""
Task Manager.

Owns all reads/writes to the `tasks` table. Nothing else in the codebase
touches that table directly — this is the single source of truth for
"what stage is this task in, what revision, what status," matching
Document 06's ownership rule ("no department may modify a task it
doesn't own") applied at the infrastructure level: only the Task Manager
writes task state, driven by the Workflow Engine's decisions.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from app.utils.time_utils import utc_now_iso


class TaskNotFoundError(KeyError):
    pass


@dataclass(frozen=True)
class TaskRecord:
    task_id: str
    correlation_id: str
    workflow_name: str
    workflow_version: str
    current_stage: str | None
    status: str
    revision: int
    payload: dict[str, Any]
    created_at: str
    updated_at: str


class TaskManager:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def create_task(
        self,
        *,
        task_id: str,
        correlation_id: str,
        workflow_name: str,
        workflow_version: str,
        current_stage: str,
        payload: dict[str, Any],
        status: str = "in_progress",
    ) -> TaskRecord:
        now = utc_now_iso()
        self._conn.execute(
            """
            INSERT INTO tasks
                (task_id, correlation_id, workflow_name, workflow_version,
                 current_stage, status, revision, payload, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
            """,
            (
                task_id,
                correlation_id,
                workflow_name,
                workflow_version,
                current_stage,
                status,
                json.dumps(payload),
                now,
                now,
            ),
        )
        self._conn.commit()
        return self.get_task(task_id)

    def get_task(self, task_id: str) -> TaskRecord:
        row = self._conn.execute(
            """
            SELECT task_id, correlation_id, workflow_name, workflow_version,
                   current_stage, status, revision, payload, created_at, updated_at
            FROM tasks WHERE task_id = ?
            """,
            (task_id,),
        ).fetchone()
        if row is None:
            raise TaskNotFoundError(f"No task with task_id={task_id!r}")
        return self._row_to_record(row)

    def update_stage(
        self, task_id: str, *, current_stage: str | None, status: str, revision: int
    ) -> TaskRecord:
        self._conn.execute(
            """
            UPDATE tasks
            SET current_stage = ?, status = ?, revision = ?, updated_at = ?
            WHERE task_id = ?
            """,
            (current_stage, status, revision, utc_now_iso(), task_id),
        )
        self._conn.commit()
        return self.get_task(task_id)

    def mark_done(self, task_id: str) -> TaskRecord:
        return self.update_stage(
            task_id,
            current_stage=None,
            status="done",
            revision=self.get_task(task_id).revision,
        )

    @staticmethod
    def _row_to_record(row: sqlite3.Row | tuple) -> TaskRecord:
        (
            task_id,
            correlation_id,
            workflow_name,
            workflow_version,
            current_stage,
            status,
            revision,
            payload,
            created_at,
            updated_at,
        ) = row
        return TaskRecord(
            task_id=task_id,
            correlation_id=correlation_id,
            workflow_name=workflow_name,
            workflow_version=workflow_version,
            current_stage=current_stage,
            status=status,
            revision=revision,
            payload=json.loads(payload) if payload else {},
            created_at=created_at,
            updated_at=updated_at,
        )
