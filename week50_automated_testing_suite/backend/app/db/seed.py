"""Idempotent seed data generator for PulseTest quality gates and baseline run."""

import sqlite3

from app.models.coverage_report import CoverageReportDAO
from app.models.quality_gate import QualityGateDAO
from app.models.test_case import TestCaseDAO
from app.models.test_run import TestRunDAO


def seed_database(conn: sqlite3.Connection) -> None:
    """Seed default quality gate policy and initial baseline telemetry run."""
    QualityGateDAO.upsert(
        conn,
        policy_name="production",
        min_pass_rate=100.0,
        min_coverage_pct=90.0,
        min_mutation_score=75.0,
        max_lint_issues=0,
        max_security_issues=0,
    )

    if not TestRunDAO.list_recent(conn, limit=1):
        run = TestRunDAO.create(
            conn,
            suite_name="baseline_pyramid",
            trigger_source="seed",
            status="passed",
            total_tests=4,
            passed_tests=4,
            failed_tests=0,
            skipped_tests=0,
            duration_ms=42.5,
            coverage_pct=95.0,
        )
        for node_id, tier in (
            ("tests/test_sut_unit.py::test_deposit_and_withdraw", "unit"),
            ("tests/test_sut_integration.py::test_checkout_flow", "integration"),
            ("tests/test_sut_contract.py::test_order_envelope", "contract"),
            ("tests/test_sut_fuzz.py::test_conservation_invariant", "fuzz"),
        ):
            TestCaseDAO.record(conn, run["id"], node_id, tier, "passed", 10.2)

        CoverageReportDAO.record(
            conn, run["id"], "app.sut.ledger_service", 90, 4, 95.56
        )
