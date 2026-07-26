# Upgrade Guide — Sprint 3 -> Sprint 4

Exactly which files are new, which are modified, and how to install and
verify. Everything is additive except one one-line fix to an existing
Sprint 3 file (`app/llm/factory.py`), called out explicitly below.

(For the Sprint 2 -> Sprint 3 upgrade, see git history or SPRINT3_SUMMARY.md —
this file now documents Sprint 3 -> Sprint 4 only.)

## New files

### Memory package (all new)
```
app/memory/__init__.py
app/memory/models.py             # MemoryRecord, DecisionRecord, KnowledgeRecord, TaskMemoryContext
app/memory/memory_store.py       # MemoryStore -- all persistence, reuses the shared sqlite3.Connection
app/memory/retrieval.py          # MemoryRetrieverInterface ABC + KeywordMemoryRetriever
app/memory/summarizer.py         # MemorySummarizer -- Gateway-backed with deterministic fallback
app/memory/context_builder.py    # ContextBuilder + LLMContext
```

### Migration (new)
```
app/database/migrations/0004_memory.sql
```
Adds `memories`, `decisions`, `knowledge` tables. Applied automatically
and idempotently on the next `python main.py` run alongside migrations
0001-0003 -- no manual step needed.

### Tests (all new)
```
tests/test_memory_store.py
tests/test_memory_retrieval.py
tests/test_context_builder.py
tests/test_department_memory.py
tests/test_memory_integration.py
```

### Documentation (new)
```
SPRINT4_SUMMARY.md
UPGRADE_GUIDE.md   (this file)
```

## Modified files

### `app/departments/base.py`
**What changed:** `Department.__init__` gained three new optional
parameters -- `context_builder`, `memory_store`, `summarizer` -- all
defaulting to `None`. New method `_save_memory_after_completion()`.
`_build_completion_payload()` now optionally builds an `LLMContext`
before the Gateway call and saves a memory + decision after it.
**Why it's backward compatible:** every existing call site (Sprint
1/2/3 tests, `main.py` before this sprint) doesn't pass these three
parameters, so they default to `None` and every code path behaves
exactly as it did in Sprint 3. Verified:
`test_backward_compatible_with_no_memory_params_at_all`.

### `app/departments/research.py`, `architecture.py`, `development.py`, `qa.py`
**What changed:** each gained the same three new optional parameters,
forwarded to the base class.
**Why it's backward compatible:** `ResearchDepartment(logger=...,
send_callback=...)` -- the exact Sprint 1/2/3 signature -- still works.

### `app/ceo/orchestrator.py`
**What changed:** `WorkflowOrchestrator.__init__` gained three new
optional parameters -- `memory_store`, `memory_retriever`, `summarizer`
-- all defaulting to `None`. Two new private methods:
`_retrieve_memory_before_dispatch()` (called from `start_task()`) and
`_save_memory_after_task_completion()` (called from `on_message()` when
a task reaches Done).
**Why it's backward compatible:** all existing Sprint 2/3 orchestrator
tests construct it without these three parameters and still pass
unmodified.

### `main.py`
**What changed:** builds `MemoryStore`, `KeywordMemoryRetriever`,
`MemorySummarizer`, and `ContextBuilder` (with a small
`department_instructions` dict), then passes them into every department
except CEO, and into the orchestrator.
**Why it's backward compatible:** the startup sequence and pipeline run
structure are unchanged -- this is additive wiring.

### `app/llm/factory.py`
**What changed:** one line. `_DEFAULT_CAPABILITIES` gained
`"summarization"` alongside the existing `"research"`, `"architecture"`,
`"coding"`, `"review"`.
**Why this needed fixing:** without it, `MemorySummarizer`'s Gateway
calls (capability `"summarization"`) would always resolve to the
offline provider regardless of whether `llm.default_provider` was
configured to `"anthropic"` -- an inconsistency discovered while
testing, not a design choice. See `ARCHITECTURE_REVIEW.md` item 10.

### `ARCHITECTURE_REVIEW.md`, `README.md`
Updated to reflect Sprint 4 -- see those files directly.

## What was NOT touched

- `app/messaging/envelope.py`, `app/ceo/router.py` -- unchanged since
  Sprint 2/3.
- `app/workflow/*` (engine, sqlite_engine, task_manager, event_log,
  task_state_machine, schema, loader) -- completely untouched this
  sprint.
- `app/llm/gateway.py`, `app/llm/provider.py`, both providers,
  `app/llm/usage_ledger.py` -- unchanged (only `factory.py`'s capability
  list changed, not the Gateway itself).
- `app/registry/agent_registry.py`, `app/config/loader.py`,
  `app/database/connection.py`, `app/database/migrator.py` -- unchanged.
- Every Sprint 1, 2, and 3 test file -- unchanged, all still passing.

## Installation steps

```bash
# 1. Install dependencies (unchanged -- Sprint 4 adds zero new runtime
#    dependencies; MemoryStore uses the same stdlib sqlite3 as every
#    other persistence class in this codebase)
pip install -e ".[dev]"

# 2. .env is unchanged from Sprint 3 -- nothing new to configure for
#    memory itself; ANTHROPIC_API_KEY still only matters if you want
#    real (rather than offline) generation and summarization.

# 3. Run -- this applies migration 0004 automatically, alongside 0001-0003
python3 main.py

# 4. Run tests (119 total; pytest preferred, unittest as fallback)
pytest
# or, if pytest isn't installed:
python3 -m unittest discover -s tests

# 5. Static analysis (unverified in the sandbox this was built in;
#    run these for real before treating Sprint 4 as fully verified)
ruff check .
black --check .
mypy app
```

## Inspecting what got remembered

After running `python3 main.py`, the memory tables are queryable
directly:

```bash
python3 -c "
import sqlite3
conn = sqlite3.connect('data/company.db')
print('--- memories ---')
for row in conn.execute('SELECT department, summary, importance, tags FROM memories'):
    print(row)
print('--- decisions ---')
for row in conn.execute('SELECT department, decision, reason FROM decisions'):
    print(row)
"
```

## Rollback

Everything is additive. The department and orchestrator classes fully
support running without any memory components (that's the whole point
of the optional-parameter design) -- an actual rollback means removing
the `context_builder=`, `memory_store=`, and `summarizer=` keyword
arguments from the construction calls in `main.py`, or checking out the
prior version of that file. No deeper revert is needed anywhere else.
