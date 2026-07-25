"""
LLM Usage Ledger.

Persists one row per Gateway.generate() call — including failed calls
that triggered a fallback — to the `llm_usage` table. This is what makes
"how much did department X spend on capability Y" an answerable query
later, per the original LLM Gateway design goal (cost tracking, retry
logic, provider selection all live at the Gateway level, not scattered
across departments).
"""

from __future__ import annotations

import sqlite3
import uuid

from app.utils.time_utils import utc_now_iso


class LLMUsageLedger:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def record(
        self,
        *,
        task_id: str | None,
        correlation_id: str | None,
        department: str,
        capability: str,
        provider: str,
        model: str | None,
        success: bool,
        error: str | None = None,
        prompt_chars: int | None = None,
        completion_chars: int | None = None,
        latency_ms: int | None = None,
    ) -> None:
        estimated_tokens = None
        if prompt_chars is not None and completion_chars is not None:
            # Rough heuristic (~4 chars/token), not a real tokenizer.
            # Good enough for relative cost tracking, not for billing.
            estimated_tokens = (prompt_chars + completion_chars) // 4

        self._conn.execute(
            """
            INSERT INTO llm_usage
                (usage_id, task_id, correlation_id, department, capability,
                 provider, model, success, error, prompt_chars, completion_chars,
                 estimated_tokens, latency_ms, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                task_id,
                correlation_id,
                department,
                capability,
                provider,
                model,
                1 if success else 0,
                error,
                prompt_chars,
                completion_chars,
                estimated_tokens,
                latency_ms,
                utc_now_iso(),
            ),
        )
        self._conn.commit()

    def totals_by_department(self) -> dict[str, int]:
        """Sum of estimated_tokens per department, across all recorded
        calls (successful or not — a failed call still cost latency and,
        for some providers, partial usage)."""
        rows = self._conn.execute(
            """
            SELECT department, COALESCE(SUM(estimated_tokens), 0)
            FROM llm_usage GROUP BY department
            """
        ).fetchall()
        return {row[0]: row[1] for row in rows}
