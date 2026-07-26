# Dependency Policy — Sprint 1

Per the Dependency Policy in the Sprint 1 handoff prompt: prefer the standard
library; every third-party dependency must be justified here.

## Runtime dependencies

### PyYAML
- **Why:** Workflow definitions (Document 07) are required to be YAML, and
  Python's standard library has no YAML parser (`json`/`configparser` do not
  cover YAML syntax).
- **Alternatives considered:** Hand-writing a minimal YAML subset parser —
  rejected as unnecessary risk/maintenance for a well-solved problem; YAML
  parsing correctness (anchors, multiline strings, types) is exactly the
  kind of thing worth not reinventing.
- **Stdlib insufficiency:** No YAML support exists in the standard library.

## Deliberately NOT used (and why)

### A vector database / embeddings library (Sprint 4)
- The Memory System's `search_memories`/`retrieve_related` use plain SQL
  `LIKE` word-matching (`app/memory/memory_store.py`), not a vector
  database or embeddings library. `MemoryRetrieverInterface`
  (`app/memory/retrieval.py`) was specifically designed so a
  `VectorMemoryRetriever` can be added later as a new class implementing
  the same interface — see `ARCHITECTURE_REVIEW.md`'s "Future vector
  database upgrade path" — without touching `ContextBuilder`,
  `Department`, or `WorkflowOrchestrator`. Adding one now would be
  premature: there's no evidence yet that keyword matching is
  insufficient for this system's actual usage patterns.

### `anthropic` SDK / `requests`
- Sprint 3's `AnthropicProvider` (`app/llm/providers/anthropic_provider.py`)
  calls the Anthropic Messages API using only `urllib.request` and `json`
  (both standard library). This keeps Sprint 3 (and Sprint 4, which adds
  zero new runtime dependencies of its own) at the same `pyproject.toml`
  dependency list as Sprint 1.
  The tradeoff: no automatic retries, streaming, or SDK-level type
  safety that the official `anthropic` package provides. If real
  production usage needs those, switching is a contained change — only
  `anthropic_provider.py` would need to change, since everything else
  talks to the `LLMProvider` interface, not to this class directly.

### python-dotenv
- `.env` loading is implemented as a ~15-line hand-rolled parser in
  `app/config/loader.py` instead. The format required (`KEY=VALUE` lines,
  `#` comments) is simple enough that a dependency wasn't justified, and it
  keeps the config loader entirely stdlib + PyYAML.

### SQLAlchemy / Alembic
- Explicitly excluded by the Sprint 1 spec: "Do not use an ORM. Do not use
  Alembic." Raw `sqlite3` (stdlib) plus a ~90-line hand-rolled migration
  runner (`app/database/migrator.py`) covers Sprint 1's needs: apply
  versioned `.sql` files in order, track what's applied, fail loudly on
  error. This avoids a dependency for something the standard library
  already does well enough at this scale.

### pydantic
- The Message Envelope uses a frozen stdlib `dataclass` with manual
  validation in `__post_init__` instead. This keeps envelope validation
  dependency-free and fully inspectable, and frozen dataclasses already
  give us the immutability the spec requires without adding a dependency
  whose main value (declarative schema validation) isn't yet load-bearing
  in a system this size.

## Development-only dependencies (required by the Sprint 1 spec directly)

`pytest`, `ruff`, `black`, `mypy` are listed in `pyproject.toml`
`[project.optional-dependencies].dev` as instructed by the spec. **Note:**
this sandboxed build environment has no network access, so these could not
be installed or run here. Verification in this environment was instead done
with:
- Python's built-in `unittest` module (functionally equivalent test
  coverage to what's in `tests/`, run via
  `python3 -m unittest discover -s tests`)
- `python3 -m py_compile` across every source file (catches syntax errors;
  not a substitute for mypy's type checking)

When you clone this into an environment with network access, run:

```bash
pip install -e ".[dev]"
pytest
ruff check .
black --check .
mypy app
```

and treat any mypy findings as real feedback — strict mode is enabled in
`pyproject.toml`, and this codebase has not been checked against it yet.
