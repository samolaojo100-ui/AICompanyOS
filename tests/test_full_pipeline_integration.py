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


class TestFullPipelineIntegration(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")

        self.task_manager = TaskManager(self.conn)
        self.event_log = EventLog(self.conn)
        self.message_bus = MessageBus(self.conn)
        self.workflow = load_workflow("workflows/feature_development.yaml")

        self.router = CEORouter(
            logger=_silent_logger("test.router"), message_bus=self.message_bus
        )

        departments = {
            "ceo": CeoDepartment,
            "research": ResearchDepartment,
            "architecture": ArchitectureDepartment,
            "development": DevelopmentDepartment,
            "qa": QaDepartment,
        }
        for name, cls in departments.items():
            dept = cls(logger=_silent_logger(f"test.{name}"), send_callback=self.router.route)
            self.router.register_department(dept)

        self.engine = SqliteWorkflowEngine(self.task_manager, self.event_log)
        self.orchestrator = WorkflowOrchestrator(
            workflow=self.workflow,
            engine=self.engine,
            router=self.router,
            task_manager=self.task_manager,
            event_log=self.event_log,
            logger=_silent_logger("test.orchestrator"),
        )
        self.router.add_observer(self.orchestrator.on_message)

    def test_task_flows_founder_to_done(self):
        task_id = self.orchestrator.start_task(payload={"request": "integration test"})
        final_task = self.task_manager.get_task(task_id)

        self.assertEqual(final_task.status, "done")
        self.assertIsNone(final_task.current_stage)
        self.assertEqual(final_task.revision, 1)  # no rejections in the dummy happy path

    def test_every_stage_appears_in_event_trail(self):
        task_id = self.orchestrator.start_task(payload={"request": "integration test"})
        events = [e.event_type.value for e in self.event_log.for_task(task_id)]

        self.assertEqual(events[0], "TASK_CREATED")
        self.assertEqual(events[-1], "TASK_COMPLETED")
        # 3 STAGE_ADVANCED transitions: research->architecture,
        # architecture->development, development->qa.
        self.assertEqual(events.count("STAGE_ADVANCED"), 3)

    def test_messages_are_persisted_to_bus(self):
        task_id = self.orchestrator.start_task(payload={"request": "integration test"})
        persisted = self.message_bus.for_task(task_id)
        self.assertGreater(len(persisted), 0)
        # Every persisted message must belong to this task.
        self.assertTrue(all(m.task_id == task_id for m in persisted))

    def test_departments_never_see_workflow_details(self):
        """Sanity check on the architectural claim: dummy departments'
        payloads never reference stage ids, approvals, or workflow
        structure — only the orchestrator/engine know that."""
        task_id = self.orchestrator.start_task(payload={"request": "integration test"})
        for message in self.message_bus.for_task(task_id):
            if message.sender.startswith(("research.", "architecture.", "development.", "qa.")):
                self.assertNotIn("requires_approval", message.payload)
                self.assertNotIn("on_complete", message.payload)


if __name__ == "__main__":
    unittest.main()
