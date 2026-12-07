"""MutationRun Data Access Object for PulseTest."""

import json
import sqlite3
from typing import Any, Dict, List


class MutationRunDAO:
    """Persistence operations for AST mutation testing runs."""

    @staticmethod
    def record(
        conn: sqlite3.Connection,
        target_module: str,
        total_mutants: int,
        killed_mutants: int,
        survived_mutants: int,
        mutation_score: float,
        details: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Insert a completed mutation test run."""
        cursor = conn.execute(
            """
            INSERT INTO mutation_runs (
                target_module, total_mutants, killed_mutants,
                survived_mutants, mutation_score, details_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                target_module,
                int(total_mutants),
                int(killed_mutants),
                int(survived_mutants),
                round(float(mutation_score), 2),
                json.dumps(details),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM mutation_runs WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        if not row:
            raise RuntimeError("Failed to retrieve mutation run.")
        item = dict(row)
        item["details"] = json.loads(item["details_json"])
        return item

    @staticmethod
    def list_recent(conn: sqlite3.Connection, limit: int = 10) -> List[Dict[str, Any]]:
        """List recent mutation runs newest first."""
        rows = conn.execute(
            "SELECT * FROM mutation_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        results: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item["details_json"])
            results.append(item)
        return results
