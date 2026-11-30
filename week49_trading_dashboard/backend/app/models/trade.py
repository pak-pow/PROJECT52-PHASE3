"""Trade Data Access Object for PulseTrade."""

import sqlite3
from typing import Any, Dict, List, Optional


class TradeDAO:
    """Persistence operations for executed trade prints."""

    @staticmethod
    def record_trade(
        conn: sqlite3.Connection,
        symbol: str,
        price: float,
        quantity: float,
        buy_order_id: Optional[int] = None,
        sell_order_id: Optional[int] = None,
        buyer_id: Optional[int] = None,
        seller_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Record an executed trade and return the stored row."""
        cursor = conn.execute(
            """
            INSERT INTO trades (
                symbol, buy_order_id, sell_order_id,
                buyer_id, seller_id, price, quantity
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                symbol.strip().upper(),
                buy_order_id,
                sell_order_id,
                buyer_id,
                seller_id,
                round(float(price), 4),
                round(float(quantity), 6),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM trades WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        if not row:
            raise RuntimeError("Failed to retrieve recorded trade.")
        return dict(row)

    @staticmethod
    def list_for_symbol(
        conn: sqlite3.Connection, symbol: str, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """List recent executed trades for a given symbol."""
        rows = conn.execute(
            """
            SELECT * FROM trades
            WHERE symbol = ?
            ORDER BY executed_at DESC, id DESC
            LIMIT ?
            """,
            (symbol.strip().upper(), limit),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def list_for_user(
        conn: sqlite3.Connection, user_id: int, limit: int = 100
    ) -> List[Dict[str, Any]]:
        """List recent trades where user was either buyer or seller."""
        rows = conn.execute(
            """
            SELECT * FROM trades
            WHERE buyer_id = ? OR seller_id = ?
            ORDER BY executed_at DESC, id DESC
            LIMIT ?
            """,
            (user_id, user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
