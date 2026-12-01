"""Unit tests for pure-Python IndicatorEngine calculations."""

import sqlite3

import pytest

from app.models import CandleDAO
from app.services.indicator_engine import IndicatorEngine


def test_sma_and_ema_calculations() -> None:
    """Verify SMA and EMA values and warmup None padding."""
    values = [10.0, 12.0, 14.0, 16.0, 18.0]
    sma3 = IndicatorEngine.sma(values, 3)
    assert sma3 == [None, None, 12.0, 14.0, 16.0]

    ema3 = IndicatorEngine.ema(values, 3)
    assert ema3[:2] == [None, None]
    assert ema3[2] == 12.0
    assert ema3[3] == 14.0
    assert ema3[4] == 16.0

    assert IndicatorEngine.ema([], 3) == []
    assert IndicatorEngine.ema([1.0, 2.0], 5) == [None, None]


def test_rsi_bounds_and_monotonic_series() -> None:
    """Verify RSI stays in [0, 100] and reaches 100 on strictly rising prices."""
    rising = [float(i) for i in range(1, 30)]
    rsi_vals = IndicatorEngine.rsi(rising, 14)
    assert all(v is None for v in rsi_vals[:14])
    assert rsi_vals[14] == 100.0
    assert rsi_vals[-1] == 100.0

    flat = [50.0] * 20
    assert IndicatorEngine.rsi(flat, 14)[-1] == 50.0


def test_macd_bollinger_and_vwap() -> None:
    """Verify MACD, Bollinger Bands, and VWAP outputs."""
    closes = [100.0 + (i * 0.5) + ((i % 3) - 1) for i in range(60)]
    macd_out = IndicatorEngine.macd(closes)
    assert len(macd_out["macd"]) == 60
    assert macd_out["histogram"][-1] is not None

    bb = IndicatorEngine.bollinger_bands(closes, period=20, num_std=2.0)
    assert bb["upper"][-1] > bb["middle"][-1] > bb["lower"][-1]

    candles = [
        {"high": 102.0, "low": 98.0, "close": 100.0, "volume": 100},
        {"high": 106.0, "low": 102.0, "close": 104.0, "volume": 300},
    ]
    vwap_vals = IndicatorEngine.vwap(candles)
    assert vwap_vals[0] == 100.0
    assert vwap_vals[1] == 103.0

    assert IndicatorEngine.vwap(
        [{"high": 10, "low": 10, "close": 10, "volume": 0}]
    ) == [None]


def test_compute_all_on_seeded_candles(db_conn: sqlite3.Connection) -> None:
    """Verify compute_all runs cleanly against 120 seeded 1m candles."""
    candles = CandleDAO.list_candles(db_conn, "AAPL", "1m", limit=120)
    bundle = IndicatorEngine.compute_all(candles)
    assert len(bundle["timestamps"]) == 120
    assert bundle["sma_20"][-1] is not None
    assert bundle["rsi_14"][-1] is not None
    assert bundle["macd"]["macd"][-1] is not None
    assert bundle["bollinger"]["upper"][-1] is not None
    assert bundle["vwap"][-1] is not None


def test_invalid_indicator_periods_raise_value_error() -> None:
    """Verify invalid periods raise ValueError."""
    with pytest.raises(ValueError):
        IndicatorEngine.sma([1.0, 2.0], 0)
    with pytest.raises(ValueError):
        IndicatorEngine.ema([1.0, 2.0], -1)
    with pytest.raises(ValueError):
        IndicatorEngine.rsi([1.0, 2.0], 0)
    with pytest.raises(ValueError):
        IndicatorEngine.macd([1.0, 2.0], fast=26, slow=12)
    with pytest.raises(ValueError):
        IndicatorEngine.bollinger_bands([1.0, 2.0], period=0)
