import logging
import sqlite3
import unittest

from app.database.migrator import run_migrations
from app.llm.gateway import LLMGateway
from app.llm.provider import LLMProvider, LLMProviderError, LLMResponse
from app.llm.providers.offline_provider import OfflineProvider
from app.llm.usage_ledger import LLMUsageLedger


def _silent_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


class _AlwaysFailsProvider(LLMProvider):
    name = "always_fails"

    def generate(self, *, capability, system, prompt):
        raise LLMProviderError("simulated failure")


class _StaticProvider(LLMProvider):
    name = "static"

    def generate(self, *, capability, system, prompt):
        return LLMResponse(
            text=f"static response for {capability}",
            provider=self.name,
            model="static-v1",
            prompt_chars=len(prompt),
            completion_chars=20,
            latency_ms=1,
        )


class TestLLMGateway(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")
        self.ledger = LLMUsageLedger(self.conn)

    def test_rejects_unknown_fallback_provider(self):
        with self.assertRaises(ValueError):
            LLMGateway(
                providers={"offline": OfflineProvider()},
                capability_map={},
                fallback_provider_name="nonexistent",
                usage_ledger=self.ledger,
                logger=_silent_logger("t1"),
            )

    def test_capability_routes_to_configured_provider(self):
        gateway = LLMGateway(
            providers={"offline": OfflineProvider(), "static": _StaticProvider()},
            capability_map={"coding": "static"},
            fallback_provider_name="offline",
            usage_ledger=self.ledger,
            logger=_silent_logger("t2"),
        )
        response = gateway.generate(capability="coding", department="development", prompt="x")
        self.assertEqual(response.provider, "static")

    def test_unmapped_capability_uses_fallback(self):
        gateway = LLMGateway(
            providers={"offline": OfflineProvider(), "static": _StaticProvider()},
            capability_map={},  # nothing mapped
            fallback_provider_name="offline",
            usage_ledger=self.ledger,
            logger=_silent_logger("t3"),
        )
        response = gateway.generate(capability="unmapped", department="research", prompt="x")
        self.assertEqual(response.provider, "offline")

    def test_failing_provider_falls_back_to_offline(self):
        gateway = LLMGateway(
            providers={"offline": OfflineProvider(), "always_fails": _AlwaysFailsProvider()},
            capability_map={"research": "always_fails"},
            fallback_provider_name="offline",
            usage_ledger=self.ledger,
            logger=_silent_logger("t4"),
        )
        response = gateway.generate(capability="research", department="research", prompt="x")
        self.assertEqual(response.provider, "offline")

    def test_fallback_records_both_failure_and_success_in_ledger(self):
        gateway = LLMGateway(
            providers={"offline": OfflineProvider(), "always_fails": _AlwaysFailsProvider()},
            capability_map={"research": "always_fails"},
            fallback_provider_name="offline",
            usage_ledger=self.ledger,
            logger=_silent_logger("t5"),
        )
        gateway.generate(
            capability="research", department="research", prompt="x", task_id="t1", correlation_id="c1"
        )
        rows = self.conn.execute(
            "SELECT provider, success FROM llm_usage WHERE task_id = 't1' ORDER BY created_at"
        ).fetchall()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], ("always_fails", 0))
        self.assertEqual(rows[1], ("offline", 1))

    def test_default_system_prompt_used_when_none_given(self):
        gateway = LLMGateway(
            providers={"offline": OfflineProvider()},
            capability_map={},
            fallback_provider_name="offline",
            usage_ledger=self.ledger,
            logger=_silent_logger("t6"),
        )
        # Should not raise even without an explicit system prompt.
        response = gateway.generate(capability="research", department="research", prompt="x")
        self.assertIsNotNone(response.text)


if __name__ == "__main__":
    unittest.main()
