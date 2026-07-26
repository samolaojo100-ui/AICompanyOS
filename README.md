# AI Company OS

Infrastructure foundation for a multi-agent AI company, built across
four sprints:
- **Sprint 1** — protocol, router, workflow validation, registry, memory
  *schema* (not yet a system — no execution, no AI).
- **Sprint 2** — workflow execution, task lifecycle/state machine, event
  log, message bus (still no AI — dummy departments simulate work).
- **Sprint 3** — LLM Gateway: departments call real (or offline)
  language models for actual work, behind a provider-agnostic interface.
- **Sprint 4** — Memory System: departments retrieve relevant context
  before reasoning and save summaries/decisions after completing work;
  the CEO Orchestrator retrieves before dispatch and records a
  task-level memory on completion.

See `SPRINT1_SUMMARY.md` through `SPRINT4_SUMMARY.md` and
`UPGRADE_GUIDE.md` for what changed and why each sprint.
`ARCHITECTURE_REVIEW.md` tracks every implementation-level decision made
where the specs were silent, across all four sprints.

## Requirements

- Python 3.12+
- PyYAML (the only runtime dependency, even after Sprint 3 — see
  `DEPENDENCIES.md`)

## Setup

```bash
pip install -e ".[dev]"
cp .env.example .env
```

By default, everything runs on the offline LLM provider — no API key or
network access required. To enable real generation, see
`UPGRADE_GUIDE.md`.

## Run

```bash
python3 main.py
```

Runs the full startup sequence: config, migrations, workflow validation,
LLM Gateway construction, Memory System construction (MemoryStore,
retriever, summarizer, ContextBuilder), department registration (each
wired to both the Gateway and Memory System), agent registry, and one
task run through the entire `feature_development` pipeline: Founder ->
CEO -> Research -> Architecture -> Development -> QA -> CEO -> Done.
Each stage retrieves relevant memory before its LLM call and saves a
summary/decision after. Prints the event trail and per-department LLM
usage totals. Logs are written to `logs/`.

## Test

```bash
# Preferred (requires network access to install pytest):
pytest

# Fallback, no extra dependencies required:
python3 -m unittest discover -s tests
```

## Static analysis

```bash
ruff check .
black --check .
mypy app
```

## Project layout

```
AICompanyOS/
├── app/
│   ├── ceo/              # CEO Router + CEO department endpoint + WorkflowOrchestrator
│   ├── config/            # .env + config.yaml loader
│   ├── database/          # sqlite3 connection + migration runner + migrations/
│   ├── departments/       # Department base class + Research/Architecture/Development/QA
│   ├── llm/               # Sprint 3: LLM Gateway, providers, usage ledger
│   │   └── providers/     # OfflineProvider (default), AnthropicProvider
│   ├── logging_setup/     # per-department log files
│   ├── memory/            # Sprint 4: MemoryStore, retrieval, summarizer, ContextBuilder
│   ├── messaging/         # Message Envelope + Message Bus (SQLite persistence)
│   ├── registry/          # Agent Registry + capability resolution
│   ├── utils/             # shared helpers
│   └── workflow/          # schema, YAML loader, engine interface + SqliteWorkflowEngine,
│                          # task manager, event log, task state machine
├── workflows/             # feature_development.yaml
├── prompts/               # empty — reserved
├── projects/              # empty — per-project memory lands here later
├── docs/                  # empty — reserved for Documents 01–18
├── tests/                 # 119 tests, stdlib unittest
├── config/config.yaml
├── .env.example
├── main.py                # bootstrap entrypoint
├── pyproject.toml
├── DEPENDENCIES.md
├── ARCHITECTURE_REVIEW.md
├── SPRINT1_SUMMARY.md
├── SPRINT2_SUMMARY.md
├── SPRINT3_SUMMARY.md
├── SPRINT4_SUMMARY.md
└── UPGRADE_GUIDE.md
```

## What's NOT here (on purpose)

Parallel-stage dispatch, timeout/escalation handling
(`WorkflowEngine.handle_timeout` still raises `NotImplementedError`), a
real CTO/approver department (approvals are still auto-granted by the
orchestrator — see `ARCHITECTURE_REVIEW.md` item 3), real token counting
for LLM cost (character-based estimate only — item 7), semantic/vector
memory search (keyword `LIKE` matching only — see item 10's "Future
vector database upgrade path" for the designed-in seam), work hierarchy
(Project -> Epic -> Feature -> Task). All deferred deliberately; see the
per-sprint summaries.
