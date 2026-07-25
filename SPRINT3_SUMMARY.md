# Sprint 3 Summary — AI Company OS

Goal (per your Sprint 3 objective and the earlier-agreed "Sprint 3 —
Intelligence" plan): replace dummy department output with real LLM
generation, behind a provider-agnostic Gateway, without redesigning
Sprint 1 or Sprint 2. **Achieved** — see verification below, plus one
important sandbox caveat.

## Sandbox caveat, stated up front

This build environment has no network access. `AnthropicProvider` is
real, complete code — but it has never actually completed a successful
HTTP round-trip in this sandbox. It's been compile-checked and the
Gateway's fallback behavior around it has been tested with a synthetic
always-fails provider standing in for "the real provider broke." Before
relying on this in production: run it from an environment with network
access and a valid `ANTHROPIC_API_KEY`, and double check the model
string in `config/config.yaml` against Anthropic's current docs. See
`ARCHITECTURE_REVIEW.md` item 7 for more detail.

## What was implemented

| Deliverable | Location |
|---|---|
| LLM Provider interface | `app/llm/provider.py` — `LLMProvider` ABC, `LLMResponse`, `LLMProviderError` |
| Offline provider (default) | `app/llm/providers/offline_provider.py` — deterministic, zero-network, zero-dependency |
| Anthropic provider | `app/llm/providers/anthropic_provider.py` — real HTTP calls via stdlib `urllib` only, no new dependency |
| Usage ledger | `app/llm/usage_ledger.py` + migration `0003_llm_usage.sql` — persists every `generate()` call, success or failure |
| LLM Gateway | `app/llm/gateway.py` — capability -> provider routing, automatic fallback to offline on any provider failure |
| Gateway factory | `app/llm/factory.py` — builds a Gateway from `Config`; defaults to offline-only unless explicitly configured otherwise |
| Tests | 20 new tests across `test_llm_offline_provider.py`, `test_llm_gateway.py`, `test_llm_usage_ledger.py`, `test_department_llm_integration.py`, `test_full_pipeline_with_llm_gateway.py` — 80/80 total passing |

## Modified files (additive only — see `UPGRADE_GUIDE.md` for the full diff list)

- `app/departments/base.py` — two new optional constructor params
  (`llm_gateway`, `llm_capability`, both default `None`); new
  `_build_completion_payload()` hook.
- `app/departments/research.py` / `architecture.py` / `development.py` /
  `qa.py` — one new optional constructor param (`llm_gateway`, default
  `None`) forwarding to the base class with a fixed capability name.
- `main.py` — builds the Gateway and passes it to every department
  except CEO.
- `config/config.yaml` — new `llm:` section, defaults to
  `default_provider: "offline"`.
- `.env.example` — documents `ANTHROPIC_API_KEY`.
- `app/workflow/engine.py` / `app/workflow/sqlite_engine.py` /
  `app/ceo/orchestrator.py` — see the bug fix below.

## Backward compatibility — verification

Every Sprint 1 and Sprint 2 test — all 60 of them — passes **unmodified**
against the Sprint 3 codebase. This was checked at two points during the
build: immediately after touching `Department.base` and the four
concrete department classes (before any Gateway wiring existed in
`main.py`), and again at the end. Concretely:

- `ResearchDepartment(logger=..., send_callback=...)` — the exact Sprint
  1/2 call signature, no `llm_gateway` argument at all — still works and
  still produces the Sprint 2 placeholder completion. Verified by
  `test_department_without_gateway_behaves_exactly_as_sprint_2`.
- `CEORouter(logger=...)` and `Department.receive_message()` /
  `send_message()` were not touched at all this sprint.

## A real bug found and fixed (not silently)

While wiring departments to actually use `payload["request"]` for
generation, three of four stages were generating output from an empty
prompt. Root cause: `SqliteWorkflowEngine.start()` had hardcoded
`payload={}` since Sprint 2 — the original request was used correctly
for the *first* stage dispatch but silently dropped for every stage
after that. This had zero visible effect in Sprint 2 (dummy departments
never read the payload), which is why it went unnoticed until Sprint 3
made it observable.

**Fix:** `WorkflowEngine.start()` gained an additive optional parameter
(`payload: dict | None = None`). This does technically modify a Sprint 1
frozen ABC signature — flagged explicitly in `ARCHITECTURE_REVIEW.md`
item 5, including why it's provably non-breaking (Python's `abc` module
doesn't enforce signature matching, and the Sprint 1 interface tests
prove it by still passing unmodified).

Regression test: `test_original_request_survives_through_every_stage`.

## Verification: real generated content flows through the whole pipeline

```
research.default -> ...Simulated 'research' output for prompt: "build OAuth login"
architecture.default -> ...Simulated 'architecture' output for prompt: "build OAuth login"
development.default -> ...Simulated 'coding' output for prompt: "build OAuth login"
qa.default -> ...Simulated 'review' output for prompt: "build OAuth login"
```

(Shown with the offline provider, since that's what runs in this
sandbox and what ships as the default. With `ANTHROPIC_API_KEY` set and
`llm.default_provider: "anthropic"` in config, the same code path calls
the real API instead — no department code changes required.)

## Definition of Done — verification

| Requirement | Status |
|---|---|
| LLM integration behind a provider-agnostic Gateway | ✅ `LLMGateway` + `LLMProvider` interface |
| Departments use it, capability-based (not provider-named) | ✅ `research`/`architecture`/`coding`/`review` capabilities, resolved via config |
| Zero new runtime dependencies | ✅ `AnthropicProvider` uses stdlib `urllib` only — confirmed in `DEPENDENCIES.md` |
| Backward compatible with Sprint 1/2 | ✅ all 60 prior tests pass unmodified |
| Migration included for schema changes | ✅ `0003_llm_usage.sql` |
| `python main.py` continues to work | ✅ verified fresh + idempotent re-run, offline by default |
| All tests pass | ✅ 80/80 (stdlib `unittest`; pytest still unavailable in this sandbox) |
| Static analysis | ⚠️ still not run — same sandbox limitation as prior sprints |
