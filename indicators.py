"""
Pure-function technical indicators used by the strategy engine. All
functions operate on plain lists/np arrays of CLOSED candles only — callers
are responsible for excluding the still-forming candle before passing data
in here, since the spec requires evaluation strictly on candle close.
"""
from __future__ import annotations
import numpy as np


def ema(values: list[float], period: int) -> list[float]:
    """Standard exponential moving average, seeded with a simple average."""
    if len(values) < period:
        return [float("nan")] * len(values)
    k = 2.0 / (period + 1.0)
    out = [float("nan")] * (period - 1)
    seed = sum(values[:period]) / period
    out.append(seed)
    prev = seed
    for v in values[period:]:
        cur = v * k + prev * (1 - k)
        out.append(cur)
        prev = cur
    return out


def atr_wilder(highs: list[float], lows: list[float], closes: list[float], period: int = 14) -> list[float]:
    """Wilder's ATR (RMA-smoothed true range)."""
    n = len(highs)
    if n < period + 1:
        return [float("nan")] * n
    tr = [float("nan")]
    for i in range(1, n):
        tr.append(max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        ))
    out = [float("nan")] * period
    seed = sum(tr[1:period + 1]) / period
    out.append(seed)
    prev = seed
    for i in range(period + 1, n):
        cur = (prev * (period - 1) + tr[i]) / period
        out.append(cur)
        prev = cur
    return out


def swing_high(highs: list[float], lookback: int, exclude_last: bool = True) -> float:
    """Max high of the previous `lookback` CLOSED candles, excluding the latest one."""
    series = highs[:-1] if exclude_last else highs
    window = series[-lookback:]
    if not window:
        return float("nan")
    return max(window)


def swing_low(lows: list[float], lookback: int, exclude_last: bool = True) -> float:
    series = lows[:-1] if exclude_last else lows
    window = series[-lookback:]
    if not window:
        return float("nan")
    return min(window)


def zscore_last(values: list[float]) -> tuple[float, float, float]:
    """Returns (z, mean, std) for the LAST value relative to the full window."""
    arr = np.asarray(values, dtype=float)
    if arr.size < 2:
        return 0.0, float(arr[-1]) if arr.size else 0.0, 0.0
    mean = float(arr.mean())
    std = float(arr.std(ddof=0))
    if std == 0:
        return 0.0, mean, std
    z = (float(arr[-1]) - mean) / std
    return z, mean, std


def lower_wick_ratio(o: float, h: float, l: float, c: float) -> float:
    rng = h - l
    if rng <= 0:
        return 0.0
    body_low = min(o, c)
    lower_wick = body_low - l
    return max(lower_wick, 0.0) / rng


def upper_wick_ratio(o: float, h: float, l: float, c: float) -> float:
    rng = h - l
    if rng <= 0:
        return 0.0
    body_high = max(o, c)
    upper_wick = h - body_high
    return max(upper_wick, 0.0) / rng


def is_bullish_engulfing(prev: dict, cur: dict) -> bool:
    """Strict bullish engulfing: current bullish body fully engulfs previous bearish body."""
    prev_bearish = prev["close"] < prev["open"]
    cur_bullish = cur["close"] > cur["open"]
    if not (prev_bearish and cur_bullish):
        return False
    return cur["open"] <= prev["close"] and cur["close"] >= prev["open"]


def is_bearish_engulfing(prev: dict, cur: dict) -> bool:
    prev_bullish = prev["close"] > prev["open"]
    cur_bearish = cur["close"] < cur["open"]
    if not (prev_bullish and cur_bearish):
        return False
    return cur["open"] >= prev["close"] and cur["close"] <= prev["open"]
