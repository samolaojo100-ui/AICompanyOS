# Sprint 2 Summary — AI Company OS

Goal: a complete task flows Founder → CEO → Research → Architecture →
Development → QA → Done, using dummy departments, no LLM calls, with
real workflow execution and a real event log. **Achieved** — see
verification below.

## What was implemented

| Deliverable | Location |
|---|---|
| Concrete Workflow Engine | `app/workflow/sqlite_engine.py` — `SqliteWorkflowEngine`, implements the `WorkflowEngine` ABC frozen in Sprint 1 (no method signatures changed) |
| Task Manager | `app/workflow/task_manager.py` — sole owner of the `tasks` table |
| Event Log | `app/workflow/event_log.py` + migration `0002_events.sql` — persists the Layer 3 event catalog |
| Message Bus | `app/messaging/bus.py` — persists every envelope to the `messages` table; used by the Router as an optional collaborator, not a replacement for it |
| Task lifecycle state machine | `app/workflow/task_state_machine.py` — validates every task status transition against a real graph (reuses `MessageStatus` from Document 06 rather than a new enum); wired into `SqliteWorkflowEngine.start/advance/request_review` |
| Workflow Orchestrator | `app/ceo/orchestrator.py` — drives execution by consuming Router traffic as an observer; the only component that knows the workflow's shape |
| Router: observer support | `app/ceo/router.py` — `add_observer()` + optional `message_bus` param, both backward compatible (defaults preserve Sprint 1 behavior exactly) |
| Departments: simulated completion | `app/departments/base.py` — a `TASK_ASSIGNMENT` now also produces a simulated `COMPLETION` reply; departments still have zero workflow awareness |
| Tests | 25 new tests (`test_task_manager.py`, `test_event_log.py`, `test_sqlite_engine.py`, `test_full_pipeline_integration.py`, `test_task_state_machine.py`) — 60/60 total passing |

## Task lifecycle is now a real, enforced state machine

Earlier in Sprint 2, task status was just two string literals
(`"in_progress"` / `"done"`) with no validation. Per your explicit Sprint
2 objective ("Task lifecycle/state machine" as its own deliverable),
this is now a real graph (`app/workflow/task_state_machine.py`) reusing
`MessageStatus` from Document 06:

```
IN_PROGRESS  -> {IN_PROGRESS, NEEDS_REVIEW, DONE}
NEEDS_REVIEW -> {IN_PROGRESS, DONE}
DONE         -> {}   (terminal)
```

Every write to a task's status goes through `validate_transition()`
first — e.g. attempting to reactivate a `DONE` task now raises
`IllegalTaskTransitionError` instead of silently succeeding.

The `architecture` stage (the only stage with `requires_approval`) now
genuinely passes through `NEEDS_REVIEW` — `WorkflowOrchestrator` calls
the new `request_review()` method before granting approvals, so the
event trail truthfully shows `REVIEW_REQUESTED` before `STAGE_ADVANCED`,
rather than jumping straight from in-progress to approved. Verified by
`test_task_passes_through_needs_review_for_gated_stage`.

## The QA → CEO → Done hop, verified as a real message delivery

Your Sprint 2 objective specifies the flow ends
`... → QA → CEO → Done`. This was already happening as a side effect of
how addressing works (QA's completion is sent to `ceo.orchestrator`,
which resolves to the `ceo` department), but it's now got a dedicated
test making the claim explicit and checkable:
`test_final_completion_is_addressed_to_and_delivered_to_ceo` asserts
that QA's one completion message is addressed to the `ceo` department,
and only after that message exists does the task's status read `done`.

## Stable interfaces — verification

The explicit Sprint 2 goal included "stable interfaces." Concretely:

- `CEORouter.__init__(logger)` still works unchanged — `message_bus` and
  `observers` are optional kwargs with safe defaults.
- `Department.receive_message()` / `send_message()` signatures did not
  change.
- `MessageEnvelope` did not change.
- All 20 Sprint 1 tests pass unmodified against the Sprint 2 codebase —
  this is the actual proof, not just a claim: nothing in `tests/test_envelope.py`,
  `test_migrator.py`, `test_workflow_loader.py`, `test_agent_registry.py`,
  `test_router_integration.py`, or `test_workflow_engine_interface.py`
  was edited for Sprint 2, and all still pass.

## How execution actually works (for review)

1. `WorkflowOrchestrator.start_task()` calls `engine.start()`, then sends
   a `TASK_ASSIGNMENT` to the first stage's department via
   `router.route()`.
2. Each dummy department acknowledges (`STATUS_UPDATE`, Sprint 1
   behavior, unchanged) and now additionally emits a simulated
   `COMPLETION` back to `ceo.orchestrator` (new Sprint 2 behavior).
3. `CEORouter.route()` delivers that `COMPLETION` to the `CeoDepartment`
   endpoint (logged, no-op — `COMPLETION` isn't in the acknowledgeable
   set) **and** invokes every registered observer, which is how
   `WorkflowOrchestrator.on_message()` sees it without the Router or any
   department needing to know the orchestrator exists.
4. The orchestrator looks up the task's current stage, checks
   `requires_approval`, calls `engine.advance()`, and — if there's a next
   stage — dispatches the next `TASK_ASSIGNMENT`. If not, the task is
   marked `done`.

This repeats synchronously through Research → Architecture → Development
→ QA, since everything runs in-process and each dummy department replies
immediately. `python3 main.py` completes the entire pipeline in well
under a second.

## Known simplifications (see `ARCHITECTURE_REVIEW.md` for full detail)

- **Auto-approval stub (item 3):** the `architecture` stage's `cto`
  approval requirement is auto-granted by the orchestrator, since no CTO
  department exists yet. The enforcement check itself
  (`QualityGateNotSatisfiedError`) is real and tested; only the grant is
  stubbed. Replacing the stub requires zero engine/orchestrator changes
  — a real approver just needs to send a genuine `APPROVAL` message.
- **Parallel stages unimplemented (item 4):** schema supports
  `department: [...]` but the orchestrator only dispatches to
  `department[0]`. Not exercised by `feature_development.yaml`, which has
  no parallel stage.
- **`handle_timeout()` raises `NotImplementedError`:** it records a
  `TIMEOUT_OCCURRED` event but doesn't implement retry-then-escalate
  counting, since nothing in Sprint 2 triggers a timeout (all dummy
  departments respond synchronously and immediately). This is an honest
  gap, not a silent one — calling it will fail loudly, not silently do
  nothing.
- **`AgentRegistry` still not persisted:** the `agents` SQLite table
  exists but nothing writes to it; the registry remains in-memory, same
  limitation as Sprint 1.

## Definition of Done — verification

| Requirement | Status |
|---|---|
| Workflow execution implemented | ✅ `SqliteWorkflowEngine`, all 5 interface methods except `handle_timeout` body |
| Task lifecycle / state machine | ✅ `app/workflow/task_state_machine.py`, enforced on every status write, tested including illegal-transition rejection |
| Router event logging with SQLite persistence | ✅ `MessageBus` — see `ARCHITECTURE_REVIEW.md` item 5 for exactly what this maps to |
| Event log implemented and populated | ✅ 7 events recorded for the happy-path run (`TASK_CREATED`, `TASK_ASSIGNED`, `STAGE_ADVANCED`, `REVIEW_REQUESTED`, `STAGE_ADVANCED`, `STAGE_ADVANCED`, `TASK_COMPLETED`) |
| Interfaces remain stable | ✅ all 20 Sprint 1 tests + all prior Sprint 2 tests pass unmodified after this round of changes |
| Task flows Founder → CEO → Research → Architecture → Development → QA → CEO → Done | ✅ verified via `python3 main.py` and a dedicated test proving the final QA→CEO hop is a real message, not an internal flag flip |
| Reject/revision loop works correctly | ✅ `test_rejection_reuses_task_id_and_increments_revision` — same `task_id`, `revision` 1→2, routes to `on_reject` target |
| All tests pass | ✅ 60/60 (stdlib `unittest`; pytest still unavailable in this sandbox, see Sprint 1's `DEPENDENCIES.md`) |
| Static analysis | ⚠️ still not run — same sandbox limitation as Sprint 1 |
