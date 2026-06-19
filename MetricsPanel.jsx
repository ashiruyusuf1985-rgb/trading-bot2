import React from "react";

function fmt(n, digits = 2) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function Metric({ label, value, sub }) {
  return (
    <div className="panel p-3 flex flex-col gap-1">
      <span className="eyebrow">{label}</span>
      <span className="text-lg font-semibold tabular text-gray-100">{value}</span>
      {sub ? <span className="text-[0.65rem] text-graphite-500">{sub}</span> : null}
    </div>
  );
}

export default function MetricsPanel({ summary }) {
  if (!summary) {
    return (
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="panel p-3 h-[58px] animate-pulse" />
        ))}
      </div>
    );
  }

  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
      <Metric label="Win Rate" value={`${fmt(summary.win_rate_pct, 1)}%`} sub={`${summary.total_trades ?? 0} trades`} />
      <Metric label="Profit Factor" value={fmt(summary.profit_factor)} />
      <Metric label="Wins / Losses" value={`${summary.wins ?? 0} / ${summary.losses ?? 0}`} />
      <Metric label="Open Risk" value={`${fmt(summary.open_risk)}`} sub="account currency" />
      <Metric label="Drawdown" value={`${fmt(summary.drawdown)}%`} />
      <Metric label="Daily P&L" value={`${fmt(summary.daily_pnl)}`} />
    </div>
  );
}
