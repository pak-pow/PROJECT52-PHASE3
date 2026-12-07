"""Unit tests for all PulseTest telemetry DAOs and seed data."""

import sqlite3

from app.db.seed import seed_database
from app.models import (
    CoverageReportDAO,
    MutationRunDAO,
    QualityGateDAO,
    TestCaseDAO,
    TestRunDAO,
)


def test_telemetry_daos_full_lifecycle(db_conn: sqlite3.Connection) -> None:
    """Verify CRUD across all five telemetry DAOs."""
    run = TestRunDAO.create(db_conn, suite_name="full_pyramid", trigger_source="ci")
    assert run["status"] == "running"

    tc = TestCaseDAO.record(
        db_conn, run["id"], "tests/test_a.py::test_x", "unit", "passed", 5.2
    )
    assert tc["status"] == "passed"
    assert len(TestCaseDAO.list_for_run(db_conn, run["id"])) == 1
    assert len(TestCaseDAO.list_history_grouped(db_conn, recent_runs=5)) >= 1

    CoverageReportDAO.record(db_conn, run["id"], "app.sut.ledger", 50, 2, 96.0)
    cov = CoverageReportDAO.list_for_run(db_conn, run["id"])
    assert len(cov) == 1 and cov[0]["coverage_pct"] == 96.0

    finalized = TestRunDAO.finalize(db_conn, run["id"], "passed", 1, 1, 0, 0, 5.2, 96.0)
    assert finalized is not None and finalized["status"] == "passed"

    mut = MutationRunDAO.record(
        db_conn,
        target_module="app/sut/ledger_service.py",
        total_mutants=10,
        killed_mutants=9,
        survived_mutants=1,
        mutation_score=90.0,
        details=[{"id": 1, "status": "killed"}],
    )
    assert mut["mutation_score"] == 90.0
    assert len(MutationRunDAO.list_recent(db_conn)) >= 1

    gate = QualityGateDAO.get_by_name(db_conn, "production")
    assert gate is not None and gate["min_coverage_pct"] == 90.0


def test_seed_idempotency(db_conn: sqlite3.Connection) -> None:
    """Verify seeding twice does not duplicate baseline runs."""
    before = len(TestRunDAO.list_recent(db_conn))
    seed_database(db_conn)
    after = len(TestRunDAO.list_recent(db_conn))
    assert before == after
