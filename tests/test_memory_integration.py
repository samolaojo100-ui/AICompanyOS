import logging
import sqlite3
import unittest

from app.ceo.ceo_department import CeoDepartment
from app.ceo.orchestrator import WorkflowOrchestrator
from app.ceo.router import CEORouter
from app.database.migrator import run_migrations
from app.departments.architecture import ArchitectureDepartment
from app.departments.development import DevelopmentDepartment
from app.departments.qa import QaDepartment
from app.departments.research import ResearchDepartment
from app.llm.gateway import LLMGateway
from app.llm.providers.offline_provider import OfflineProvider
from app.llm.usage_ledger import LLMUsageLedger
from app.memory.context_builder import ContextBuilder
from app.memory.memory_store import MemoryStore
from app.memory.retrieval import KeywordMemoryRetriever
from app.memory.summarizer import MemorySummarizer
from app.messaging.bus import MessageBus
from app.workflow.event_log import EventLog
from app.workflow.loader import load_workflow
from app.workflow.sqlite_engine import SqliteWorkflowEngine
from app.workflow.task_manager import TaskManager


def _silent_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


class TestFullMemoryIntegration(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")

        self.task_manager = TaskManager(self.conn)
        self.event_log = EventLog(self.conn)
        self.message_bus = MessageBus(self.conn)
        self.usage_ledger = LLMUsageLedger(self.conn)
        self.memory_store = MemoryStore(self.conn)
        self.memory_retriever = KeywordMemoryRetriever(self.memory_store)
        self.summarizer = MemorySummarizer(llm_gateway=None)  # deterministic, no LLM needed for this test
        self.context_builder = ContextBuilder(self.memory_retriever)
        self.workflow = load_workflow("workflows/feature_development.yaml")

        self.gateway = LLMGateway(
            providers={"offline": OfflineProvider()},
            capability_map={
                "research": "offline", "architecture": "offline",
                "coding": "offline", "review": "offline",
            },
            fallback_provider_name="offline",
            usage_ledger=self.usage_ledger,
            logger=_silent_logger("t.gw"),
        )

        self.router = CEORouter(logger=_silent_logger("t.router"), message_bus=self.message_bus)
        departments = {
            "ceo": (CeoDepartment, False),
            "research": (ResearchDepartment, True),
            "architecture": (ArchitectureDepartment, True),
            "development": (DevelopmentDepartment, True),
            "qa": (QaDepartment, True),
        }
        for name, (cls, wants_extras) in departments.items():
            kwargs = {"logger": _silent_logger(f"t.{name}"), "send_callback": self.router.route}
            if wants_extras:
                kwargs.update(
                    llm_gateway=self.gateway,
                    context_builder=self.context_builder,
                    memory_store=self.memory_store,
                    summarizer=self.summarizer,
                )
            self.router.register_department(cls(**kwargs))

        self.engine = SqliteWorkflowEngine(self.task_manager, self.event_log)
        self.orchestrator = WorkflowOrchestrator(
            workflow=self.workflow,
            engine=self.engine,
            router=self.router,
            task_manager=self.task_manager,
            event_log=self.event_log,
            logger=_silent_logger("t.orch"),
            memory_store=self.memory_store,
            memory_retriever=self.memory_retriever,
            summarizer=self.summarizer,
        )
        self.router.add_observer(self.orchestrator.on_message)

    def test_pipeline_completes_with_full_memory_system_wired(self):
        task_id = self.orchestrator.start_task(payload={"request": "build OAuth login"})
        final_task = self.task_manager.get_task(task_id)
        self.assertEqual(final_task.status, "done")

    def test_every_department_saved_a_memory_and_decision(self):
        task_id = self.orchestrator.start_task(payload={"request": "build OAuth login"})
        for department in ("research", "architecture", "development", "qa"):
            memories = [m for m in self.memory_store.get_memories_for_task(task_id) if m.department == department]
            decisions = [d for d in self.memory_store.get_decisions_for_task(task_id) if d.department == department]
            self.assertEqual(len(memories), 1, f"{department} should have saved exactly one memory")
            self.assertEqual(len(decisions), 1, f"{department} should have saved exactly one decision")

    def test_orchestrator_saved_task_level_completion_memory(self):
        task_id = self.orchestrator.start_task(payload={"request": "build OAuth login"})
        ceo_memories = [m for m in self.memory_store.get_memories_for_task(task_id) if m.department == "ceo"]
        self.assertEqual(len(ceo_memories), 1)
        self.assertIn("task_completed", ceo_memories[0].tags)

    def test_later_stage_prompt_contains_earlier_stage_decision(self):
        """The real proof this is a working memory system, not decorative
        plumbing: architecture's decision must actually appear in
        development's LLM prompt."""
        task_id = self.orchestrator.start_task(payload={"request": "build OAuth login"})

        architecture_decision = [
            d for d in self.memory_store.get_decisions_for_task(task_id) if d.department == "architecture"
        ][0]

        development_completion = [
            m for m in self.message_bus.for_task(task_id)
            if m.sender.startswith("development.") and "output" in m.payload
        ][0]

        # The decision text is embedded in development's prompt via
        # ContextBuilder -> the OfflineProvider echoes the prompt preview
        # back in its response, so it shows up in the completion output.
        self.assertIn(
            architecture_decision.decision[:30], development_completion.payload["output"]
        )

    def test_second_task_can_retrieve_memory_from_first_task(self):
        """Cross-task memory: search_memories/retrieve_related isn't
        scoped to one task_id, so a second, unrelated task should still
        be able to find relevant memories saved by the first."""
        self.orchestrator.start_task(payload={"request": "build OAuth login"})
        related = self.memory_retriever.retrieve_related("OAuth")
        self.assertGreater(len(related), 0)


if __name__ == "__main__":
    unittest.main()
