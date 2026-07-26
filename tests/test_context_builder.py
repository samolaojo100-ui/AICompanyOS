import sqlite3
import unittest

from app.database.migrator import run_migrations
from app.memory.context_builder import ContextBuilder, LLMContext
from app.memory.memory_store import MemoryStore
from app.memory.retrieval import KeywordMemoryRetriever


class TestLLMContext(unittest.TestCase):
    def test_to_system_includes_department_instructions_when_present(self):
        context = LLMContext(
            system_prompt="Base prompt",
            current_task="task",
            previous_decisions=(),
            relevant_memories=(),
            recent_conversation=(),
            department_instructions="Be terse.",
        )
        rendered = context.to_system()
        self.assertIn("Base prompt", rendered)
        self.assertIn("Be terse.", rendered)

    def test_to_system_omits_instructions_section_when_empty(self):
        context = LLMContext(
            system_prompt="Base prompt",
            current_task="task",
            previous_decisions=(),
            relevant_memories=(),
            recent_conversation=(),
            department_instructions="",
        )
        self.assertEqual(context.to_system(), "Base prompt")

    def test_to_prompt_includes_all_present_sections(self):
        context = LLMContext(
            system_prompt="sys",
            current_task="build login",
            previous_decisions=("use Authlib",),
            relevant_memories=("found OAuth libs",),
            recent_conversation=("hello",),
            department_instructions="",
        )
        rendered = context.to_prompt()
        self.assertIn("build login", rendered)
        self.assertIn("use Authlib", rendered)
        self.assertIn("found OAuth libs", rendered)
        self.assertIn("hello", rendered)

    def test_to_prompt_omits_empty_sections(self):
        context = LLMContext(
            system_prompt="sys",
            current_task="task",
            previous_decisions=(),
            relevant_memories=(),
            recent_conversation=(),
            department_instructions="",
        )
        rendered = context.to_prompt()
        self.assertNotIn("Previous decisions", rendered)
        self.assertNotIn("Relevant memories", rendered)
        self.assertNotIn("Recent conversation", rendered)


class TestContextBuilder(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        run_migrations(self.conn, "app/database/migrations")
        self.store = MemoryStore(self.conn)
        self.retriever = KeywordMemoryRetriever(self.store)

    def test_build_pulls_prior_decisions_for_same_task(self):
        self.store.save_decision(
            department="architecture", decision="use Authlib", reason="best", task_id="t1"
        )
        builder = ContextBuilder(self.retriever)
        context = builder.build(task_id="t1", department="development", current_task_text="implement login")
        self.assertIn("use Authlib", context.previous_decisions)

    def test_build_pulls_relevant_memories_via_keyword_match(self):
        self.store.save_memory(department="research", summary="OAuth libraries: Authlib, oauthlib")
        builder = ContextBuilder(self.retriever)
        context = builder.build(task_id="t1", department="development", current_task_text="OAuth login flow")
        self.assertTrue(any("OAuth" in m for m in context.relevant_memories))

    def test_build_applies_department_specific_instructions(self):
        builder = ContextBuilder(self.retriever, department_instructions={"qa": "Be thorough."})
        context = builder.build(task_id="t1", department="qa", current_task_text="test the login")
        self.assertEqual(context.department_instructions, "Be thorough.")

    def test_build_uses_empty_instructions_for_unlisted_department(self):
        builder = ContextBuilder(self.retriever, department_instructions={"qa": "Be thorough."})
        context = builder.build(task_id="t1", department="research", current_task_text="find libs")
        self.assertEqual(context.department_instructions, "")


if __name__ == "__main__":
    unittest.main()
