"""
Background orchestration. Owns the asyncio tasks that:
  1) keep the MT5 connection alive (and broadcast broker_status on change)
  2) sample ticks once/second per symbol for the spread filter, and stream
     ticks/spread stats over the websocket
  3) detect M1 candle close and run the full strategy pipeline
     (H1 bias -> M15 setup -> M1 entry -> scoring -> risk -> execution)
  4) manage open trades (TP1/TP2/TP3, BE, rollover forced close)
  5) refresh the news calendar daily at 00:05 UTC and check staleness
  6) broadcast account/positions snapshots

Every loop checks broker_state.connected (or news_ok / rollover_blackout)
before doing anything that requires live broker data, per the hard
non-negotiable disconnect rules.
"""
from __future__ import annotations
import asyncio
import json
import logging
from datetime import datetime, timezone

from app.config import settings
from app.database import SessionLocal
from app.broker_state import broker_state
from app.oanda_client import oanda_client as mt5_client
from app.websocket_manager import manager
from app.spread_filter import spread_filter_manager
from app.sessions import (
    session_label, is_session_allowed, is_asia_blocked,
    rollover_blackout_state, detect_rollover_time_utc, get_server_time_offset_hours,
    compute_asia_range, compute_pdh_pdl,
)
from app.news import news_filter
from app.strategy.h1_trend import compute_h1_bias
from app.strategy.m15_setup import detect_m15_setup
from app.strategy.m1_entry import evaluate_m1_entry
from app.strategy.scoring import compute_total_score, passes_threshold
from app.risk.risk_engine import can_open_new_trade, get_or_create_daily_state, register_trade_result
from app.risk.position_sizing import calculate_lot_size
from app.execution.execution_engine import execution_engine
from app.execution.trade_manager import trade_manager
from app.models import Signal, Trade

logger = logging.getLogger("scheduler")

_last_m1_time: dict[str, int] = {}
_last_h1_bias: dict[str, dict] = {}


async def mt5_connection_loop():
    while True:
        try:
            if not broker_state.connected:
                connected = mt5_client.connect()
                if connected:
                    logger.info("MT5 connected")
            else:
                mt5_client.healthcheck()
            await manager.broadcast("broker_status", {
                "connected": broker_state.connected,
                "last_error": broker_state.last_error,
            })
        except Exception:  # noqa: BLE001
            logger.exception("mt5_connection_loop error")
        await asyncio.sleep(settings.BROKER_RECONNECT_SECONDS)


async def tick_and_spread_loop():
    while True:
        try:
            if broker_state.connected:
                now_ts = datetime.now(timezone.utc).timestamp()
                for logical in settings.LOGICAL_SYMBOLS:
                    broker_symbol = settings.broker_symbol(logical)
                    tick = mt5_client.get_tick(broker_symbol)
                    if tick is None:
                        continue
                    spread_filter_manager.tracker(logical).add_sample(now_ts, tick["spread"])
                    stats = spread_filter_manager.tracker(logical).stats(tick["spread"])
                    await manager.broadcast("tick", {"symbol": logical, **tick})
                    await manager.broadcast("spread_stats", {"symbol": logical, **stats})
            else:
                await manager.broadcast("broker_status", {"connected": False, "last_error": "Waiting for Broker Connection"})
        except Exception:  # noqa: BLE001
            logger.exception("tick_and_spread_loop error")
        await asyncio.sleep(1.0)


async def account_positions_loop():
    while True:
        try:
            if broker_state.connected:
                account = mt5_client.get_account_info()
                positions = mt5_client.get_positions()
                if account:
                    await manager.broadcast("account", account)
                if positions is not None:
                    await manager.broadcast("positions", positions)
        except Exception:  # noqa: BLE001
            logger.exception("account_positions_loop error")
        await asyncio.sleep(2.0)


async def rollover_loop():
    offset = get_server_time_offset_hours(mt5_client)
    rollover_time = detect_rollover_time_utc(offset)
    while True:
        try:
            if broker_state.connected:
                in_close, blocked = rollover_blackout_state(rollover_time)
                broker_state.rollover_blackout = blocked
                if in_close:
                    db = SessionLocal()
                    try:
                        _force_close_all_for_rollover(db)
                    finally:
                        db.close()
        except Exception:  # noqa: BLE001
            logger.exception("rollover_loop error")
        await asyncio.sleep(30)


def _force_close_all_for_rollover(db):
    open_trades = db.query(Trade).filter(Trade.status.in_(["OPEN", "BE", "PARTIAL"])).all()
    for t in open_trades:
        broker_symbol = settings.broker_symbol(t.symbol)
        positions = mt5_client.get_positions(broker_symbol) or []
        for p in positions:
            if p["ticket"] == t.ticket:
                info = mt5_client.get_symbol_info(broker_symbol)
                tick = mt5_client.get_tick(broker_symbol)
                point = info["point"] if info else 0.0001
                spread_points = ((tick["ask"] - tick["bid"]) / point) if (tick and point) else 0
                deviation = round(max(3, 2 * spread_points))
                trade_manager.force_close_for_rollover(db, t, p, deviation)


async def news_loop():
    while True:
        try:
            now = datetime.now(timezone.utc)
            if now.hour == settings.NEWS_FETCH_HOUR_UTC and now.minute == settings.NEWS_FETCH_MINUTE_UTC:
                db = SessionLocal()
                try:
                    await news_filter.fetch_calendar(db)
                finally:
                    db.close()
            news_filter.check_staleness()
        except Exception:  # noqa: BLE001
            logger.exception("news_loop error")
        await asyncio.sleep(60)


async def trade_management_loop():
    while True:
        try:
            if broker_state.connected:
                db = SessionLocal()
                try:
                    open_trades = db.query(Trade).filter(Trade.status.in_(["OPEN", "BE", "PARTIAL"])).all()
                    for t in open_trades:
                        broker_symbol = settings.broker_symbol(t.symbol)
                        info = mt5_client.get_symbol_info(broker_symbol)
                        tick = mt5_client.get_tick(broker_symbol)
                        if info is None or tick is None:
                            continue
                        positions = mt5_client.get_positions(broker_symbol) or []
                        match = next((p for p in positions if p["ticket"] == t.ticket), None)
                        if match is None:
                            # Position no longer open at broker -> mark closed (SL/manual)
                            t.status = "CLOSED"
                            t.exit_time = datetime.now(timezone.utc)
                            t.exit_reason = t.exit_reason or "SL_OR_MANUAL"
                            db.commit()
                            was_loss = (t.net_pnl or 0) < 0
                            state = get_or_create_daily_state(db, mt5_client.get_account_info()["equity"])
                            register_trade_result(db, state, was_loss)
                            await manager.broadcast("trade_closed", {"trade_id": t.id, "ticket": t.ticket})
                            continue
                        point = info["point"]
                        spread_points = (tick["ask"] - tick["bid"]) / point if point else 0
                        deviation = round(max(3, 2 * spread_points))
                        before_status = t.status
                        trade_manager.evaluate_position(db, t, match, info, deviation)
                        if t.status != before_status:
                            await manager.broadcast("trade_update", {"trade_id": t.id, "status": t.status})
                finally:
                    db.close()
        except Exception:  # noqa: BLE001
            logger.exception("trade_management_loop error")
        await asyncio.sleep(2.0)


def _build_candle_context(broker_symbol: str, logical: str):
    h1 = mt5_client.get_candles(broker_symbol, "H1", 250)
    m15 = mt5_client.get_candles(broker_symbol, "M15", 400)
    m1 = mt5_client.get_candles(broker_symbol, "M1", 120)
    return h1, m15, m1


async def strategy_loop():
    """Detects M1 candle close per symbol and runs the full decision pipeline."""
    while True:
        try:
            if broker_state.connected:
                trading_ok, reason = broker_state.trading_allowed()
                for logical in settings.LOGICAL_SYMBOLS:
                    broker_symbol = settings.broker_symbol(logical)
                    m1 = mt5_client.get_candles(broker_symbol, "M1", 120)
                    if not m1 or len(m1) < 70:
                        continue
                    closed_m1 = m1[:-1]  # exclude still-forming candle
                    last_closed_time = closed_m1[-1]["time"]
                    if _last_m1_time.get(logical) == last_closed_time:
                        continue  # already evaluated this candle close
                    _last_m1_time[logical] = last_closed_time

                    db = SessionLocal()
                    try:
                        await _evaluate_symbol(db, logical, broker_symbol, closed_m1, trading_ok, reason)
                    finally:
                        db.close()
        except Exception:  # noqa: BLE001
            logger.exception("strategy_loop error")
        await asyncio.sleep(1.0)


async def _evaluate_symbol(db, logical: str, broker_symbol: str, closed_m1: list[dict], trading_ok: bool, hard_block_reason: str):
    now = datetime.now(timezone.utc)
    session_lbl = session_label(now)
    session_allowed = is_session_allowed(now)
    asia_blocked = is_asia_blocked(logical, now)

    tick = mt5_client.get_tick(broker_symbol)
    if tick is None:
        return

    spread_ok, spread_reason = spread_filter_manager.passes_filter(logical, tick["spread"])
    spread_ratio = spread_filter_manager.tracker(logical).ratio(tick["spread"])

    news_locked, news_reason = news_filter.is_locked_out(db, logical, now)

    h1_candles = mt5_client.get_candles(broker_symbol, "H1", 250)
    m15_candles_all = mt5_client.get_candles(broker_symbol, "M15", 400)
    if not h1_candles or not m15_candles_all:
        return
    closed_m15 = m15_candles_all[:-1]

    h1_result = compute_h1_bias(h1_candles[:-1])
    h1_bias = h1_result["bias"]
    _last_h1_bias[logical] = h1_result

    pdh_pdl = compute_pdh_pdl(closed_m15, now)
    asia_range = compute_asia_range(closed_m15, now) if logical in settings.FOREX_GOLD_SYMBOLS else None

    setup = detect_m15_setup(closed_m15, logical, h1_bias, pdh_pdl, asia_range, tick["ask"], tick["bid"])

    decision = "REJECTED"
    reason = "No valid setup"
    direction = "NONE"
    setup_type = None
    score_total = 0
    breakdown = {}

    hard_blockers = []
    if not trading_ok:
        hard_blockers.append(hard_block_reason)
    if asia_blocked:
        hard_blockers.append("Asia session block (Forex/Gold)")
    if not session_allowed:
        hard_blockers.append("Outside allowed session window")
    if news_locked:
        hard_blockers.append(news_reason)
    if not spread_ok:
        hard_blockers.append(spread_reason)

    if setup and not hard_blockers:
        direction = setup["direction"]
        setup_type = setup["setup"]
        zone = setup["zone"]

        m1_eval = evaluate_m1_entry(closed_m1, direction, zone, tick["ask"], tick["bid"])

        if m1_eval.get("valid"):
            bias_matches = (h1_bias == "BULL" and direction == "BUY") or (h1_bias == "BEAR" and direction == "SELL")
            m15_bos = setup.get("structure_state") == "BOS"
            m15_choch_no_bos = setup.get("structure_state") in ("CHOCH",)
            sweep_present = "sweep" in setup
            ema_state = m1_eval["ema_state"]
            ema_full = ema_state["full_bull"] if direction == "BUY" else ema_state["full_bear"]
            ema_partial = ema_state["partial_bull"] if direction == "BUY" else ema_state["partial_bear"]
            vol = m1_eval["volume"]

            score_result = compute_total_score(
                bias_matches_direction=bias_matches,
                m15_bos_displacement=m15_bos,
                m15_choch_displacement_no_bos=m15_choch_no_bos,
                setup_type=setup_type,
                sweep_present=sweep_present,
                ema_full_stack=ema_full,
                ema_partial=ema_partial,
                volume_strict=vol["strict"],
                volume_moderate=vol["moderate"],
                session_allowed=session_allowed,
                spread_ratio=spread_ratio,
            )
            score_total = score_result["total"]
            breakdown = score_result["breakdown"]

            if passes_threshold(setup_type, h1_bias, score_total):
                decision = "ENTERED"
                reason = "All checks passed"
            else:
                reason = f"Score {score_total} below threshold for {setup_type}/{h1_bias}"
        else:
            reason = "M1 confirmation failed"
    elif hard_blockers:
        reason = "; ".join(hard_blockers)

    signal = Signal(
        timestamp=now, symbol=logical, direction=direction, h1_bias=h1_bias,
        setup_type=setup_type, score_total=score_total, score_breakdown=json.dumps(breakdown),
        spread_snapshot=tick["spread"], spread_ratio=spread_ratio, session_label=session_lbl,
        news_state=broker_state.news_state, decision=decision, reason=reason,
    )
    db.add(signal)
    db.commit()
    db.refresh(signal)
    await manager.broadcast("signal", {"id": signal.id, "symbol": logical, "decision": decision, "score": score_total, "reason": reason})

    if decision == "ENTERED":
        await _attempt_execution(db, logical, broker_symbol, direction, setup_type, setup, signal, closed_m1[-1]["time"])


async def _attempt_execution(db, logical, broker_symbol, direction, setup_type, setup, signal, m1_candle_time):
    account = mt5_client.get_account_info()
    if account is None:
        return
    can_trade, risk_reason = can_open_new_trade(db, logical, account["equity"])
    if not can_trade:
        logger.info("Trade blocked by risk engine for %s: %s", logical, risk_reason)
        return

    info = mt5_client.get_symbol_info(broker_symbol)
    tick = mt5_client.get_tick(broker_symbol)
    if info is None or tick is None:
        return

    zone = setup["zone"]
    entry_price = tick["ask"] if direction == "BUY" else tick["bid"]

    # SL placed beyond the zone with a small ATR-free buffer (point-based) — beyond
    # the far side of the entry zone, in the direction away from the trade.
    point = info["point"]
    buffer_points = 20 * point
    if direction == "BUY":
        sl = zone["zone_low"] - buffer_points
    else:
        sl = zone["zone_high"] + buffer_points

    r_distance = abs(entry_price - sl)
    if direction == "BUY":
        tp1 = entry_price + settings.TP1_R * r_distance
        tp2 = entry_price + settings.TP2_R * r_distance
        tp3 = entry_price + settings.TP3_R * r_distance
    else:
        tp1 = entry_price - settings.TP1_R * r_distance
        tp2 = entry_price - settings.TP2_R * r_distance
        tp3 = entry_price - settings.TP3_R * r_distance

    sizing = calculate_lot_size(info, account["equity"], settings.RISK_PCT_PER_TRADE, entry_price, sl)
    if not sizing["valid"]:
        logger.info("Position sizing rejected for %s: %s", logical, sizing["reason"])
        return

    result = execution_engine.execute_trade(
        broker_symbol, logical, direction, sizing["lots"], sl, tp3, info, m1_candle_time,
    )

    if result.get("success"):
        trade = Trade(
            signal_id=signal.id, ticket=result.get("order"), symbol=logical, direction=direction,
            setup_type=setup_type, entry_price=result.get("price", entry_price), entry_time=datetime.now(timezone.utc),
            sl=sl, tp1=tp1, tp2=tp2, tp3=tp3, volume_initial=sizing["lots"], volume_remaining=sizing["lots"],
            status="OPEN", spread_at_entry=result.get("spread_at_entry"),
            slippage=abs(result.get("price", entry_price) - entry_price),
            score_snapshot=json.dumps({"setup": setup_type, "direction": direction}),
        )
        db.add(trade)
        db.commit()
        await manager.broadcast("trade_opened", {"symbol": logical, "direction": direction, "lots": sizing["lots"], "entry": result.get("price", entry_price)})
    else:
        logger.warning("Order failed for %s: %s", logical, result.get("comment"))


async def run_all_background_tasks():
    await asyncio.gather(
        mt5_connection_loop(),
        tick_and_spread_loop(),
        account_positions_loop(),
        rollover_loop(),
        news_loop(),
        trade_management_loop(),
        strategy_loop(),
    )
