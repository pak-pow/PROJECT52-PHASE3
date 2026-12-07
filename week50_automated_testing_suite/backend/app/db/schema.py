"""SQLite telemetry schema DDL and initializer for PulseTest."""

from contextlib import closing
from pathlib import Path
from typing import Union

from app.db.connection import get_db_connection

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS test_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    suite_name TEXT NOT NULL,
    trigger_source TEXT NOT NULL DEFAULT 'manual',
    status TEXT NOT NULL CHECK (status IN ('running', 'passed', 'failed')),
    total_tests INTEGER NOT NULL DEFAULT 0 CHECK (total_tests >= 0),
    passed_tests INTEGER NOT NULL DEFAULT 0 CHECK (passed_tests >= 0),
    failed_tests INTEGER NOT NULL DEFAULT 0 CHECK (failed_tests >= 0),
    skipped_tests INTEGER NOT NULL DEFAULT 0 CHECK (skipped_tests >= 0),
    duration_ms REAL NOT NULL DEFAULT 0.0 CHECK (duration_ms >= 0.0),
    coverage_pct REAL NOT NULL DEFAULT 0.0 CHECK (coverage_pct >= 0.0),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS test_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    node_id TEXT NOT NULL,
    suite_tier TEXT NOT NULL CHECK (
        suite_tier IN ('unit', 'integration', 'contract', 'fuzz', 'e2e')
    ),
    status TEXT NOT NULL CHECK (status IN ('passed', 'failed', 'skipped')),
    duration_ms REAL NOT NULL DEFAULT 0.0 CHECK (duration_ms >= 0.0),
    error_message TEXT,
    FOREIGN KEY (run_id) REFERENCES test_runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS coverage_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    module_name TEXT NOT NULL,
    statements INTEGER NOT NULL DEFAULT 0 CHECK (statements >= 0),
    missed INTEGER NOT NULL DEFAULT 0 CHECK (missed >= 0),
    coverage_pct REAL NOT NULL DEFAULT 0.0 CHECK (coverage_pct >= 0.0),
    FOREIGN KEY (run_id) REFERENCES test_runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS mutation_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_module TEXT NOT NULL,
    total_mutants INTEGER NOT NULL DEFAULT 0 CHECK (total_mutants >= 0),
    killed_mutants INTEGER NOT NULL DEFAULT 0 CHECK (killed_mutants >= 0),
    survived_mutants INTEGER NOT NULL DEFAULT 0 CHECK (survived_mutants >= 0),
    mutation_score REAL NOT NULL DEFAULT 0.0 CHECK (mutation_score >= 0.0),
    details_json TEXT NOT NULL DEFAULT '[]',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS quality_gates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    policy_name TEXT NOT NULL UNIQUE,
    min_pass_rate REAL NOT NULL DEFAULT 100.0,
    min_coverage_pct REAL NOT NULL DEFAULT 90.0,
    min_mutation_score REAL NOT NULL DEFAULT 75.0,
    max_lint_issues INTEGER NOT NULL DEFAULT 0,
    max_security_issues INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_test_cases_run_id ON test_cases(run_id);
CREATE INDEX IF NOT EXISTS idx_test_cases_node_id ON test_cases(node_id);
CREATE INDEX IF NOT EXISTS idx_coverage_run_id ON coverage_reports(run_id);
"""


def init_db(
    db_path: Union[str, Path, None] = None,
    seed_defaults: bool = False,
) -> None:
    """Create schema tables/indexes and optionally populate baseline data."""
    with closing(get_db_connection(db_path)) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.commit()

        if seed_defaults:
            from app.db.seed import seed_database

            seed_database(conn)
