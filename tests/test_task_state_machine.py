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
from app.messaging.envelope import MessageStatus, MessageType
from app.workflow.event_log import EventLog
from app.workflow.loader import load_workflow
from app.workflow.sqlite_engine import SqliteWorkflowEngine
from app.workflow.task_manager import TaskManager
from app.workflow.task_state_machine import IllegalTaskTransitionError, validate_transition


def _silent_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


class TestTaskStateMachine(unittest.TestCase):
    def test_legal_transitions_allowed(self):
        validate_transition(MessageStatus.IN_PROGRESS, MessageStatus.NEEDS_REVIEW)
        validate_transition(MessageStatus.IN_PROGRESS, MessageStatus.DONE)
        validate_transition(MessageStatus.NEEDS_REVIEW, MessageStatus.IN_PROGRESS)
        validate_transition(MessageStatus.NEEDS_REVIEW, MessageStatus.DONE)

    def test_done_is_terminal(self):
        with self.assertRaises(IllegalTaskTransitionError):
            validate_transition(MessageStatus.DONE, MessageStatus.IN_PROGRESS)

    def test_unrecognized_source_state_raises(self):
        with self.assertRaises(IllegalTaskTransitionError):
            validate_transition(MessageStatus.BLOCKED, MessageStatus.IN_PROGRESS)


class TestQaToCeoHopIsReal(unittest.TestCase):
    """Verifies the exact flow: QA's completion is a genuine message
    delivered to CEO (not just an internal engine state flip) before the
    task is marked done — matching Founder -> CEO -> ... -> QA -> CEO -> Done."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")

        self.task_manager = TaskManager(self.conn)
        self.event_log = EventLog(self.conn)
        self.message_bus = MessageBus(self.conn)
        self.workflow = load_workflow("workflows/feature_development.yaml")

        self.router = CEORouter(
            logger=_silent_logger("test.router.hop"), message_bus=self.message_bus
        )
        departments = {
            "ceo": CeoDepartment,
            "research": ResearchDepartment,
            "architecture": ArchitectureDepartment,
            "development": DevelopmentDepartment,
            "qa": QaDepartment,
        }
        for name, cls in departments.items():
            dept = cls(logger=_silent_logger(f"test.hop.{name}"), send_callback=self.router.route)
            self.router.register_department(dept)

        self.engine = SqliteWorkflowEngine(self.task_manager, self.event_log)
        self.orchestrator = WorkflowOrchestrator(
            workflow=self.workflow,
            engine=self.engine,
            router=self.router,
            task_manager=self.task_manager,
            event_log=self.event_log,
            logger=_silent_logger("test.orchestrator.hop"),
        )
        self.router.add_observer(self.orchestrator.on_message)

    def test_final_completion_is_addressed_to_and_delivered_to_ceo(self):
        task_id = self.orchestrator.start_task(payload={"request": "hop test"})

        messages = self.message_bus.for_task(task_id)
        qa_completions = [
            m
            for m in messages
            if m.sender.startswith("qa.") and m.type is MessageType.COMPLETION
        ]
        self.assertEqual(len(qa_completions), 1, "QA should send exactly one completion")

        final_message = qa_completions[0]
        # The literal "QA -> CEO" hop: QA's completion is addressed to
        # the ceo department, not directly marking anything done itself.
        self.assertEqual(
            final_message.recipient.split(".", 1)[0],
            "ceo",
            "QA's completion must be addressed to CEO, per the required flow.",
        )

        # And only AFTER that CEO-addressed message exists do we expect
        # the task to have reached 'done'.
        final_task = self.task_manager.get_task(task_id)
        self.assertEqual(final_task.status, "done")

    def test_task_passes_through_needs_review_for_gated_stage(self):
        task_id = self.orchestrator.start_task(payload={"request": "hop test"})
        events = [e.event_type.value for e in self.event_log.for_task(task_id)]
        self.assertIn(
            "REVIEW_REQUESTED",
            events,
            "The architecture stage requires approval; REVIEW_REQUESTED must appear "
            "in the event trail, not just an instant approval.",
        )


if __name__ == "__main__":
    unittest.main()
