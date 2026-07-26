import sqlite3
import unittest

from app.database.migrator import run_migrations
from app.memory.memory_store import MemoryStore
from app.memory.retrieval import KeywordMemoryRetriever, MemoryRetrieverInterface


class TestMemoryRetrieverInterface(unittest.TestCase):
    def test_cannot_instantiate_abstract_interface_directly(self):
        with self.assertRaises(TypeError):
            MemoryRetrieverInterface()  # type: ignore[abstract]

    def test_incomplete_subclass_cannot_be_instantiated(self):
        class Incomplete(MemoryRetrieverInterface):
            def retrieve_for_task(self, task_id):
                raise NotImplementedError
            # Missing the other three abstract methods.

        with self.assertRaises(TypeError):
            Incomplete()  # type: ignore[abstract]


class TestKeywordMemoryRetriever(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")
        self.store = MemoryStore(self.conn)
        self.retriever = KeywordMemoryRetriever(self.store)

    def test_retrieve_for_task_combines_memories_and_decisions(self):
        self.store.save_memory(department="research", summary="found libs", task_id="t1")
        self.store.save_decision(
            department="architecture", decision="use Authlib", reason="best", task_id="t1"
        )
        context = self.retriever.retrieve_for_task("t1")
        self.assertEqual(context.task_id, "t1")
        self.assertEqual(len(context.memories), 1)
        self.assertEqual(len(context.decisions), 1)

    def test_retrieve_for_task_empty_when_nothing_recorded(self):
        context = self.retriever.retrieve_for_task("nonexistent")
        self.assertEqual(context.memories, ())
        self.assertEqual(context.decisions, ())

    def test_retrieve_recent_respects_limit(self):
        for i in range(5):
            self.store.save_memory(department="research", summary=f"memory {i}")
        results = self.retriever.retrieve_recent(limit=2)
        self.assertEqual(len(results), 2)

    def test_retrieve_by_department_filters_correctly(self):
        self.store.save_memory(department="research", summary="r")
        self.store.save_memory(department="qa", summary="q")
        results = self.retriever.retrieve_by_department("qa")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].department, "qa")

    def test_retrieve_related_uses_keyword_search(self):
        self.store.save_memory(department="research", summary="OAuth libraries comparison")
        self.store.save_memory(department="research", summary="completely unrelated")
        results = self.retriever.retrieve_related("OAuth")
        self.assertEqual(len(results), 1)


if __name__ == "__main__":
    unittest.main()
