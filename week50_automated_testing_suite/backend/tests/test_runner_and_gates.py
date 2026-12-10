"""Unit tests for RunnerEngine, RegressionDetector, and GateEvaluator."""

import sqlite3

import pytest

from app.models import MutationRunDAO, TestCaseDAO, TestRunDAO
from app.services import GateEvaluator, RegressionDetector, RunnerEngine


def test_runner_engine_executes_unit_suite_and_persists_coverage(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify RunnerEngine runs pytest on unit suite and records telemetry."""
    suites = RunnerEngine.list_suites()
    assert any(s["name"] == "full_pyramid" for s in suites)

    run = RunnerEngine.execute_suite(db_conn, suite_name="unit", trigger_source="test")
    assert run["status"] == "passed"
    assert run["total_tests"] >= 3
    assert run["passed_tests"] == run["total_tests"]
    assert run["coverage_pct"] >= 80.0

    with pytest.raises(ValueError):
        RunnerEngine.execute_suite(db_conn, suite_name="nonexistent")


def test_regression_and_flaky_detection(db_conn: sqlite3.Connection) -> None:
    """Verify RegressionDetector identifies newly broken and oscillating tests."""
    r1 = TestRunDAO.create(
        db_conn, "unit", status="passed", total_tests=2, passed_tests=2
    )
    TestCaseDAO.record(db_conn, r1["id"], "t::stable", "unit", "passed", 1.0)
    TestCaseDAO.record(db_conn, r1["id"], "t::flaky", "unit", "passed", 1.0)

    r2 = TestRunDAO.create(
        db_conn, "unit", status="failed", total_tests=2, passed_tests=1, failed_tests=1
    )
    TestCaseDAO.record(db_conn, r2["id"], "t::stable", "unit", "passed", 1.0)
    TestCaseDAO.record(
        db_conn, r2["id"], "t::flaky", "unit", "failed", 1.0, "AssertionError"
    )

    regressions = RegressionDetector.detect_regressions(db_conn)
    assert len(regressions) == 1
    assert regressions[0]["node_id"] == "t::flaky"

    r3 = TestRunDAO.create(
        db_conn, "unit", status="passed", total_tests=2, passed_tests=2
    )
    TestCaseDAO.record(db_conn, r3["id"], "t::stable", "unit", "passed", 1.0)
    TestCaseDAO.record(db_conn, r3["id"], "t::flaky", "unit", "passed", 1.0)

    flaky = RegressionDetector.detect_flaky_tests(db_conn, recent_runs=5)
    assert len(flaky) == 1
    assert flaky[0]["node_id"] == "t::flaky"
    assert flaky[0]["transitions"] == 2
    assert flaky[0]["flakiness_score"] == 1.0


def test_gate_evaluator_pass_and_fail_thresholds(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify GateEvaluator enforces pass_rate, coverage, mutation, and lint."""
    # Seeded run has 100% pass rate and 95% coverage, but no mutation run yet -> fails
    fail_eval = GateEvaluator.evaluate(db_conn, policy_name="production")
    assert fail_eval["passed"] is False

    MutationRunDAO.record(
        db_conn,
        target_module="ledger_service.py",
        total_mutants=10,
        killed_mutants=9,
        survived_mutants=1,
        mutation_score=90.0,
        details=[],
    )
    pass_eval = GateEvaluator.evaluate(
        db_conn, policy_name="production", lint_issues=0, security_issues=0
    )
    assert pass_eval["passed"] is True

    lint_fail = GateEvaluator.evaluate(db_conn, policy_name="production", lint_issues=2)
    assert lint_fail["passed"] is False

    with pytest.raises(ValueError):
        GateEvaluator.evaluate(db_conn, policy_name="missing_policy")
