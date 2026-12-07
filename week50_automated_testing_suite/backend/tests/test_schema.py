"""Schema integrity tests for PulseTest SQLite telemetry tables."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.db.connection import get_db_connection
from app.db.schema import init_db


def test_all_expected_tables_exist(tmp_path: Path) -> None:
    """Verify all 5 telemetry tables are created."""
    db_file = tmp_path / "schema.db"
    init_db(db_path=db_file, seed_defaults=False)

    with closing(get_db_connection(db_file)) as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        names = {r["name"] for r in rows}

    expected = {
        "test_runs",
        "test_cases",
        "coverage_reports",
        "mutation_runs",
        "quality_gates",
    }
    assert expected.issubset(names)


def test_schema_check_constraints_enforced(tmp_path: Path) -> None:
    """Verify CHECK constraints reject invalid test_run statuses."""
    db_file = tmp_path / "constraints.db"
    init_db(db_path=db_file, seed_defaults=False)

    with closing(get_db_connection(db_file)) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("""
                INSERT INTO test_runs (suite_name, status)
                VALUES ('bad_suite', 'unknown_status')
                """)
