"""
SqliteWorkflowEngine — first concrete implementation of the WorkflowEngine
interface frozen in Sprint 1 (app/workflow/engine.py). Backed by
TaskManager (task state) and EventLog (standardized event trail).

Per the interface's own docstrings, method signatures are unchanged from
Sprint 1 — only bodies were filled in. `request_review()` is a new
concrete method not part of the frozen ABC; adding methods to a concrete
subclass doesn't violate interface stability, only changing the ABC's
five frozen signatures would.

Task lifecycle transitions are validated against
app/workflow/task_state_machine.py before being written — this is what
makes "task lifecycle/state machine" a real, enforced thing rather than
just two string literals.
"""

from __future__ import annotations

from app.messaging.envelope import MessageStatus
from app.workflow.engine import StageTransitionResult, WorkflowEngine, WorkflowEvent
from app.workflow.event_log import EventLog
from app.workflow.schema import Workflow, WorkflowStage
from app.workflow.task_manager import TaskManager
from app.workflow.task_state_machine import validate_transition


class QualityGateNotSatisfiedError(RuntimeError):
    """Raised if advance(approved=True) is called for a stage whose
    requires_approval has not actually been recorded as satisfied. This
    is the enforcement mechanism for Document 07's Quality Gates."""


class SqliteWorkflowEngine(WorkflowEngine):
    def __init__(self, task_manager: TaskManager, event_log: EventLog) -> None:
        self._tasks = task_manager
        self._events = event_log
        # Sprint 2 in-memory record of which (task_id, stage_id) pairs have
        # had their required approvals granted. This is intentionally
        # simple — a set of granted roles per task+stage — rather than a
        # new table, since Sprint 2's only approval requirement is a
        # single role ("cto") on one stage. A real multi-approver ledger
        # is a reasonable Sprint 3+ addition if more roles/stages need it.
        self._granted_approvals: dict[tuple[str, str], set[str]] = {}

    def record_approval(self, task_id: str, stage_id: str, role: str) -> None:
        """Record that `role` has approved `stage_id` for `task_id`. Called
        by whoever receives a genuine APPROVAL message — see
        WorkflowOrchestrator. This is the ONLY way requires_approval can be
        satisfied; advance() will refuse to proceed without it."""
        self._granted_approvals.setdefault((task_id, stage_id), set()).add(role)

    def _approvals_satisfied(self, task_id: str, stage: WorkflowStage) -> bool:
        if not stage.requires_approval:
            return True
        granted = self._granted_approvals.get((task_id, stage.id), set())
        return set(stage.requires_approval).issubset(granted)

    def start(
        self,
        workflow: Workflow,
        task_id: str,
        correlation_id: str,
        payload: dict | None = None,
    ) -> StageTransitionResult:
        first_stage = workflow.stages[0]
        self._tasks.create_task(
            task_id=task_id,
            correlation_id=correlation_id,
            workflow_name=workflow.name,
            workflow_version=workflow.version,
            current_stage=first_stage.id,
            payload=payload or {},
            status=MessageStatus.IN_PROGRESS.value,
        )
        self._events.record(
            task_id=task_id,
            correlation_id=correlation_id,
            event_type=WorkflowEvent.TASK_CREATED,
            stage=first_stage.id,
            revision=1,
        )
        self._events.record(
            task_id=task_id,
            correlation_id=correlation_id,
            event_type=WorkflowEvent.TASK_ASSIGNED,
            stage=first_stage.id,
            revision=1,
        )
        return StageTransitionResult(
            task_id=task_id,
            from_stage="",
            to_stage=first_stage.id,
            event=WorkflowEvent.TASK_ASSIGNED,
            revision=1,
        )

    def request_review(
        self, workflow: Workflow, task_id: str, stage: WorkflowStage
    ) -> StageTransitionResult:
        """Move a task into NEEDS_REVIEW ahead of an approval-gated stage
        being advanced. Not part of the frozen WorkflowEngine ABC — called
        by WorkflowOrchestrator only for stages with requires_approval,
        before it grants/collects approvals. Makes the 'task is waiting on
        review' state genuinely observable (task.status, event log)
        instead of approval happening invisibly inside advance()."""
        task = self._tasks.get_task(task_id)
        current_status = MessageStatus(task.status)
        validate_transition(current_status, MessageStatus.NEEDS_REVIEW)

        self._tasks.update_stage(
            task_id,
            current_stage=stage.id,
            status=MessageStatus.NEEDS_REVIEW.value,
            revision=task.revision,
        )
        self._events.record(
            task_id=task_id,
            correlation_id=task.correlation_id,
            event_type=WorkflowEvent.REVIEW_REQUESTED,
            stage=stage.id,
            revision=task.revision,
        )
        return StageTransitionResult(
            task_id=task_id,
            from_stage=stage.id,
            to_stage=stage.id,
            event=WorkflowEvent.REVIEW_REQUESTED,
            revision=task.revision,
        )

    def advance(
        self,
        workflow: Workflow,
        task_id: str,
        current_stage: WorkflowStage,
        approved: bool,
        revision: int,
    ) -> StageTransitionResult:
        task = self._tasks.get_task(task_id)
        current_status = MessageStatus(task.status)

        if not approved:
            if current_stage.on_reject is None:
                raise ValueError(
                    f"Stage '{current_stage.id}' was rejected but defines no on_reject target."
                )
            new_revision = revision + 1
            validate_transition(current_status, MessageStatus.IN_PROGRESS)
            self._tasks.update_stage(
                task_id,
                current_stage=current_stage.on_reject,
                status=MessageStatus.IN_PROGRESS.value,
                revision=new_revision,
            )
            self._events.record(
                task_id=task_id,
                correlation_id=task.correlation_id,
                event_type=WorkflowEvent.REVIEW_REJECTED,
                stage=current_stage.id,
                revision=new_revision,
            )
            return StageTransitionResult(
                task_id=task_id,
                from_stage=current_stage.id,
                to_stage=current_stage.on_reject,
                event=WorkflowEvent.REVIEW_REJECTED,
                revision=new_revision,
            )

        if not self._approvals_satisfied(task_id, current_stage):
            raise QualityGateNotSatisfiedError(
                f"Stage '{current_stage.id}' requires approval from "
                f"{list(current_stage.requires_approval)} before advancing; "
                f"not all have been granted yet."
            )

        next_stage_id = current_stage.on_complete
        target_status = MessageStatus.DONE if next_stage_id is None else MessageStatus.IN_PROGRESS
        validate_transition(current_status, target_status)

        self._tasks.update_stage(
            task_id, current_stage=next_stage_id, status=target_status.value, revision=revision
        )
        event = WorkflowEvent.TASK_COMPLETED if next_stage_id is None else WorkflowEvent.STAGE_ADVANCED
        self._events.record(
            task_id=task_id,
            correlation_id=task.correlation_id,
            event_type=event,
            stage=current_stage.id,
            revision=revision,
        )
        return StageTransitionResult(
            task_id=task_id,
            from_stage=current_stage.id,
            to_stage=next_stage_id,
            event=event,
            revision=revision,
        )

    def current_stage(self, workflow: Workflow, task_id: str) -> WorkflowStage:
        task = self._tasks.get_task(task_id)
        if task.current_stage is None:
            raise ValueError(f"Task {task_id} has already completed; no current stage.")
        return workflow.get_stage(task.current_stage)

    def is_complete(self, workflow: Workflow, task_id: str) -> bool:
        return self._tasks.get_task(task_id).status == MessageStatus.DONE.value

    def handle_timeout(
        self, workflow: Workflow, task_id: str, current_stage: WorkflowStage
    ) -> StageTransitionResult:
        task = self._tasks.get_task(task_id)
        self._events.record(
            task_id=task_id,
            correlation_id=task.correlation_id,
            event_type=WorkflowEvent.TIMEOUT_OCCURRED,
            stage=current_stage.id,
            revision=task.revision,
        )
        # Sprint 2 keeps the retry-then-escalate distinction as a TODO for
        # the caller: this method records the timeout event; deciding
        # "first timeout -> retry, second -> escalate" requires timeout
        # counting per (task_id, stage_id), which no caller needs yet
        # since Sprint 2 has no real timeout-triggering scenario (all
        # dummy departments respond immediately, synchronously).
        raise NotImplementedError(
            "Timeout retry/escalation counting is not yet implemented — "
            "no Sprint 2 caller triggers this path yet."
        )
