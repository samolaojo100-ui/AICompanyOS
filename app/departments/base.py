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

Sprint 3 addition: two OPTIONAL constructor parameters, `llm_gateway`
and `llm_capability`, both defaulting to None. When absent, behavior is
byte-for-byte identical to Sprint 2.

Sprint 4 addition (this file, modified again — see UPGRADE_GUIDE.md):
three more OPTIONAL constructor parameters — `context_builder`,
`memory_store`, `summarizer` — all defaulting to None. When absent,
behavior is byte-for-byte identical to Sprint 3 (raw request text goes
straight to the Gateway, nothing gets saved to memory). When present:
    - `context_builder` assembles a full LLMContext (prior decisions,
      relevant memories) before the LLM call, instead of sending the
      Gateway a bare prompt string.
    - `memory_store` (+ optional `summarizer`) saves a memory and a
      decision record after a successful LLM completion.
Departments still have zero knowledge of the workflow they're part of —
they don't know their stage id, approval requirements, or what comes
next. That knowledge belongs entirely to the WorkflowOrchestrator.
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
    from app.memory.context_builder import ContextBuilder
    from app.memory.memory_store import MemoryStore
    from app.memory.summarizer import MemorySummarizer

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
        context_builder: "ContextBuilder | None" = None,
        memory_store: "MemoryStore | None" = None,
        summarizer: "MemorySummarizer | None" = None,
    ) -> None:
        self._name = name
        self._logger = logger
        self._send_callback = send_callback
        self._llm_gateway = llm_gateway
        self._llm_capability = llm_capability
        self._context_builder = context_builder
        self._memory_store = memory_store
        self._summarizer = summarizer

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
        Sprint 3: if configured with an LLM Gateway and capability, call
        it for real generated output instead. Sprint 4: if additionally
        configured with a context_builder, assemble full context (prior
        decisions + relevant memories) before the call rather than
        sending a bare prompt; if configured with a memory_store, save a
        memory + decision record after a successful call.

        Any failure anywhere in this path falls back to the Sprint 2
        placeholder rather than raising — the Gateway itself already has
        its own offline fallback, so reaching this except block means
        something odd happened even beyond that; the pipeline should
        still complete rather than crash."""
        if self._llm_gateway is not None and self._llm_capability is not None:
            try:
                request_text = str(message.payload.get("request", message.payload))
                prompt_text = request_text
                system_override = None

                if self._context_builder is not None:
                    context = self._context_builder.build(
                        task_id=message.task_id,
                        department=self._name,
                        current_task_text=request_text,
                    )
                    prompt_text = context.to_prompt()
                    system_override = context.to_system()

                response = self._llm_gateway.generate(
                    capability=self._llm_capability,
                    department=self._name,
                    prompt=prompt_text,
                    system=system_override,
                    task_id=message.task_id,
                    correlation_id=message.correlation_id,
                )

                self._save_memory_after_completion(message, response.text)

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

    def _save_memory_after_completion(self, message: MessageEnvelope, output_text: str) -> None:
        """Sprint 4: save a memory summary and a decision record for this
        department's own contribution. This does NOT require any
        workflow knowledge (no stage id, no approval requirements) —
        a department is simply recording what it produced, which is
        legitimate for it to know about its own work regardless of
        where that work sits in a larger pipeline. See
        ARCHITECTURE_REVIEW.md for why decision-saving lives here
        rather than only in the orchestrator."""
        if self._memory_store is None:
            return
        try:
            summary = output_text
            if self._summarizer is not None:
                summary = self._summarizer.summarize_task(
                    task_id=message.task_id, department=self._name, output_text=output_text
                )
            self._memory_store.save_memory(
                department=self._name,
                summary=summary,
                task_id=message.task_id,
                importance=3,
                tags=[self._llm_capability] if self._llm_capability else [],
            )
            self._memory_store.save_decision(
                department=self._name,
                decision=summary,
                reason=f"Completed {self._llm_capability} work for this stage.",
                task_id=message.task_id,
            )
        except Exception as exc:  # noqa: BLE001 — never let memory-saving break the pipeline
            self._logger.error(
                "Failed to save memory after completion for department '%s': %s",
                self._name,
                exc,
            )
