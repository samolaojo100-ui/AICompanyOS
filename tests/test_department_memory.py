import logging
import sqlite3
import unittest

from app.database.migrator import run_migrations
from app.departments.research import ResearchDepartment
from app.llm.gateway import LLMGateway
from app.llm.providers.offline_provider import OfflineProvider
from app.llm.usage_ledger import LLMUsageLedger
from app.memory.context_builder import ContextBuilder
from app.memory.memory_store import MemoryStore
from app.memory.retrieval import KeywordMemoryRetriever
from app.memory.summarizer import MemorySummarizer
from app.messaging.envelope import MessageType, Priority, new_envelope


def _silent_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


class TestDepartmentMemoryIntegration(unittest.TestCase):
    def setUp(self):
        self.sent_messages = []
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")
        self.memory_store = MemoryStore(self.conn)
        self.retriever = KeywordMemoryRetriever(self.memory_store)
        self.context_builder = ContextBuilder(self.retriever)

        ledger = LLMUsageLedger(self.conn)
        self.gateway = LLMGateway(
            providers={"offline": OfflineProvider()},
            capability_map={"research": "offline", "summarization": "offline"},
            fallback_provider_name="offline",
            usage_ledger=ledger,
            logger=_silent_logger("t.gw"),
        )
        self.summarizer = MemorySummarizer(llm_gateway=self.gateway)

    def _capture(self, message):
        self.sent_messages.append(message)

    def _assignment(self, task_id="t1", request="find best auth library"):
        return new_envelope(
            sender="ceo.orchestrator",
            recipient="research.default",
            type=MessageType.TASK_ASSIGNMENT,
            payload={"request": request},
            task_id=task_id,
            priority=Priority.NORMAL,
        )

    def test_backward_compatible_with_no_memory_params_at_all(self):
        """Sprint 1/2/3 call signature — no memory-related kwargs — must
        keep working exactly as before."""
        dept = ResearchDepartment(logger=_silent_logger("t1"), send_callback=self._capture)
        dept.receive_message(self._assignment())
        completions = [m for m in self.sent_messages if m.type is MessageType.COMPLETION]
        self.assertEqual(len(completions), 1)
        self.assertIn("note", completions[0].payload)

    def test_department_with_gateway_but_no_memory_still_works(self):
        """Sprint 3 configuration (gateway only, no memory) must still
        work unchanged after Sprint 4's additions."""
        dept = ResearchDepartment(
            logger=_silent_logger("t2"), send_callback=self._capture, llm_gateway=self.gateway
        )
        dept.receive_message(self._assignment())
        completions = [m for m in self.sent_messages if m.type is MessageType.COMPLETION]
        self.assertIn("output", completions[0].payload)
        # No memory_store configured -> nothing should be saved.
        self.assertEqual(self.memory_store.list_recent(limit=10), [])

    def test_full_configuration_saves_memory_and_decision(self):
        dept = ResearchDepartment(
            logger=_silent_logger("t3"),
            send_callback=self._capture,
            llm_gateway=self.gateway,
            context_builder=self.context_builder,
            memory_store=self.memory_store,
            summarizer=self.summarizer,
        )
        dept.receive_message(self._assignment(task_id="t3"))

        memories = self.memory_store.get_memories_for_task("t3")
        decisions = self.memory_store.get_decisions_for_task("t3")
        self.assertEqual(len(memories), 1)
        self.assertEqual(len(decisions), 1)
        self.assertEqual(memories[0].department, "research")
        self.assertEqual(decisions[0].department, "research")

    def test_context_builder_injects_prior_decisions_into_prompt(self):
        self.memory_store.save_decision(
            department="architecture", decision="use Authlib", reason="best", task_id="t4"
        )
        dept = ResearchDepartment(
            logger=_silent_logger("t4"),
            send_callback=self._capture,
            llm_gateway=self.gateway,
            context_builder=self.context_builder,
        )
        dept.receive_message(self._assignment(task_id="t4"))
        completions = [m for m in self.sent_messages if m.type is MessageType.COMPLETION]
        self.assertIn("Authlib", completions[0].payload["output"])

    def test_memory_failure_does_not_break_completion(self):
        class _BrokenStore:
            def save_memory(self, **kwargs):
                raise RuntimeError("db exploded")

            def save_decision(self, **kwargs):
                raise RuntimeError("db exploded")

        dept = ResearchDepartment(
            logger=_silent_logger("t5"),
            send_callback=self._capture,
            llm_gateway=self.gateway,
            memory_store=_BrokenStore(),  # type: ignore[arg-type]
        )
        dept.receive_message(self._assignment(task_id="t5"))  # must not raise
        completions = [m for m in self.sent_messages if m.type is MessageType.COMPLETION]
        self.assertEqual(len(completions), 1)
        self.assertIn("output", completions[0].payload)


if __name__ == "__main__":
    unittest.main()
