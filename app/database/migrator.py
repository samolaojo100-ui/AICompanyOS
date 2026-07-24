"""
Lightweight migration runner.

Executes versioned .sql files from a migrations directory, in filename
order, exactly once each, tracked in a schema_migrations table. No ORM,
no Alembic — see DEPENDENCIES.md.

Migration filenames must sort in the order they should apply, e.g.:
    0001_initial.sql
    0002_add_index.sql
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


class MigrationError(RuntimeError):
    pass


@dataclass(frozen=True)
class MigrationRecord:
    version: str
    applied_at: str


def _ensure_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


def _applied_versions(conn: sqlite3.Connection) -> set[str]:
    # Deliberately indexed by position (row[0]), not row["version"]: this
    # function must work regardless of whether the caller's connection has
    # row_factory set to sqlite3.Row. The migrator should not assume
    # anything about connection configuration it doesn't own.
    rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
    return {row[0] for row in rows}


def run_migrations(conn: sqlite3.Connection, migrations_dir: str | Path) -> list[MigrationRecord]:
    """Apply all unapplied .sql migrations in order. Returns the records
    for migrations applied during THIS call (empty list if already
    up to date)."""
    directory = Path(migrations_dir)
    if not directory.exists():
        raise MigrationError(f"Migrations directory not found: {directory}")

    _ensure_migrations_table(conn)
    already_applied = _applied_versions(conn)

    applied_now: list[MigrationRecord] = []
    migration_files = sorted(directory.glob("*.sql"))

    if not migration_files:
        raise MigrationError(f"No migration files found in {directory}")

    for path in migration_files:
        version = path.stem
        if version in already_applied:
            continue

        sql = path.read_text(encoding="utf-8")
        try:
            conn.executescript(sql)
        except sqlite3.Error as exc:
            conn.rollback()
            raise MigrationError(f"Migration {version} failed: {exc}") from exc

        applied_at = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (version, applied_at),
        )
        conn.commit()
        applied_now.append(MigrationRecord(version=version, applied_at=applied_at))

    return applied_now
