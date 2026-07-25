import logging
import sqlite3
import unittest

from app.database.migrator import run_migrations
from app.departments.research import ResearchDepartment
from app.llm.gateway import LLMGateway
from app.llm.providers.offline_provider import OfflineProvider
from app.llm.usage_ledger import LLMUsageLedger
from app.messaging.envelope import MessageType, Priority, new_envelope


def _silent_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


class TestDepartmentLlmIntegration(unittest.TestCase):
    def setUp(self):
        self.sent_messages = []

    def _capture(self, message):
        self.sent_messages.append(message)

    def test_department_without_gateway_behaves_exactly_as_sprint_2(self):
        """Backward compatibility: no llm_gateway kwarg at all — the
        original Sprint 1/2 call signature — must produce the Sprint 2
        placeholder note, unchanged."""
        dept = ResearchDepartment(logger=_silent_logger("t1"), send_callback=self._capture)
        message = new_envelope(
            sender="ceo.orchestrator",
            recipient="research.default",
            type=MessageType.TASK_ASSIGNMENT,
            payload={"request": "test"},
            priority=Priority.NORMAL,
        )
        dept.receive_message(message)

        completions = [m for m in self.sent_messages if m.type is MessageType.COMPLETION]
        self.assertEqual(len(completions), 1)
        self.assertIn("note", completions[0].payload)
        self.assertNotIn("output", completions[0].payload)

    def test_department_with_gateway_produces_real_output_field(self):
        conn = sqlite3.connect(":memory:")
        run_migrations(conn, "app/database/migrations")
        ledger = LLMUsageLedger(conn)
        gateway = LLMGateway(
            providers={"offline": OfflineProvider()},
            capability_map={"research": "offline"},
            fallback_provider_name="offline",
            usage_ledger=ledger,
            logger=_silent_logger("t2"),
        )
        dept = ResearchDepartment(
            logger=_silent_logger("t3"), send_callback=self._capture, llm_gateway=gateway
        )
        message = new_envelope(
            sender="ceo.orchestrator",
            recipient="research.default",
            type=MessageType.TASK_ASSIGNMENT,
            payload={"request": "find the best auth library"},
            priority=Priority.NORMAL,
        )
        dept.receive_message(message)

        completions = [m for m in self.sent_messages if m.type is MessageType.COMPLETION]
        self.assertEqual(len(completions), 1)
        payload = completions[0].payload
        self.assertIn("output", payload)
        self.assertIn("provider", payload)
        self.assertIn("model", payload)
        self.assertIn("find the best auth library", payload["output"])

    def test_gateway_failure_falls_back_to_sprint2_note(self):
        """If the gateway itself raises something unexpected (bug, bad
        wiring), the department must still complete the message rather
        than crash the pipeline."""

        class _BrokenGateway:
            def generate(self, **kwargs):
                raise RuntimeError("something broke")

        dept = ResearchDepartment(
            logger=_silent_logger("t4"),
            send_callback=self._capture,
            llm_gateway=_BrokenGateway(),  # type: ignore[arg-type]
        )
        message = new_envelope(
            sender="ceo.orchestrator",
            recipient="research.default",
            type=MessageType.TASK_ASSIGNMENT,
            payload={"request": "test"},
            priority=Priority.NORMAL,
        )
        dept.receive_message(message)  # must not raise

        completions = [m for m in self.sent_messages if m.type is MessageType.COMPLETION]
        self.assertEqual(len(completions), 1)
        self.assertIn("note", completions[0].payload)


if __name__ == "__main__":
    unittest.main()
