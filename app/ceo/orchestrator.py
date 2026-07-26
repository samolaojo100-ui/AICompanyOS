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
Sprint 4 addition: three OPTIONAL constructor parameters —
`memory_store`, `memory_retriever`, `summarizer` — all defaulting to
None. When absent, behavior is byte-for-byte identical to Sprint 3.
When present: retrieves recent memories for the first stage's
department before dispatch (audit/visibility — see
ARCHITECTURE_REVIEW.md for why this is deliberately lightweight rather
than duplicating each department's own context_builder retrieval), and
saves a task-level memory summary once the whole workflow reaches Done.
"""

from __future__ import annotations

import uuid
from logging import Logger
from typing import TYPE_CHECKING, Any

from app.ceo.router import CEORouter
from app.messaging.envelope import MessageEnvelope, MessageType, Priority, new_envelope
from app.workflow.event_log import EventLog
from app.workflow.schema import Workflow
from app.workflow.sqlite_engine import SqliteWorkflowEngine
from app.workflow.task_manager import TaskManager

if TYPE_CHECKING:
    from app.memory.memory_store import MemoryStore
    from app.memory.retrieval import MemoryRetrieverInterface
    from app.memory.summarizer import MemorySummarizer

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
        memory_store: "MemoryStore | None" = None,
        memory_retriever: "MemoryRetrieverInterface | None" = None,
        summarizer: "MemorySummarizer | None" = None,
    ) -> None:
        self._workflow = workflow
        self._engine = engine
        self._router = router
        self._tasks = task_manager
        self._events = event_log
        self._logger = logger
        self._memory_store = memory_store
        self._memory_retriever = memory_retriever
        self._summarizer = summarizer

    def start_task(self, payload: dict[str, Any]) -> str:
        """Begin a new task through this orchestrator's workflow. Returns
        the task_id. This is the Founder -> CEO entry point."""
        task_id = str(uuid.uuid4())
        correlation_id = task_id
        transition = self._engine.start(self._workflow, task_id, correlation_id, payload=payload)

        first_stage = self._workflow.get_stage(transition.to_stage)
        self._retrieve_memory_before_dispatch(first_stage.department[0])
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
            self._save_memory_after_task_completion(task.task_id)
            return

        next_stage = self._workflow.get_stage(transition.to_stage)
        self._dispatch_assignment(
            task_id=task.task_id,
            correlation_id=task.correlation_id,
            stage_department=next_stage.department[0],
            revision=transition.revision,
            payload=task.payload,
        )

    def _retrieve_memory_before_dispatch(self, department: str) -> None:
        """Sprint 4 CEO integration: retrieve recent memories for the
        department about to receive a stage's TASK_ASSIGNMENT. This is
        deliberately lightweight — audit/visibility logging, not prompt
        injection — because prompt-level retrieval already happens once,
        per department, via ContextBuilder (see
        app/memory/context_builder.py). Doing it again here with
        different intent avoids two components disagreeing about what
        "relevant context" means for the same LLM call. See
        ARCHITECTURE_REVIEW.md."""
        if self._memory_retriever is None:
            return
        try:
            recent = self._memory_retriever.retrieve_by_department(department, limit=3)
            self._logger.info(
                "Retrieved %d prior memories for department '%s' before dispatch.",
                len(recent),
                department,
            )
        except Exception as exc:  # noqa: BLE001 — never block dispatch over this
            self._logger.error(
                "Memory retrieval before dispatch failed for department '%s': %s",
                department,
                exc,
            )

    def _save_memory_after_task_completion(self, task_id: str) -> None:
        """Sprint 4 CEO integration: once the entire workflow reaches
        Done, save one task-level memory (department="ceo") summarizing
        the whole run. Distinct from each department's own per-stage
        memory (saved in Department._save_memory_after_completion) —
        this is company-wide knowledge about the task as a whole, not
        any one department's contribution to it."""
        if self._memory_store is None:
            return
        try:
            task = self._tasks.get_task(task_id)
            request_text = str(task.payload.get("request", task.payload))
            summary_source = f"Task completed via workflow '{self._workflow.name}': {request_text}"
            summary = summary_source
            if self._summarizer is not None:
                summary = self._summarizer.summarize_output(summary_source)
            self._memory_store.save_memory(
                department="ceo",
                summary=summary,
                task_id=task_id,
                importance=4,
                tags=["task_completed", self._workflow.name],
            )
        except Exception as exc:  # noqa: BLE001 — never fail task completion over this
            self._logger.error(
                "Failed to save task-completion memory for task %s: %s", task_id, exc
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
