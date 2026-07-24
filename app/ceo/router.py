"""
CEO Router — Document 06/07.

Sprint 1 scope: registration, envelope validation, destination resolution,
forwarding, and logging.

Sprint 2 addition: the Router gained two OPTIONAL collaborators —
a MessageBus (for persistence) and a list of observers (callables invoked
after every successful delivery). Both default to "off" so existing
Sprint 1 callers and tests are unaffected — the constructor signature is
backward compatible; nothing that worked before requires a change.

The Router still does not decide WHAT should happen (that's the Workflow
Engine's job) — observers are how the WorkflowOrchestrator watches message
traffic to drive execution, without the Router itself knowing anything
about workflows, stages, or approvals. This keeps Rule #11 intact:
departments are handed only a bound `send_message` callback into this
Router, never a reference to another department, and the Router remains
the sole component that knows about every department.
"""

from __future__ import annotations

from logging import Logger
from typing import Callable

from app.messaging.envelope import MessageEnvelope

Observer = Callable[[MessageEnvelope], None]


class RoutingError(RuntimeError):
    pass


class CEORouter:
    def __init__(
        self,
        logger: Logger,
        message_bus=None,  # noqa: ANN001 (avoids circular import; optional collaborator)
        observers: list[Observer] | None = None,
    ) -> None:
        self._logger = logger
        self._departments: dict[str, "Department"] = {}  # type: ignore[name-defined]
        self._message_bus = message_bus
        self._observers: list[Observer] = list(observers) if observers else []

    def register_department(self, department) -> None:  # noqa: ANN001 (avoids circular import)
        if department.name in self._departments:
            raise RoutingError(f"Department '{department.name}' is already registered.")
        self._departments[department.name] = department
        self._logger.info("Registered department: %s", department.name)

    def registered_departments(self) -> list[str]:
        return list(self._departments.keys())

    def add_observer(self, observer: Observer) -> None:
        """Register a callable invoked with every message AFTER it has
        been successfully delivered. Used by WorkflowOrchestrator; the
        Router does not know or care what an observer does with the
        message."""
        self._observers.append(observer)

    def _resolve_department_name(self, recipient: str) -> str:
        """Recipient is 'department.role' or bare 'department'; the
        Router only ever needs the department portion to find the handler."""
        return recipient.split(".", 1)[0]

    def route(self, message: MessageEnvelope) -> None:
        """Validate the envelope's destination and forward it. The envelope
        itself was already structurally validated at construction time
        (MessageEnvelope.__post_init__); here the Router validates that a
        real destination exists."""
        department_name = self._resolve_department_name(message.recipient)

        if department_name not in self._departments:
            self._logger.error(
                "Routing failed: no department registered for recipient '%s' "
                "(message_id=%s, task_id=%s)",
                message.recipient,
                message.message_id,
                message.task_id,
            )
            raise RoutingError(f"No department registered for recipient '{message.recipient}'.")

        self._logger.info(
            "Routing message %s (task=%s, revision=%s, type=%s) from %s to %s",
            message.message_id,
            message.task_id,
            message.revision,
            message.type.value,
            message.sender,
            message.recipient,
        )

        if self._message_bus is not None:
            self._message_bus.record(message)

        self._departments[department_name].receive_message(message)

        for observer in self._observers:
            observer(message)
