"""
Workflow schema — Document 07.

Workflows are data (YAML), never code. These dataclasses are the in-memory
representation after loading and validating a workflow file. This module
defines the shape only; app/workflow/loader.py does the parsing/validation.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class WorkflowValidationError(ValueError):
    """Raised when a workflow YAML file fails schema validation."""


@dataclass(frozen=True)
class WorkflowStage:
    id: str
    department: tuple[str, ...]  # tuple of 1 (sequential) or many (parallel)
    on_complete: str | None
    on_reject: str | None = None
    requires_approval: tuple[str, ...] = field(default_factory=tuple)
    requires: tuple[str, ...] = field(default_factory=tuple)
    produces: tuple[str, ...] = field(default_factory=tuple)
    timeout_seconds: int | None = None

    @property
    def is_parallel(self) -> bool:
        return len(self.department) > 1


@dataclass(frozen=True)
class Workflow:
    name: str
    version: str
    stages: tuple[WorkflowStage, ...]

    def stage_ids(self) -> set[str]:
        return {stage.id for stage in self.stages}

    def get_stage(self, stage_id: str) -> WorkflowStage:
        for stage in self.stages:
            if stage.id == stage_id:
                return stage
        raise KeyError(f"Unknown stage '{stage_id}' in workflow '{self.name}'")
