"""
WorkflowOrchestrator.

Ties together the WorkflowEngine (decides WHAT), the CEORouter (decides
WHO/delivers), and the TaskManager/EventLog (persist state and history).

This is registered as a Router observer (see CEORouter.add_observer), so
it sees every message AFTER delivery without the Router or any Department
needing to know it exists. Departments remain completely unaware of
workflows, stages, or approvals — only the orchestrator (and, by
necessity, the CEO's Executive Board role) knows the workflow's shape.

Sprint 2 known simplification (see ARCHITECTURE_REVIEW.md item 3):
stages with `requires_approval` are auto-approved here rather than
waiting for a real approving department, since no dedicated approver
department (e.g. a CTO department) exists yet. The enforcement mechanism
itself (SqliteWorkflowEngine refusing to advance without a recorded
approval) is real; only the act of granting the approval is a stub.
"""

from __future__ import annotations

import uuid
from logging import Logger
from typing import Any

from app.ceo.router import CEORouter
from app.messaging.envelope import MessageEnvelope, MessageType, Priority, new_envelope
from app.workflow.event_log import EventLog
from app.workflow.schema import Workflow
from app.workflow.sqlite_engine import SqliteWorkflowEngine
from app.workflow.task_manager import TaskManager

# Message types that represent "this stage's work is done" from the
# perspective of the orchestrator driving the pipeline forward.
_ADVANCING_TYPES = frozenset(
    {MessageType.COMPLETION, MessageType.APPROVAL, MessageType.REJECTION}
)


class WorkflowOrchestrator:
    def __init__(
        self,
        workflow: Workflow,
        engine: SqliteWorkflowEngine,
        router: CEORouter,
        task_manager: TaskManager,
        event_log: EventLog,
        logger: Logger,
    ) -> None:
        self._workflow = workflow
        self._engine = engine
        self._router = router
        self._tasks = task_manager
        self._events = event_log
        self._logger = logger

    def start_task(self, payload: dict[str, Any]) -> str:
        """Begin a new task through this orchestrator's workflow. Returns
        the task_id. This is the Founder -> CEO entry point."""
        task_id = str(uuid.uuid4())
        correlation_id = task_id
        transition = self._engine.start(self._workflow, task_id, correlation_id, payload=payload)

        first_stage = self._workflow.get_stage(transition.to_stage)
        self._dispatch_assignment(
            task_id=task_id,
            correlation_id=correlation_id,
            stage_department=first_stage.department[0],
            revision=transition.revision,
            payload=payload,
        )
        self._logger.info(
            "Started task %s on workflow '%s' v%s, first stage '%s'",
            task_id,
            self._workflow.name,
            self._workflow.version,
            first_stage.id,
        )
        return task_id

    def on_message(self, message: MessageEnvelope) -> None:
        """Router observer callback. Ignores anything not addressed to
        'ceo' and anything that isn't a stage-advancing message type —
        those are just acks/status updates the orchestrator doesn't need."""
        if message.recipient.split(".", 1)[0] != "ceo":
            return
        if message.type not in _ADVANCING_TYPES:
            return

        try:
            task = self._tasks.get_task(message.task_id)
        except KeyError:
            self._logger.warning(
                "Received advancing message for unknown task_id=%s; ignoring.",
                message.task_id,
            )
            return

        if task.status == "done":
            return

        current_stage = self._workflow.get_stage(task.current_stage)

        if message.type is MessageType.REJECTION:
            transition = self._engine.advance(
                self._workflow, task.task_id, current_stage, approved=False, revision=task.revision
            )
            self._logger.info(
                "Task %s rejected at stage '%s' -> revision %s, back to stage '%s'",
                task.task_id,
                current_stage.id,
                transition.revision,
                transition.to_stage,
            )
            next_stage = self._workflow.get_stage(transition.to_stage)
            self._dispatch_assignment(
                task_id=task.task_id,
                correlation_id=task.correlation_id,
                stage_department=next_stage.department[0],
                revision=transition.revision,
                payload=task.payload,
            )
            return

        # COMPLETION or APPROVAL: both mean "grant approval if needed, then
        # try to advance."
        if message.type is MessageType.APPROVAL:
            role = message.payload.get("role", "unknown")
            self._engine.record_approval(task.task_id, current_stage.id, str(role))
        elif current_stage.requires_approval:
            # Genuinely enter NEEDS_REVIEW before granting anything, so the
            # task's status/event trail truthfully reflects "waiting on
            # review" rather than jumping straight from in_progress to
            # approved. The grant itself is still a Sprint 2 stub — see
            # ARCHITECTURE_REVIEW.md item 3.
            self._engine.request_review(self._workflow, task.task_id, current_stage)
            self._logger.warning(
                "AUTO-APPROVING stage '%s' (requires=%s) for task %s — "
                "Sprint 2 stub, no dedicated approver department exists yet. "
                "See ARCHITECTURE_REVIEW.md item 3.",
                current_stage.id,
                list(current_stage.requires_approval),
                task.task_id,
            )
            for role in current_stage.requires_approval:
                self._engine.record_approval(task.task_id, current_stage.id, role)

        transition = self._engine.advance(
            self._workflow, task.task_id, current_stage, approved=True, revision=task.revision
        )

        if transition.to_stage is None:
            self._logger.info(
                "Task %s completed workflow '%s' at stage '%s'.",
                task.task_id,
                self._workflow.name,
                current_stage.id,
            )
            return

        next_stage = self._workflow.get_stage(transition.to_stage)
        self._dispatch_assignment(
            task_id=task.task_id,
            correlation_id=task.correlation_id,
            stage_department=next_stage.department[0],
            revision=transition.revision,
            payload=task.payload,
        )

    def _dispatch_assignment(
        self,
        *,
        task_id: str,
        correlation_id: str,
        stage_department: str,
        revision: int,
        payload: dict[str, Any],
    ) -> None:
        assignment = new_envelope(
            sender="ceo.orchestrator",
            recipient=f"{stage_department}.default",
            type=MessageType.TASK_ASSIGNMENT,
            payload=payload,
            task_id=task_id,
            correlation_id=correlation_id,
            revision=revision,
            priority=Priority.NORMAL,
        )
        self._router.route(assignment)
