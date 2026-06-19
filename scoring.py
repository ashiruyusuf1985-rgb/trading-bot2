"""
Scoring Engine (LOCKED). Combines H1 / M15 / Sweep / EMA / Volume / Session /
Spread sub-scores into a 0-100 total, and applies the per-setup minimum
thresholds (CAP>=85, RAR>=88, BOR>=90, BOR-in-NEUTRAL>=95).
"""
from __future__ import annotations

from app.config import settings


def score_h1(bias_matches_direction: bool) -> int:
    return 20 if bias_matches_direction else 0


def score_m15_structure(has_bos_and_displacement: bool, has_choch_and_displacement_no_bos: bool) -> int:
    if has_bos_and_displacement:
        return 20
    if has_choch_and_displacement_no_bos:
        return 10
    return 0


def score_sweep(setup_type: str | None, sweep_present: bool) -> int:
    if setup_type == "RAR" and sweep_present:
        return 15
    if sweep_present:
        return 7
    return 0


def score_ema(full_stack: bool, partial: bool) -> int:
    if full_stack:
        return 15
    if partial:
        return 8
    return 0


def score_volume(strict: bool, moderate: bool) -> int:
    if strict:
        return 10
    if moderate:
        return 5
    return 0


def score_session(session_allowed: bool) -> int:
    return 10 if session_allowed else 0


def score_spread(spread_ratio: float | None) -> int:
    if spread_ratio is None:
        return 0
    if spread_ratio <= 1.00:
        return 10
    if spread_ratio <= 1.25:
        return 5
    return 0


def compute_total_score(
    bias_matches_direction: bool,
    m15_bos_displacement: bool,
    m15_choch_displacement_no_bos: bool,
    setup_type: str | None,
    sweep_present: bool,
    ema_full_stack: bool,
    ema_partial: bool,
    volume_strict: bool,
    volume_moderate: bool,
    session_allowed: bool,
    spread_ratio: float | None,
) -> dict:
    breakdown = {
        "h1": score_h1(bias_matches_direction),
        "m15_structure": score_m15_structure(m15_bos_displacement, m15_choch_displacement_no_bos),
        "sweep": score_sweep(setup_type, sweep_present),
        "ema": score_ema(ema_full_stack, ema_partial),
        "volume": score_volume(volume_strict, volume_moderate),
        "session": score_session(session_allowed),
        "spread": score_spread(spread_ratio),
    }
    total = sum(breakdown.values())
    return {"total": total, "breakdown": breakdown}


def setup_minimum(setup_type: str, h1_bias: str) -> int:
    if setup_type == "BOR" and h1_bias == "NEUTRAL":
        return settings.SCORE_MIN_BOR_NEUTRAL
    return {
        "CAP": settings.SCORE_MIN_CAP,
        "RAR": settings.SCORE_MIN_RAR,
        "BOR": settings.SCORE_MIN_BOR,
    }.get(setup_type, settings.SCORE_MIN_GLOBAL)


def passes_threshold(setup_type: str, h1_bias: str, total_score: int) -> bool:
    if total_score < settings.SCORE_MIN_GLOBAL:
        return False
    return total_score >= setup_minimum(setup_type, h1_bias)
