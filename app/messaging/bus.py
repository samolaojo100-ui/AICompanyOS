"""
Message Bus.

Persists every Message Envelope to the `messages` table. This is
deliberately NOT a replacement for the CEO Router's delivery logic — the
Router still decides destination and calls department.receive_message()
directly (in-process, per the Modular Monolith decision). The Bus's job
is durability: every message that ever moved through the system is
recorded, which is what makes correlation_id tracing and message-level
debugging possible later.

Kept as a separate component (rather than folded into the Router) so that
swapping the transport later (Document 06's migration path — Redis,
RabbitMQ, NATS) means replacing this module without touching the Router's
routing/observer logic.
"""

from __future__ import annotations

import sqlite3

from app.messaging.envelope import MessageEnvelope


class MessageBus:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def record(self, message: MessageEnvelope) -> None:
        data = message.to_dict()
        self._conn.execute(
            """
            INSERT INTO messages
                (message_id, correlation_id, task_id, revision, protocol_version,
                 sender, recipient, type, priority, status, depends_on, payload,
                 timeout_seconds, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["message_id"],
                data["correlation_id"],
                data["task_id"],
                data["revision"],
                data["protocol_version"],
                data["sender"],
                data["recipient"],
                data["type"],
                data["priority"],
                data["status"],
                _json_or_none(data["depends_on"]),
                _json_or_none(data["payload"]),
                data["timeout_seconds"],
                data["created_at"],
            ),
        )
        self._conn.commit()

    def for_task(self, task_id: str) -> list[MessageEnvelope]:
        rows = self._conn.execute(
            """
            SELECT message_id, correlation_id, task_id, revision, protocol_version,
                   sender, recipient, type, priority, status, depends_on, payload,
                   timeout_seconds, created_at
            FROM messages WHERE task_id = ? ORDER BY created_at ASC
            """,
            (task_id,),
        ).fetchall()
        return [_row_to_envelope(row) for row in rows]


def _json_or_none(value: object) -> str | None:
    import json

    return json.dumps(value) if value is not None else None


def _row_to_envelope(row: sqlite3.Row | tuple) -> MessageEnvelope:
    import json

    (
        message_id,
        correlation_id,
        task_id,
        revision,
        protocol_version,
        sender,
        recipient,
        type_,
        priority,
        status,
        depends_on,
        payload,
        timeout_seconds,
        created_at,
    ) = row
    return MessageEnvelope.from_dict(
        {
            "message_id": message_id,
            "correlation_id": correlation_id,
            "task_id": task_id,
            "revision": revision,
            "protocol_version": protocol_version,
            "sender": sender,
            "recipient": recipient,
            "type": type_,
            "priority": priority,
            "status": status,
            "depends_on": json.loads(depends_on) if depends_on else [],
            "payload": json.loads(payload) if payload else {},
            "timeout_seconds": timeout_seconds,
            "created_at": created_at,
        }
    )
