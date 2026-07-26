# Sprint 4 Summary — AI Company OS

Goal: a complete Memory System — every department remembers previous
work, retrieves relevant context before reasoning, and saves new
knowledge after completing tasks. **Achieved** — see verification below.

One correction up front: the Sprint 4 brief described the existing
architecture as already including a FastAPI API and a Git repository.
Neither exists in this codebase — it's a plain Python package with
`main.py` as the entrypoint, no web framework, no git history in this
build environment. Flagging this once rather than silently building
against an assumption that isn't true; it didn't block anything below.

## What was implemented

| Deliverable | Location |
|---|---|
| Data models | `app/memory/models.py` — `MemoryRecord`, `DecisionRecord`, `KnowledgeRecord`, `TaskMemoryContext` |
| MemoryStore | `app/memory/memory_store.py` — all 7 spec'd methods (`save_memory`, `get_memory`, `list_recent`, `delete_memory`, `save_decision`, `search_memories`, `save_knowledge`) plus small helpers (`get_memories_for_task`, `get_decisions_for_task`, `get_knowledge`) needed by retrieval/context building |
| MemoryRetriever | `app/memory/retrieval.py` — `MemoryRetrieverInterface` ABC + `KeywordMemoryRetriever`, all 4 spec'd methods |
| MemorySummarizer | `app/memory/summarizer.py` — uses the LLM Gateway (capability `"summarization"`) when available, deterministic truncation fallback otherwise |
| ContextBuilder | `app/memory/context_builder.py` — assembles system prompt, current task, previous decisions, relevant memories, recent conversation, department instructions into one `LLMContext` |
| Migration | `app/database/migrations/0004_memory.sql` — `memories`, `decisions`, `knowledge` tables, exactly the columns specified |
| Tests | 39 new tests across `test_memory_store.py`, `test_memory_retrieval.py`, `test_context_builder.py`, `test_department_memory.py`, `test_memory_integration.py` — 119/119 total passing |

## Modified files (additive only — see `UPGRADE_GUIDE.md` for the full diff)

- `app/departments/base.py` — three new optional constructor params
  (`context_builder`, `memory_store`, `summarizer`); new
  `_save_memory_after_completion()` method.
- `app/departments/research.py` / `architecture.py` / `development.py` /
  `qa.py` — forward the three new optional params to the base class.
- `app/ceo/orchestrator.py` — three new optional constructor params
  (`memory_store`, `memory_retriever`, `summarizer`); two new private
  methods (`_retrieve_memory_before_dispatch`,
  `_save_memory_after_task_completion`).
- `main.py` — builds the Memory System and wires it into every
  department (except CEO) and the orchestrator.
- `app/llm/factory.py` — one-line addition: `"summarization"` added to
  the default capability list, so it follows the same provider
  resolution as `"research"`/`"coding"`/etc. instead of always defaulting
  to offline regardless of configuration.

## Backward compatibility — verification

All 80 Sprint 1–3 tests pass **unmodified**. Checked twice: immediately
after the department/base.py changes (before any orchestrator or
main.py wiring existed), and again at the end. Every new constructor
parameter across every touched file defaults to `None` and preserves
prior behavior exactly when omitted.

## How memory actually flows (for review)

1. **Before an LLM call:** if a department has a `context_builder`, it
   calls `retriever.retrieve_for_task(task_id)` (memories + decisions
   already recorded for this task) and `retriever.retrieve_related(text)`
   (keyword-matched memories from *any* task), assembles both into an
   `LLMContext`, and sends `context.to_prompt()` / `context.to_system()`
   to the Gateway instead of a bare request string.
2. **After a successful LLM call:** the department saves one `MemoryRecord`
   (via the summarizer, if configured) and one `DecisionRecord` — both
   tagged with the department's capability and the task_id.
3. **CEO-level:** before dispatching the first stage, the orchestrator
   logs how many recent memories exist for that department (audit
   visibility — see `ARCHITECTURE_REVIEW.md` item 9 for why this doesn't
   duplicate department-level retrieval). Once the whole workflow
   reaches `Done`, the orchestrator saves one task-level memory
   summarizing the run, tagged `task_completed`.

**Verified concretely, not just asserted:** the test
`test_later_stage_prompt_contains_earlier_stage_decision` checks that
Architecture's saved decision literally appears inside Development's
actual LLM prompt — proving memory really crosses stage boundaries
rather than each department operating in isolation.

## A real bug found and fixed during testing

`MemoryStore.search_memories` originally matched an entire multi-word
query as one literal substring, which meant `ContextBuilder` — which
passes whatever text a department is working on, e.g. `"build OAuth
login"` — almost never found anything, since saved memories rarely
contain that exact phrase. A test written specifically to check
cross-stage retrieval caught this immediately. Fixed to match on any
individual word in the query. Full explanation in
`ARCHITECTURE_REVIEW.md` item 10.

## Definition of Done — verification

| Requirement | Status |
|---|---|
| `app/memory/` package with all 6 specified files | ✅ |
| Migration `0004_memory.sql` with exactly the specified columns | ✅ |
| MemoryStore with all 7 specified methods | ✅ |
| MemoryRetriever with all 4 specified methods, designed for future vector search | ✅ `MemoryRetrieverInterface` ABC — see "Future vector database upgrade" in `ARCHITECTURE_REVIEW.md` |
| MemorySummarizer, Gateway-backed with offline fallback | ✅ |
| ContextBuilder assembling all 6 specified sections | ✅ |
| Department integration without breaking existing interfaces | ✅ all new params optional, default `None` |
| CEO integration: retrieval before dispatch, updates after completion | ✅ |
| Existing Sprint 1-3 tests continue to pass | ✅ 80/80 unmodified |
| New tests for all new functionality | ✅ 39 new tests, 119/119 total |
| `python main.py` continues to work | ✅ verified fresh + idempotent re-run |
| Documentation: SPRINT4_SUMMARY, UPGRADE_GUIDE, ARCHITECTURE_REVIEW | ✅ this file + the other two |
| Static analysis (pytest/ruff/mypy) | ⚠️ still not run — no network access in this sandbox to install them, same limitation as every prior sprint |
