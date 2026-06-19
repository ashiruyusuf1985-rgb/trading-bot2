import React from "react";

function fmt(n, digits = 2) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function Stat({ label, value, accent }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="eyebrow">{label}</span>
      <span className={`text-xl font-semibold tabular ${accent || "text-gray-100"}`}>{value}</span>
    </div>
  );
}

export default function AccountPanel({ account, dailyPnl, connected }) {
  const pnlPositive = (dailyPnl ?? 0) >= 0;

  return (
    <div className="panel p-4 grid grid-cols-2 sm:grid-cols-4 gap-4">
      <Stat label="Balance" value={connected ? fmt(account?.balance) : "—"} />
      <Stat label="Equity" value={connected ? fmt(account?.equity) : "—"} />
      <Stat
        label="Daily P&L"
        value={connected ? `${pnlPositive ? "+" : ""}${fmt(dailyPnl)}` : "—"}
        accent={connected ? (pnlPositive ? "text-mint-400" : "text-crimson-400") : ""}
      />
      <Stat label="Margin Level" value={connected ? `${fmt(account?.margin_level, 1)}%` : "—"} />
    </div>
  );
}
