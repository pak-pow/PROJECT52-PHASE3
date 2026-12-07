"""Baseline smoke tests for LedgerService System Under Test (SUT)."""

import pytest

from app.sut import LedgerService


def test_ledger_service_baseline_order_and_refund() -> None:
    """Verify account creation, deposit, order checkout, and refund."""
    sut = LedgerService()
    acc = sut.create_account("acct-1", initial_balance=500.0)
    assert acc.balance == 500.0
    assert sut.deposit("acct-1", 100.0) == 600.0

    item = sut.add_sku("SKU-1", unit_price=20.0, stock=15)
    assert item.available == 15

    order = sut.place_order("acct-1", "SKU-1", quantity=10)
    assert order["status"] == "fulfilled"
    assert order["discount"] == 20.0
    assert order["tax"] == 14.4
    assert order["total"] == 194.4
    assert sut.accounts["acct-1"].balance == 405.6
    assert sut.inventory["SKU-1"].stock == 5

    refunded = sut.refund_order(str(order["order_id"]))
    assert refunded["status"] == "refunded"
    assert sut.accounts["acct-1"].balance == 600.0
    assert sut.inventory["SKU-1"].stock == 15


def test_ledger_service_validation_guards() -> None:
    """Verify baseline error paths on invalid inputs."""
    sut = LedgerService()
    sut.create_account("acct-2", initial_balance=10.0)
    sut.add_sku("SKU-2", unit_price=50.0, stock=2)

    with pytest.raises(ValueError):
        sut.place_order("acct-2", "SKU-2", quantity=5)
    with pytest.raises(ValueError):
        sut.place_order("acct-2", "SKU-2", quantity=1)
