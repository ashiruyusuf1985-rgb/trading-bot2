"""
Broker client for OANDA's v20 REST API.

This replaces the Windows-only MetaTrader5 integration. OANDA exposes a
plain HTTPS REST API (no native terminal, no Windows requirement), so this
backend can now run on any Linux box, a small cloud VM, or a Raspberry Pi —
nothing native to install. There is still no simulated/mock data path:
every method here either returns real data from OANDA's servers or returns
None/a failure dict, and callers must treat that as "Waiting for Broker
Connection", exactly as before.

Public method names and return shapes intentionally mirror the previous
MT5Client so the rest of the codebase (scheduler, routers, execution
engine) needed only an import swap, not a rewrite.

OANDA concepts used:
- "units" replace MT5 "lots": positive units = long, negative units = short.
- Instruments use underscore notation: XAU_USD, GBP_JPY, BTC_USD, ETH_USD.
- Orders are placed via POST /v3/accounts/{id}/orders with a marketOrder.
- Positions are fetched via GET /v3/accounts/{id}/openPositions and
  /v3/accounts/{id}/openTrades (OANDA separates "trades" from netted
  "positions"; this client works at the trade level so partial closes and
  per-trade SL/TP match the original MT5 per-ticket semantics).

Simplifying assumption (documented, not hidden): position sizing here
treats 1 price-unit move's value in account currency as the quote-currency
value of `units` at the instrument's tick size, which is exact when the
account currency equals the instrument's quote currency (e.g. account in
USD, trading XAU_USD or BTC_USD) and an approximation otherwise (e.g.
GBP_JPY in a USD account ignores the JPY/USD conversion). For a USD
account this only affects GBP_JPY sizing precision, not direction or
safety — risk is still capped, just not pip-perfect on that one pair.
Tighten with a live currency-conversion lookup before scaling real size.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from app.config import settings
from app.broker_state import broker_state

logger = logging.getLogger("oanda_client")

GRANULARITY_MAP = {
    "M1": "M1",
    "M5": "M5",
    "M15": "M15",
    "H1": "H1",
    "H4": "H4",
    "D1": "D",
}

ENVIRONMENT_HOSTS = {
    "practice": "https://api-fxpractice.oanda.com",
    "live": "https://api-fxtrade.oanda.com",
}


class OandaClient:
    def __init__(self):
        self._initialized = False
        self._client: httpx.Client | None = None
        self._instrument_cache: dict[str, dict] = {}

    # ------------------------------------------------------------------
    # Connection lifecycle
    # ------------------------------------------------------------------
    def connect(self) -> bool:
        if not settings.OANDA_API_KEY or not settings.OANDA_ACCOUNT_ID:
            broker_state.set_connected(False, "OANDA_API_KEY / OANDA_ACCOUNT_ID not configured")
            return False

        host = ENVIRONMENT_HOSTS.get(settings.OANDA_ENVIRONMENT, ENVIRONMENT_HOSTS["practice"])
        try:
            self._client = httpx.Client(
                base_url=host,
                headers={
                    "Authorization": f"Bearer {settings.OANDA_API_KEY}",
                    "Content-Type": "application/json",
                },
                timeout=10.0,
            )
            resp = self._client.get(f"/v3/accounts/{settings.OANDA_ACCOUNT_ID}")
            if resp.status_code != 200:
                broker_state.set_connected(False, f"Account fetch failed: {resp.status_code} {resp.text[:200]}")
                return False

            self._initialized = True
            broker_state.set_connected(True)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.exception("OANDA connect failed")
            broker_state.set_connected(False, str(exc))
            return False

    def disconnect(self):
        if self._client is not None:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001
                pass
        self._initialized = False
        broker_state.set_connected(False, "Shutdown requested")

    def healthcheck(self) -> bool:
        if not self._initialized or self._client is None:
            return False
        try:
            resp = self._client.get(f"/v3/accounts/{settings.OANDA_ACCOUNT_ID}/summary")
            alive = resp.status_code == 200
            broker_state.set_connected(alive, None if alive else f"summary check failed: {resp.status_code}")
            return alive
        except Exception as exc:  # noqa: BLE001
            broker_state.set_connected(False, str(exc))
            return False

    # ------------------------------------------------------------------
    # Market data
    # ------------------------------------------------------------------
    def get_tick(self, broker_symbol: str):
        if not broker_state.connected or self._client is None:
            return None
        try:
            resp = self._client.get(
                f"/v3/accounts/{settings.OANDA_ACCOUNT_ID}/pricing",
                params={"instruments": broker_symbol},
            )
            if resp.status_code != 200:
                return None
            prices = resp.json().get("prices", [])
            if not prices:
                return None
            p = prices[0]
            bid = float(p["bids"][0]["price"])
            ask = float(p["asks"][0]["price"])
            ts = p.get("time")
            time_msc = int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() * 1000) if ts else None
            return {
                "symbol": broker_symbol,
                "bid": bid,
                "ask": ask,
                "spread": round(ask - bid, 8),
                "time_msc": time_msc,
                "volume": None,
            }
        except Exception:  # noqa: BLE001
            logger.exception("get_tick failed for %s", broker_symbol)
            return None

    def get_candles(self, broker_symbol: str, timeframe: str, count: int = 300):
        if not broker_state.connected or self._client is None:
            return None
        granularity = GRANULARITY_MAP.get(timeframe)
        if granularity is None:
            raise ValueError(f"Unsupported timeframe {timeframe}")
        try:
            resp = self._client.get(
                f"/v3/instruments/{broker_symbol}/candles",
                params={"granularity": granularity, "count": min(count, 5000), "price": "M"},
            )
            if resp.status_code != 200:
                return None
            raw = resp.json().get("candles", [])
            candles = []
            for c in raw:
                if not c.get("complete", True):
                    continue
                mid = c["mid"]
                t = datetime.fromisoformat(c["time"].replace("Z", "+00:00"))
                candles.append({
                    "time": int(t.timestamp()),
                    "open": float(mid["o"]),
                    "high": float(mid["h"]),
                    "low": float(mid["l"]),
                    "close": float(mid["c"]),
                    "tick_volume": int(c.get("volume", 0)),
                    "spread": 0,
                    "real_volume": int(c.get("volume", 0)),
                })
            return candles
        except Exception:  # noqa: BLE001
            logger.exception("get_candles failed for %s", broker_symbol)
            return None

    def get_candles_range(self, broker_symbol: str, timeframe: str, date_from: datetime, date_to: datetime):
        if not broker_state.connected or self._client is None:
            return None
        granularity = GRANULARITY_MAP.get(timeframe)
        try:
            resp = self._client.get(
                f"/v3/instruments/{broker_symbol}/candles",
                params={
                    "granularity": granularity,
                    "from": date_from.astimezone(timezone.utc).isoformat(),
                    "to": date_to.astimezone(timezone.utc).isoformat(),
                    "price": "M",
                },
            )
            if resp.status_code != 200:
                return None
            raw = resp.json().get("candles", [])
            out = []
            for c in raw:
                if not c.get("complete", True):
                    continue
                mid = c["mid"]
                t = datetime.fromisoformat(c["time"].replace("Z", "+00:00"))
                out.append({
                    "time": int(t.timestamp()),
                    "open": float(mid["o"]), "high": float(mid["h"]),
                    "low": float(mid["l"]), "close": float(mid["c"]),
                    "tick_volume": int(c.get("volume", 0)),
                })
            return out
        except Exception:  # noqa: BLE001
            logger.exception("get_candles_range failed for %s", broker_symbol)
            return None

    def _instrument_meta(self, broker_symbol: str):
        if broker_symbol in self._instrument_cache:
            return self._instrument_cache[broker_symbol]
        if self._client is None:
            return None
        try:
            resp = self._client.get(
                f"/v3/accounts/{settings.OANDA_ACCOUNT_ID}/instruments",
                params={"instruments": broker_symbol},
            )
            if resp.status_code != 200:
                return None
            instruments = resp.json().get("instruments", [])
            if not instruments:
                return None
            meta = instruments[0]
            self._instrument_cache[broker_symbol] = meta
            return meta
        except Exception:  # noqa: BLE001
            logger.exception("instrument meta fetch failed for %s", broker_symbol)
            return None

    def get_symbol_info(self, broker_symbol: str):
        if not broker_state.connected:
            return None
        meta = self._instrument_meta(broker_symbol)
        if meta is None:
            return None
        display_precision = int(meta.get("displayPrecision", 5))
        tick_size = 10 ** (-display_precision)
        # See module docstring: exact for quote-currency == account-currency
        # instruments, approximate otherwise.
        tick_value = tick_size
        min_units = float(meta.get("minimumTradeSize", "1"))
        trade_units_precision = int(meta.get("tradeUnitsPrecision", 0))
        volume_step = 10 ** (-trade_units_precision) if trade_units_precision > 0 else 1.0
        return {
            "point": tick_size,
            "digits": display_precision,
            "trade_tick_size": tick_size,
            "trade_tick_value": tick_value,
            "volume_step": volume_step,
            "volume_min": min_units,
            "volume_max": float(meta.get("maximumOrderUnits", "100000000")),
            "trade_contract_size": 1.0,
        }

    def ensure_symbol_visible(self, broker_symbol: str) -> bool:
        # OANDA has no "Market Watch visibility" concept — any instrument
        # the account is entitled to trade is always tradable. Treat a
        # successful instrument-metadata fetch as confirmation it exists.
        return self._instrument_meta(broker_symbol) is not None

    # ------------------------------------------------------------------
    # Account / positions
    # ------------------------------------------------------------------
    def get_account_info(self):
        if not broker_state.connected or self._client is None:
            return None
        try:
            resp = self._client.get(f"/v3/accounts/{settings.OANDA_ACCOUNT_ID}/summary")
            if resp.status_code != 200:
                return None
            acc = resp.json().get("account", {})
            return {
                "balance": float(acc.get("balance", 0)),
                "equity": float(acc.get("NAV", acc.get("balance", 0))),
                "margin": float(acc.get("marginUsed", 0)),
                "free_margin": float(acc.get("marginAvailable", 0)),
                "margin_level": (
                    (float(acc.get("NAV", 0)) / float(acc.get("marginUsed", 1)) * 100)
                    if float(acc.get("marginUsed", 0)) > 0 else 0.0
                ),
                "currency": acc.get("currency", "USD"),
                "leverage": round(1 / float(acc.get("marginRate", 0.02))) if acc.get("marginRate") else None,
            }
        except Exception:  # noqa: BLE001
            logger.exception("get_account_info failed")
            return None

    def get_positions(self, broker_symbol: str | None = None):
        """Returns one entry per open OANDA trade (trade-level, like MT5 tickets)."""
        if not broker_state.connected or self._client is None:
            return None
        try:
            resp = self._client.get(f"/v3/accounts/{settings.OANDA_ACCOUNT_ID}/openTrades")
            if resp.status_code != 200:
                return []
            trades = resp.json().get("trades", [])
            out = []
            for t in trades:
                symbol = t["instrument"]
                if broker_symbol and symbol != broker_symbol:
                    continue
                units = float(t["currentUnits"])
                sl = None
                tp = None
                if "stopLossOrder" in t:
                    sl = float(t["stopLossOrder"].get("price", 0)) or None
                if "takeProfitOrder" in t:
                    tp = float(t["takeProfitOrder"].get("price", 0)) or None
                out.append({
                    "ticket": int(t["id"]),
                    "symbol": symbol,
                    "type": "BUY" if units > 0 else "SELL",
                    "volume": abs(units),
                    "price_open": float(t["price"]),
                    "sl": sl,
                    "tp": tp,
                    "price_current": float(t.get("price", 0)),
                    "profit": float(t.get("unrealizedPL", 0)),
                    "time": t.get("openTime"),
                    "comment": "",
                })
            return out
        except Exception:  # noqa: BLE001
            logger.exception("get_positions failed")
            return None

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    def place_market_order(self, broker_symbol: str, units: float, sl_price: float | None, tp_price: float | None):
        """
        Places a market order. `units` positive = buy, negative = sell.
        Returns a normalized result dict compatible with the execution
        engine's expectations (success, comment, order/trade id, price).
        """
        if not broker_state.connected or self._client is None:
            return {"success": False, "retcode": None, "comment": "Waiting for Broker Connection"}

        order = {
            "order": {
                "type": "MARKET",
                "instrument": broker_symbol,
                "units": str(units),
                "timeInForce": "FOK",
                "positionFill": "DEFAULT",
            }
        }
        if sl_price is not None:
            order["order"]["stopLossOnFill"] = {"price": f"{sl_price:.5f}"}
        if tp_price is not None:
            order["order"]["takeProfitOnFill"] = {"price": f"{tp_price:.5f}"}

        try:
            resp = self._client.post(f"/v3/accounts/{settings.OANDA_ACCOUNT_ID}/orders", json=order)
            body = resp.json()
            fill = body.get("orderFillTransaction")
            if resp.status_code == 201 and fill:
                return {
                    "success": True,
                    "retcode": "FILLED",
                    "comment": "ok",
                    "order": int(body.get("orderCreateTransaction", {}).get("id", 0)),
                    "deal": int(fill.get("id", 0)),
                    "trade_id": int(fill.get("tradeOpened", {}).get("tradeID", 0)) if fill.get("tradeOpened") else None,
                    "price": float(fill.get("price", 0)),
                    "volume": abs(units),
                }
            reason = body.get("orderCancelTransaction", {}).get("reason") or body.get("errorMessage") or resp.text[:200]
            return {"success": False, "retcode": resp.status_code, "comment": str(reason)}
        except Exception as exc:  # noqa: BLE001
            logger.exception("place_market_order failed")
            return {"success": False, "retcode": None, "comment": str(exc)}

    def position_close_partial(self, position: dict, volume: float, deviation_points: int = 0):
        """Closes `volume` units of an open trade (OANDA: partial trade close by units)."""
        if not broker_state.connected or self._client is None:
            return {"success": False, "comment": "Waiting for Broker Connection"}
        try:
            resp = self._client.put(
                f"/v3/accounts/{settings.OANDA_ACCOUNT_ID}/trades/{position['ticket']}/close",
                json={"units": str(round(volume, 6))},
            )
            body = resp.json()
            if resp.status_code == 200:
                fill = body.get("orderFillTransaction", {})
                return {"success": True, "comment": "ok", "price": float(fill.get("price", 0)) if fill else None}
            reason = body.get("errorMessage") or resp.text[:200]
            return {"success": False, "comment": str(reason)}
        except Exception as exc:  # noqa: BLE001
            logger.exception("position_close_partial failed")
            return {"success": False, "comment": str(exc)}

    def modify_sltp(self, ticket: int, symbol: str, sl: float, tp: float):
        if not broker_state.connected or self._client is None:
            return {"success": False, "comment": "Waiting for Broker Connection"}
        try:
            resp = self._client.put(
                f"/v3/accounts/{settings.OANDA_ACCOUNT_ID}/trades/{ticket}/orders",
                json={
                    "stopLoss": {"price": f"{sl:.5f}"} if sl else None,
                    "takeProfit": {"price": f"{tp:.5f}"} if tp else None,
                },
            )
            if resp.status_code == 200:
                return {"success": True, "comment": "ok"}
            body = resp.json()
            reason = body.get("errorMessage") or resp.text[:200]
            return {"success": False, "comment": str(reason)}
        except Exception as exc:  # noqa: BLE001
            logger.exception("modify_sltp failed")
            return {"success": False, "comment": str(exc)}


oanda_client = OandaClient()
