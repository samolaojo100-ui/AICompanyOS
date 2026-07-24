import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.database.migrator import MigrationError, run_migrations


class TestMigrator(unittest.TestCase):
    def test_applies_migrations_and_records_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            migrations_dir = Path(tmp) / "migrations"
            migrations_dir.mkdir()
            (migrations_dir / "0001_initial.sql").write_text(
                "CREATE TABLE widgets (id INTEGER PRIMARY KEY);"
            )
            conn = sqlite3.connect(":memory:")
            applied = run_migrations(conn, migrations_dir)
            self.assertEqual([m.version for m in applied], ["0001_initial"])

            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            table_names = {row[0] for row in tables}
            self.assertIn("widgets", table_names)
            self.assertIn("schema_migrations", table_names)

    def test_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            migrations_dir = Path(tmp) / "migrations"
            migrations_dir.mkdir()
            (migrations_dir / "0001_initial.sql").write_text(
                "CREATE TABLE widgets (id INTEGER PRIMARY KEY);"
            )
            conn = sqlite3.connect(":memory:")
            first = run_migrations(conn, migrations_dir)
            second = run_migrations(conn, migrations_dir)
            self.assertEqual(len(first), 1)
            self.assertEqual(len(second), 0)

    def test_applies_in_filename_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            migrations_dir = Path(tmp) / "migrations"
            migrations_dir.mkdir()
            (migrations_dir / "0002_second.sql").write_text(
                "CREATE TABLE second_table (id INTEGER PRIMARY KEY);"
            )
            (migrations_dir / "0001_first.sql").write_text(
                "CREATE TABLE first_table (id INTEGER PRIMARY KEY);"
            )
            conn = sqlite3.connect(":memory:")
            applied = run_migrations(conn, migrations_dir)
            self.assertEqual(
                [m.version for m in applied], ["0001_first", "0002_second"]
            )

    def test_missing_directory_raises(self):
        conn = sqlite3.connect(":memory:")
        with self.assertRaises(MigrationError):
            run_migrations(conn, "/nonexistent/path")

    def test_invalid_sql_raises_and_does_not_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            migrations_dir = Path(tmp) / "migrations"
            migrations_dir.mkdir()
            (migrations_dir / "0001_bad.sql").write_text("NOT VALID SQL;")
            conn = sqlite3.connect(":memory:")
            with self.assertRaises(MigrationError):
                run_migrations(conn, migrations_dir)
            rows = conn.execute(
                "SELECT * FROM schema_migrations WHERE version = '0001_bad'"
            ).fetchall()
            self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
