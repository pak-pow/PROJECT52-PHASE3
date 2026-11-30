"""Position Data Access Object for PulseTrade."""

import sqlite3
from typing import Any, Dict, List, Optional


class PositionDAO:
    """Persistence operations for user equity holdings and cost basis."""

    @staticmethod
    def get_position(
        conn: sqlite3.Connection, user_id: int, symbol: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch a user's position in a specific symbol."""
        row = conn.execute(
            """
            SELECT * FROM positions
            WHERE user_id = ? AND symbol = ?
            """,
            (user_id, symbol.strip().upper()),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_for_user(conn: sqlite3.Connection, user_id: int) -> List[Dict[str, Any]]:
        """List all non-zero positions for a user joined with asset quotes."""
        rows = conn.execute(
            """
            SELECT p.*, a.name AS asset_name, a.last_price, a.prev_close
            FROM positions p
            JOIN assets a ON a.symbol = p.symbol
            WHERE p.user_id = ? AND p.quantity > 0
            ORDER BY p.symbol ASC
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def upsert_position(
        conn: sqlite3.Connection,
        user_id: int,
        symbol: str,
        quantity: float,
        reserved_quantity: float,
        avg_cost: float,
        realized_pnl: float = 0.0,
    ) -> Dict[str, Any]:
        """Insert or update a user's position row."""
        norm_symbol = symbol.strip().upper()
        conn.execute(
            """
            INSERT INTO positions (
                user_id, symbol, quantity, reserved_quantity,
                avg_cost, realized_pnl
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, symbol) DO UPDATE SET
                quantity = excluded.quantity,
                reserved_quantity = excluded.reserved_quantity,
                avg_cost = excluded.avg_cost,
                realized_pnl = excluded.realized_pnl,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                user_id,
                norm_symbol,
                round(float(quantity), 6),
                round(float(reserved_quantity), 6),
                round(float(avg_cost), 4),
                round(float(realized_pnl), 4),
            ),
        )
        conn.commit()
        pos = PositionDAO.get_position(conn, user_id, norm_symbol)
        if not pos:
            raise RuntimeError("Failed to retrieve upserted position.")
        return pos
