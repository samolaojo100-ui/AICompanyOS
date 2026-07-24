import unittest

from app.workflow.engine import StageTransitionResult, WorkflowEngine, WorkflowEvent


class TestWorkflowEngineInterface(unittest.TestCase):
    def test_cannot_instantiate_abstract_engine_directly(self):
        with self.assertRaises(TypeError):
            WorkflowEngine()  # type: ignore[abstract]

    def test_incomplete_subclass_cannot_be_instantiated(self):
        class IncompleteEngine(WorkflowEngine):
            def start(self, workflow, task_id, correlation_id):
                raise NotImplementedError

            # Deliberately missing the other four abstract methods.

        with self.assertRaises(TypeError):
            IncompleteEngine()  # type: ignore[abstract]

    def test_fully_implemented_subclass_can_be_instantiated(self):
        class StubEngine(WorkflowEngine):
            def start(self, workflow, task_id, correlation_id):
                raise NotImplementedError

            def advance(self, workflow, task_id, current_stage, approved, revision):
                raise NotImplementedError

            def current_stage(self, workflow, task_id):
                raise NotImplementedError

            def is_complete(self, workflow, task_id):
                raise NotImplementedError

            def handle_timeout(self, workflow, task_id, current_stage):
                raise NotImplementedError

        engine = StubEngine()
        with self.assertRaises(NotImplementedError):
            engine.start(workflow=None, task_id="t1", correlation_id="c1")

    def test_stage_transition_result_is_immutable(self):
        result = StageTransitionResult(
            task_id="t1",
            from_stage="research",
            to_stage="architecture",
            event=WorkflowEvent.STAGE_ADVANCED,
            revision=1,
        )
        with self.assertRaises(Exception):
            result.to_stage = "development"  # type: ignore[misc]

    def test_event_catalog_has_no_duplicate_values(self):
        values = [e.value for e in WorkflowEvent]
        self.assertEqual(len(values), len(set(values)))


if __name__ == "__main__":
    unittest.main()
