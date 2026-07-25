"""
Department base class.

Per spec: every department exposes ONLY receive_message() and
send_message() publicly. All internal behavior is private (prefixed
with a single underscore) and departments never import one another —
they only ever talk to the CEO Router, which is injected here as a
callback rather than a direct reference to a Router object, so a
department cannot reach into the Router's internals either.

Sprint 1 scope (this is the complete, non-placeholder behavior for
that sprint — see SPRINT1_SUMMARY.md):
    - validate the incoming envelope
    - log receipt
    - emit a valid status_update back through the CEO Router

Sprint 2 addition: a TASK_ASSIGNMENT also gets a simulated COMPLETION
reply (see SPRINT2_SUMMARY.md).

Sprint 3 addition (this file, modified — see UPGRADE_GUIDE.md): two new
OPTIONAL constructor parameters, `llm_gateway` and `llm_capability`, both
defaulting to None. When absent (the default, and every Sprint 1/2 call
site), behavior is byte-for-byte identical to Sprint 2 — this is what
"backward compatible" means concretely here. When both are provided, the
TASK_ASSIGNMENT completion payload contains real generated text from the
LLM Gateway instead of the Sprint 2 placeholder note. Departments still
have zero knowledge of the workflow they're part of — they don't know
their stage id, approval requirements, or what comes next. That
knowledge belongs entirely to the WorkflowOrchestrator/WorkflowEngine.
"""

from __future__ import annotations

from abc import ABC
from logging import Logger
from typing import TYPE_CHECKING, Callable

from app.messaging.envelope import (
    MessageEnvelope,
    MessageStatus,
    MessageType,
    Priority,
    new_envelope,
)

if TYPE_CHECKING:
    from app.llm.gateway import LLMGateway

SendCallback = Callable[[MessageEnvelope], None]


class Department(ABC):
    """Base class for all departments (Research, Architecture, Development, QA, ...).

    `name` must match the department name used in workflow YAML files and
    agent registrations, e.g. "research", "architecture".
    """

    def __init__(
        self,
        name: str,
        logger: Logger,
        send_callback: SendCallback,
        llm_gateway: "LLMGateway | None" = None,
        llm_capability: str | None = None,
    ) -> None:
        self._name = name
        self._logger = logger
        self._send_callback = send_callback
        self._llm_gateway = llm_gateway
        self._llm_capability = llm_capability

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
                payload=self._build_completion_payload(message),
                task_id=message.task_id,
                correlation_id=message.correlation_id,
                revision=message.revision,
                priority=Priority.NORMAL,
                status=MessageStatus.DONE,
            )
            self.send_message(completion)

    def _build_completion_payload(self, message: MessageEnvelope) -> dict:
        """Sprint 2 default: a clearly-labeled simulated-work note.
        Sprint 3: if this department was configured with an LLM Gateway
        and capability, call it for real generated output instead. Any
        failure here falls back to the Sprint 2 placeholder rather than
        raising — the Gateway itself already has its own offline
        fallback, so reaching this except block means something odd
        happened even beyond that (e.g. a bug in the Gateway wiring);
        the pipeline should still complete rather than crash."""
        if self._llm_gateway is not None and self._llm_capability is not None:
            try:
                request_text = message.payload.get("request", str(message.payload))
                response = self._llm_gateway.generate(
                    capability=self._llm_capability,
                    department=self._name,
                    prompt=str(request_text),
                    task_id=message.task_id,
                    correlation_id=message.correlation_id,
                )
                return {
                    "completed_message_id": message.message_id,
                    "output": response.text,
                    "provider": response.provider,
                    "model": response.model,
                }
            except Exception as exc:  # noqa: BLE001 — last-resort guard, see docstring
                self._logger.error(
                    "Unexpected LLM Gateway failure for department '%s': %s",
                    self._name,
                    exc,
                )

        return {
            "completed_message_id": message.message_id,
            "note": "Sprint 2 simulated completion — no real work performed.",
        }
