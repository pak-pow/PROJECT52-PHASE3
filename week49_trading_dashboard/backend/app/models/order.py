"""Order Data Access Object for PulseTrade."""

import sqlite3
from typing import Any, Dict, List, Optional


class OrderDAO:
    """Persistence operations for trading orders."""

    @staticmethod
    def create(
        conn: sqlite3.Connection,
        user_id: int,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        limit_price: Optional[float] = None,
        stop_price: Optional[float] = None,
        status: str = "open",
    ) -> Dict[str, Any]:
        """Insert a new order and return the created row."""
        cursor = conn.execute(
            """
            INSERT INTO orders (
                user_id, symbol, side, order_type, quantity,
                filled_quantity, limit_price, stop_price, status
            ) VALUES (?, ?, ?, ?, ?, 0.0, ?, ?, ?)
            """,
            (
                user_id,
                symbol.strip().upper(),
                side.upper(),
                order_type.upper(),
                round(float(quantity), 6),
                round(float(limit_price), 4) if limit_price is not None else None,
                round(float(stop_price), 4) if stop_price is not None else None,
                status,
            ),
        )
        conn.commit()
        order = OrderDAO.get_by_id(conn, cursor.lastrowid)
        if not order:
            raise RuntimeError("Failed to retrieve created order.")
        return order

    @staticmethod
    def get_by_id(conn: sqlite3.Connection, order_id: int) -> Optional[Dict[str, Any]]:
        """Fetch an order by ID."""
        row = conn.execute(
            "SELECT * FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_for_user(
        conn: sqlite3.Connection,
        user_id: int,
        status: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """List orders belonging to a user, optionally filtered by status."""
        if status:
            rows = conn.execute(
                """
                SELECT * FROM orders
                WHERE user_id = ? AND status = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
                """,
                (user_id, status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM orders
                WHERE user_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def list_open_for_symbol(
        conn: sqlite3.Connection, symbol: str
    ) -> List[Dict[str, Any]]:
        """List active open or partially filled orders for an equity symbol."""
        rows = conn.execute(
            """
            SELECT * FROM orders
            WHERE symbol = ? AND status IN ('open', 'partially_filled')
            ORDER BY created_at ASC, id ASC
            """,
            (symbol.strip().upper(),),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def update_fill(
        conn: sqlite3.Connection,
        order_id: int,
        filled_quantity: float,
        status: str,
    ) -> Optional[Dict[str, Any]]:
        """Update filled quantity and status for an order."""
        conn.execute(
            """
            UPDATE orders
            SET filled_quantity = ?, status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (round(float(filled_quantity), 6), status, order_id),
        )
        conn.commit()
        return OrderDAO.get_by_id(conn, order_id)

    @staticmethod
    def cancel(conn: sqlite3.Connection, order_id: int) -> Optional[Dict[str, Any]]:
        """Mark an open or partially filled order as canceled."""
        conn.execute(
            """
            UPDATE orders
            SET status = 'canceled', updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status IN ('open', 'partially_filled')
            """,
            (order_id,),
        )
        conn.commit()
        return OrderDAO.get_by_id(conn, order_id)
