import sqlite3
import unittest

from app.database.migrator import run_migrations
from app.llm.usage_ledger import LLMUsageLedger


class TestLLMUsageLedger(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")
        self.ledger = LLMUsageLedger(self.conn)

    def test_record_success_computes_estimated_tokens(self):
        self.ledger.record(
            task_id="t1",
            correlation_id="c1",
            department="research",
            capability="research",
            provider="offline",
            model="offline-stub-v1",
            success=True,
            prompt_chars=100,
            completion_chars=100,
            latency_ms=5,
        )
        row = self.conn.execute(
            "SELECT estimated_tokens, success FROM llm_usage WHERE task_id = 't1'"
        ).fetchone()
        self.assertEqual(row[0], (100 + 100) // 4)
        self.assertEqual(row[1], 1)

    def test_record_failure_stores_error_and_null_tokens(self):
        self.ledger.record(
            task_id="t2",
            correlation_id="c2",
            department="development",
            capability="coding",
            provider="anthropic",
            model=None,
            success=False,
            error="timeout",
        )
        row = self.conn.execute(
            "SELECT estimated_tokens, success, error FROM llm_usage WHERE task_id = 't2'"
        ).fetchone()
        self.assertIsNone(row[0])
        self.assertEqual(row[1], 0)
        self.assertEqual(row[2], "timeout")

    def test_totals_by_department_sums_correctly(self):
        self.ledger.record(
            task_id="t3", correlation_id="c3", department="research", capability="research",
            provider="offline", model="m", success=True, prompt_chars=40, completion_chars=40,
        )
        self.ledger.record(
            task_id="t4", correlation_id="c4", department="research", capability="research",
            provider="offline", model="m", success=True, prompt_chars=40, completion_chars=40,
        )
        self.ledger.record(
            task_id="t5", correlation_id="c5", department="qa", capability="review",
            provider="offline", model="m", success=True, prompt_chars=20, completion_chars=20,
        )
        totals = self.ledger.totals_by_department()
        self.assertEqual(totals["research"], 40)
        self.assertEqual(totals["qa"], 10)


if __name__ == "__main__":
    unittest.main()
