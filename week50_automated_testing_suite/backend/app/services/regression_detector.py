"""Regression and flaky test detector over historical test telemetry."""

import sqlite3
from collections import defaultdict
from typing import Any, Dict, List

from app.models.test_case import TestCaseDAO
from app.models.test_run import TestRunDAO


class RegressionDetector:
    """Analyzes historical test case runs for regressions and flakiness."""

    @staticmethod
    def detect_regressions(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        """Identify tests that passed in the previous run and failed in latest."""
        recent_runs = TestRunDAO.list_recent(conn, limit=2)
        if len(recent_runs) < 2:
            return []

        latest_run = recent_runs[0]
        prev_run = recent_runs[1]

        prev_cases = {
            c["node_id"]: c for c in TestCaseDAO.list_for_run(conn, prev_run["id"])
        }
        latest_cases = TestCaseDAO.list_for_run(conn, latest_run["id"])

        regressions: List[Dict[str, Any]] = []
        for case in latest_cases:
            prev = prev_cases.get(case["node_id"])
            if prev and prev["status"] == "passed" and case["status"] == "failed":
                regressions.append(
                    {
                        "node_id": case["node_id"],
                        "suite_tier": case["suite_tier"],
                        "previous_run_id": prev_run["id"],
                        "latest_run_id": latest_run["id"],
                        "error_message": case.get("error_message"),
                    }
                )
        return regressions

    @staticmethod
    def detect_flaky_tests(
        conn: sqlite3.Connection, recent_runs: int = 10
    ) -> List[Dict[str, Any]]:
        """Detect tests that oscillate between passed and failed across runs."""
        rows = TestCaseDAO.list_history_grouped(conn, recent_runs=recent_runs)
        grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for row in rows:
            grouped[row["node_id"]].append(row)

        flaky: List[Dict[str, Any]] = []
        for node_id, history in grouped.items():
            statuses = [
                h["status"] for h in history if h["status"] in {"passed", "failed"}
            ]
            if len(statuses) < 2:
                continue

            transitions = sum(
                1 for i in range(1, len(statuses)) if statuses[i] != statuses[i - 1]
            )
            if transitions > 0:
                score = round(transitions / (len(statuses) - 1), 2)
                flaky.append(
                    {
                        "node_id": node_id,
                        "suite_tier": history[-1]["suite_tier"],
                        "observations": len(statuses),
                        "transitions": transitions,
                        "flakiness_score": score,
                        "statuses": statuses,
                    }
                )

        flaky.sort(key=lambda item: item["flakiness_score"], reverse=True)
        return flaky
