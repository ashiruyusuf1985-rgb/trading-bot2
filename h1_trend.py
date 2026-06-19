"""
H1 Trend Engine (LOCKED). Computes BULL / BEAR / NEUTRAL bias from EMA50,
EMA200, EMA200 slope, and H1 structure (break of prior 20-bar swing).
All inputs are CLOSED H1 candles (caller excludes the still-forming bar).
"""
from __future__ import annotations

from app.indicators import ema, swing_high, swing_low

SWING_LOOKBACK = 20
SLOPE_LOOKBACK = 10


def compute_h1_bias(h1_candles: list[dict]) -> dict:
    """
    h1_candles: list of CLOSED candles, oldest -> newest, each with
    open/high/low/close. Returns {"bias": "BULL"|"BEAR"|"NEUTRAL", "detail": {...}}
    """
    if len(h1_candles) < max(200, SWING_LOOKBACK + 1, SLOPE_LOOKBACK + 1) + 1:
        return {"bias": "NEUTRAL", "detail": {"reason": "insufficient H1 history"}}

    closes = [c["close"] for c in h1_candles]
    highs = [c["high"] for c in h1_candles]
    lows = [c["low"] for c in h1_candles]

    ema50 = ema(closes, 50)
    ema200 = ema(closes, 200)

    latest_ema50 = ema50[-1]
    latest_ema200 = ema200[-1]
    prior_ema200 = ema200[-1 - SLOPE_LOOKBACK]

    slope = latest_ema200 - prior_ema200
    latest_close = closes[-1]

    prior_swing_high = swing_high(highs, SWING_LOOKBACK, exclude_last=True)
    prior_swing_low = swing_low(lows, SWING_LOOKBACK, exclude_last=True)

    detail = {
        "ema50": latest_ema50,
        "ema200": latest_ema200,
        "ema200_slope": slope,
        "prior_swing_high": prior_swing_high,
        "prior_swing_low": prior_swing_low,
        "latest_close": latest_close,
    }

    bull = (
        latest_ema50 > latest_ema200
        and slope > 0
        and latest_close > prior_swing_high
    )
    bear = (
        latest_ema50 < latest_ema200
        and slope < 0
        and latest_close < prior_swing_low
    )

    if bull:
        return {"bias": "BULL", "detail": detail}
    if bear:
        return {"bias": "BEAR", "detail": detail}
    return {"bias": "NEUTRAL", "detail": detail}
