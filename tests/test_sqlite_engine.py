import sqlite3
import unittest

from app.database.migrator import run_migrations
from app.workflow.event_log import EventLog
from app.workflow.loader import load_workflow
from app.workflow.sqlite_engine import QualityGateNotSatisfiedError, SqliteWorkflowEngine
from app.workflow.task_manager import TaskManager


class TestSqliteWorkflowEngine(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")
        self.tasks = TaskManager(self.conn)
        self.events = EventLog(self.conn)
        self.engine = SqliteWorkflowEngine(self.tasks, self.events)
        self.workflow = load_workflow("workflows/feature_development.yaml")

    def test_start_creates_task_at_first_stage(self):
        transition = self.engine.start(self.workflow, "t1", "c1")
        self.assertEqual(transition.to_stage, "research")
        task = self.tasks.get_task("t1")
        self.assertEqual(task.current_stage, "research")
        self.assertEqual(task.revision, 1)

    def test_advance_through_stage_without_approval_requirement(self):
        self.engine.start(self.workflow, "t1", "c1")
        research_stage = self.workflow.get_stage("research")
        transition = self.engine.advance(
            self.workflow, "t1", research_stage, approved=True, revision=1
        )
        self.assertEqual(transition.to_stage, "architecture")

    def test_advance_blocked_without_required_approval(self):
        self.engine.start(self.workflow, "t1", "c1")
        research_stage = self.workflow.get_stage("research")
        self.engine.advance(self.workflow, "t1", research_stage, approved=True, revision=1)

        architecture_stage = self.workflow.get_stage("architecture")
        with self.assertRaises(QualityGateNotSatisfiedError):
            self.engine.advance(
                self.workflow, "t1", architecture_stage, approved=True, revision=1
            )

    def test_advance_succeeds_once_approval_recorded(self):
        self.engine.start(self.workflow, "t1", "c1")
        research_stage = self.workflow.get_stage("research")
        self.engine.advance(self.workflow, "t1", research_stage, approved=True, revision=1)

        architecture_stage = self.workflow.get_stage("architecture")
        self.engine.record_approval("t1", "architecture", "cto")
        transition = self.engine.advance(
            self.workflow, "t1", architecture_stage, approved=True, revision=1
        )
        self.assertEqual(transition.to_stage, "development")

    def test_rejection_reuses_task_id_and_increments_revision(self):
        """Document 06 Addendum B: rejected work never gets a new task_id —
        same task_id, revision increments."""
        self.engine.start(self.workflow, "t1", "c1")
        # Walk to QA without going through real approvals (test focuses on
        # the reject/revision behavior, not the full happy path).
        research_stage = self.workflow.get_stage("research")
        self.engine.advance(self.workflow, "t1", research_stage, approved=True, revision=1)

        architecture_stage = self.workflow.get_stage("architecture")
        self.engine.record_approval("t1", "architecture", "cto")
        self.engine.advance(self.workflow, "t1", architecture_stage, approved=True, revision=1)

        development_stage = self.workflow.get_stage("development")
        self.engine.advance(self.workflow, "t1", development_stage, approved=True, revision=1)

        qa_stage = self.workflow.get_stage("qa")
        rejection = self.engine.advance(
            self.workflow, "t1", qa_stage, approved=False, revision=1
        )

        self.assertEqual(rejection.task_id, "t1")  # same task_id
        self.assertEqual(rejection.revision, 2)  # incremented
        self.assertEqual(rejection.to_stage, "development")  # per on_reject

        task = self.tasks.get_task("t1")
        self.assertEqual(task.revision, 2)
        self.assertEqual(task.current_stage, "development")
        self.assertEqual(task.status, "in_progress")

    def test_rejection_without_on_reject_target_raises(self):
        self.engine.start(self.workflow, "t1", "c1")
        research_stage = self.workflow.get_stage("research")  # on_reject is None
        with self.assertRaises(ValueError):
            self.engine.advance(self.workflow, "t1", research_stage, approved=False, revision=1)

    def test_is_complete_false_until_final_stage(self):
        self.engine.start(self.workflow, "t1", "c1")
        self.assertFalse(self.engine.is_complete(self.workflow, "t1"))

    def test_full_happy_path_reaches_done(self):
        self.engine.start(self.workflow, "t1", "c1")
        for stage_id in ["research", "architecture", "development", "qa"]:
            stage = self.workflow.get_stage(stage_id)
            if stage.requires_approval:
                self.engine.record_approval("t1", stage_id, "cto")
            self.engine.advance(self.workflow, "t1", stage, approved=True, revision=1)
        self.assertTrue(self.engine.is_complete(self.workflow, "t1"))

    def test_events_recorded_for_full_happy_path(self):
        self.engine.start(self.workflow, "t1", "c1")
        for stage_id in ["research", "architecture", "development", "qa"]:
            stage = self.workflow.get_stage(stage_id)
            if stage.requires_approval:
                self.engine.record_approval("t1", stage_id, "cto")
            self.engine.advance(self.workflow, "t1", stage, approved=True, revision=1)

        recorded = [e.event_type.value for e in self.events.for_task("t1")]
        self.assertIn("TASK_CREATED", recorded)
        self.assertIn("TASK_COMPLETED", recorded)


if __name__ == "__main__":
    unittest.main()
