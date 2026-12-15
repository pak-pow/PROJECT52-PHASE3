"""Unit tests for InventoryService and movement audit ledger."""

import sqlite3

import pytest

from app.models import InventoryMovementDAO, ProductDAO
from app.services import InventoryError, InventoryService, OutOfStockError


def test_reserve_commit_release_and_return_lifecycle(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify full stock lifecycle and immutable movement audit entries."""
    prod = ProductDAO.get_by_sku(db_conn, "DOCK-TB4-05")
    assert prod is not None
    pid = prod["id"]
    initial_stock = prod["stock"]

    # Reserve 3 units
    reserved = InventoryService.reserve_stock(db_conn, pid, 3, reference_id="ORD-1")
    assert reserved["reserved_stock"] == 3
    assert reserved["available_stock"] == initial_stock - 3

    # Release 1 unit
    released = InventoryService.release_stock(db_conn, pid, 1, reference_id="ORD-1")
    assert released["reserved_stock"] == 2
    assert released["available_stock"] == initial_stock - 2

    # Commit remaining 2 units
    committed = InventoryService.commit_stock(db_conn, pid, 2, reference_id="ORD-1")
    assert committed["stock"] == initial_stock - 2
    assert committed["reserved_stock"] == 0

    # Return 2 units on refund
    returned = InventoryService.return_stock(db_conn, pid, 2, reference_id="ORD-1")
    assert returned["stock"] == initial_stock

    movements = InventoryMovementDAO.list_for_product(db_conn, pid)
    types = [m["movement_type"] for m in movements]
    assert {"return", "commit", "release", "reserve", "restock"}.issubset(set(types))


def test_out_of_stock_and_validation_errors(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify OutOfStockError and InventoryError on invalid operations."""
    prod = ProductDAO.get_by_sku(db_conn, "CAM-4K-07")
    assert prod is not None

    with pytest.raises(OutOfStockError):
        InventoryService.reserve_stock(db_conn, prod["id"], 999)

    with pytest.raises(InventoryError):
        InventoryService.reserve_stock(db_conn, prod["id"], 0)

    with pytest.raises(InventoryError):
        InventoryService.restock_product(db_conn, prod["id"], -5)

    with pytest.raises(InventoryError):
        InventoryService.release_stock(db_conn, 999999, 1)


def test_low_stock_alerts_and_restock(db_conn: sqlite3.Connection) -> None:
    """Verify low-stock alert query detects CAM-4K-07 and clears after restock."""
    low = InventoryService.list_low_stock(db_conn)
    assert any(item["sku"] == "CAM-4K-07" for item in low)

    cam = ProductDAO.get_by_sku(db_conn, "CAM-4K-07")
    assert cam is not None
    restocked = InventoryService.restock_product(db_conn, cam["id"], 20)
    assert restocked["available_stock"] == cam["available_stock"] + 20

    low_after = InventoryService.list_low_stock(db_conn)
    assert not any(item["sku"] == "CAM-4K-07" for item in low_after)
