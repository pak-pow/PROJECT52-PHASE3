"""Idempotent seed data generator for PulseTrade equities, candles, and users."""

import random
import sqlite3
import time
from typing import List, Tuple

from app.models.asset import AssetDAO
from app.models.candle import CandleDAO
from app.models.user import UserDAO
from app.models.watchlist import WatchlistDAO

SEED_ASSETS: List[Tuple[str, str, str, float, float]] = [
    ("AAPL", "Apple Inc.", "Technology", 228.50, 0.015),
    ("MSFT", "Microsoft Corp.", "Technology", 422.10, 0.014),
    ("NVDA", "NVIDIA Corp.", "Semiconductors", 138.40, 0.028),
    ("GOOGL", "Alphabet Inc.", "Technology", 174.25, 0.016),
    ("AMZN", "Amazon.com Inc.", "Consumer", 206.80, 0.018),
    ("TSLA", "Tesla Inc.", "Automotive", 312.60, 0.032),
    ("META", "Meta Platforms Inc.", "Technology", 584.15, 0.021),
    ("AMD", "Advanced Micro Devices", "Semiconductors", 152.90, 0.027),
]


def _generate_historical_candles(
    symbol: str,
    anchor_price: float,
    volatility: float,
    count: int = 120,
) -> List[Tuple[str, str, int, float, float, float, float, int]]:
    """Generate deterministic historical 1m OHLCV candles ending near anchor_price."""
    rng = random.Random(hash(symbol) & 0xFFFFFFFF)  # nosec B311
    now_bucket = (int(time.time()) // 60) * 60
    start_bucket = now_bucket - (count * 60)

    price = anchor_price * 0.97
    rows: List[Tuple[str, str, int, float, float, float, float, int]] = []
    for i in range(count):
        bucket_ts = start_bucket + (i * 60)
        drift = (anchor_price - price) / max(1, count - i)
        shock = rng.gauss(0.0, volatility * 0.25) * price
        open_p = round(max(1.0, price), 2)
        close_p = round(max(1.0, open_p + drift + shock), 2)
        wick_up = abs(rng.gauss(0.0, volatility * 0.12)) * open_p
        wick_dn = abs(rng.gauss(0.0, volatility * 0.12)) * open_p
        high_p = round(max(open_p, close_p) + wick_up, 2)
        low_p = round(max(0.5, min(open_p, close_p) - wick_dn), 2)
        vol = rng.randint(1200, 18500)
        rows.append((symbol, "1m", bucket_ts, open_p, high_p, low_p, close_p, vol))
        price = close_p

    return rows


def seed_database(conn: sqlite3.Connection) -> None:
    """Populate default accounts, 8 equities, historical candles, and watchlist."""
    admin = UserDAO.get_by_username(conn, "admin")
    if not admin:
        admin = UserDAO.create(
            conn,
            username="admin",
            email="admin@pulsetrade.io",
            password="AdminPassword123!",  # nosec B106
            role="admin",
            cash_balance=250000.0,
        )

    trader = UserDAO.get_by_username(conn, "trader")
    if not trader:
        trader = UserDAO.create(
            conn,
            username="trader",
            email="trader@pulsetrade.io",
            password="TraderPassword123!",  # nosec B106
            role="trader",
            cash_balance=100000.0,
        )

    existing_assets = AssetDAO.list_all(conn)
    if not existing_assets:
        for symbol, name, sector, price, vol in SEED_ASSETS:
            candles = _generate_historical_candles(symbol, price, vol, count=120)
            last_close = candles[-1][6]
            first_open = candles[0][3]
            spread = round(max(0.02, last_close * 0.0005), 2)
            total_vol = sum(c[7] for c in candles)

            AssetDAO.upsert(
                conn,
                symbol=symbol,
                name=name,
                sector=sector,
                last_price=last_close,
                prev_close=first_open,
                bid_price=round(last_close - spread, 2),
                ask_price=round(last_close + spread, 2),
                volume=total_vol,
                volatility=vol,
            )
            CandleDAO.bulk_insert(conn, candles)

    if not WatchlistDAO.list_for_user(conn, trader["id"]):
        for sym in ("AAPL", "NVDA", "MSFT", "TSLA"):
            WatchlistDAO.add(conn, trader["id"], sym)
