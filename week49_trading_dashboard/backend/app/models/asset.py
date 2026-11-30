"""Asset Data Access Object for PulseTrade."""

import sqlite3
from typing import Any, Dict, List, Optional


class AssetDAO:
    """Persistence operations for tradable equity symbols and quotes."""

    @staticmethod
    def upsert(
        conn: sqlite3.Connection,
        symbol: str,
        name: str,
        sector: str,
        last_price: float,
        prev_close: float,
        bid_price: float,
        ask_price: float,
        volume: int = 0,
        volatility: float = 0.02,
    ) -> Dict[str, Any]:
        """Insert or update a tradable asset record."""
        norm_symbol = symbol.strip().upper()
        conn.execute(
            """
            INSERT INTO assets (
                symbol, name, sector, last_price, prev_close,
                bid_price, ask_price, volume, volatility
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(symbol) DO UPDATE SET
                name = excluded.name,
                sector = excluded.sector,
                last_price = excluded.last_price,
                prev_close = excluded.prev_close,
                bid_price = excluded.bid_price,
                ask_price = excluded.ask_price,
                volume = excluded.volume,
                volatility = excluded.volatility,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                norm_symbol,
                name.strip(),
                sector.strip(),
                round(last_price, 4),
                round(prev_close, 4),
                round(bid_price, 4),
                round(ask_price, 4),
                int(volume),
                float(volatility),
            ),
        )
        conn.commit()
        asset = AssetDAO.get_by_symbol(conn, norm_symbol)
        if not asset:
            raise RuntimeError(f"Failed to retrieve asset {norm_symbol}.")
        return asset

    @staticmethod
    def get_by_symbol(
        conn: sqlite3.Connection, symbol: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch an asset by ticker symbol."""
        row = conn.execute(
            "SELECT * FROM assets WHERE symbol = ?",
            (symbol.strip().upper(),),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def list_all(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
        """Return all tradable assets ordered alphabetically by symbol."""
        rows = conn.execute("SELECT * FROM assets ORDER BY symbol ASC").fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def update_quote(
        conn: sqlite3.Connection,
        symbol: str,
        last_price: float,
        bid_price: float,
        ask_price: float,
        volume_delta: int = 0,
    ) -> Optional[Dict[str, Any]]:
        """Update live quote prices and increment cumulative session volume."""
        norm_symbol = symbol.strip().upper()
        conn.execute(
            """
            UPDATE assets
            SET last_price = ?,
                bid_price = ?,
                ask_price = ?,
                volume = volume + ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE symbol = ?
            """,
            (
                round(last_price, 4),
                round(bid_price, 4),
                round(ask_price, 4),
                max(0, int(volume_delta)),
                norm_symbol,
            ),
        )
        conn.commit()
        return AssetDAO.get_by_symbol(conn, norm_symbol)
