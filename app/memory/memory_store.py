"""
MemoryStore.

Pure persistence over the `memories`, `decisions`, and `knowledge` tables
(migration 0004). Takes a shared `sqlite3.Connection` in its constructor
— the exact same pattern as TaskManager, EventLog, and LLMUsageLedger —
so it reuses the connection main.py already opens via
app/database/connection.py rather than creating a second one. No new
database code exists here beyond table-specific SQL.
"""

from __future__ import annotations

import json
import sqlite3
import uuid

from app.memory.models import DecisionRecord, KnowledgeRecord, MemoryRecord
from app.utils.time_utils import utc_now_iso


class MemoryStore:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    # ---- memories ----------------------------------------------------

    def save_memory(
        self,
        *,
        department: str,
        summary: str,
        task_id: str | None = None,
        importance: int = 3,
        tags: list[str] | None = None,
    ) -> MemoryRecord:
        record_id = str(uuid.uuid4())
        created_at = utc_now_iso()
        tags = tags or []
        self._conn.execute(
            """
            INSERT INTO memories (id, task_id, department, summary, importance, tags, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (record_id, task_id, department, summary, importance, json.dumps(tags), created_at),
        )
        self._conn.commit()
        return MemoryRecord(
            id=record_id,
            task_id=task_id,
            department=department,
            summary=summary,
            importance=importance,
            tags=tuple(tags),
            created_at=created_at,
        )

    def get_memory(self, memory_id: str) -> MemoryRecord | None:
        """Returns None rather than raising when not found. Unlike
        TaskManager.get_task (where a missing task always indicates a
        bug — tasks are only ever looked up by ID the caller itself
        created), "no memory with this id" is an ordinary, expected
        outcome here (e.g. probing before a delete)."""
        row = self._conn.execute(
            "SELECT id, task_id, department, summary, importance, tags, created_at "
            "FROM memories WHERE id = ?",
            (memory_id,),
        ).fetchone()
        return self._row_to_memory(row) if row else None

    def list_recent(self, *, department: str | None = None, limit: int = 20) -> list[MemoryRecord]:
        if department is not None:
            rows = self._conn.execute(
                """
                SELECT id, task_id, department, summary, importance, tags, created_at
                FROM memories WHERE department = ? ORDER BY created_at DESC LIMIT ?
                """,
                (department, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT id, task_id, department, summary, importance, tags, created_at
                FROM memories ORDER BY created_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_memory(row) for row in rows]

    def delete_memory(self, memory_id: str) -> bool:
        cursor = self._conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        self._conn.commit()
        return cursor.rowcount > 0

    def search_memories(
        self, query: str, *, department: str | None = None, limit: int = 10
    ) -> list[MemoryRecord]:
        """Keyword search via SQL LIKE, matching on ANY word in `query`
        against `summary` or `tags` — not the whole query as one literal
        substring. A query like "OAuth login flow" should match a memory
        whose summary only contains "OAuth"; requiring the full phrase
        as a substring would make this nearly useless for multi-word
        prompts, which is exactly what ContextBuilder passes in.

        This is deliberately the only method whose *implementation*
        might change later (e.g. SQLite FTS5, or a vector similarity
        search against an embeddings table) — its signature is the
        stable seam. See app/memory/retrieval.py and
        ARCHITECTURE_REVIEW.md for how callers are insulated from this.
        """
        words = [w for w in query.split() if len(w) >= 3]  # skip tiny words like "a", "to"
        if not words:
            words = [query] if query else [""]

        conditions = " OR ".join(["(summary LIKE ? OR tags LIKE ?)"] * len(words))
        params: list[str] = []
        for word in words:
            like_pattern = f"%{word}%"
            params.extend([like_pattern, like_pattern])

        sql = f"""
            SELECT id, task_id, department, summary, importance, tags, created_at
            FROM memories
            WHERE ({conditions})
        """
        if department is not None:
            sql += " AND department = ?"
            params.append(department)
        sql += " ORDER BY importance DESC, created_at DESC LIMIT ?"
        params.append(limit)  # type: ignore[arg-type]

        rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_memory(row) for row in rows]

    def get_memories_for_task(self, task_id: str) -> list[MemoryRecord]:
        rows = self._conn.execute(
            """
            SELECT id, task_id, department, summary, importance, tags, created_at
            FROM memories WHERE task_id = ? ORDER BY created_at ASC
            """,
            (task_id,),
        ).fetchall()
        return [self._row_to_memory(row) for row in rows]

    @staticmethod
    def _row_to_memory(row: sqlite3.Row | tuple) -> MemoryRecord:
        record_id, task_id, department, summary, importance, tags, created_at = row
        return MemoryRecord(
            id=record_id,
            task_id=task_id,
            department=department,
            summary=summary,
            importance=importance,
            tags=tuple(json.loads(tags)) if tags else (),
            created_at=created_at,
        )

    # ---- decisions -----------------------------------------------------

    def save_decision(
        self, *, department: str, decision: str, reason: str, task_id: str | None = None
    ) -> DecisionRecord:
        record_id = str(uuid.uuid4())
        created_at = utc_now_iso()
        self._conn.execute(
            """
            INSERT INTO decisions (id, task_id, decision, reason, department, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (record_id, task_id, decision, reason, department, created_at),
        )
        self._conn.commit()
        return DecisionRecord(
            id=record_id,
            task_id=task_id,
            department=department,
            decision=decision,
            reason=reason,
            created_at=created_at,
        )

    def get_decisions_for_task(self, task_id: str) -> list[DecisionRecord]:
        rows = self._conn.execute(
            """
            SELECT id, task_id, decision, reason, department, created_at
            FROM decisions WHERE task_id = ? ORDER BY created_at ASC
            """,
            (task_id,),
        ).fetchall()
        return [
            DecisionRecord(
                id=r[0], task_id=r[1], decision=r[2], reason=r[3], department=r[4], created_at=r[5]
            )
            for r in rows
        ]

    # ---- knowledge -----------------------------------------------------

    def save_knowledge(
        self, *, topic: str, content: str, source: str | None = None
    ) -> KnowledgeRecord:
        record_id = str(uuid.uuid4())
        created_at = utc_now_iso()
        self._conn.execute(
            "INSERT INTO knowledge (id, topic, content, source, created_at) VALUES (?, ?, ?, ?, ?)",
            (record_id, topic, content, source, created_at),
        )
        self._conn.commit()
        return KnowledgeRecord(
            id=record_id, topic=topic, content=content, source=source, created_at=created_at
        )

    def get_knowledge(self, topic: str) -> list[KnowledgeRecord]:
        rows = self._conn.execute(
            "SELECT id, topic, content, source, created_at FROM knowledge WHERE topic = ? "
            "ORDER BY created_at DESC",
            (topic,),
        ).fetchall()
        return [
            KnowledgeRecord(id=r[0], topic=r[1], content=r[2], source=r[3], created_at=r[4])
            for r in rows
        ]
