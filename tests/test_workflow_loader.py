import tempfile
import unittest
from pathlib import Path

from app.workflow.loader import (
    WorkflowValidationError,
    load_workflow,
    load_workflows_from_dir,
)

VALID_WORKFLOW = """
workflow: test_workflow
version: "1.0"
stages:
  - id: a
    department: research
    on_complete: b
  - id: b
    department: qa
    on_complete: null
"""

MISSING_TOP_LEVEL_KEY = """
workflow: test_workflow
stages:
  - id: a
    department: research
    on_complete: null
"""

DANGLING_REFERENCE = """
workflow: test_workflow
version: "1.0"
stages:
  - id: a
    department: research
    on_complete: nonexistent_stage
"""

DUPLICATE_STAGE_IDS = """
workflow: test_workflow
version: "1.0"
stages:
  - id: a
    department: research
    on_complete: null
  - id: a
    department: qa
    on_complete: null
"""


class TestWorkflowLoader(unittest.TestCase):
    def _write(self, tmp: str, content: str, name: str = "wf.yaml") -> Path:
        path = Path(tmp) / name
        path.write_text(content)
        return path

    def test_loads_valid_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, VALID_WORKFLOW)
            wf = load_workflow(path)
            self.assertEqual(wf.name, "test_workflow")
            self.assertEqual(wf.version, "1.0")
            self.assertEqual(wf.stage_ids(), {"a", "b"})

    def test_missing_top_level_key_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, MISSING_TOP_LEVEL_KEY)
            with self.assertRaises(WorkflowValidationError):
                load_workflow(path)

    def test_dangling_transition_reference_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, DANGLING_REFERENCE)
            with self.assertRaises(WorkflowValidationError):
                load_workflow(path)

    def test_duplicate_stage_ids_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, DUPLICATE_STAGE_IDS)
            with self.assertRaises(WorkflowValidationError):
                load_workflow(path)

    def test_nonexistent_file_raises(self):
        with self.assertRaises(WorkflowValidationError):
            load_workflow("/nonexistent/workflow.yaml")

    def test_load_dir_with_duplicate_workflow_names_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write(tmp, VALID_WORKFLOW, name="a.yaml")
            self._write(tmp, VALID_WORKFLOW, name="b.yaml")
            with self.assertRaises(WorkflowValidationError):
                load_workflows_from_dir(tmp)

    def test_load_dir_empty_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(WorkflowValidationError):
                load_workflows_from_dir(tmp)

    def test_real_feature_development_workflow_loads(self):
        wf = load_workflow("workflows/feature_development.yaml")
        self.assertEqual(wf.name, "feature_development")
        self.assertEqual(
            [s.id for s in wf.stages], ["research", "architecture", "development", "qa"]
        )
        arch_stage = wf.get_stage("architecture")
        self.assertEqual(arch_stage.requires_approval, ("cto",))


if __name__ == "__main__":
    unittest.main()
