"""Order and OrderItem Data Access Object for PulseCart v2."""

import sqlite3
from typing import Any, Dict, List, Optional


class OrderDAO:
    """Persistence operations for orders and line items."""

    @staticmethod
    def create(
        conn: sqlite3.Connection,
        user_id: int,
        subtotal: float,
        discount_amount: float,
        shipping_fee: float,
        tax_amount: float,
        total_amount: float,
        items: List[Dict[str, Any]],
        idempotency_key: Optional[str] = None,
        promo_code: Optional[str] = None,
        shipping_address: str = "",
        status: str = "paid",
    ) -> Dict[str, Any]:
        """Insert an order and its line items."""
        cursor = conn.execute(
            """
            INSERT INTO orders (
                user_id, idempotency_key, status, subtotal,
                discount_amount, shipping_fee, tax_amount,
                total_amount, promo_code, shipping_address
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                idempotency_key,
                status,
                round(float(subtotal), 2),
                round(float(discount_amount), 2),
                round(float(shipping_fee), 2),
                round(float(tax_amount), 2),
                round(float(total_amount), 2),
                promo_code,
                shipping_address.strip(),
            ),
        )
        order_id = cursor.lastrowid
        for item in items:
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id, product_id, sku, product_name,
                    unit_price, quantity, line_total
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    int(item["product_id"]),
                    item["sku"],
                    item["product_name"],
                    round(float(item["unit_price"]), 2),
                    int(item["quantity"]),
                    round(float(item["line_total"]), 2),
                ),
            )
        conn.commit()
        order = OrderDAO.get_by_id(conn, order_id)
        if not order:
            raise RuntimeError("Failed to retrieve created order.")
        return order

    @staticmethod
    def get_by_id(conn: sqlite3.Connection, order_id: int) -> Optional[Dict[str, Any]]:
        """Fetch an order with its line items."""
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            return None
        order = dict(row)
        item_rows = conn.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC",
            (order_id,),
        ).fetchall()
        order["items"] = [dict(r) for r in item_rows]
        return order

    @staticmethod
    def get_by_idempotency_key(
        conn: sqlite3.Connection, key: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch an order by idempotency key."""
        row = conn.execute(
            "SELECT id FROM orders WHERE idempotency_key = ?", (key,)
        ).fetchone()
        if not row:
            return None
        return OrderDAO.get_by_id(conn, int(row["id"]))

    @staticmethod
    def list_for_user(conn: sqlite3.Connection, user_id: int) -> List[Dict[str, Any]]:
        """List orders belonging to a specific customer."""
        rows = conn.execute(
            "SELECT id FROM orders WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ).fetchall()
        return [
            order
            for r in rows
            if (order := OrderDAO.get_by_id(conn, int(r["id"]))) is not None
        ]

    @staticmethod
    def list_all(
        conn: sqlite3.Connection, status: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List all orders (admin view), optionally filtered by status."""
        if status:
            rows = conn.execute(
                "SELECT id FROM orders WHERE status = ? ORDER BY id DESC",
                (status,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT id FROM orders ORDER BY id DESC").fetchall()
        return [
            order
            for r in rows
            if (order := OrderDAO.get_by_id(conn, int(r["id"]))) is not None
        ]

    @staticmethod
    def update_status(
        conn: sqlite3.Connection, order_id: int, new_status: str
    ) -> Optional[Dict[str, Any]]:
        """Update order status."""
        conn.execute(
            """
            UPDATE orders
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (new_status, order_id),
        )
        conn.commit()
        return OrderDAO.get_by_id(conn, order_id)
