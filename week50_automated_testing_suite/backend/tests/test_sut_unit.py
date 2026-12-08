"""Tier 1: Comprehensive unit tests for LedgerService SUT."""

import pytest

from app.sut import LedgerService


def test_account_creation_and_deposit_guards() -> None:
    """Verify account creation and deposit boundary validations."""
    sut = LedgerService()
    with pytest.raises(ValueError):
        sut.create_account("  ")
    with pytest.raises(ValueError):
        sut.create_account("a1", initial_balance=-1.0)

    acc = sut.create_account("a1", initial_balance=100.0)
    assert acc.balance == 100.0

    with pytest.raises(ValueError):
        sut.create_account("a1")
    with pytest.raises(ValueError):
        sut.deposit("a1", 0.0)
    with pytest.raises(KeyError):
        sut.deposit("missing", 10.0)

    acc.frozen = True
    with pytest.raises(PermissionError):
        sut.deposit("a1", 10.0)


def test_sku_and_pricing_bulk_discount_boundary() -> None:
    """Verify SKU validation and 9 vs 10 unit bulk discount threshold."""
    sut = LedgerService()
    with pytest.raises(ValueError):
        sut.add_sku(" ", 10.0, 5)
    with pytest.raises(ValueError):
        sut.add_sku("BOOK", 0.0, 5)
    with pytest.raises(ValueError):
        sut.add_sku("BOOK", 10.0, -1)

    no_disc = LedgerService.calculate_order_total(10.0, 9)
    assert no_disc["discount"] == 0.0
    assert no_disc["subtotal"] == 90.0

    with_disc = LedgerService.calculate_order_total(10.0, 10)
    assert with_disc["discount"] == 10.0
    assert with_disc["tax"] == 7.2
    assert with_disc["total"] == 97.2

    with pytest.raises(ValueError):
        LedgerService.calculate_order_total(-5.0, 1)


def test_place_order_and_refund_error_paths() -> None:
    """Verify all error guards in place_order and refund_order."""
    sut = LedgerService()
    acc = sut.create_account("buyer", initial_balance=200.0)
    sut.add_sku("PEN", unit_price=5.0, stock=10)

    with pytest.raises(KeyError):
        sut.place_order("unknown", "PEN", 1)
    with pytest.raises(KeyError):
        sut.place_order("buyer", "UNKNOWN", 1)
    with pytest.raises(ValueError):
        sut.place_order("buyer", "PEN", 0)

    acc.frozen = True
    with pytest.raises(PermissionError):
        sut.place_order("buyer", "PEN", 1)
    acc.frozen = False

    order = sut.place_order("buyer", "PEN", 2)
    refunded = sut.refund_order(str(order["order_id"]))
    assert refunded["status"] == "refunded"

    with pytest.raises(KeyError):
        sut.refund_order("ORD-9999")
    with pytest.raises(ValueError):
        sut.refund_order(str(order["order_id"]))
