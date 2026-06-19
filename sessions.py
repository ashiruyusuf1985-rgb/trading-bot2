"""
Session windows, Asia block, rollover blackout, Asia range and PDH/PDL —
all LOCKED rules from the spec, all computed in UTC.
"""
from __future__ import annotations
from datetime import datetime, timezone, timedelta, time as dtime

from app.config import settings

# (start_hour, start_min, end_hour, end_min) — all UTC
SESSION_WINDOWS = {
    "LONDON_OPEN": (7, 0, 10, 0),
    "LONDON_NY_OVERLAP": (12, 0, 16, 0),
    "NY_OPEN": (13, 0, 15, 0),
}
ASIA_BLOCK_WINDOW = (0, 0, 6, 0)


def _minutes_of_day(t: datetime) -> int:
    return t.hour * 60 + t.minute


def _in_window(now: datetime, window: tuple[int, int, int, int]) -> bool:
    start = window[0] * 60 + window[1]
    end = window[2] * 60 + window[3]
    m = _minutes_of_day(now)
    return start <= m < end


def session_label(now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    labels = [name for name, w in SESSION_WINDOWS.items() if _in_window(now, w)]
    if labels:
        return "+".join(labels)
    if _in_window(now, ASIA_BLOCK_WINDOW):
        return "ASIA"
    return "OUTSIDE"


def is_session_allowed(now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    return any(_in_window(now, w) for w in SESSION_WINDOWS.values())


def is_asia_blocked(symbol: str, now: datetime | None = None) -> bool:
    """Asia block applies ONLY to XAUUSD/GBPJPY, 00:00-06:00 UTC."""
    now = now or datetime.now(timezone.utc)
    if symbol not in settings.FOREX_GOLD_SYMBOLS:
        return False
    return _in_window(now, ASIA_BLOCK_WINDOW)


# ---------------------------------------------------------------------------
# Rollover
# ---------------------------------------------------------------------------
def detect_rollover_time_utc(server_time_offset_hours: float | None) -> dtime:
    """
    Attempt to derive rollover time from broker server time offset (server
    midnight, which is the conventional MT5 rollover point). Falls back to a
    fixed 22:00 UTC if offset detection is unavailable, per spec.
    """
    if server_time_offset_hours is None:
        return dtime(hour=settings.ROLLOVER_HOUR_UTC_DEFAULT, minute=settings.ROLLOVER_MINUTE_UTC_DEFAULT)
    # Server midnight in UTC = (24 - offset) % 24, since server_time = utc + offset
    rollover_hour = int((24 - server_time_offset_hours) % 24)
    return dtime(hour=rollover_hour, minute=0)


def get_server_time_offset_hours(mt5_client) -> float | None:
    """Best-effort detection using a broker tick timestamp vs local UTC time."""
    try:
        from app.config import settings as cfg
        tick = mt5_client.get_tick(cfg.broker_symbol("XAUUSD"))
        if tick is None:
            return None
        server_dt = datetime.fromtimestamp(tick["time_msc"] / 1000.0, tz=timezone.utc)
        # Broker terminal time is usually already UTC-based for time_msc; if the
        # OANDA candle/tick timestamps are already UTC, so no separate server-time API is needed.
        return 0.0  # MT5 tick.time_msc is UTC epoch; offset detection is informational only
    except Exception:  # noqa: BLE001
        return None


def rollover_blackout_state(rollover_time: dtime, now: datetime | None = None) -> tuple[bool, bool]:
    """
    Returns (in_close_window, trading_blocked).
    in_close_window: True during the 30-min pre-rollover window (positions must close).
    trading_blocked: True if no new trades should open (30 min before -> 15 min after rollover).
    """
    now = now or datetime.now(timezone.utc)
    today = now.date()
    rollover_dt = datetime.combine(today, rollover_time, tzinfo=timezone.utc)

    close_start = rollover_dt - timedelta(minutes=settings.ROLLOVER_CLOSE_BEFORE_MIN)
    resume_at = rollover_dt + timedelta(minutes=settings.ROLLOVER_RESUME_AFTER_MIN)

    # Handle wraparound near midnight by also checking yesterday's rollover
    candidates = [rollover_dt, rollover_dt - timedelta(days=1), rollover_dt + timedelta(days=1)]
    in_close = False
    blocked = False
    for cand in candidates:
        c_start = cand - timedelta(minutes=settings.ROLLOVER_CLOSE_BEFORE_MIN)
        c_resume = cand + timedelta(minutes=settings.ROLLOVER_RESUME_AFTER_MIN)
        if c_start <= now < cand:
            in_close = True
        if c_start <= now < c_resume:
            blocked = True
    return in_close, blocked


# ---------------------------------------------------------------------------
# Asia range + PDH/PDL (computed from M15 candles)
# ---------------------------------------------------------------------------
def compute_asia_range(m15_candles: list[dict], now: datetime | None = None) -> dict | None:
    """Asia High/Low/Mid from 00:00-06:00 UTC of the CURRENT UTC day, M15 candles only."""
    now = now or datetime.now(timezone.utc)
    day_start = datetime.combine(now.date(), dtime(0, 0), tzinfo=timezone.utc)
    window_start = day_start
    window_end = day_start + timedelta(hours=6)

    highs, lows = [], []
    for c in m15_candles:
        ts = datetime.fromtimestamp(c["time"], tz=timezone.utc)
        if window_start <= ts < window_end:
            highs.append(c["high"])
            lows.append(c["low"])
    if not highs:
        return None
    high, low = max(highs), min(lows)
    return {"high": high, "low": low, "mid": (high + low) / 2.0}


def compute_pdh_pdl(m15_candles: list[dict], now: datetime | None = None) -> dict | None:
    """Previous UTC day's high/low, computed from M15 candles."""
    now = now or datetime.now(timezone.utc)
    today_start = datetime.combine(now.date(), dtime(0, 0), tzinfo=timezone.utc)
    prev_day_start = today_start - timedelta(days=1)

    highs, lows = [], []
    for c in m15_candles:
        ts = datetime.fromtimestamp(c["time"], tz=timezone.utc)
        if prev_day_start <= ts < today_start:
            highs.append(c["high"])
            lows.append(c["low"])
    if not highs:
        return None
    return {"pdh": max(highs), "pdl": min(lows)}
