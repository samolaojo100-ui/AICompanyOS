import unittest

from app.messaging.envelope import (
    EnvelopeValidationError,
    MessageEnvelope,
    MessageStatus,
    MessageType,
    Priority,
    new_envelope,
)


class TestMessageEnvelope(unittest.TestCase):
    def test_new_envelope_generates_required_ids(self):
        msg = new_envelope(
            sender="research.default",
            recipient="ceo.default",
            type=MessageType.STATUS_UPDATE,
            payload={"foo": "bar"},
        )
        self.assertTrue(msg.message_id)
        self.assertTrue(msg.task_id)
        self.assertEqual(msg.correlation_id, msg.task_id)
        self.assertEqual(msg.revision, 1)
        self.assertEqual(msg.protocol_version, "1.0")

    def test_envelope_is_immutable(self):
        msg = new_envelope(
            sender="research.default",
            recipient="ceo.default",
            type=MessageType.STATUS_UPDATE,
            payload={"foo": "bar"},
        )
        with self.assertRaises(Exception):
            msg.status = MessageStatus.DONE  # type: ignore[misc]

    def test_payload_is_frozen(self):
        msg = new_envelope(
            sender="research.default",
            recipient="ceo.default",
            type=MessageType.STATUS_UPDATE,
            payload={"foo": "bar"},
        )
        with self.assertRaises(TypeError):
            msg.payload["foo"] = "changed"  # type: ignore[index]

    def test_missing_required_field_raises(self):
        with self.assertRaises(EnvelopeValidationError):
            MessageEnvelope(
                message_id="",
                correlation_id="c1",
                task_id="t1",
                revision=1,
                sender="research.default",
                recipient="ceo.default",
                type=MessageType.STATUS_UPDATE,
                priority=Priority.NORMAL,
                created_at="2026-01-01T00:00:00+00:00",
                payload={},
                status=MessageStatus.PENDING,
            )

    def test_sender_without_department_dot_raises(self):
        with self.assertRaises(EnvelopeValidationError):
            new_envelope(
                sender="research",  # missing ".role"
                recipient="ceo.default",
                type=MessageType.STATUS_UPDATE,
                payload={},
            )

    def test_round_trip_json_serialization(self):
        original = new_envelope(
            sender="research.default",
            recipient="ceo.default",
            type=MessageType.TASK_ASSIGNMENT,
            payload={"topic": "auth"},
            depends_on=("task-a", "task-b"),
            timeout_seconds=60,
        )
        restored = MessageEnvelope.from_json(original.to_json())
        self.assertEqual(original.to_dict(), restored.to_dict())

    def test_negative_timeout_raises(self):
        with self.assertRaises(EnvelopeValidationError):
            new_envelope(
                sender="research.default",
                recipient="ceo.default",
                type=MessageType.STATUS_UPDATE,
                payload={},
                timeout_seconds=-5,
            )


if __name__ == "__main__":
    unittest.main()
