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


class TestFullPipelineWithLlmGateway(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")

        self.task_manager = TaskManager(self.conn)
        self.event_log = EventLog(self.conn)
        self.message_bus = MessageBus(self.conn)
        self.usage_ledger = LLMUsageLedger(self.conn)
        self.workflow = load_workflow("workflows/feature_development.yaml")

        self.gateway = LLMGateway(
            providers={"offline": OfflineProvider()},
            capability_map={
                "research": "offline",
                "architecture": "offline",
                "coding": "offline",
                "review": "offline",
            },
            fallback_provider_name="offline",
            usage_ledger=self.usage_ledger,
            logger=_silent_logger("test.gateway"),
        )

        self.router = CEORouter(
            logger=_silent_logger("test.router.llm"), message_bus=self.message_bus
        )
        departments = {
            "ceo": (CeoDepartment, False),
            "research": (ResearchDepartment, True),
            "architecture": (ArchitectureDepartment, True),
            "development": (DevelopmentDepartment, True),
            "qa": (QaDepartment, True),
        }
        for name, (cls, wants_gateway) in departments.items():
            kwargs = {"logger": _silent_logger(f"test.llm.{name}"), "send_callback": self.router.route}
            if wants_gateway:
                kwargs["llm_gateway"] = self.gateway
            dept = cls(**kwargs)
            self.router.register_department(dept)

        self.engine = SqliteWorkflowEngine(self.task_manager, self.event_log)
        self.orchestrator = WorkflowOrchestrator(
            workflow=self.workflow,
            engine=self.engine,
            router=self.router,
            task_manager=self.task_manager,
            event_log=self.event_log,
            logger=_silent_logger("test.orchestrator.llm"),
        )
        self.router.add_observer(self.orchestrator.on_message)

    def test_pipeline_reaches_done_with_gateway_wired(self):
        task_id = self.orchestrator.start_task(payload={"request": "build OAuth login"})
        final_task = self.task_manager.get_task(task_id)
        self.assertEqual(final_task.status, "done")

    def test_every_department_recorded_llm_usage(self):
        task_id = self.orchestrator.start_task(payload={"request": "build OAuth login"})
        rows = self.conn.execute(
            "SELECT DISTINCT department FROM llm_usage WHERE task_id = ?", (task_id,)
        ).fetchall()
        departments_used = {row[0] for row in rows}
        self.assertEqual(departments_used, {"research", "architecture", "development", "qa"})

    def test_all_completions_contain_real_generated_output(self):
        task_id = self.orchestrator.start_task(payload={"request": "build OAuth login"})
        completions = [
            m for m in self.message_bus.for_task(task_id)
            if m.sender.endswith(".default") and "output" in m.payload
        ]
        self.assertEqual(len(completions), 4)  # research, architecture, development, qa
        for message in completions:
            self.assertIn("build OAuth login", message.payload["output"])

    def test_original_request_survives_through_every_stage(self):
        """Regression test for the payload-drop bug found during Sprint 3:
        engine.start() previously hardcoded payload={}, so every stage
        after the first silently lost the original request."""
        task_id = self.orchestrator.start_task(payload={"request": "build OAuth login"})
        task = self.task_manager.get_task(task_id)
        # Task record itself should retain the original payload even
        # after reaching 'done' (current_stage becomes None, but payload
        # is never cleared).
        self.assertEqual(task.payload, {"request": "build OAuth login"})


if __name__ == "__main__":
    unittest.main()
