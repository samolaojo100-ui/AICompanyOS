"""
MemoryRetriever.

Same pattern as app/workflow/engine.py:WorkflowEngine — an ABC freezing
the contract, with one concrete implementation today. Departments and
ContextBuilder depend only on MemoryRetrieverInterface, never on
KeywordMemoryRetriever directly, so a future
`VectorMemoryRetriever(MemoryRetrieverInterface)` (backed by an
embeddings table + cosine similarity, or an external vector DB) is a
drop-in replacement — no caller code changes, only which retriever gets
constructed in main.py.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.memory.memory_store import MemoryStore
from app.memory.models import MemoryRecord, TaskMemoryContext


class MemoryRetrieverInterface(ABC):
    @abstractmethod
    def retrieve_for_task(self, task_id: str) -> TaskMemoryContext:
        """All memories and decisions recorded against one specific task."""
        raise NotImplementedError

    @abstractmethod
    def retrieve_recent(self, *, department: str | None = None, limit: int = 10) -> list[MemoryRecord]:
        """Most recent memories, optionally filtered by department."""
        raise NotImplementedError

    @abstractmethod
    def retrieve_by_department(self, department: str, *, limit: int = 10) -> list[MemoryRecord]:
        """Most recent memories for one specific department."""
        raise NotImplementedError

    @abstractmethod
    def retrieve_related(self, query: str, *, limit: int = 5) -> list[MemoryRecord]:
        """Memories relevant to `query`. Sprint 4: SQL LIKE keyword
        matching. Future: this is the method a vector-search
        implementation replaces — same signature, same return type,
        different matching strategy underneath."""
        raise NotImplementedError


class KeywordMemoryRetriever(MemoryRetrieverInterface):
    """Sprint 4's only concrete retriever. Backed entirely by
    MemoryStore's existing SQL LIKE-based search_memories() — no new
    database access patterns introduced here."""

    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def retrieve_for_task(self, task_id: str) -> TaskMemoryContext:
        memories = tuple(self._store.get_memories_for_task(task_id))
        decisions = tuple(self._store.get_decisions_for_task(task_id))
        return TaskMemoryContext(task_id=task_id, memories=memories, decisions=decisions)

    def retrieve_recent(self, *, department: str | None = None, limit: int = 10) -> list[MemoryRecord]:
        return self._store.list_recent(department=department, limit=limit)

    def retrieve_by_department(self, department: str, *, limit: int = 10) -> list[MemoryRecord]:
        return self._store.list_recent(department=department, limit=limit)

    def retrieve_related(self, query: str, *, limit: int = 5) -> list[MemoryRecord]:
        return self._store.search_memories(query, limit=limit)
