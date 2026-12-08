"""Tier 4: Property-based randomized fuzz tests for LedgerService invariants."""

import random

from app.sut import LedgerService


def test_randomized_order_and_refund_conservation_invariants() -> None:
    """Fuzz 60 randomized operations verifying balance & stock conservation."""
    rng = random.Random(20261208)  # nosec B311
    sut = LedgerService()
    initial_balance = 5000.0
    initial_stock = 100
    sut.create_account("fuzz-acct", initial_balance=initial_balance)
    sut.add_sku("FUZZ", unit_price=12.5, stock=initial_stock)

    total_deposited = initial_balance
    active_orders: list[str] = []

    for _ in range(60):
        action = rng.choice(["deposit", "order", "order", "refund"])
        if action == "deposit":
            amt = round(rng.uniform(5.0, 150.0), 2)
            sut.deposit("fuzz-acct", amt)
            total_deposited = round(total_deposited + amt, 2)
        elif action == "order":
            qty = rng.randint(1, 15)
            try:
                order = sut.place_order("fuzz-acct", "FUZZ", qty)
                active_orders.append(str(order["order_id"]))
            except ValueError:
                pass
        elif action == "refund" and active_orders:
            oid = active_orders.pop(rng.randrange(len(active_orders)))
            sut.refund_order(oid)

    # Invariant 1: non-negative balance and stock
    acc = sut.accounts["fuzz-acct"]
    item = sut.inventory["FUZZ"]
    assert acc.balance >= 0.0
    assert item.stock >= 0

    # Invariant 2: stock + fulfilled quantities == initial_stock
    fulfilled_qty = sum(
        int(o["quantity"]) for o in sut.orders.values() if o["status"] == "fulfilled"
    )
    assert item.stock + fulfilled_qty == initial_stock

    # Invariant 3: balance + fulfilled order totals == total_deposited
    fulfilled_spend = round(
        sum(
            float(o["total"]) for o in sut.orders.values() if o["status"] == "fulfilled"
        ),
        2,
    )
    assert round(acc.balance + fulfilled_spend, 2) == total_deposited
