"""
Memory System data models.

Frozen dataclasses, consistent with every other record type in this
codebase (TaskRecord, EventRecord, LLMResponse, etc.) — immutable once
constructed, since these represent historical facts, not mutable
working state.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MemoryRecord:
    id: str
    task_id: str | None
    department: str
    summary: str
    importance: int
    tags: tuple[str, ...]
    created_at: str


@dataclass(frozen=True)
class DecisionRecord:
    id: str
    task_id: str | None
    department: str
    decision: str
    reason: str
    created_at: str


@dataclass(frozen=True)
class KnowledgeRecord:
    id: str
    topic: str
    content: str
    source: str | None
    created_at: str


@dataclass(frozen=True)
class TaskMemoryContext:
    """Everything remembered about one specific task: its own memories
    and the decisions made while working on it. Returned by
    MemoryRetriever.retrieve_for_task()."""

    task_id: str
    memories: tuple[MemoryRecord, ...]
    decisions: tuple[DecisionRecord, ...]
