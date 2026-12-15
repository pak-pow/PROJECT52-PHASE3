"""Atomic inventory management with optimistic concurrency and audit ledger."""

import sqlite3
from typing import Any, Dict, List, Optional

from app.models.inventory_movement import InventoryMovementDAO
from app.models.product import ProductDAO


class InventoryError(ValueError):
    """Base error for inventory operations."""


class OutOfStockError(InventoryError):
    """Raised when requested quantity exceeds available stock."""


class InventoryService:
    """Coordinates optimistic stock reservations, commits, restocks, and alerts."""

    @staticmethod
    def reserve_stock(
        conn: sqlite3.Connection,
        product_id: int,
        quantity: int,
        reference_id: Optional[str] = None,
        max_retries: int = 4,
    ) -> Dict[str, Any]:
        """Atomically reserve available stock using optimistic version locking."""
        qty = int(quantity)
        if qty <= 0:
            raise InventoryError("Reservation quantity must be positive.")

        for _ in range(max_retries):
            prod = ProductDAO.get_by_id(conn, product_id)
            if not prod or not prod["is_active"]:
                raise InventoryError(f"Product {product_id} not found or inactive.")

            if int(prod["available_stock"]) < qty:
                raise OutOfStockError(
                    f"Insufficient stock for {prod['sku']}: "
                    f"requested {qty}, available {prod['available_stock']}."
                )

            if ProductDAO.reserve_with_version(
                conn, product_id, qty, int(prod["version"])
            ):
                InventoryMovementDAO.record(
                    conn=conn,
                    product_id=product_id,
                    movement_type="reserve",
                    quantity_delta=-qty,
                    reference_id=reference_id,
                    note="Checkout reservation",
                )
                refreshed = ProductDAO.get_by_id(conn, product_id)
                if refreshed:
                    return refreshed

        raise InventoryError(
            f"Concurrent inventory conflict reserving product {product_id}."
        )

    @staticmethod
    def release_stock(
        conn: sqlite3.Connection,
        product_id: int,
        quantity: int,
        reference_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Release previously reserved stock back to available inventory."""
        qty = int(quantity)
        if qty <= 0:
            raise InventoryError("Release quantity must be positive.")

        prod = ProductDAO.get_by_id(conn, product_id)
        if not prod:
            raise InventoryError(f"Product {product_id} not found.")

        release_qty = min(qty, int(prod["reserved_stock"]))
        conn.execute(
            """
            UPDATE products
            SET reserved_stock = MAX(0, reserved_stock - ?),
                version = version + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (release_qty, product_id),
        )
        conn.commit()

        if release_qty > 0:
            InventoryMovementDAO.record(
                conn=conn,
                product_id=product_id,
                movement_type="release",
                quantity_delta=release_qty,
                reference_id=reference_id,
                note="Reservation released",
            )
        refreshed = ProductDAO.get_by_id(conn, product_id)
        if not refreshed:
            raise RuntimeError("Failed to retrieve product after release.")
        return refreshed

    @staticmethod
    def commit_stock(
        conn: sqlite3.Connection,
        product_id: int,
        quantity: int,
        reference_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Commit reserved stock upon order fulfillment/shipment."""
        qty = int(quantity)
        if qty <= 0:
            raise InventoryError("Commit quantity must be positive.")

        prod = ProductDAO.get_by_id(conn, product_id)
        if not prod:
            raise InventoryError(f"Product {product_id} not found.")

        conn.execute(
            """
            UPDATE products
            SET stock = MAX(0, stock - ?),
                reserved_stock = MAX(0, reserved_stock - ?),
                version = version + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (qty, qty, product_id),
        )
        conn.commit()
        InventoryMovementDAO.record(
            conn=conn,
            product_id=product_id,
            movement_type="commit",
            quantity_delta=-qty,
            reference_id=reference_id,
            note="Fulfilled order stock commit",
        )
        refreshed = ProductDAO.get_by_id(conn, product_id)
        if not refreshed:
            raise RuntimeError("Failed to retrieve product after commit.")
        return refreshed

    @staticmethod
    def return_stock(
        conn: sqlite3.Connection,
        product_id: int,
        quantity: int,
        reference_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Restore physical stock on customer refund/return."""
        qty = int(quantity)
        if qty <= 0:
            raise InventoryError("Return quantity must be positive.")

        prod = ProductDAO.get_by_id(conn, product_id)
        if not prod:
            raise InventoryError(f"Product {product_id} not found.")

        conn.execute(
            """
            UPDATE products
            SET stock = stock + ?,
                version = version + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (qty, product_id),
        )
        conn.commit()
        InventoryMovementDAO.record(
            conn=conn,
            product_id=product_id,
            movement_type="return",
            quantity_delta=qty,
            reference_id=reference_id,
            note="Customer refund stock return",
        )
        refreshed = ProductDAO.get_by_id(conn, product_id)
        if not refreshed:
            raise RuntimeError("Failed to retrieve product after return.")
        return refreshed

    @staticmethod
    def restock_product(
        conn: sqlite3.Connection,
        product_id: int,
        quantity: int,
        note: str = "Admin restock",
    ) -> Dict[str, Any]:
        """Add physical inventory units to a SKU."""
        qty = int(quantity)
        if qty <= 0:
            raise InventoryError("Restock quantity must be positive.")

        prod = ProductDAO.get_by_id(conn, product_id)
        if not prod:
            raise InventoryError(f"Product {product_id} not found.")

        conn.execute(
            """
            UPDATE products
            SET stock = stock + ?,
                version = version + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (qty, product_id),
        )
        conn.commit()
        InventoryMovementDAO.record(
            conn=conn,
            product_id=product_id,
            movement_type="restock",
            quantity_delta=qty,
            reference_id="ADMIN",
            note=note,
        )
        refreshed = ProductDAO.get_by_id(conn, product_id)
        if not refreshed:
            raise RuntimeError("Failed to retrieve product after restock.")
        return refreshed

    @staticmethod
    def list_low_stock(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        """Return active products at or below their low_stock_threshold."""
        rows = conn.execute("""
            SELECT * FROM products
            WHERE is_active = 1
              AND (stock - reserved_stock) <= low_stock_threshold
            ORDER BY (stock - reserved_stock) ASC, id ASC
            """).fetchall()
        results: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["available_stock"] = max(
                0, int(item["stock"]) - int(item["reserved_stock"])
            )
            results.append(item)
        return results
