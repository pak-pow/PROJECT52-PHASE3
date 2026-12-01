"""Market data simulator and multi-timeframe OHLCV candle aggregator."""

import math
import random
import sqlite3
import time
from typing import Any, Dict, List, Optional

from app.models.asset import AssetDAO
from app.models.candle import CandleDAO

TIMEFRAME_SECONDS: Dict[str, int] = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "1d": 86400,
}


class MarketSimulator:
    """Generates GBM price ticks and aggregates multi-timeframe OHLCV candles."""

    def __init__(self, seed: Optional[int] = None, drift: float = 0.0001) -> None:
        self._rng = random.Random(seed)  # nosec B311
        self.drift = drift

    def generate_tick(
        self,
        asset: Dict[str, Any],
        dt: float = 1.0 / 252.0,
    ) -> Dict[str, Any]:
        """Compute next synthetic price, bid/ask quote, and tick volume via GBM."""
        last_price = float(asset["last_price"])
        volatility = float(asset.get("volatility", 0.02))
        prev_close = float(asset.get("prev_close", last_price))

        z = self._rng.gauss(0.0, 1.0)
        exponent = (self.drift - 0.5 * volatility * volatility) * dt + (
            volatility * math.sqrt(dt) * z
        )
        next_price = round(max(0.50, last_price * math.exp(exponent)), 2)

        half_spread = round(max(0.01, next_price * 0.0005), 2)
        bid_price = round(max(0.01, next_price - half_spread), 2)
        ask_price = round(next_price + half_spread, 2)
        tick_volume = self._rng.randint(50, 2500)

        change = round(next_price - prev_close, 2)
        change_pct = round((change / prev_close) * 100.0, 2) if prev_close > 0 else 0.0

        return {
            "symbol": asset["symbol"],
            "last_price": next_price,
            "bid_price": bid_price,
            "ask_price": ask_price,
            "volume_delta": tick_volume,
            "change": change,
            "change_pct": change_pct,
        }

    @staticmethod
    def aggregate_tick_to_candles(
        conn: sqlite3.Connection,
        symbol: str,
        price: float,
        volume: int,
        timestamp: Optional[int] = None,
    ) -> None:
        """Upsert a price tick across all supported OHLCV timeframes."""
        now_ts = int(timestamp if timestamp is not None else time.time())
        for timeframe, bucket_size in TIMEFRAME_SECONDS.items():
            bucket_ts = (now_ts // bucket_size) * bucket_size
            CandleDAO.upsert_candle(
                conn=conn,
                symbol=symbol,
                timeframe=timeframe,
                bucket_ts=bucket_ts,
                open_price=price,
                high_price=price,
                low_price=price,
                close_price=price,
                volume=volume,
            )

    def step_symbol(
        self,
        conn: sqlite3.Connection,
        symbol: str,
        timestamp: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """Advance a single equity by one simulated tick and persist quote/candles."""
        asset = AssetDAO.get_by_symbol(conn, symbol)
        if not asset:
            return None

        tick = self.generate_tick(asset)
        updated = AssetDAO.update_quote(
            conn=conn,
            symbol=tick["symbol"],
            last_price=tick["last_price"],
            bid_price=tick["bid_price"],
            ask_price=tick["ask_price"],
            volume_delta=tick["volume_delta"],
        )
        self.aggregate_tick_to_candles(
            conn=conn,
            symbol=tick["symbol"],
            price=tick["last_price"],
            volume=tick["volume_delta"],
            timestamp=timestamp,
        )

        if updated:
            tick["total_volume"] = updated["volume"]
        tick["timestamp"] = int(timestamp if timestamp is not None else time.time())
        return tick

    def step_market(
        self,
        conn: sqlite3.Connection,
        timestamp: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Advance all listed equities by one tick and return ticker payloads."""
        assets = AssetDAO.list_all(conn)
        ticks: List[Dict[str, Any]] = []
        for asset in assets:
            tick = self.step_symbol(conn, asset["symbol"], timestamp=timestamp)
            if tick:
                ticks.append(tick)
        return ticks
