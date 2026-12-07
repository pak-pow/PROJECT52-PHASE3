"""TestRun Data Access Object for PulseTest."""

import sqlite3
from typing import Any, Dict, List, Optional


class TestRunDAO:
    """Persistence operations for test execution runs."""

    @staticmethod
    def create(
        conn: sqlite3.Connection,
        suite_name: str,
        trigger_source: str = "manual",
        status: str = "running",
        total_tests: int = 0,
        passed_tests: int = 0,
        failed_tests: int = 0,
        skipped_tests: int = 0,
        duration_ms: float = 0.0,
        coverage_pct: float = 0.0,
    ) -> Dict[str, Any]:
        """Insert a new test run record."""
        cursor = conn.execute(
            """
            INSERT INTO test_runs (
                suite_name, trigger_source, status, total_tests,
                passed_tests, failed_tests, skipped_tests,
                duration_ms, coverage_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                suite_name,
                trigger_source,
                status,
                total_tests,
                passed_tests,
                failed_tests,
                skipped_tests,
                round(float(duration_ms), 2),
                round(float(coverage_pct), 2),
            ),
        )
        conn.commit()
        run = TestRunDAO.get_by_id(conn, cursor.lastrowid)
        if not run:
            raise RuntimeError("Failed to retrieve created test run.")
        return run

    @staticmethod
    def get_by_id(conn: sqlite3.Connection, run_id: int) -> Optional[Dict[str, Any]]:
        """Fetch a single test run by ID."""
        row = conn.execute("SELECT * FROM test_runs WHERE id = ?", (run_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_recent(conn: sqlite3.Connection, limit: int = 25) -> List[Dict[str, Any]]:
        """List recent test runs newest first."""
        rows = conn.execute(
            "SELECT * FROM test_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def finalize(
        conn: sqlite3.Connection,
        run_id: int,
        status: str,
        total_tests: int,
        passed_tests: int,
        failed_tests: int,
        skipped_tests: int,
        duration_ms: float,
        coverage_pct: float,
    ) -> Optional[Dict[str, Any]]:
        """Update a test run with final execution metrics."""
        conn.execute(
            """
            UPDATE test_runs
            SET status = ?, total_tests = ?, passed_tests = ?,
                failed_tests = ?, skipped_tests = ?,
                duration_ms = ?, coverage_pct = ?
            WHERE id = ?
            """,
            (
                status,
                total_tests,
                passed_tests,
                failed_tests,
                skipped_tests,
                round(float(duration_ms), 2),
                round(float(coverage_pct), 2),
                run_id,
            ),
        )
        conn.commit()
        return TestRunDAO.get_by_id(conn, run_id)
