"""
Task State Machine.

Validates that a task's status only ever moves along legal edges. Reuses
`MessageStatus` (Document 06's protocol vocabulary) rather than inventing
a parallel task-status enum — a task's lifecycle status and a message's
status are the same concept applied to different objects, and Document
06 already froze that vocabulary.

Scope: only the states Sprint 2 actually exercises are wired into the
graph (IN_PROGRESS, NEEDS_REVIEW, DONE). BLOCKED, ESCALATED, and FAILED
are reserved for when timeout/escalation handling is implemented
(app/workflow/engine.py:WorkflowEngine.handle_timeout is still
NotImplemented) — adding edges for states nothing produces yet would be
speculative, not validated.

This lives here rather than in TaskManager because TaskManager is pure
persistence (see its own docstring); lifecycle *rules* belong with the
Workflow Engine, same as quality-gate enforcement already does.
"""

from __future__ import annotations

from app.messaging.envelope import MessageStatus

ALLOWED_TRANSITIONS: dict[MessageStatus, frozenset[MessageStatus]] = {
    MessageStatus.IN_PROGRESS: frozenset(
        {MessageStatus.IN_PROGRESS, MessageStatus.NEEDS_REVIEW, MessageStatus.DONE}
    ),
    MessageStatus.NEEDS_REVIEW: frozenset({MessageStatus.IN_PROGRESS, MessageStatus.DONE}),
    MessageStatus.DONE: frozenset(),
}


class IllegalTaskTransitionError(RuntimeError):
    pass


def validate_transition(current: MessageStatus, target: MessageStatus) -> None:
    """Raise IllegalTaskTransitionError if moving a task from `current`
    to `target` is not a defined edge in the graph above."""
    allowed = ALLOWED_TRANSITIONS.get(current)
    if allowed is None:
        raise IllegalTaskTransitionError(
            f"'{current.value}' is not a recognized task lifecycle state "
            f"in this state machine (no outgoing edges defined)."
        )
    if target not in allowed:
        raise IllegalTaskTransitionError(
            f"Illegal task transition: '{current.value}' -> '{target.value}'. "
            f"Allowed from '{current.value}': {sorted(s.value for s in allowed)}"
        )
