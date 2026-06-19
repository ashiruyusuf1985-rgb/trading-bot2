"""
Building blocks for the M15 setup engine: displacement, FVG, order blocks,
zone freshness, liquidity sweeps, BOS and CHOCH. Implemented exactly per the
LOCKED spec formulas. All candle lists here are CLOSED M15 candles, oldest
to newest.
"""
from __future__ import annotations

from app.indicators import atr_wilder, swing_high, swing_low

ATR_PERIOD = 14
DISPLACEMENT_ATR_MULT = 0.60
SWEEP_LOOKBACK = 20
BOS_LOOKBACK = 20
CHOCH_MAX_CANDLES = 3
OB_LOOKBACK = 5
CAP_LOOKBACK = 12
BOR_RETEST_LOOKBACK = 12


def compute_atr_series(candles: list[dict]) -> list[float]:
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    closes = [c["close"] for c in candles]
    return atr_wilder(highs, lows, closes, ATR_PERIOD)


def is_displacement(candle: dict, atr_value: float) -> bool:
    if atr_value != atr_value:  # NaN check
        return False
    return abs(candle["close"] - candle["open"]) >= DISPLACEMENT_ATR_MULT * atr_value


def zone_is_fresh(zone_low: float, zone_high: float, candles_after: list[dict]) -> bool:
    """Fresh = no subsequent M15 candle overlaps the zone."""
    for c in candles_after:
        if c["low"] <= zone_high and c["high"] >= zone_low:
            return False
    return True


def detect_fvg(c1: dict, c2: dict, c3: dict) -> dict | None:
    """Three-candle FVG (c1, c2, c3 in chronological order)."""
    if c3["low"] > c1["high"]:
        return {"type": "BULL_FVG", "zone_low": c1["high"], "zone_high": c3["low"]}
    if c3["high"] < c1["low"]:
        return {"type": "BEAR_FVG", "zone_low": c3["high"], "zone_high": c1["low"]}
    return None


def find_fresh_fvgs(candles: list[dict], direction: str) -> list[dict]:
    """Scan all consecutive triplets for FVGs of the requested direction, fresh only."""
    out = []
    n = len(candles)
    for i in range(n - 2):
        c1, c2, c3 = candles[i], candles[i + 1], candles[i + 2]
        fvg = detect_fvg(c1, c2, c3)
        if fvg is None:
            continue
        wanted = "BULL_FVG" if direction == "BUY" else "BEAR_FVG"
        if fvg["type"] != wanted:
            continue
        after = candles[i + 3:]
        if zone_is_fresh(fvg["zone_low"], fvg["zone_high"], after):
            fvg["created_index"] = i + 2  # index of c3 (the candle that completes the gap)
            out.append(fvg)
    return out


def find_order_block(candles: list[dict], break_index: int, direction: str) -> dict | None:
    """
    break_index: index (into `candles`) of the displacement BOS/CHOCH candle.
    OB candle = most recent OPPOSITE candle within the previous 5 candles.
    Bullish break -> look for a bearish candle; bearish break -> bullish candle.
    """
    start = max(0, break_index - OB_LOOKBACK)
    window = candles[start:break_index]
    for c in reversed(window):
        bearish = c["close"] < c["open"]
        bullish = c["close"] > c["open"]
        if direction == "BUY" and bearish:
            return {"type": "OB", "zone_low": c["low"], "zone_high": c["high"], "created_index": candles.index(c)}
        if direction == "SELL" and bullish:
            return {"type": "OB", "zone_low": c["low"], "zone_high": c["high"], "created_index": candles.index(c)}
    return None


def detect_sweep(candles: list[dict], level: float, kind: str, current_spread: float, atr_value: float) -> dict | None:
    """
    kind = "HIGH" (sweep above a resistance level, e.g. PDH) or "LOW" (sweep
    below a support level, e.g. PDL). Returns the sweeping candle info, or None.
    raid_distance = max(0.15*ATR, 2*current_spread)
    """
    if atr_value != atr_value:
        return None
    raid_distance = max(0.15 * atr_value, 2 * current_spread)
    for idx, c in enumerate(candles):
        if kind == "HIGH" and c["high"] >= level + raid_distance and c["close"] < level:
            return {"index": idx, "candle": c, "level": level, "kind": "HIGH"}
        if kind == "LOW" and c["low"] <= level - raid_distance and c["close"] > level:
            return {"index": idx, "candle": c, "level": level, "kind": "LOW"}
    return None


def detect_bos(candles: list[dict], atr_series: list[float], current_spread: float) -> dict | None:
    """
    Checks the LATEST closed candle for a BOS against the prior 20-bar swing,
    with displacement and a buffer of max(0.05*ATR, current_spread).
    """
    if len(candles) < BOS_LOOKBACK + 1:
        return None
    latest = candles[-1]
    atr_value = atr_series[-1]
    if atr_value != atr_value:
        return None

    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    prior_high = swing_high(highs, BOS_LOOKBACK, exclude_last=True)
    prior_low = swing_low(lows, BOS_LOOKBACK, exclude_last=True)
    buffer = max(0.05 * atr_value, current_spread)

    displacement = is_displacement(latest, atr_value)

    if latest["close"] > prior_high + buffer and displacement:
        return {"direction": "BUY", "level": prior_high, "index": len(candles) - 1}
    if latest["close"] < prior_low - buffer and displacement:
        return {"direction": "SELL", "level": prior_low, "index": len(candles) - 1}
    return None


def detect_choch_after_sweep(
    candles: list[dict],
    atr_series: list[float],
    sweep_index: int,
    sweep_kind: str,
    current_spread: float,
) -> dict | None:
    """
    After a sweep LOW -> bullish CHOCH level = max high of the 20 candles
    BEFORE the sweep candle. After sweep HIGH -> bearish CHOCH level = min
    low of those 20. Valid if, within the next 3 CLOSED candles after the
    sweep, close crosses choch_level +/- buffer AND that candle is displacement.
    """
    lookback_start = max(0, sweep_index - 20)
    pre_sweep = candles[lookback_start:sweep_index]
    if not pre_sweep:
        return None

    if sweep_kind == "LOW":
        choch_level = max(c["high"] for c in pre_sweep)
        direction = "BUY"
    else:
        choch_level = min(c["low"] for c in pre_sweep)
        direction = "SELL"

    check_range = candles[sweep_index + 1: sweep_index + 1 + CHOCH_MAX_CANDLES]
    for offset, c in enumerate(check_range):
        idx = sweep_index + 1 + offset
        atr_value = atr_series[idx] if idx < len(atr_series) else float("nan")
        buffer = max(0.05 * atr_value, current_spread) if atr_value == atr_value else current_spread
        displacement = is_displacement(c, atr_value)
        if direction == "BUY" and c["close"] > choch_level + buffer and displacement:
            return {"direction": "BUY", "level": choch_level, "index": idx}
        if direction == "SELL" and c["close"] < choch_level - buffer and displacement:
            return {"direction": "SELL", "level": choch_level, "index": idx}
    return None
