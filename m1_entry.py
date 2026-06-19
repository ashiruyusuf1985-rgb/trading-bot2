"""
M1 Entry Engine (LOCKED). Evaluated ONLY on M1 candle close. Checks zone
tap (live tick), EMA9/13/21 alignment, micro-CHOCH, candlestick pattern,
and volume confirmation via tick_volume z-score.
"""
from __future__ import annotations

from app.indicators import (
    ema, swing_high, zscore_last, lower_wick_ratio, upper_wick_ratio,
    is_bullish_engulfing, is_bearish_engulfing,
)

MICRO_CHOCH_LOOKBACK = 10
VOLUME_LOOKBACK = 60
REJECTION_WICK_RATIO = 0.55


def zone_tap(direction: str, zone: dict, ask: float, bid: float) -> bool:
    price = ask if direction == "BUY" else bid
    return zone["zone_low"] <= price <= zone["zone_high"]


def ema_alignment(m1_candles: list[dict]) -> dict:
    closes = [c["close"] for c in m1_candles]
    e9 = ema(closes, 9)[-1]
    e13 = ema(closes, 13)[-1]
    e21 = ema(closes, 21)[-1]

    full_bull = e9 > e13 > e21
    full_bear = e9 < e13 < e21
    partial_bull = e9 > e13 and not full_bull
    partial_bear = e9 < e13 and not full_bear

    return {
        "ema9": e9, "ema13": e13, "ema21": e21,
        "full_bull": full_bull, "full_bear": full_bear,
        "partial_bull": partial_bull, "partial_bear": partial_bear,
    }


def micro_choch(m1_candles: list[dict], direction: str) -> bool:
    closes = [c["close"] for c in m1_candles]
    highs = [c["high"] for c in m1_candles]
    lows = [c["low"] for c in m1_candles]
    latest_close = closes[-1]
    if direction == "BUY":
        prior_high = swing_high(highs, MICRO_CHOCH_LOOKBACK, exclude_last=True)
        return latest_close > prior_high
    else:
        from app.indicators import swing_low
        prior_low = swing_low(lows, MICRO_CHOCH_LOOKBACK, exclude_last=True)
        return latest_close < prior_low


def candlestick_confirmation(m1_candles: list[dict], direction: str) -> bool:
    prev, cur = m1_candles[-2], m1_candles[-1]
    if direction == "BUY":
        if is_bullish_engulfing(prev, cur):
            return True
        ratio = lower_wick_ratio(cur["open"], cur["high"], cur["low"], cur["close"])
        return ratio >= REJECTION_WICK_RATIO
    else:
        if is_bearish_engulfing(prev, cur):
            return True
        ratio = upper_wick_ratio(cur["open"], cur["high"], cur["low"], cur["close"])
        return ratio >= REJECTION_WICK_RATIO


def volume_confirmation(m1_candles: list[dict]) -> dict:
    window = m1_candles[-VOLUME_LOOKBACK:]
    volumes = [c["tick_volume"] for c in window]
    z, mean, std = zscore_last(volumes)
    cur = volumes[-1]
    strict = z >= 1.50 and cur >= 1.20 * mean
    moderate = (1.00 <= z < 1.50) and cur >= mean
    return {"z": z, "mean": mean, "cur": cur, "strict": strict, "moderate": moderate}


def evaluate_m1_entry(
    m1_candles: list[dict],
    direction: str,
    zone: dict,
    ask: float,
    bid: float,
) -> dict:
    """Returns a dict of all M1 sub-checks; caller (scoring engine) combines them."""
    if len(m1_candles) < max(VOLUME_LOOKBACK, MICRO_CHOCH_LOOKBACK) + 1:
        return {"valid": False, "reason": "insufficient M1 history"}

    tap = zone_tap(direction, zone, ask, bid)
    ema_state = ema_alignment(m1_candles)
    ema_ok = ema_state["full_bull"] if direction == "BUY" else ema_state["full_bear"]
    choch_ok = micro_choch(m1_candles, direction)
    candle_ok = candlestick_confirmation(m1_candles, direction)
    vol_state = volume_confirmation(m1_candles)

    return {
        "valid": tap and ema_ok and choch_ok and candle_ok,
        "zone_tap": tap,
        "ema_state": ema_state,
        "ema_full_stack": ema_ok,
        "micro_choch": choch_ok,
        "candlestick_ok": candle_ok,
        "volume": vol_state,
    }
