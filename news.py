"""
News filter: fetches the TradingEconomics economic calendar once daily at
00:05 UTC, stores the next 48 hours of events, and hard-blocks entries if
the fetch fails or the stored data goes stale. This is a LOCKED safety rule:
no fetch / stale data => no entries, full stop.
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone, timedelta

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import NewsEvent
from app.broker_state import broker_state

logger = logging.getLogger("news")

TE_CALENDAR_URL = "https://api.tradingeconomics.com/calendar"

CURRENCY_RELEVANCE = {
    "XAUUSD": {"USD"},
    "GBPJPY": {"GBP", "JPY"},
    "BTCUSD": {"USD"},
    "ETHUSD": {"USD"},
}


class NewsFilter:
    def __init__(self):
        self.last_fetch_success_at: datetime | None = None

    async def fetch_calendar(self, db: Session) -> bool:
        """Fetch next 48h of calendar events from TradingEconomics. Returns success bool."""
        now = datetime.now(timezone.utc)
        d1 = now.strftime("%Y-%m-%d")
        d2 = (now + timedelta(hours=48)).strftime("%Y-%m-%d")
        params = {
            "d1": d1,
            "d2": d2,
            "c": settings.TRADINGECONOMICS_API_KEY,
            "format": "json",
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(TE_CALENDAR_URL, params=params)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.error("TradingEconomics fetch failed: %s", exc)
            broker_state.news_ok = False
            broker_state.news_state = "STALE"
            return False

        try:
            # Purge events older than now and re-insert the fresh 48h window.
            db.query(NewsEvent).filter(NewsEvent.event_time < now - timedelta(hours=1)).delete()
            inserted = 0
            for item in data:
                impact_raw = str(item.get("Importance", item.get("importance", ""))).strip()
                impact = self._normalize_impact(impact_raw)
                currency = (item.get("Currency") or item.get("currency") or "").upper()
                title = item.get("Event") or item.get("event") or "Unknown Event"
                date_str = item.get("Date") or item.get("date")
                if not date_str:
                    continue
                event_time = self._parse_date(date_str)
                if event_time is None:
                    continue
                ev = NewsEvent(
                    event_time=event_time,
                    currency=currency,
                    impact=impact,
                    title=title,
                    fetched_at=now,
                )
                db.add(ev)
                inserted += 1
            db.commit()
            self.last_fetch_success_at = now
            broker_state.news_ok = True
            broker_state.news_state = "OK"
            broker_state.news_last_fetch = now
            logger.info("News calendar refreshed: %d events", inserted)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to persist news events")
            db.rollback()
            broker_state.news_ok = False
            broker_state.news_state = "STALE"
            return False

    @staticmethod
    def _normalize_impact(raw: str) -> str:
        raw = raw.strip()
        if raw in ("3", "High", "high", "HIGH"):
            return "High"
        if raw in ("2", "Medium", "medium", "MEDIUM"):
            return "Medium"
        return "Low"

    @staticmethod
    def _parse_date(date_str: str) -> datetime | None:
        fmts = ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"]
        for fmt in fmts:
            try:
                dt = datetime.strptime(date_str.replace("Z", ""), fmt)
                return dt.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
        return None

    def check_staleness(self):
        """Called periodically; flips news_ok False if data is stale (hard safety)."""
        if self.last_fetch_success_at is None:
            broker_state.news_ok = False
            broker_state.news_state = "STALE"
            return
        age_hours = (datetime.now(timezone.utc) - self.last_fetch_success_at).total_seconds() / 3600.0
        if age_hours > settings.NEWS_STALE_HOURS:
            broker_state.news_ok = False
            broker_state.news_state = "STALE"
        else:
            broker_state.news_ok = True
            broker_state.news_state = "OK"

    def is_locked_out(self, db: Session, symbol: str, now: datetime | None = None) -> tuple[bool, str | None]:
        """True if a relevant HIGH-impact event falls within T-45/T+15 of now."""
        now = now or datetime.now(timezone.utc)
        relevant_currencies = CURRENCY_RELEVANCE.get(symbol, set())
        if not relevant_currencies:
            return False, None

        window_start = now - timedelta(minutes=settings.NEWS_LOCKOUT_AFTER_MIN)
        window_end = now + timedelta(minutes=settings.NEWS_LOCKOUT_BEFORE_MIN)

        events = (
            db.query(NewsEvent)
            .filter(NewsEvent.impact == "High")
            .filter(NewsEvent.currency.in_(list(relevant_currencies)))
            .filter(NewsEvent.event_time >= window_start)
            .filter(NewsEvent.event_time <= window_end)
            .all()
        )
        if events:
            titles = ", ".join(e.title for e in events[:3])
            return True, f"High-impact news lockout: {titles}"
        return False, None


news_filter = NewsFilter()
