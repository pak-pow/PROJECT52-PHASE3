"""QualityGate Data Access Object for PulseTest."""

import sqlite3
from typing import Any, Dict, Optional


class QualityGateDAO:
    """Persistence operations for configurable CI/CD quality gate policies."""

    @staticmethod
    def upsert(
        conn: sqlite3.Connection,
        policy_name: str,
        min_pass_rate: float = 100.0,
        min_coverage_pct: float = 90.0,
        min_mutation_score: float = 75.0,
        max_lint_issues: int = 0,
        max_security_issues: int = 0,
    ) -> Dict[str, Any]:
        """Create or update a named quality gate policy."""
        conn.execute(
            """
            INSERT INTO quality_gates (
                policy_name, min_pass_rate, min_coverage_pct,
                min_mutation_score, max_lint_issues, max_security_issues
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(policy_name) DO UPDATE SET
                min_pass_rate = excluded.min_pass_rate,
                min_coverage_pct = excluded.min_coverage_pct,
                min_mutation_score = excluded.min_mutation_score,
                max_lint_issues = excluded.max_lint_issues,
                max_security_issues = excluded.max_security_issues,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                policy_name,
                float(min_pass_rate),
                float(min_coverage_pct),
                float(min_mutation_score),
                int(max_lint_issues),
                int(max_security_issues),
            ),
        )
        conn.commit()
        policy = QualityGateDAO.get_by_name(conn, policy_name)
        if not policy:
            raise RuntimeError("Failed to retrieve quality gate policy.")
        return policy

    @staticmethod
    def get_by_name(
        conn: sqlite3.Connection, policy_name: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch a quality gate policy by name."""
        row = conn.execute(
            "SELECT * FROM quality_gates WHERE policy_name = ?", (policy_name,)
        ).fetchone()
        return dict(row) if row else None
