# Architecture Review — Sprint 1

Per instruction: architectural concerns are raised here, not silently
resolved. Nothing below required deviating from the approved specification
— both items are implementation-level decisions the spec left open — but
both affect protocol *behavior*, so they're surfaced rather than buried in
code comments alone.

## 1. Acknowledgement loop prevention

**Issue found during implementation:** the spec says every department's
Sprint 1 behavior is "validate, log, emit a status update." Implemented
literally, this creates an infinite loop: Department A sends a
`status_update` to Department B acknowledging A's original message; B's
default handler then acknowledges *that* status_update with another
status_update; A acknowledges that one; forever.

**Resolution implemented:** a department only emits an acknowledgement
for message types that represent an actionable request —
`task_assignment`, `review_request`, `question`, `escalation`. Messages of
type `status_update`, `approval`, `rejection`, and `completion` are logged
but not auto-acknowledged.

**Why this doesn't conflict with spec:** it's consistent with how the
Communication Protocol (Document 06) already works — a `status_update` is
itself a reply, and replying to a reply with a reply isn't part of any
defined message flow in Document 06 or 07. This is closer to a bug fix
than a design change, but it does mean "every department acknowledges
every message" (if read that literally) is not what Sprint 1 implements.

**Recommendation:** keep this rule in Document 06 explicitly once you're
back to updating specs (post-Sprint-1), so Sprint 3's real department
logic doesn't have to rediscover it.

## 2. CEO as a registered, addressable department

The Sprint 1 prompt lists "CEO, Research, Architecture, Development, QA"
as the five departments, but the CEO Router spec section describes the
CEO Router as a routing component, not a message recipient. In practice,
any department's reply to a CEO-originated message needs *somewhere* to
be delivered. `CeoDepartment` was added as a thin addressable endpoint
(same minimal Sprint 1 behavior as every other department) distinct from
`CEORouter` (which does the routing). This matches the spirit of "CEO is
one of the five departments" without adding any capability the router
didn't already imply.

## 3. Sprint 2: auto-approval stub for `requires_approval` stages

**Issue:** the `feature_development` workflow requires `cto` approval on
the `architecture` stage (Document 07's Quality Gates). No dedicated CTO
department/agent exists yet — Sprint 1/2 only built the five departments
explicitly listed in your spec (CEO, Research, Architecture, Development,
QA), none of which is "CTO."

**Resolution implemented:** `WorkflowOrchestrator.on_message` — when a
stage's dummy department reports `COMPLETION` and that stage has a
`requires_approval` list, the orchestrator auto-grants every required
role's approval itself, logging a `WARNING`-level line naming the stage
and the roles involved, before calling `engine.advance()`.

**What's real vs. stubbed:** the *enforcement* mechanism is real —
`SqliteWorkflowEngine.advance()` raises `QualityGateNotSatisfiedError` if
called with `approved=True` before every required role's approval has
actually been recorded (see `record_approval()`); nothing bypasses that
check. Only the *granting* of the approval is currently automatic rather
than coming from a real reviewing department.

**Recommendation:** Sprint 3 (or whenever a CTO/Security/QA-reviewer
department is introduced) should have that department emit a genuine
`APPROVAL` message via `record_approval()` instead of the orchestrator
auto-granting it. No engine or orchestrator code needs to change for
that — `on_message` already has a real `MessageType.APPROVAL` branch
that calls `record_approval()` with the sender's actual role; it's just
unused today because nothing sends that message type yet.

## 4. Parallel stage dispatch not implemented

`WorkflowStage.is_parallel` and `department: [...]` (multiple departments
per stage) are supported in the schema (Document 07), but
`WorkflowOrchestrator._dispatch_assignment` only ever sends to
`stage.department[0]` — it does not fan out to multiple departments or
wait for a join. The `feature_development` workflow has no parallel
stage, so this gap didn't block Sprint 2's goal, but it means parallel
execution is schema-supported, not behavior-supported. Flagging so it
isn't assumed to work.

## 5. Sprint 3: fixed a real payload-drop bug, required an additive ABC change

**Bug found:** `SqliteWorkflowEngine.start()` hardcoded `payload={}` when
creating a task, regardless of what was actually passed to
`WorkflowOrchestrator.start_task()`. The original request text was used
correctly for the *first* stage dispatch (which used the caller's
in-memory `payload` directly) but silently became `{}` for every stage
after that, since those dispatches read `task.payload` back from
storage. This existed since Sprint 2 but had no visible effect until
Sprint 3, when departments started actually using `payload["request"]`
for real generation — at which point Architecture, Development, and QA
were all generating output from an empty prompt.

**Fix:** `WorkflowEngine.start()` gained a new parameter,
`payload: dict | None = None`, defaulting to `None`. This is a change to
the frozen Sprint 1 ABC's signature, which the Sprint 3 objective asked
to avoid where possible — flagging it here rather than making it
silently.

**Why this is safe despite being an ABC change:** Python's `abc` module
only checks that abstract methods are *overridden by name*; it does not
enforce signature matching. `test_workflow_engine_interface.py`'s stub
subclasses (written in Sprint 1, never touched since) still instantiate
and pass without modification — concrete proof this wasn't a breaking
change, not just an assertion that it wasn't. Every real caller
(`SqliteWorkflowEngine.start()`, `WorkflowOrchestrator.start_task()`)
was updated to pass the parameter through; nothing was left silently
broken.

**Recommendation:** if Sprint 4 adds a second concrete `WorkflowEngine`
implementation, it should accept and use `payload` from day one — this
review is the paper trail explaining why the parameter exists.

## 6. What "Router event logging with SQLite persistence" maps to
"task lifecycle/state machine." To avoid ambiguity: this is implemented
as `MessageBus` (`app/messaging/bus.py`), which the Router calls on
every `route()` invocation, persisting every routed message to the
`messages` table — durable, queryable, correlatable by `task_id` and
`correlation_id`.

This is deliberately a *separate* table from `events`
(`app/workflow/event_log.py`), which holds the standardized Layer 3
vocabulary (`TASK_CREATED`, `STAGE_ADVANCED`, etc.) used for metrics and
dashboards. Document 06 already distinguishes these two things — a
message is a transport-level fact ("X sent Y to Z"), an event is a
workflow-lifecycle fact ("this task reached this milestone") — and
collapsing them into one table would make both harder to query later
(e.g. "every message about task X" vs. "every milestone task X hit" are
different questions with different shapes).

**If you actually want the Router itself to write directly to the
`events` table** (rather than via `MessageBus` into `messages`), that's
a real design decision worth confirming before implementing — it would
mean the Router knows about the Layer 3 event vocabulary, which today it
deliberately doesn't (only the Workflow Engine and Orchestrator do). Flag
it back if that's what you meant and it's a small, additive change to
make.

## 7. LLM Gateway: untested-in-sandbox real provider, default-safe fallback

Two decisions worth surfacing rather than burying in code comments:

**Default provider is "offline," not "anthropic," even with an API key
configured.** `app/llm/factory.py` only activates `AnthropicProvider` if
`llm.default_provider` in `config.yaml` is explicitly set to
`"anthropic"` AND `ANTHROPIC_API_KEY` is present. Both must be true. This
was a deliberate choice so cloning this repo into a fresh environment
never silently starts making paid API calls — someone has to explicitly
opt in on two fronts (env var + config flag).

**`AnthropicProvider` has never made a successful real call in this
build environment** — this sandbox has no network access at all (see
the container's network configuration). It's been compile-checked and
structurally reviewed against the Messages API's documented shape, and
the Gateway's fallback logic has been tested against a synthetic
always-fails provider standing in for "real provider broke" — but the
actual HTTP round-trip to `api.anthropic.com` is unverified. Treat it as
"should work" not "known to work" until you run it somewhere with
network access. See `SPRINT3_SUMMARY.md` for the exact verification
steps to run.

**Character-based cost estimation, not real token counting.**
`LLMUsageLedger` estimates tokens as `(prompt_chars + completion_chars)
// 4` — a rough heuristic, not a real tokenizer (none is in the standard
library, and adding one would be exactly the kind of dependency the
Dependency Policy asks to justify carefully). Good enough for relative
comparison ("architecture used roughly 2x what research did"), not
accurate enough for actual billing reconciliation. If real cost tracking
matters later, the Anthropic API response includes real usage counts in
its JSON body (`usage.input_tokens` / `usage.output_tokens`) —
`AnthropicProvider.generate()` currently discards that field entirely
and would need a small change to surface it through `LLMResponse`.
