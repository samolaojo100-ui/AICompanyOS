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

## 5. What "Router event logging with SQLite persistence" maps to

Your Sprint 2 objective lists this as its own deliverable, distinct from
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
