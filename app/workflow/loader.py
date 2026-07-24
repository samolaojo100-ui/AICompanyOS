"""
Workflow loader — Document 07.

Loads workflow YAML files and validates their structure at startup.
This module does NOT execute workflows; that is explicitly out of scope
for Sprint 1. Its only job is: load, validate, fail loudly if malformed.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from app.workflow.schema import Workflow, WorkflowStage, WorkflowValidationError

_REQUIRED_STAGE_FIELDS = {"id", "department"}


def _normalize_department(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list):
        return tuple(str(v) for v in value)
    raise WorkflowValidationError(
        f"stage 'department' must be a string or list of strings, got: {value!r}"
    )


def _parse_stage(raw: dict, workflow_name: str) -> WorkflowStage:
    missing = _REQUIRED_STAGE_FIELDS - raw.keys()
    if missing:
        raise WorkflowValidationError(
            f"Workflow '{workflow_name}': stage missing required field(s): {sorted(missing)}"
        )
    return WorkflowStage(
        id=raw["id"],
        department=_normalize_department(raw["department"]),
        on_complete=raw.get("on_complete"),
        on_reject=raw.get("on_reject"),
        requires_approval=tuple(raw.get("requires_approval", []) or []),
        requires=tuple(raw.get("requires", []) or []),
        produces=tuple(raw.get("produces", []) or []),
        timeout_seconds=raw.get("timeout_seconds"),
    )


def load_workflow(path: str | Path) -> Workflow:
    """Load and validate a single workflow YAML file. Raises
    WorkflowValidationError on any structural problem."""
    file_path = Path(path)
    if not file_path.exists():
        raise WorkflowValidationError(f"Workflow file not found: {file_path}")

    raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise WorkflowValidationError(f"Workflow file '{file_path}' is not a mapping.")

    for key in ("workflow", "version", "stages"):
        if key not in raw:
            raise WorkflowValidationError(
                f"Workflow file '{file_path}' missing required top-level key: '{key}'"
            )

    name = raw["workflow"]
    version = str(raw["version"])
    raw_stages = raw["stages"]
    if not isinstance(raw_stages, list) or not raw_stages:
        raise WorkflowValidationError(
            f"Workflow '{name}': 'stages' must be a non-empty list."
        )

    stages = tuple(_parse_stage(s, name) for s in raw_stages)

    stage_ids = {s.id for s in stages}
    if len(stage_ids) != len(stages):
        raise WorkflowValidationError(f"Workflow '{name}': duplicate stage ids detected.")

    # Every on_complete / on_reject must point at a real stage (or be null,
    # meaning "workflow ends here").
    for stage in stages:
        for target, field_name in (
            (stage.on_complete, "on_complete"),
            (stage.on_reject, "on_reject"),
        ):
            if target is not None and target not in stage_ids:
                raise WorkflowValidationError(
                    f"Workflow '{name}': stage '{stage.id}' {field_name} "
                    f"references unknown stage '{target}'."
                )

    return Workflow(name=name, version=version, stages=stages)


def load_workflows_from_dir(directory: str | Path) -> dict[str, Workflow]:
    """Load and validate every *.yaml / *.yml file in a directory.
    Returns a dict keyed by workflow name. Raises on the first invalid
    file — a malformed workflow must fail loudly at startup, not silently
    at runtime."""
    dir_path = Path(directory)
    if not dir_path.exists():
        raise WorkflowValidationError(f"Workflows directory not found: {dir_path}")

    workflows: dict[str, Workflow] = {}
    files = sorted(dir_path.glob("*.yaml")) + sorted(dir_path.glob("*.yml"))
    if not files:
        raise WorkflowValidationError(f"No workflow files found in {dir_path}")

    for file_path in files:
        workflow = load_workflow(file_path)
        if workflow.name in workflows:
            raise WorkflowValidationError(
                f"Duplicate workflow name '{workflow.name}' found in {file_path}"
            )
        workflows[workflow.name] = workflow

    return workflows
