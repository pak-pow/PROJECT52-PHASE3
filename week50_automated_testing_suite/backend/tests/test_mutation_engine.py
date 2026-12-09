"""Unit tests for AST-based MutationEngine."""

import sqlite3
import types
from pathlib import Path

from app.services.mutation_engine import MutationEngine


def test_discover_mutants_operators() -> None:
    """Verify BinOp, Compare, and BoolConstant mutant discovery."""
    sample = (
        "def calc(a, b):\n"
        "    flag = True\n"
        "    if a >= b and flag:\n"
        "        return a + b\n"
        "    return a - b\n"
    )
    mutants = MutationEngine.discover_mutants(sample, max_mutants=10)
    op_types = {m.operator_type for m in mutants}
    assert "BoolConstant" in op_types
    assert "Compare" in op_types
    assert "BinOp" in op_types
    assert len(mutants) >= 4


def test_mutation_campaign_killed_vs_survived(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify strong suite kills mutants on LedgerService while weak suite misses."""
    sut_path = Path(__file__).resolve().parents[1] / "app" / "sut" / "ledger_service.py"

    def _strong_suite(mod: types.ModuleType) -> None:
        svc = mod.LedgerService()
        zero_acc = svc.create_account("zero", initial_balance=0.0)
        assert zero_acc.balance == 0.0
        assert zero_acc.frozen is False
        acc = svc.create_account("m1", initial_balance=500.0)
        assert svc.deposit("m1", 50.0) == 550.0
        try:
            svc.deposit("m1", 0.0)
            raise AssertionError("Expected ValueError for zero deposit")
        except ValueError:
            pass
        svc.add_sku("EMPTY", unit_price=10.0, stock=0)
        svc.add_sku("SKU", unit_price=10.0, stock=20)
        no_disc = svc.calculate_order_total(10.0, 9)
        assert no_disc["discount"] == 0.0
        with_disc = svc.calculate_order_total(10.0, 10)
        assert with_disc["discount"] == 10.0
        assert with_disc["total"] == 97.2
        order = svc.place_order("m1", "SKU", 10)
        assert order["status"] == "fulfilled"
        assert acc.balance == 452.8
        svc.refund_order(str(order["order_id"]))
        assert acc.balance == 550.0

    strong_run = MutationEngine.run_campaign(
        db_conn, sut_path, _strong_suite, max_mutants=12
    )
    assert strong_run["total_mutants"] == 12
    assert strong_run["killed_mutants"] >= 8
    assert strong_run["mutation_score"] >= 65.0

    def _weak_suite(mod: types.ModuleType) -> None:
        # Only checks instantiation -> lets logic mutants survive
        assert mod.LedgerService() is not None

    weak_run = MutationEngine.run_campaign(
        db_conn, sut_path, _weak_suite, max_mutants=5
    )
    assert weak_run["survived_mutants"] == 5
    assert weak_run["mutation_score"] == 0.0
