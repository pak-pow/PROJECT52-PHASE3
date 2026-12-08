"""Tier 2: Integration tests combining LedgerService SUT and SQLite telemetry."""

import sqlite3

from app.models import TestCaseDAO, TestRunDAO
from app.sut import LedgerService


def test_sut_execution_persists_telemetry_run(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify SUT workflow outcomes persist cleanly in SQLite WAL telemetry."""
    run = TestRunDAO.create(
        db_conn, suite_name="sut_integration", trigger_source="pytest"
    )
    sut = LedgerService()
    sut.create_account("int-user", initial_balance=1000.0)
    sut.add_sku("GPU", unit_price=250.0, stock=4)

    order = sut.place_order("int-user", "GPU", 2)
    assert order["status"] == "fulfilled"
    TestCaseDAO.record(
        db_conn,
        run["id"],
        "tests/test_sut_integration.py::place_order",
        "integration",
        "passed",
        3.5,
    )

    refund = sut.refund_order(str(order["order_id"]))
    assert refund["status"] == "refunded"
    TestCaseDAO.record(
        db_conn,
        run["id"],
        "tests/test_sut_integration.py::refund_order",
        "integration",
        "passed",
        2.1,
    )

    finalized = TestRunDAO.finalize(db_conn, run["id"], "passed", 2, 2, 0, 0, 5.6, 98.0)
    assert finalized is not None
    assert finalized["passed_tests"] == 2
    assert len(TestCaseDAO.list_for_run(db_conn, run["id"])) == 2
