"""CI/CD Quality Gate policy evaluator for PulseTest."""

import sqlite3
from typing import Any, Dict, List

from app.models.mutation_run import MutationRunDAO
from app.models.quality_gate import QualityGateDAO
from app.models.test_run import TestRunDAO


class GateEvaluator:
    """Evaluates latest test, coverage, mutation, lint, and security metrics."""

    @staticmethod
    def evaluate(
        conn: sqlite3.Connection,
        policy_name: str = "production",
        lint_issues: int = 0,
        security_issues: int = 0,
    ) -> Dict[str, Any]:
        """Evaluate quality gate policy against latest recorded telemetry."""
        policy = QualityGateDAO.get_by_name(conn, policy_name)
        if not policy:
            raise ValueError(f"Quality gate policy '{policy_name}' not found.")

        runs = TestRunDAO.list_recent(conn, limit=1)
        latest_run = runs[0] if runs else None

        muts = MutationRunDAO.list_recent(conn, limit=1)
        latest_mut = muts[0] if muts else None

        if latest_run and int(latest_run["total_tests"]) > 0:
            pass_rate = round(
                (int(latest_run["passed_tests"]) / int(latest_run["total_tests"]))
                * 100.0,
                2,
            )
            coverage_pct = float(latest_run["coverage_pct"])
        else:
            pass_rate = 0.0
            coverage_pct = 0.0

        mutation_score = float(latest_mut["mutation_score"]) if latest_mut else 0.0

        checks: List[Dict[str, Any]] = [
            {
                "name": "pass_rate",
                "actual": pass_rate,
                "threshold": float(policy["min_pass_rate"]),
                "operator": ">=",
                "passed": pass_rate >= float(policy["min_pass_rate"]),
            },
            {
                "name": "coverage_pct",
                "actual": coverage_pct,
                "threshold": float(policy["min_coverage_pct"]),
                "operator": ">=",
                "passed": coverage_pct >= float(policy["min_coverage_pct"]),
            },
            {
                "name": "mutation_score",
                "actual": mutation_score,
                "threshold": float(policy["min_mutation_score"]),
                "operator": ">=",
                "passed": mutation_score >= float(policy["min_mutation_score"]),
            },
            {
                "name": "lint_issues",
                "actual": int(lint_issues),
                "threshold": int(policy["max_lint_issues"]),
                "operator": "<=",
                "passed": int(lint_issues) <= int(policy["max_lint_issues"]),
            },
            {
                "name": "security_issues",
                "actual": int(security_issues),
                "threshold": int(policy["max_security_issues"]),
                "operator": "<=",
                "passed": int(security_issues) <= int(policy["max_security_issues"]),
            },
        ]

        overall_passed = all(c["passed"] for c in checks)
        return {
            "policy": policy_name,
            "passed": overall_passed,
            "checks": checks,
            "latest_run_id": latest_run["id"] if latest_run else None,
            "latest_mutation_id": latest_mut["id"] if latest_mut else None,
        }
