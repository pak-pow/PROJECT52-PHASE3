"""CoverageReport Data Access Object for PulseTest."""

import sqlite3
from typing import Any, Dict, List


class CoverageReportDAO:
    """Persistence operations for per-module statement coverage."""

    @staticmethod
    def record(
        conn: sqlite3.Connection,
        run_id: int,
        module_name: str,
        statements: int,
        missed: int,
        coverage_pct: float,
    ) -> None:
        """Store module-level coverage for a test run."""
        conn.execute(
            """
            INSERT INTO coverage_reports (
                run_id, module_name, statements, missed, coverage_pct
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                run_id,
                module_name,
                int(statements),
                int(missed),
                round(float(coverage_pct), 2),
            ),
        )
        conn.commit()

    @staticmethod
    def list_for_run(conn: sqlite3.Connection, run_id: int) -> List[Dict[str, Any]]:
        """Return module coverage rows for a run."""
        rows = conn.execute(
            """
            SELECT * FROM coverage_reports
            WHERE run_id = ?
            ORDER BY module_name ASC
            """,
            (run_id,),
        ).fetchall()
        return [dict(r) for r in rows]
