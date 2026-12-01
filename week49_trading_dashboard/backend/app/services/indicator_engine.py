"""Pure-Python technical indicators engine for OHLCV candle series."""

import math
from typing import Any, Dict, List, Optional


class IndicatorEngine:
    """Computes SMA, EMA, RSI, MACD, Bollinger Bands, and VWAP over candles."""

    @staticmethod
    def sma(values: List[float], period: int) -> List[Optional[float]]:
        """Compute Simple Moving Average with None padding for warmup bars."""
        if period <= 0:
            raise ValueError("SMA period must be positive.")
        result: List[Optional[float]] = []
        running_sum = 0.0
        for idx, val in enumerate(values):
            running_sum += val
            if idx >= period:
                running_sum -= values[idx - period]
            if idx + 1 >= period:
                result.append(round(running_sum / period, 4))
            else:
                result.append(None)
        return result

    @staticmethod
    def ema(values: List[float], period: int) -> List[Optional[float]]:
        """Compute Exponential Moving Average seeded by initial SMA."""
        if period <= 0:
            raise ValueError("EMA period must be positive.")
        if not values:
            return []
        result: List[Optional[float]] = [None] * len(values)
        if len(values) < period:
            return result

        multiplier = 2.0 / (period + 1)
        ema_val = sum(values[:period]) / period
        result[period - 1] = round(ema_val, 4)

        for idx in range(period, len(values)):
            ema_val = (values[idx] - ema_val) * multiplier + ema_val
            result[idx] = round(ema_val, 4)
        return result

    @staticmethod
    def rsi(values: List[float], period: int = 14) -> List[Optional[float]]:
        """Compute Relative Strength Index using Wilder's smoothing method."""
        if period <= 0:
            raise ValueError("RSI period must be positive.")
        n = len(values)
        result: List[Optional[float]] = [None] * n
        if n <= period:
            return result

        gains = 0.0
        losses = 0.0
        for i in range(1, period + 1):
            delta = values[i] - values[i - 1]
            if delta >= 0:
                gains += delta
            else:
                losses += -delta

        avg_gain = gains / period
        avg_loss = losses / period

        def _calc_rsi(g: float, loss: float) -> float:
            if loss == 0.0:
                return 100.0 if g > 0.0 else 50.0
            rs = g / loss
            return round(100.0 - (100.0 / (1.0 + rs)), 4)

        result[period] = _calc_rsi(avg_gain, avg_loss)

        for i in range(period + 1, n):
            delta = values[i] - values[i - 1]
            gain = delta if delta > 0 else 0.0
            loss = -delta if delta < 0 else 0.0
            avg_gain = ((avg_gain * (period - 1)) + gain) / period
            avg_loss = ((avg_loss * (period - 1)) + loss) / period
            result[i] = _calc_rsi(avg_gain, avg_loss)

        return result

    @staticmethod
    def macd(
        values: List[float],
        fast: int = 12,
        slow: int = 26,
        signal: int = 9,
    ) -> Dict[str, List[Optional[float]]]:
        """Compute MACD line, signal line, and histogram."""
        if fast <= 0 or slow <= 0 or signal <= 0 or fast >= slow:
            raise ValueError("Invalid MACD periods.")

        ema_fast = IndicatorEngine.ema(values, fast)
        ema_slow = IndicatorEngine.ema(values, slow)

        macd_line: List[Optional[float]] = []
        valid_macd: List[float] = []
        valid_indices: List[int] = []

        for idx in range(len(values)):
            f_val = ema_fast[idx]
            s_val = ema_slow[idx]
            if f_val is not None and s_val is not None:
                diff = round(f_val - s_val, 4)
                macd_line.append(diff)
                valid_macd.append(diff)
                valid_indices.append(idx)
            else:
                macd_line.append(None)

        signal_line: List[Optional[float]] = [None] * len(values)
        histogram: List[Optional[float]] = [None] * len(values)

        if valid_macd:
            sig_vals = IndicatorEngine.ema(valid_macd, signal)
            for pos, sig_val in enumerate(sig_vals):
                orig_idx = valid_indices[pos]
                signal_line[orig_idx] = sig_val
                if sig_val is not None and macd_line[orig_idx] is not None:
                    histogram[orig_idx] = round(macd_line[orig_idx] - sig_val, 4)

        return {
            "macd": macd_line,
            "signal": signal_line,
            "histogram": histogram,
        }

    @staticmethod
    def bollinger_bands(
        values: List[float],
        period: int = 20,
        num_std: float = 2.0,
    ) -> Dict[str, List[Optional[float]]]:
        """Compute Bollinger Bands (upper, middle SMA, lower)."""
        if period <= 0 or num_std <= 0:
            raise ValueError("Invalid Bollinger Band parameters.")

        middle = IndicatorEngine.sma(values, period)
        upper: List[Optional[float]] = [None] * len(values)
        lower: List[Optional[float]] = [None] * len(values)

        for idx in range(period - 1, len(values)):
            mean = middle[idx]
            if mean is None:
                continue
            window = values[idx - period + 1 : idx + 1]
            variance = sum((x - mean) ** 2 for x in window) / period
            std_dev = math.sqrt(variance)
            upper[idx] = round(mean + num_std * std_dev, 4)
            lower[idx] = round(mean - num_std * std_dev, 4)

        return {"upper": upper, "middle": middle, "lower": lower}

    @staticmethod
    def vwap(candles: List[Dict[str, Any]]) -> List[Optional[float]]:
        """Compute cumulative Volume-Weighted Average Price across OHLCV candles."""
        result: List[Optional[float]] = []
        cum_pv = 0.0
        cum_vol = 0.0

        for bar in candles:
            typical_price = (
                float(bar["high"]) + float(bar["low"]) + float(bar["close"])
            ) / 3.0
            vol = float(bar.get("volume", 0))
            cum_pv += typical_price * vol
            cum_vol += vol
            if cum_vol > 0:
                result.append(round(cum_pv / cum_vol, 4))
            else:
                result.append(None)

        return result

    @staticmethod
    def compute_all(candles: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Compute full indicator suite for a chronological list of candles."""
        closes = [float(c["close"]) for c in candles]
        timestamps = [int(c["bucket_ts"]) for c in candles]

        return {
            "timestamps": timestamps,
            "sma_20": IndicatorEngine.sma(closes, 20),
            "ema_12": IndicatorEngine.ema(closes, 12),
            "ema_26": IndicatorEngine.ema(closes, 26),
            "rsi_14": IndicatorEngine.rsi(closes, 14),
            "macd": IndicatorEngine.macd(closes, 12, 26, 9),
            "bollinger": IndicatorEngine.bollinger_bands(closes, 20, 2.0),
            "vwap": IndicatorEngine.vwap(candles),
        }
