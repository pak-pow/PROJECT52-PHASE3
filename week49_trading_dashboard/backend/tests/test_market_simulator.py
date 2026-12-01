"""Unit tests for MarketSimulator and multi-timeframe candle aggregation."""

import sqlite3

from app.models import AssetDAO, CandleDAO
from app.services.market_simulator import TIMEFRAME_SECONDS, MarketSimulator


def test_generate_tick_determinism_and_spread(db_conn: sqlite3.Connection) -> None:
    """Verify deterministic GBM ticks with valid positive prices and bid/ask spread."""
    asset = AssetDAO.get_by_symbol(db_conn, "AAPL")
    assert asset is not None

    sim1 = MarketSimulator(seed=12345)
    sim2 = MarketSimulator(seed=12345)
    t1 = sim1.generate_tick(asset)
    t2 = sim2.generate_tick(asset)

    assert t1 == t2
    assert t1["last_price"] > 0.0
    assert t1["bid_price"] < t1["last_price"] < t1["ask_price"]
    assert t1["volume_delta"] >= 50


def test_step_symbol_updates_asset_and_all_timeframes(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify step_symbol updates asset quote and all 5 OHLCV timeframes."""
    sim = MarketSimulator(seed=99)
    before = AssetDAO.get_by_symbol(db_conn, "NVDA")
    assert before is not None

    ts = 1700000100
    tick = sim.step_symbol(db_conn, "NVDA", timestamp=ts)
    assert tick is not None
    assert tick["symbol"] == "NVDA"

    after = AssetDAO.get_by_symbol(db_conn, "NVDA")
    assert after is not None
    assert after["last_price"] == tick["last_price"]
    assert after["volume"] == before["volume"] + tick["volume_delta"]

    for tf, bucket_size in TIMEFRAME_SECONDS.items():
        candles = CandleDAO.list_candles(db_conn, "NVDA", tf, limit=200)
        expected_bucket = (ts // bucket_size) * bucket_size
        assert any(c["bucket_ts"] == expected_bucket for c in candles)

    assert sim.step_symbol(db_conn, "UNKNOWN") is None


def test_step_market_advances_all_seeded_assets(
    db_conn: sqlite3.Connection,
) -> None:
    """Verify step_market advances all 8 seeded equities."""
    sim = MarketSimulator(seed=7)
    ticks = sim.step_market(db_conn, timestamp=1700000200)
    assert len(ticks) == 8
    symbols = {t["symbol"] for t in ticks}
    assert {"AAPL", "MSFT", "NVDA", "TSLA"}.issubset(symbols)
