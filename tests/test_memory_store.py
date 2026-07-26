import sqlite3
import unittest

from app.database.migrator import run_migrations
from app.memory.memory_store import MemoryStore


class TestMemoryStore(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")
        self.store = MemoryStore(self.conn)

    # ---- memories ----

    def test_save_and_get_memory(self):
        saved = self.store.save_memory(
            department="research", summary="Found OAuth libraries", task_id="t1",
            importance=4, tags=["oauth"],
        )
        fetched = self.store.get_memory(saved.id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.summary, "Found OAuth libraries")
        self.assertEqual(fetched.importance, 4)
        self.assertEqual(fetched.tags, ("oauth",))

    def test_get_memory_returns_none_when_missing(self):
        self.assertIsNone(self.store.get_memory("nonexistent"))

    def test_list_recent_orders_newest_first(self):
        self.store.save_memory(department="research", summary="first")
        self.store.save_memory(department="research", summary="second")
        recent = self.store.list_recent(limit=10)
        self.assertEqual(recent[0].summary, "second")
        self.assertEqual(recent[1].summary, "first")

    def test_list_recent_filters_by_department(self):
        self.store.save_memory(department="research", summary="r1")
        self.store.save_memory(department="qa", summary="q1")
        research_only = self.store.list_recent(department="research", limit=10)
        self.assertEqual(len(research_only), 1)
        self.assertEqual(research_only[0].department, "research")

    def test_delete_memory(self):
        saved = self.store.save_memory(department="research", summary="temp")
        self.assertTrue(self.store.delete_memory(saved.id))
        self.assertIsNone(self.store.get_memory(saved.id))

    def test_delete_nonexistent_memory_returns_false(self):
        self.assertFalse(self.store.delete_memory("nonexistent"))

    def test_search_memories_matches_summary(self):
        self.store.save_memory(department="research", summary="Best OAuth library is Authlib")
        self.store.save_memory(department="research", summary="Unrelated topic entirely")
        results = self.store.search_memories("OAuth")
        self.assertEqual(len(results), 1)
        self.assertIn("OAuth", results[0].summary)

    def test_search_memories_matches_tags(self):
        self.store.save_memory(department="research", summary="something", tags=["security"])
        results = self.store.search_memories("security")
        self.assertEqual(len(results), 1)

    def test_search_memories_orders_by_importance(self):
        self.store.save_memory(department="research", summary="oauth low", importance=1)
        self.store.save_memory(department="research", summary="oauth high", importance=5)
        results = self.store.search_memories("oauth")
        self.assertEqual(results[0].summary, "oauth high")

    def test_get_memories_for_task(self):
        self.store.save_memory(department="research", summary="a", task_id="t1")
        self.store.save_memory(department="qa", summary="b", task_id="t1")
        self.store.save_memory(department="research", summary="c", task_id="t2")
        results = self.store.get_memories_for_task("t1")
        self.assertEqual(len(results), 2)

    # ---- decisions ----

    def test_save_decision(self):
        decision = self.store.save_decision(
            department="architecture", decision="Use Authlib", reason="best support", task_id="t1"
        )
        self.assertEqual(decision.decision, "Use Authlib")
        fetched = self.store.get_decisions_for_task("t1")
        self.assertEqual(len(fetched), 1)
        self.assertEqual(fetched[0].reason, "best support")

    def test_get_decisions_for_task_empty_when_none(self):
        self.assertEqual(self.store.get_decisions_for_task("nonexistent"), [])

    # ---- knowledge ----

    def test_save_and_get_knowledge(self):
        self.store.save_knowledge(topic="oauth", content="OAuth2 is delegated auth", source="research")
        results = self.store.get_knowledge("oauth")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].content, "OAuth2 is delegated auth")

    def test_get_knowledge_empty_for_unknown_topic(self):
        self.assertEqual(self.store.get_knowledge("nonexistent"), [])


if __name__ == "__main__":
    unittest.main()
