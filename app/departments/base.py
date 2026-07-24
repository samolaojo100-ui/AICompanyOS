"""
Department base class.

Per spec: every department exposes ONLY receive_message() and
send_message() publicly. All internal behavior is private (prefixed
with a single underscore) and departments never import one another —
they only ever talk to the CEO Router, which is injected here as a
callback rather than a direct reference to a Router object, so a
department cannot reach into the Router's internals either.

Sprint 1 scope (this is the complete, non-placeholder behavior for
this sprint — see SPRINT1_SUMMARY.md):
    - validate the incoming envelope
    - log receipt
    - emit a valid status_update back through the CEO Router
No business-specific logic exists yet; that begins in Sprint 3.
"""

from __future__ import annotations

from abc import ABC
from logging import Logger
from typing import Callable

from app.messaging.envelope import (
    MessageEnvelope,
    MessageStatus,
    MessageType,
    Priority,
    new_envelope,
)

SendCallback = Callable[[MessageEnvelope], None]


class Department(ABC):
    """Base class for all departments (Research, Architecture, Development, QA, ...).

    `name` must match the department name used in workflow YAML files and
    agent registrations, e.g. "research", "architecture".
    """

    def __init__(self, name: str, logger: Logger, send_callback: SendCallback) -> None:
        self._name = name
        self._logger = logger
        self._send_callback = send_callback

    @property
    def name(self) -> str:
        return self._name

    def receive_message(self, message: MessageEnvelope) -> None:
        """Public entrypoint. The Router calls this to deliver a message.
        Validation already happened at envelope construction time
        (MessageEnvelope.__post_init__); here we additionally confirm the
        message was actually addressed to this department."""
        expected_prefix = f"{self._name}."
        if not message.recipient.startswith(expected_prefix) and message.recipient != self._name:
            raise ValueError(
                f"Department '{self._name}' received a message addressed to "
                f"'{message.recipient}'."
            )

        self._logger.info(
            "Received message %s (task=%s, revision=%s, type=%s) from %s",
            message.message_id,
            message.task_id,
            message.revision,
            message.type.value,
            message.sender,
        )

        self._handle(message)

    def send_message(self, message: MessageEnvelope) -> None:
        """Public entrypoint for a department to hand an outgoing message
        to the CEO Router. Departments never call another department's
        receive_message() directly."""
        self._logger.info(
            "Sending message %s (task=%s, revision=%s, type=%s) to %s",
            message.message_id,
            message.task_id,
            message.revision,
            message.type.value,
            message.recipient,
        )
        self._send_callback(message)

    # Message types that warrant an acknowledgement reply. STATUS_UPDATE is
    # deliberately excluded: acknowledging a status_update with another
    # status_update would create an infinite reply loop between two
    # departments. A department only acknowledges messages that represent
    # an actionable request directed at it.
    _ACKNOWLEDGEABLE_TYPES = frozenset(
        {
            MessageType.TASK_ASSIGNMENT,
            MessageType.REVIEW_REQUEST,
            MessageType.QUESTION,
            MessageType.ESCALATION,
        }
    )

    def _handle(self, message: MessageEnvelope) -> None:
        """Sprint 1 default behavior: acknowledge actionable messages with
        a status_update. Subclasses may override to customize the payload,
        but must not add business logic in this sprint. Non-actionable
        messages (status updates, approvals, rejections, completions) are
        logged only — replying to those would create reply loops.

        Sprint 2 addition: a TASK_ASSIGNMENT additionally gets a simulated
        COMPLETION reply, standing in for "this department did its stage's
        work." This department has zero knowledge of the workflow it's
        part of — it doesn't know its stage id, whether approval is
        required, or what comes next. That knowledge belongs entirely to
        the WorkflowOrchestrator/WorkflowEngine, which is what "departments
        never know the whole picture" (Document 07) means in practice.
        """
        if message.type not in self._ACKNOWLEDGEABLE_TYPES:
            return

        reply = new_envelope(
            sender=f"{self._name}.default",
            recipient=message.sender,
            type=MessageType.STATUS_UPDATE,
            payload={"acknowledged_message_id": message.message_id},
            task_id=message.task_id,
            correlation_id=message.correlation_id,
            revision=message.revision,
            priority=Priority.NORMAL,
            status=MessageStatus.IN_PROGRESS,
        )
        self.send_message(reply)

        if message.type is MessageType.TASK_ASSIGNMENT:
            completion = new_envelope(
                sender=f"{self._name}.default",
                recipient=message.sender,
                type=MessageType.COMPLETION,
                payload={
                    "completed_message_id": message.message_id,
                    "note": "Sprint 2 simulated completion — no real work performed.",
                },
                task_id=message.task_id,
                correlation_id=message.correlation_id,
                revision=message.revision,
                priority=Priority.NORMAL,
                status=MessageStatus.DONE,
            )
            self.send_message(completion)
