"""
Workflow Engine — execution interface (Document 07).

This defines the CONTRACT for workflow execution. No implementation
exists yet — that is explicitly out of Sprint 1 scope (the engine may
only load and validate workflows this sprint). This module exists so
Sprint 2 builds against a fixed interface instead of inventing method
signatures ad hoc once execution logic is written.

Relationship to other components (unchanged from Document 07):
    - The Workflow Engine decides WHAT should happen next for a task.
    - The CEO Router decides WHO performs it (via the Agent Registry).
    - Neither one invokes department logic directly; both act only
      through message envelopes.

Do not implement the bodies of these methods in Sprint 1. A future
sprint replaces `NotImplementedError` with real logic; the signatures
below should not need to change when that happens — that's the point
of freezing the interface now.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum

from app.workflow.schema import Workflow, WorkflowStage


class WorkflowEvent(str, Enum):
    """Layer 3 event catalog (Document 06). Standardized vocabulary so
    logs, dashboards, and analytics never depend on ad hoc verbs invented
    per department."""

    TASK_CREATED = "TASK_CREATED"
    TASK_ASSIGNED = "TASK_ASSIGNED"
    TASK_STARTED = "TASK_STARTED"
    TASK_BLOCKED = "TASK_BLOCKED"
    TASK_COMPLETED = "TASK_COMPLETED"
    TASK_FAILED = "TASK_FAILED"
    REVIEW_REQUESTED = "REVIEW_REQUESTED"
    REVIEW_APPROVED = "REVIEW_APPROVED"
    REVIEW_REJECTED = "REVIEW_REJECTED"
    STAGE_ADVANCED = "STAGE_ADVANCED"
    DEPLOYMENT_STARTED = "DEPLOYMENT_STARTED"
    DEPLOYMENT_COMPLETED = "DEPLOYMENT_COMPLETED"
    ALERT_TRIGGERED = "ALERT_TRIGGERED"
    TIMEOUT_OCCURRED = "TIMEOUT_OCCURRED"


@dataclass(frozen=True)
class StageTransitionResult:
    """Return value of advance(): where a task ended up, and why.
    Frozen/immutable for the same reason MessageEnvelope is — a
    transition result is a historical fact once produced, not a
    mutable working object."""

    task_id: str
    from_stage: str
    to_stage: str | None  # None means the workflow has completed.
    event: WorkflowEvent
    revision: int


class WorkflowEngine(ABC):
    """Abstract execution interface. Sprint 1 provides no concrete
    subclass — instantiating one is a Sprint 2+ activity. This class
    exists purely to freeze the contract."""

    @abstractmethod
    def start(
        self,
        workflow: Workflow,
        task_id: str,
        correlation_id: str,
        payload: dict | None = None,
    ) -> StageTransitionResult:
        """Begin executing `workflow` for `task_id`. Must emit
        TASK_CREATED then TASK_ASSIGNED for the workflow's first stage.

        Sprint 3 addition: optional `payload`, defaulting to None (=
        empty). This is an additive signature change — every Sprint 1/2
        caller that omits it keeps working, since Python's ABC mechanism
        only checks that abstract methods are overridden by name, not
        that signatures match exactly (test_workflow_engine_interface.py
        confirms this: its stub subclasses were never updated and still
        pass). This was added to fix a real Sprint 2 bug: without it, the
        task's persisted payload was always {}, silently dropping the
        original request for every stage after the first. See
        ARCHITECTURE_REVIEW.md."""
        raise NotImplementedError

    @abstractmethod
    def advance(
        self,
        workflow: Workflow,
        task_id: str,
        current_stage: WorkflowStage,
        approved: bool,
        revision: int,
    ) -> StageTransitionResult:
        """Move a task out of `current_stage`.

        If `approved` is True: follow `current_stage.on_complete`.
        If `approved` is False: follow `current_stage.on_reject`, and the
        returned StageTransitionResult's revision MUST be `revision + 1`
        (Document 06 Addendum B — same task_id, incremented revision,
        never a new task_id).

        Must check `current_stage.requires_approval` has been satisfied
        before allowing an `approved=True` transition — that is how
        Document 07's Quality Gates get enforced, not as separate logic
        bolted on elsewhere.
        """
        raise NotImplementedError

    @abstractmethod
    def current_stage(self, workflow: Workflow, task_id: str) -> WorkflowStage:
        """Return the stage a task is currently sitting in."""
        raise NotImplementedError

    @abstractmethod
    def is_complete(self, workflow: Workflow, task_id: str) -> bool:
        """True once a task has reached a stage whose on_complete is None."""
        raise NotImplementedError

    @abstractmethod
    def handle_timeout(self, workflow: Workflow, task_id: str, current_stage: WorkflowStage) -> StageTransitionResult:
        """Called when a stage's timeout_seconds elapses without a
        response. Per Document 06 Addendum: retry once, then escalate —
        implementations must emit TIMEOUT_OCCURRED and, on the second
        occurrence for the same task_id+stage, ESCALATED via the CEO
        Router rather than retrying indefinitely."""
        raise NotImplementedError
