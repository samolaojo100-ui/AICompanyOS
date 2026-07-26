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

## 8. Sprint 4: decision-saving lives in departments, not just the orchestrator

Your Sprint 4 spec's "Department Integration" section lists "save
important decisions" as department-level behavior, alongside "load
memory before reasoning" and "save summaries after completion." This
sat in tension with the design principle established since Sprint 1
that departments have zero knowledge of the workflow they're part of —
no stage id, no approval requirements, no notion of what "important"
means at the pipeline level.

**Resolution:** a department saves a decision whenever it successfully
completes real LLM-backed work — not because it evaluated the work's
significance to the workflow, but because it's recording its own
contribution ("I decided to do X this way"), which requires no
knowledge of the surrounding pipeline. The decision text and reason are
mechanical (`f"Completed {capability} work for this stage."`), not a
judgment call the department makes about importance.

**Why this preserves the Sprint 1-3 decoupling:** a department still
cannot answer "does my stage require approval," "what comes next," or
"who reviews my output" — it just knows what it itself produced. The
CEO Orchestrator remains the only component that reasons about workflow
structure; it separately saves its own task-level completion memory
(`WorkflowOrchestrator._save_memory_after_task_completion`), distinct
from each department's per-stage memory. Two different, non-overlapping
notions of "memory," both real:
- Department memory = "what did I, this department, produce."
- CEO memory = "what happened on this task, overall."

## 9. Sprint 4: CEO-level memory retrieval is audit logging, not a second context path

The Sprint 4 spec asks for "memory retrieval before dispatch" at the CEO
Orchestrator level, distinct from department-level retrieval. Rather
than have the orchestrator ALSO build an LLM context (duplicating
`ContextBuilder`'s job with a second, possibly-inconsistent notion of
"relevant"), `WorkflowOrchestrator._retrieve_memory_before_dispatch`
only logs what it retrieves — it does not inject that retrieval into
the dispatched message payload. The actual prompt-shaping retrieval
happens exactly once, in `ContextBuilder`, per department, per LLM call.

**If you want the orchestrator's retrieval to actually influence the
dispatched payload** (e.g. attaching a `_prior_context` field departments
could optionally read), that's a reasonable Sprint 5 extension — flagged
here rather than built speculatively, since it would mean deciding how
two independent retrieval results (orchestrator's + each department's
own ContextBuilder call) should be reconciled if they disagree.

## 10. A real keyword-search bug found and fixed during testing

`MemoryStore.search_memories` originally used the entire multi-word
query string as one literal `LIKE '%...%'` substring. Since
`ContextBuilder.build()` passes whatever text the department is working
on (e.g. `"build OAuth login"`) as the search query verbatim, and a
saved memory might only contain `"OAuth"` — not the exact phrase `"build
OAuth login"` — the original implementation almost never matched
anything beyond exact-phrase coincidences. A test written specifically
to check this (`test_build_pulls_relevant_memories_via_keyword_match`)
caught it immediately.

**Fix:** the query is split into words (skipping very short ones like
"a"/"to"), and a memory matches if ANY word appears in its summary or
tags, OR'd together in the SQL `WHERE` clause. Still plain SQL `LIKE` —
no FTS5, no new dependency — just correct word-level matching instead
of accidental phrase-level matching. This is exactly the kind of
implementation detail the `MemoryRetrieverInterface` seam (item in
`app/memory/retrieval.py`) was designed to let you replace later (e.g.
with SQLite FTS5 or a real vector search) without touching
`ContextBuilder` or any department code.

## Future vector database upgrade path

Everything in the Memory System was built so a semantic/vector search
backend is a swap, not a rewrite:

- `MemoryRetrieverInterface` (app/memory/retrieval.py) is the seam.
  A `VectorMemoryRetriever(MemoryRetrieverInterface)` implementing the
  same four methods — `retrieve_for_task`, `retrieve_recent`,
  `retrieve_by_department`, `retrieve_related` — is a drop-in
  replacement for `KeywordMemoryRetriever`. Only `retrieve_related`
  would meaningfully change behavior (cosine similarity against
  embeddings instead of SQL `LIKE`); the other three are structural
  queries (by task_id, by recency, by department) that don't benefit
  from vector search anyway.
- `ContextBuilder`, every `Department`, and `WorkflowOrchestrator` all
  depend on `MemoryRetrieverInterface`, never on `KeywordMemoryRetriever`
  directly — swap which concrete class gets constructed in `main.py`,
  and nothing else changes.
- The `memories` table itself would need one addition for real vector
  search: an embedding column (or a separate `memory_embeddings` table
  keyed by `memories.id`, keeping the existing table untouched — likely
  the better choice, since not every deployment will want embeddings,
  and a separate table means the migration is additive rather than
  altering `memories` itself).
- Generating embeddings would be a new LLM Gateway capability
  (`"embedding"`), following the exact same pattern as `"research"` or
  `"summarization"` — another provider (`OpenAIEmbeddingProvider`, or
  Anthropic's embedding-compatible offerings, or a local model) behind
  the same `LLMProvider`-style interface.
