"""
Message Envelope — Document 06 (Communication Protocol), Layer 1: Transport.

The envelope is the single, immutable unit of communication between the
CEO Router and every department. Departments never construct or mutate an
envelope directly outside of this module's factory function; the Router is
the only component permitted to create new envelopes (e.g. rejections,
escalations) on a department's behalf, and it does so by producing a NEW
envelope rather than mutating an existing one.

Design notes:
- Frozen dataclass -> the envelope is immutable after construction, per spec.
- `payload` and `depends_on` are stored as immutable structures
  (MappingProxyType / tuple) so nothing can reach in and mutate an
  already-created envelope through a mutable container reference.
- Validation happens in __post_init__ so an invalid envelope can never
  exist in memory. This is what "the Router validates envelopes" depends on.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping

PROTOCOL_VERSION = "1.0"


class MessageType(str, Enum):
    TASK_ASSIGNMENT = "task_assignment"
    STATUS_UPDATE = "status_update"
    REVIEW_REQUEST = "review_request"
    APPROVAL = "approval"
    REJECTION = "rejection"
    ESCALATION = "escalation"
    QUESTION = "question"
    COMPLETION = "completion"


class Priority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class MessageStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ESCALATED = "escalated"
    DONE = "done"
    FAILED = "failed"


class EnvelopeValidationError(ValueError):
    """Raised when a Message Envelope fails validation at construction time."""


def _freeze(value: Any) -> Any:
    """Recursively convert dicts/lists into immutable Mapping/tuple structures."""
    if isinstance(value, Mapping):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    return value


def _unfreeze(value: Any) -> Any:
    """Inverse of _freeze, for JSON serialization."""
    if isinstance(value, MappingProxyType):
        return {k: _unfreeze(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_unfreeze(v) for v in value]
    return value


@dataclass(frozen=True)
class MessageEnvelope:
    message_id: str
    correlation_id: str
    task_id: str
    revision: int
    sender: str
    recipient: str
    type: MessageType
    priority: Priority
    created_at: str
    payload: Mapping[str, Any]
    status: MessageStatus
    depends_on: tuple[str, ...] = field(default_factory=tuple)
    timeout_seconds: int | None = None
    protocol_version: str = PROTOCOL_VERSION

    def __post_init__(self) -> None:
        errors: list[str] = []

        if not self.message_id:
            errors.append("message_id is required")
        if not self.correlation_id:
            errors.append("correlation_id is required")
        if not self.task_id:
            errors.append("task_id is required")
        if not isinstance(self.revision, int) or self.revision < 1:
            errors.append("revision must be an integer >= 1")
        if not self.sender or "." not in self.sender:
            errors.append("sender must be a non-empty 'department.role' string")
        if not self.recipient or "." not in self.recipient:
            errors.append("recipient must be a non-empty 'department.role' string")
        if not isinstance(self.type, MessageType):
            errors.append("type must be a MessageType")
        if not isinstance(self.priority, Priority):
            errors.append("priority must be a Priority")
        if not isinstance(self.status, MessageStatus):
            errors.append("status must be a MessageStatus")
        if self.timeout_seconds is not None and self.timeout_seconds <= 0:
            errors.append("timeout_seconds must be positive when provided")
        try:
            datetime.fromisoformat(self.created_at)
        except (TypeError, ValueError):
            errors.append("created_at must be an ISO 8601 timestamp string")

        if errors:
            raise EnvelopeValidationError(
                f"Invalid MessageEnvelope: {'; '.join(errors)}"
            )

        # Freeze mutable inputs so the envelope is truly immutable end-to-end.
        object.__setattr__(self, "payload", _freeze(dict(self.payload)))
        object.__setattr__(self, "depends_on", tuple(self.depends_on))

    def to_dict(self) -> dict[str, Any]:
        return {
            "message_id": self.message_id,
            "correlation_id": self.correlation_id,
            "task_id": self.task_id,
            "revision": self.revision,
            "protocol_version": self.protocol_version,
            "sender": self.sender,
            "recipient": self.recipient,
            "type": self.type.value,
            "priority": self.priority.value,
            "created_at": self.created_at,
            "depends_on": list(self.depends_on),
            "payload": _unfreeze(self.payload),
            "status": self.status.value,
            "timeout_seconds": self.timeout_seconds,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "MessageEnvelope":
        return cls(
            message_id=data["message_id"],
            correlation_id=data["correlation_id"],
            task_id=data["task_id"],
            revision=int(data["revision"]),
            sender=data["sender"],
            recipient=data["recipient"],
            type=MessageType(data["type"]),
            priority=Priority(data["priority"]),
            created_at=data["created_at"],
            payload=data.get("payload", {}),
            status=MessageStatus(data["status"]),
            depends_on=tuple(data.get("depends_on", [])),
            timeout_seconds=data.get("timeout_seconds"),
            protocol_version=data.get("protocol_version", PROTOCOL_VERSION),
        )

    @classmethod
    def from_json(cls, raw: str) -> "MessageEnvelope":
        return cls.from_dict(json.loads(raw))


def new_envelope(
    *,
    sender: str,
    recipient: str,
    type: MessageType,
    payload: Mapping[str, Any],
    task_id: str | None = None,
    correlation_id: str | None = None,
    revision: int = 1,
    priority: Priority = Priority.NORMAL,
    status: MessageStatus = MessageStatus.PENDING,
    depends_on: tuple[str, ...] = (),
    timeout_seconds: int | None = None,
) -> MessageEnvelope:
    """
    Factory for creating a new envelope. Generates message_id/task_id/
    correlation_id/created_at automatically when not supplied, so callers
    (departments, the Router) never hand-roll IDs or timestamps themselves.
    """
    resolved_task_id = task_id or str(uuid.uuid4())
    resolved_correlation_id = correlation_id or resolved_task_id
    return MessageEnvelope(
        message_id=str(uuid.uuid4()),
        correlation_id=resolved_correlation_id,
        task_id=resolved_task_id,
        revision=revision,
        sender=sender,
        recipient=recipient,
        type=type,
        priority=priority,
        created_at=datetime.now(timezone.utc).isoformat(),
        payload=payload,
        status=status,
        depends_on=depends_on,
        timeout_seconds=timeout_seconds,
    )
