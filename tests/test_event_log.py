import sqlite3
import unittest

from app.database.migrator import run_migrations
from app.workflow.engine import WorkflowEvent
from app.workflow.event_log import EventLog
from app.workflow.task_manager import TaskManager


class TestEventLog(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")
        self.tasks = TaskManager(self.conn)
        self.events = EventLog(self.conn)
        self.tasks.create_task(
            task_id="t1",
            correlation_id="c1",
            workflow_name="feature_development",
            workflow_version="1.0",
            current_stage="research",
            payload={},
        )

    def test_record_and_retrieve(self):
        self.events.record(
            task_id="t1",
            correlation_id="c1",
            event_type=WorkflowEvent.TASK_CREATED,
            stage="research",
            revision=1,
            details={"note": "started"},
        )
        records = self.events.for_task("t1")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].event_type, WorkflowEvent.TASK_CREATED)
        self.assertEqual(records[0].details, {"note": "started"})

    def test_events_ordered_by_creation(self):
        self.events.record(
            task_id="t1", correlation_id="c1", event_type=WorkflowEvent.TASK_CREATED
        )
        self.events.record(
            task_id="t1", correlation_id="c1", event_type=WorkflowEvent.TASK_ASSIGNED
        )
        self.events.record(
            task_id="t1", correlation_id="c1", event_type=WorkflowEvent.STAGE_ADVANCED
        )
        records = self.events.for_task("t1")
        self.assertEqual(
            [r.event_type for r in records],
            [WorkflowEvent.TASK_CREATED, WorkflowEvent.TASK_ASSIGNED, WorkflowEvent.STAGE_ADVANCED],
        )

    def test_for_task_empty_when_no_events(self):
        self.assertEqual(self.events.for_task("nonexistent"), [])


if __name__ == "__main__":
    unittest.main()
