# AI Company OS — Sprint 1

Infrastructure foundation for a multi-agent AI company. Sprint 1 contains
no AI/LLM logic by design — it proves the plumbing (protocol, router,
workflow validation, registry, memory schema) works before any tokens are
spent. See `SPRINT1_SUMMARY.md` for exactly what was built and
`ARCHITECTURE_REVIEW.md` for two implementation-level decisions made
where the spec was silent.

## Requirements

- Python 3.12+
- PyYAML (only runtime dependency — see `DEPENDENCIES.md`)

## Setup

```bash
pip install -e ".[dev]"
cp .env.example .env
```

## Run

```bash
python3 main.py
```

This runs the full Sprint 1 startup sequence: loads config, runs database
migrations, loads and validates the `feature_development` workflow,
registers the five departments (CEO, Research, Architecture, Development,
QA) with the CEO Router, registers a placeholder agent per department,
and routes one message end-to-end to prove the message protocol works.
Logs are written to `logs/`.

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
│   ├── ceo/            # CEO Router + CEO department endpoint
│   ├── config/         # .env + config.yaml loader
│   ├── database/       # sqlite3 connection + migration runner + migrations/
│   ├── departments/    # Department base class + Research/Architecture/Development/QA
│   ├── logging_setup/  # per-department log files
│   ├── messaging/      # Message Envelope (Document 06)
│   ├── registry/       # Agent Registry + capability resolution
│   ├── utils/          # shared helpers
│   └── workflow/       # workflow schema + YAML loader/validator
├── workflows/          # feature_development.yaml
├── prompts/            # empty — Sprint 3
├── projects/           # empty — per-project memory lands here later
├── docs/               # empty — reserved for Documents 01–18
├── tests/              # 30 tests, stdlib unittest
├── config/config.yaml
├── .env.example
├── main.py             # bootstrap entrypoint
├── pyproject.toml
├── DEPENDENCIES.md
├── ARCHITECTURE_REVIEW.md
└── SPRINT1_SUMMARY.md
```

## What's NOT here (on purpose)

No LLM calls, no LLM Gateway, no workflow *execution* (only load +
validate), no CLI beyond `main.py`, no Markdown memory files, no work
hierarchy (Project → Epic → Feature → Task). All deferred per the agreed
build order — see `SPRINT1_SUMMARY.md`.
