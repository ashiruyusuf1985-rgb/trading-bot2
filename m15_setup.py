"""
M15 Setup Engine (LOCKED). Detects CAP (continuation pullback), RAR
(liquidity sweep reversal) and BOR (breakout retest) setups, in that
priority order, against the external liquidity levels (PDH/PDL always;
Asia High/Low for XAUUSD/GBPJPY only).
"""
from __future__ import annotations

from app.strategy.zones import (
    compute_atr_series, is_displacement, find_fresh_fvgs, find_order_block,
    detect_sweep, detect_bos, detect_choch_after_sweep, zone_is_fresh,
    CAP_LOOKBACK, BOR_RETEST_LOOKBACK,
)


def _external_levels(symbol: str, pdh_pdl: dict | None, asia_range: dict | None) -> list[dict]:
    levels = []
    if pdh_pdl:
        levels.append({"name": "PDH", "value": pdh_pdl["pdh"], "kind": "HIGH"})
        levels.append({"name": "PDL", "value": pdh_pdl["pdl"], "kind": "LOW"})
    if asia_range:
        levels.append({"name": "ASIA_HIGH", "value": asia_range["high"], "kind": "HIGH"})
        levels.append({"name": "ASIA_LOW", "value": asia_range["low"], "kind": "LOW"})
    return levels


def detect_cap(candles: list[dict], atr_series: list[float], h1_bias: str, current_tick_ask: float, current_tick_bid: float) -> dict | None:
    """Trend continuation pullback: displacement in bias direction within last
    12 closed candles, fresh FVG/OB zone, price currently tapping the zone."""
    if h1_bias not in ("BULL", "BEAR"):
        return None
    direction = "BUY" if h1_bias == "BULL" else "SELL"

    recent = candles[-CAP_LOOKBACK:]
    has_displacement = any(
        is_displacement(c, atr_series[candles.index(c)]) and
        ((c["close"] > c["open"]) if direction == "BUY" else (c["close"] < c["open"]))
        for c in recent
    )
    if not has_displacement:
        return None

    fvgs = find_fresh_fvgs(candles, direction)
    zones = list(fvgs)

    bos = detect_bos(candles, atr_series, current_spread=abs(current_tick_ask - current_tick_bid))
    if bos and bos["direction"] == direction:
        ob = find_order_block(candles, bos["index"], direction)
        if ob and zone_is_fresh(ob["zone_low"], ob["zone_high"], candles[ob["created_index"] + 1:]):
            zones.append(ob)

    for zone in zones:
        tap_price = current_tick_ask if direction == "BUY" else current_tick_bid
        if zone["zone_low"] <= tap_price <= zone["zone_high"]:
            return {
                "setup": "CAP",
                "direction": direction,
                "zone": zone,
                "structure_state": "BOS" if (bos and bos["direction"] == direction) else "DISPLACEMENT",
            }
    return None


def detect_rar(
    candles: list[dict],
    atr_series: list[float],
    levels: list[dict],
    current_spread: float,
    current_tick_ask: float,
    current_tick_bid: float,
) -> dict | None:
    """Liquidity sweep reversal at an external level, with CHOCH + required FVG."""
    for level in levels:
        sweep = detect_sweep(candles, level["value"], level["kind"], current_spread, atr_series[-1] if atr_series else float("nan"))
        if sweep is None:
            continue
        choch = detect_choch_after_sweep(candles, atr_series, sweep["index"], sweep["kind"], current_spread)
        if choch is None:
            continue
        direction = choch["direction"]

        # FVG must be created by the displacement move (created at/after the CHOCH candle)
        fvgs = find_fresh_fvgs(candles, direction)
        relevant_fvgs = [f for f in fvgs if f["created_index"] >= choch["index"]]
        if not relevant_fvgs:
            continue

        for zone in relevant_fvgs:
            tap_price = current_tick_ask if direction == "BUY" else current_tick_bid
            if zone["zone_low"] <= tap_price <= zone["zone_high"]:
                return {
                    "setup": "RAR",
                    "direction": direction,
                    "zone": zone,
                    "sweep": sweep,
                    "structure_state": "CHOCH",
                }
    return None


def detect_bor(
    candles: list[dict],
    atr_series: list[float],
    levels: list[dict],
    current_spread: float,
    current_tick_ask: float,
    current_tick_bid: float,
) -> dict | None:
    """Breakout-retest: displacement closes beyond a level, valid BOS, then
    retest of the broken level or its breakout FVG within 12 candles."""
    bos = detect_bos(candles, atr_series, current_spread)
    if bos is None:
        return None
    direction = bos["direction"]

    broken_level = None
    for level in levels:
        if direction == "BUY" and level["kind"] == "HIGH" and bos["level"] >= level["value"] * 0.999:
            broken_level = level
        if direction == "SELL" and level["kind"] == "LOW" and bos["level"] <= level["value"] * 1.001:
            broken_level = level
    if broken_level is None:
        return None

    fvgs = find_fresh_fvgs(candles, direction)
    breakout_fvgs = [f for f in fvgs if f["created_index"] >= bos["index"] - 2]

    recent_window = candles[-BOR_RETEST_LOOKBACK:]
    if not recent_window:
        return None

    tap_price = current_tick_ask if direction == "BUY" else current_tick_bid
    level_retested = any(
        (c["low"] <= broken_level["value"] <= c["high"]) for c in recent_window
    )
    zone_for_tap = None
    for zone in breakout_fvgs:
        if zone["zone_low"] <= tap_price <= zone["zone_high"]:
            zone_for_tap = zone
            break

    if level_retested or zone_for_tap:
        zone = zone_for_tap or {"type": "LEVEL_RETEST", "zone_low": broken_level["value"], "zone_high": broken_level["value"]}
        return {
            "setup": "BOR",
            "direction": direction,
            "zone": zone,
            "structure_state": "BOS",
            "broken_level": broken_level["name"],
        }
    return None


def detect_m15_setup(
    candles: list[dict],
    symbol: str,
    h1_bias: str,
    pdh_pdl: dict | None,
    asia_range: dict | None,
    current_tick_ask: float,
    current_tick_bid: float,
) -> dict | None:
    """Priority: CAP -> RAR -> BOR. Returns the first valid setup, or None."""
    if len(candles) < 30:
        return None
    atr_series = compute_atr_series(candles)
    current_spread = abs(current_tick_ask - current_tick_bid)
    levels = _external_levels(symbol, pdh_pdl, asia_range)

    cap = detect_cap(candles, atr_series, h1_bias, current_tick_ask, current_tick_bid)
    if cap:
        return cap

    rar = detect_rar(candles, atr_series, levels, current_spread, current_tick_ask, current_tick_bid)
    if rar:
        return rar

    bor = detect_bor(candles, atr_series, levels, current_spread, current_tick_ask, current_tick_bid)
    if bor:
        return bor

    return None
