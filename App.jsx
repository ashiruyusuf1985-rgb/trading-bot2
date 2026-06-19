import React, { useEffect, useState } from "react";
import { api } from "./api.js";
import { useWebSocket } from "./hooks/useWebSocket.js";
import StatusStrip from "./components/StatusStrip.jsx";
import AccountPanel from "./components/AccountPanel.jsx";
import MetricsPanel from "./components/MetricsPanel.jsx";
import PositionsTable from "./components/PositionsTable.jsx";
import TradesJournal from "./components/TradesJournal.jsx";
import SymbolStatusTable from "./components/SymbolStatusTable.jsx";
import ChartPanel from "./components/ChartPanel.jsx";

export default function App() {
  const { channels, events } = useWebSocket();
  const [status, setStatus] = useState(null);
  const [summary, setSummary] = useState(null);
  const [trades, setTrades] = useState([]);
  const [activeSymbol, setActiveSymbol] = useState("XAUUSD");
  const [ticks, setTicks] = useState({});
  const [spreadStats, setSpreadStats] = useState({});

  // Poll slow-moving REST data; websocket supplies fast-moving ticks/positions.
  useEffect(() => {
    let cancelled = false;

    async function poll() {
      try {
        const s = await api.status();
        if (!cancelled) setStatus(s);
      } catch {
        if (!cancelled) setStatus((prev) => ({ ...(prev || {}), connected: false }));
      }
      try {
        const sum = await api.analyticsSummary();
        if (!cancelled) setSummary(sum);
      } catch {
        /* leave previous summary */
      }
      try {
        const t = await api.trades({ status: "CLOSED" });
        if (!cancelled) setTrades(t.trades || t || []);
      } catch {
        /* leave previous trades */
      }
    }

    poll();
    const interval = setInterval(poll, 4000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  // Websocket channel updates: broker_status, account, positions, tick, spread_stats
  useEffect(() => {
    if (channels.broker_status) {
      setStatus((prev) => ({ ...(prev || {}), ...channels.broker_status }));
    }
  }, [channels.broker_status]);

  useEffect(() => {
    if (channels.tick) {
      const t = channels.tick;
      setTicks((prev) => ({ ...prev, [t.symbol]: t }));
    }
  }, [channels.tick]);

  useEffect(() => {
    if (channels.spread_stats) {
      const s = channels.spread_stats;
      setSpreadStats((prev) => ({ ...prev, [s.symbol]: s }));
    }
  }, [channels.spread_stats]);

  const connected = status?.connected ?? false;
  const account = channels.account || null;
  const positions = channels.positions || [];

  return (
    <div className="min-h-screen flex flex-col">
      <StatusStrip status={status} serverTimeUtc={status?.server_time_utc} />

      <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 py-5 flex flex-col gap-4">
        <header className="flex items-baseline justify-between flex-wrap gap-2">
          <div>
            <h1 className="text-lg font-bold text-gray-100 tracking-tight font-grotesk">
              Live Trading Terminal
            </h1>
            <p className="text-xs text-graphite-500">
              XAUUSD · GBPJPY · BTCUSD · ETHUSD — rule-based multi-timeframe execution
            </p>
          </div>
        </header>

        <AccountPanel account={account} dailyPnl={summary?.daily_pnl} connected={connected} />
        <MetricsPanel summary={summary} />

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="lg:col-span-2 flex flex-col gap-4">
            <ChartPanel symbol={activeSymbol} onSymbolChange={setActiveSymbol} connected={connected} />
            <PositionsTable positions={positions} connected={connected} />
          </div>
          <div className="flex flex-col gap-4">
            <SymbolStatusTable
              ticks={ticks}
              spreadStats={spreadStats}
              activeSymbol={activeSymbol}
              onSelect={setActiveSymbol}
            />
            <RecentEvents events={events} />
          </div>
        </div>

        <TradesJournal trades={trades} />
      </main>

      <footer className="text-center text-[0.65rem] text-graphite-600 py-4">
        MT5 Live Trading Terminal — institutional rule engine, zero simulated data
      </footer>
    </div>
  );
}

function RecentEvents({ events }) {
  return (
    <div className="panel overflow-hidden">
      <div className="px-3 py-2 border-b border-graphite-700 eyebrow">Live Feed</div>
      <div className="max-h-56 overflow-y-auto divide-y divide-graphite-800">
        {events.length === 0 ? (
          <div className="px-3 py-6 text-center text-graphite-500 text-xs">No events yet</div>
        ) : (
          events.map((e, i) => (
            <div key={i} className="px-3 py-2 text-[0.7rem] flex justify-between gap-2">
              <span className="text-graphite-400">{e.channel.replace("trade_", "")}</span>
              <span className="text-gray-300 truncate">
                {e.data?.symbol} {e.data?.direction || ""}
              </span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
