# Live Trading Terminal (OANDA)

An institutional-style, rule-based algorithmic trading application trading
**XAUUSD, GBPJPY, BTCUSD, ETHUSD** with a deterministic multi-timeframe
strategy engine (H1 trend → M15 setup → M1 entry), full risk management,
and a live dashboard. There is no simulated or mock market data anywhere —
all prices, candles, account state, and execution go through OANDA's live
REST API. If that connection drops, trading halts immediately.

This version connects to **OANDA** instead of MetaTrader 5, which means
**no Windows, no MT5 terminal, and no VPS are required.** OANDA is a plain
HTTPS API, so the backend runs on any small Linux server — including a
$5/month cloud VM you manage entirely from your phone over SSH or a
web-based terminal.

---

## 1. Architecture

```
backend/   FastAPI app (Python 3.12) — strategy engine, risk engine,
           execution engine, REST API, WebSocket broadcast, SQLite DB,
           OANDA REST client (app/oanda_client.py)
frontend/  React + Vite + Tailwind dashboard, lightweight-charts candles
docs/      This file
```

---

## 2. Requirements

- A Linux server (a cheap cloud VM, a Raspberry Pi, or even a free-tier
  instance from any cloud provider — no Windows needed)
- An OANDA account — practice (demo) is free and recommended for testing:
  https://www.oanda.com/demo-account/
- Python 3.12
- Node.js 20+ (only needed to build the frontend)
- A TradingEconomics API key (free tier works) for the news filter

> Note on instrument coverage: OANDA's crypto CFD offering (BTC_USD,
> ETH_USD) is region-restricted — available to some accounts and not
> others. Check your account's tradable instrument list before relying on
> those two symbols; if unavailable, the app degrades gracefully (that
> symbol's loop never passes the broker's symbol check, the other three
> keep working).

---

## 3. Get OANDA API credentials

1. Open a free practice account: https://www.oanda.com/demo-account/
2. Log in to the OANDA web platform, then go to **Manage API Access**
   (under account settings) and **Generate** a Personal Access Token.
3. Note your **Account ID**, formatted like `101-001-12345678-001`.
4. No terminal install, no login/server/path triple to manage.

---

## 4. Backend setup

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:

```ini
OANDA_API_KEY=your_personal_access_token_here
OANDA_ACCOUNT_ID=101-001-12345678-001
OANDA_ENVIRONMENT=practice        # switch to "live" only when ready

SYMBOL_XAUUSD=XAU_USD
SYMBOL_GBPJPY=GBP_JPY
SYMBOL_BTCUSD=BTC_USD
SYMBOL_ETHUSD=ETH_USD

DATABASE_URL=sqlite:///./data/trading.db
TRADINGECONOMICS_CLIENT=your:key
```

Run it:

```bash
mkdir -p data
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Until the OANDA connection succeeds, every broker-data endpoint returns
`503 Waiting for Broker Connection` and the strategy loop will not trade.

```bash
curl http://localhost:8000/status
```

---

## 5. Frontend setup

```bash
cd frontend
npm install
npm run dev
```

Vite runs on `http://localhost:5173`, proxying `/api` and `/ws` to
`http://localhost:8000`. Production build:

```bash
npm run build
npm run preview
```

---

## 6. Running continuously on a small Linux server

No GUI terminal, no unattended-login tricks — just a process to keep alive.

1. Get any small Linux VM ($5/month tier is plenty).
2. SSH in (most providers also offer a browser-based console, so this can
   be done entirely from a phone/tablet).
3. Install Python 3.12, Node 20, upload/clone this project.
4. Follow Sections 4–5 to configure and run it.
5. Keep it running with systemd:

   ```ini
   # /etc/systemd/system/trading-backend.service
   [Unit]
   Description=Trading backend
   After=network.target

   [Service]
   WorkingDirectory=/path/to/backend
   ExecStart=/path/to/backend/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
   Restart=always
   EnvironmentFile=/path/to/backend/.env

   [Install]
   WantedBy=multi-user.target
   ```
   ```bash
   sudo systemctl enable --now trading-backend
   ```
6. Serve the built frontend with any static file server, or the provided
   `frontend/Dockerfile` + nginx.
7. Open the firewall for port 8000 and your chosen frontend port,
   restricted to your own IP if possible, and check on it anytime from
   your phone's browser.

---

## 7. Docker

```bash
docker compose up -d --build
```

Builds `backend` (FastAPI + OANDA client) and `frontend` (static dashboard
via nginx). Simplest path if your VM already has Docker installed.

---

## 8. Safety behavior (by design)

- **Broker disconnect** → all broker-data endpoints return 503; strategy
  loop pauses; dashboard shows a persistent red banner.
- **News data stale or fetch fails** → trading is hard-blocked until a
  successful fetch.
- **Spread filter** → 300-sample (5-minute) warm-up per symbol required;
  hard-blocks if current spread exceeds 1.5× the rolling 15-minute average.
- **Daily loss limit** → 2% equity drawdown in a UTC day disables new
  entries for the rest of that day.
- **Consecutive losses** → 4 consecutive losses locks out new entries
  until the next allowed session window.
- **Rollover** → all symbols force-flattened 30 minutes before rollover,
  trading resumes 15 minutes after.

None of these gates can be bypassed from the frontend.

---

## 9. REST API summary

| Endpoint | Purpose |
|---|---|
| `GET /status` | Connection, news, session, rollover state |
| `GET /broker/account` | Live balance/equity/margin |
| `GET /broker/positions` | Open positions |
| `GET /broker/tick?symbol=` | Latest tick |
| `GET /broker/candles?symbol=&timeframe=&count=` | OHLC candles |
| `GET /trading/trades` | Trade history (filterable) |
| `GET /trading/signals` | Signal log with score breakdowns |
| `GET /analytics/summary` | Win rate, profit factor, drawdown, open risk |
| `GET /reports/daily` `/weekly` `/monthly` | Aggregated performance reports |
| `WS /ws` | Multiplexed channel stream |

WebSocket channels: `broker_status`, `tick`, `spread_stats`, `account`,
`positions`, `trade_opened`, `trade_update`, `trade_closed`.

---

## 10. A note on position sizing precision

Position sizing is exact for instruments quoted in your account currency
(e.g. a USD account trading XAU_USD or BTC_USD) and a close approximation
for cross pairs like GBP_JPY in a USD account, since true pip value there
depends on the live GBP/USD or JPY/USD rate. See the comment block at the
top of `app/oanda_client.py` for the exact assumption and how to tighten
it for pip-perfect sizing on cross pairs.

---

## 11. Disclaimer

This software places real orders against your OANDA account when
connected and `OANDA_ENVIRONMENT=live`. Trading carries risk of loss.
Test thoroughly on `practice` before considering live deployment.
