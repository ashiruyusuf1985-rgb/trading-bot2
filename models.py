"""
ORM models. Signals store every evaluated decision (taken or not) with full
score breakdown for audit. Trades store the full lifecycle of executed orders
including partial closes, break-even time, and final net PnL.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey
)
from sqlalchemy.orm import relationship

from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Signal(Base):
    __tablename__ = "signals"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=utcnow, index=True)
    symbol = Column(String, index=True)
    direction = Column(String)  # BUY / SELL / NONE
    h1_bias = Column(String)
    setup_type = Column(String, nullable=True)  # CAP / RAR / BOR / None
    score_total = Column(Integer, default=0)
    score_breakdown = Column(Text)  # JSON string
    spread_snapshot = Column(Float, nullable=True)
    spread_ratio = Column(Float, nullable=True)
    session_label = Column(String, nullable=True)
    news_state = Column(String, nullable=True)  # OK / LOCKED / STALE
    decision = Column(String)  # ENTERED / REJECTED
    reason = Column(Text, nullable=True)

    trades = relationship("Trade", back_populates="signal")


class Trade(Base):
    __tablename__ = "trades"

    id = Column(Integer, primary_key=True, index=True)
    signal_id = Column(Integer, ForeignKey("signals.id"), nullable=True)
    ticket = Column(Integer, index=True, nullable=True)
    symbol = Column(String, index=True)
    direction = Column(String)  # BUY / SELL
    setup_type = Column(String)

    entry_price = Column(Float)
    entry_time = Column(DateTime, default=utcnow)
    sl = Column(Float)
    tp1 = Column(Float)
    tp2 = Column(Float)
    tp3 = Column(Float)

    volume_initial = Column(Float)
    volume_remaining = Column(Float)

    status = Column(String, default="OPEN")  # OPEN / BE / PARTIAL / CLOSED
    exit_price = Column(Float, nullable=True)
    exit_time = Column(DateTime, nullable=True)
    exit_reason = Column(String, nullable=True)  # TP1/TP2/TP3/SL/ROLLOVER/MANUAL

    be_time = Column(DateTime, nullable=True)
    tp1_time = Column(DateTime, nullable=True)
    tp2_time = Column(DateTime, nullable=True)
    tp3_time = Column(DateTime, nullable=True)

    net_pnl = Column(Float, default=0.0)
    spread_at_entry = Column(Float, nullable=True)
    slippage = Column(Float, nullable=True)
    score_snapshot = Column(Text, nullable=True)  # JSON string

    signal = relationship("Signal", back_populates="trades")
    partial_closes = relationship("PartialClose", back_populates="trade")


class PartialClose(Base):
    __tablename__ = "partial_closes"

    id = Column(Integer, primary_key=True, index=True)
    trade_id = Column(Integer, ForeignKey("trades.id"))
    level = Column(String)  # TP1 / TP2 / TP3 / ROLLOVER / SL
    volume = Column(Float)
    price = Column(Float)
    time = Column(DateTime, default=utcnow)
    pnl = Column(Float, default=0.0)

    trade = relationship("Trade", back_populates="partial_closes")


class NewsEvent(Base):
    __tablename__ = "news_events"

    id = Column(Integer, primary_key=True, index=True)
    event_time = Column(DateTime, index=True)
    currency = Column(String, index=True)
    impact = Column(String)  # High / Medium / Low
    title = Column(String)
    fetched_at = Column(DateTime, default=utcnow)


class DailyState(Base):
    """Tracks per-UTC-day risk state: starting equity, consecutive losses, lockout."""
    __tablename__ = "daily_state"

    id = Column(Integer, primary_key=True, index=True)
    date_utc = Column(String, unique=True, index=True)  # YYYY-MM-DD
    starting_equity = Column(Float)
    consecutive_losses = Column(Integer, default=0)
    trading_disabled = Column(Boolean, default=False)
    disabled_reason = Column(String, nullable=True)
    consecutive_loss_lockout_until = Column(DateTime, nullable=True)
