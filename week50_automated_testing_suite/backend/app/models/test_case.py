"""TestCase Data Access Object for PulseTest."""

import sqlite3
from typing import Any, Dict, List, Optional


class TestCaseDAO:
    """Persistence operations for individual test case outcomes."""

    @staticmethod
    def record(
        conn: sqlite3.Connection,
        run_id: int,
        node_id: str,
        suite_tier: str,
        status: str,
        duration_ms: float = 0.0,
        error_message: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Insert a single test case result."""
        cursor = conn.execute(
            """
            INSERT INTO test_cases (
                run_id, node_id, suite_tier, status, duration_ms, error_message
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                node_id,
                suite_tier,
                status,
                round(float(duration_ms), 2),
                error_message,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM test_cases WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        if not row:
            raise RuntimeError("Failed to retrieve test case.")
        return dict(row)

    @staticmethod
    def list_for_run(conn: sqlite3.Connection, run_id: int) -> List[Dict[str, Any]]:
        """List all test cases belonging to a specific run."""
        rows = conn.execute(
            "SELECT * FROM test_cases WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def list_history_grouped(
        conn: sqlite3.Connection, recent_runs: int = 10
    ) -> List[Dict[str, Any]]:
        """Fetch recent test case statuses chronologically for flaky analysis."""
        rows = conn.execute(
            """
            SELECT tc.node_id, tc.suite_tier, tc.status, tc.run_id
            FROM test_cases tc
            JOIN (
                SELECT id FROM test_runs ORDER BY id DESC LIMIT ?
            ) rr ON rr.id = tc.run_id
            ORDER BY tc.node_id ASC, tc.run_id ASC
            """,
            (recent_runs,),
        ).fetchall()
        return [dict(r) for r in rows]
