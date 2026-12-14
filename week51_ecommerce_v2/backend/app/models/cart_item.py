"""CartItem Data Access Object for PulseCart v2."""

import sqlite3
from typing import Any, Dict, List


class CartItemDAO:
    """Persistence operations for persistent per-user shopping carts."""

    @staticmethod
    def upsert_item(
        conn: sqlite3.Connection, user_id: int, product_id: int, quantity: int
    ) -> None:
        """Set or update quantity for a product in a user's cart."""
        conn.execute(
            """
            INSERT INTO cart_items (user_id, product_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, product_id) DO UPDATE SET
                quantity = excluded.quantity,
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, product_id, int(quantity)),
        )
        conn.commit()

    @staticmethod
    def remove_item(conn: sqlite3.Connection, user_id: int, product_id: int) -> bool:
        """Remove a single product from a user's cart."""
        cursor = conn.execute(
            "DELETE FROM cart_items WHERE user_id = ? AND product_id = ?",
            (user_id, product_id),
        )
        conn.commit()
        return cursor.rowcount > 0

    @staticmethod
    def clear_cart(conn: sqlite3.Connection, user_id: int) -> None:
        """Delete all items from a user's cart."""
        conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))
        conn.commit()

    @staticmethod
    def list_for_user(conn: sqlite3.Connection, user_id: int) -> List[Dict[str, Any]]:
        """Return cart items joined with product pricing and stock info."""
        rows = conn.execute(
            """
            SELECT c.id, c.user_id, c.product_id, c.quantity,
                   p.sku, p.name, p.price, p.stock, p.reserved_stock,
                   (p.stock - p.reserved_stock) AS available_stock
            FROM cart_items c
            JOIN products p ON p.id = c.product_id
            WHERE c.user_id = ?
            ORDER BY c.id ASC
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
