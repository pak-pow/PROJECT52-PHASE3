"""Watchlist Data Access Object for PulseTrade."""

import sqlite3
from typing import Any, Dict, List


class WatchlistDAO:
    """Persistence operations for user symbol watchlists."""

    @staticmethod
    def add(conn: sqlite3.Connection, user_id: int, symbol: str) -> None:
        """Add a symbol to a user's watchlist (idempotent)."""
        conn.execute(
            """
            INSERT OR IGNORE INTO watchlists (user_id, symbol)
            VALUES (?, ?)
            """,
            (user_id, symbol.strip().upper()),
        )
        conn.commit()

    @staticmethod
    def remove(conn: sqlite3.Connection, user_id: int, symbol: str) -> bool:
        """Remove a symbol from a user's watchlist."""
        cursor = conn.execute(
            "DELETE FROM watchlists WHERE user_id = ? AND symbol = ?",
            (user_id, symbol.strip().upper()),
        )
        conn.commit()
        return cursor.rowcount > 0

    @staticmethod
    def list_for_user(conn: sqlite3.Connection, user_id: int) -> List[Dict[str, Any]]:
        """Return watchlisted symbols joined with live asset quotes."""
        rows = conn.execute(
            """
            SELECT a.*
            FROM watchlists w
            JOIN assets a ON a.symbol = w.symbol
            WHERE w.user_id = ?
            ORDER BY w.created_at ASC
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
