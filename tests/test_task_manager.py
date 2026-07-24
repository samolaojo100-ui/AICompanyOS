import sqlite3
import unittest

from app.database.migrator import run_migrations
from app.workflow.task_manager import TaskManager, TaskNotFoundError


class TestTaskManager(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")
        self.tasks = TaskManager(self.conn)

    def test_create_and_get_task(self):
        record = self.tasks.create_task(
            task_id="t1",
            correlation_id="c1",
            workflow_name="feature_development",
            workflow_version="1.0",
            current_stage="research",
            payload={"request": "test"},
        )
        self.assertEqual(record.status, "in_progress")
        self.assertEqual(record.revision, 1)

        fetched = self.tasks.get_task("t1")
        self.assertEqual(fetched.current_stage, "research")
        self.assertEqual(fetched.payload, {"request": "test"})

    def test_get_missing_task_raises(self):
        with self.assertRaises(TaskNotFoundError):
            self.tasks.get_task("nonexistent")

    def test_update_stage_and_mark_done(self):
        self.tasks.create_task(
            task_id="t2",
            correlation_id="c2",
            workflow_name="feature_development",
            workflow_version="1.0",
            current_stage="research",
            payload={},
        )
        self.tasks.update_stage("t2", current_stage="architecture", status="in_progress", revision=1)
        updated = self.tasks.get_task("t2")
        self.assertEqual(updated.current_stage, "architecture")

        done = self.tasks.mark_done("t2")
        self.assertEqual(done.status, "done")
        self.assertIsNone(done.current_stage)

    def test_revision_increment_persists(self):
        self.tasks.create_task(
            task_id="t3",
            correlation_id="c3",
            workflow_name="feature_development",
            workflow_version="1.0",
            current_stage="qa",
            payload={},
        )
        self.tasks.update_stage("t3", current_stage="development", status="in_progress", revision=2)
        record = self.tasks.get_task("t3")
        self.assertEqual(record.revision, 2)


if __name__ == "__main__":
    unittest.main()
