"""OHLCV Candle Data Access Object for PulseTrade."""

import sqlite3
from typing import Any, Dict, List, Tuple


class CandleDAO:
    """Persistence operations for historical and live OHLCV candles."""

    @staticmethod
    def upsert_candle(
        conn: sqlite3.Connection,
        symbol: str,
        timeframe: str,
        bucket_ts: int,
        open_price: float,
        high_price: float,
        low_price: float,
        close_price: float,
        volume: int,
    ) -> None:
        """Insert or update a single OHLCV candle bucket."""
        conn.execute(
            """
            INSERT INTO candles (
                symbol, timeframe, bucket_ts, open, high, low, close, volume
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(symbol, timeframe, bucket_ts) DO UPDATE SET
                high = MAX(candles.high, excluded.high),
                low = MIN(candles.low, excluded.low),
                close = excluded.close,
                volume = candles.volume + excluded.volume
            """,
            (
                symbol.strip().upper(),
                timeframe,
                int(bucket_ts),
                round(float(open_price), 4),
                round(float(high_price), 4),
                round(float(low_price), 4),
                round(float(close_price), 4),
                int(volume),
            ),
        )
        conn.commit()

    @staticmethod
    def bulk_insert(
        conn: sqlite3.Connection,
        rows: List[Tuple[str, str, int, float, float, float, float, int]],
    ) -> None:
        """Batch-insert precomputed historical candles."""
        conn.executemany(
            """
            INSERT OR IGNORE INTO candles (
                symbol, timeframe, bucket_ts, open, high, low, close, volume
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()

    @staticmethod
    def list_candles(
        conn: sqlite3.Connection,
        symbol: str,
        timeframe: str = "1m",
        limit: int = 120,
    ) -> List[Dict[str, Any]]:
        """Return chronological OHLCV candles for charting."""
        rows = conn.execute(
            """
            SELECT symbol, timeframe, bucket_ts, open, high, low, close, volume
            FROM candles
            WHERE symbol = ? AND timeframe = ?
            ORDER BY bucket_ts DESC
            LIMIT ?
            """,
            (symbol.strip().upper(), timeframe, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]
