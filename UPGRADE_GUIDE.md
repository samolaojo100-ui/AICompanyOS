# Upgrade Guide — Sprint 2 → Sprint 3

Exactly which files are new, which are modified, and how to install and
verify. Nothing in Sprint 1 or Sprint 2 was rewritten — everything below
is additive except the four small, deliberate modifications called out
explicitly.

## New files

### LLM package (all new)
```
app/llm/__init__.py
app/llm/provider.py              # LLMProvider ABC, LLMResponse, LLMProviderError
app/llm/gateway.py                # LLMGateway — capability routing + fallback
app/llm/factory.py                # build_gateway(config, ledger, logger)
app/llm/usage_ledger.py           # LLMUsageLedger — persists to llm_usage table
app/llm/providers/__init__.py
app/llm/providers/offline_provider.py   # default provider, zero network/deps
app/llm/providers/anthropic_provider.py # real provider, stdlib urllib only
```

### Migration (new)
```
app/database/migrations/0003_llm_usage.sql
```
Adds the `llm_usage` table. Applied automatically and idempotently on
the next `python main.py` run — no manual migration step needed, same as
Sprint 1/2's migrations.

### Tests (all new)
```
tests/test_llm_offline_provider.py
tests/test_llm_gateway.py
tests/test_llm_usage_ledger.py
tests/test_department_llm_integration.py
tests/test_full_pipeline_with_llm_gateway.py
```

### Documentation (new)
```
SPRINT3_SUMMARY.md
UPGRADE_GUIDE.md   (this file)
```

## Modified files

### `app/departments/base.py`
**What changed:** `Department.__init__` gained two new optional
parameters, `llm_gateway: LLMGateway | None = None` and
`llm_capability: str | None = None`. New private method
`_build_completion_payload()` — calls the Gateway when both are set,
otherwise returns the exact Sprint 2 placeholder dict.
**Why it's backward compatible:** every existing call site
(`Department(name=..., logger=..., send_callback=...)`, and all four
concrete subclasses called the same way) doesn't pass these new
parameters, so they default to `None` and the method falls through to
the original Sprint 2 behavior. Verified: all Sprint 1/2 tests that
construct departments pass unmodified.

### `app/departments/research.py`, `architecture.py`, `development.py`, `qa.py`
**What changed:** each gained one new optional constructor parameter,
`llm_gateway: LLMGateway | None = None`, forwarded to the base class
along with a fixed `llm_capability` string (`"research"`,
`"architecture"`, `"coding"`, `"review"` respectively).
**Why it's backward compatible:** `ResearchDepartment(logger=...,
send_callback=...)` — the exact Sprint 1/2 signature — still works.

### `app/workflow/engine.py`
**What changed:** `WorkflowEngine.start()`'s abstract signature gained
one new optional parameter, `payload: dict | None = None`.
**Why this one needs a closer look:** this is the one change in Sprint 3
that touches a Sprint 1 "frozen" interface. It was necessary to fix a
real bug (see `SPRINT3_SUMMARY.md` and `ARCHITECTURE_REVIEW.md` item 5)
where task payloads were silently dropped after the first stage. It's
provably non-breaking: Python's `abc` module only checks that abstract
methods are overridden by name, not that signatures match, and
`tests/test_workflow_engine_interface.py` — written in Sprint 1, never
touched since — still passes unmodified as concrete proof.

### `app/workflow/sqlite_engine.py`
**What changed:** `SqliteWorkflowEngine.start()` now accepts and
actually persists the `payload` parameter (`payload=payload or {}`)
instead of hardcoding `payload={}`.
**Why:** this is the actual bug fix; `engine.py` above only changed the
interface contract, this is where the real behavior changed.

### `app/ceo/orchestrator.py`
**What changed:** `WorkflowOrchestrator.start_task()` now passes
`payload=payload` into `engine.start(...)` instead of dropping it.
**Why:** completes the bug fix — this is the caller that was losing the
data in the first place.

### `main.py`
**What changed:** three additions, all inside `bootstrap()`:
1. New imports: `build_gateway`, `LLMUsageLedger`.
2. Builds `llm_usage_ledger` and `llm_gateway` before department
   registration.
3. Every department except `CeoDepartment` is now constructed with
   `llm_gateway=llm_gateway`. CEO doesn't do stage work, so it doesn't
   get one.
4. Final output now prints per-department LLM usage totals.
**Why it's backward compatible:** the startup sequence, migrations,
workflow loading, and pipeline run are unchanged in structure — this is
additive wiring, not a rewrite. `python main.py` still does exactly what
it did in Sprint 2, plus real (or offline) generation.

### `config/config.yaml`
**What changed:** new `llm:` section added at the end.
```yaml
llm:
  default_provider: "offline"   # "offline" | "anthropic"
  anthropic:
    model: "claude-sonnet-5"
    timeout_seconds: 30
```
**Why it's safe:** defaults to `"offline"` — no behavior change unless
you edit this file.

### `.env.example`
**What changed:** documents the optional `ANTHROPIC_API_KEY` variable.
No functional change (`.env.example` is a template, not consumed by
code directly).

### `ARCHITECTURE_REVIEW.md`, `DEPENDENCIES.md`, `README.md`
Updated to reflect Sprint 3 — see those files directly for content;
not re-summarized here to avoid duplication.

## What was NOT touched

- `app/messaging/envelope.py` — Message Envelope, unchanged.
- `app/ceo/router.py` — CEO Router, unchanged since Sprint 2.
- `app/workflow/task_manager.py`, `event_log.py`, `task_state_machine.py`
  — unchanged.
- `app/registry/agent_registry.py` — unchanged.
- `app/config/loader.py` — unchanged (the new `llm.*` keys work through
  the existing dotted-key flattening with zero loader changes).
- `app/database/connection.py`, `migrator.py` — unchanged (migration
  0003 uses the same runner as 0001/0002).
- Every Sprint 1 and Sprint 2 test file — unchanged, all still passing.

## Installation steps

```bash
# 1. Install dependencies (unchanged from Sprint 1 — still just PyYAML
#    at runtime; see DEPENDENCIES.md for why Sprint 3 added zero new ones)
pip install -e ".[dev]"

# 2. Set up environment file
cp .env.example .env
# Leave ANTHROPIC_API_KEY unset to stay fully offline (default, safe,
# zero-config). To enable real generation, see "Enabling real LLM calls"
# below.

# 3. Run — this applies migration 0003 automatically, alongside 0001/0002
python3 main.py

# 4. Run tests (80 tests total; pytest preferred, unittest as fallback)
pytest
# or, if pytest isn't installed:
python3 -m unittest discover -s tests

# 5. Static analysis (unverified in the sandbox this was built in — see
#    SPRINT1_SUMMARY.md's Known Limitations; run these for real before
#    treating Sprint 3 as fully verified)
ruff check .
black --check .
mypy app
```

## Enabling real LLM calls

1. Get an Anthropic API key.
2. In `.env`:
   ```
   ANTHROPIC_API_KEY=sk-ant-your-real-key
   ```
3. In `config/config.yaml`, change:
   ```yaml
   llm:
     default_provider: "anthropic"
   ```
4. Run `python3 main.py` from an environment with real network access
   (this was never verified in the sandbox this was built in — see
   `ARCHITECTURE_REVIEW.md` item 7 and `SPRINT3_SUMMARY.md`'s sandbox
   caveat). Double-check the `model` string in `config.yaml` against
   Anthropic's current documentation before relying on it.
5. If the API call fails for any reason (bad key, network issue, rate
   limit), the Gateway automatically falls back to the offline provider
   and logs a warning — the pipeline will still complete, just without
   real generated content for that call. Check `logs/llm_gateway.log`
   and the `llm_usage` table (`success` column) to see what actually
   happened.

## Rollback

Since every change is additive (except the two files with the
documented interface extension), rolling back to Sprint 2 behavior
without reverting any files: leave `ANTHROPIC_API_KEY` unset and
`llm.default_provider: "offline"` in `config.yaml` (the shipped
default). The pipeline behaves identically to Sprint 2 except that
completion payloads now contain an `"output"` field with offline-stub
text instead of Sprint 2's `"note"` field — everything else (routing,
task lifecycle, event log, message bus) is untouched.
