import React from "react";

function fmt(n, digits = 2) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function fmtTime(ts) {
  if (!ts) return "—";
  try {
    return new Date(ts).toLocaleString(undefined, {
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return ts;
  }
}

export default function TradesJournal({ trades }) {
  const rows = trades || [];

  return (
    <div className="panel overflow-hidden">
      <div className="px-3 py-2 border-b border-graphite-700 eyebrow">Trade Journal</div>
      <div className="overflow-x-auto max-h-80 overflow-y-auto">
        <table className="w-full text-xs">
          <thead className="sticky top-0 bg-graphite-900">
            <tr className="text-graphite-500 text-left border-b border-graphite-700">
              <th className="px-3 py-2 font-medium">Closed</th>
              <th className="px-3 py-2 font-medium">Symbol</th>
              <th className="px-3 py-2 font-medium">Side</th>
              <th className="px-3 py-2 font-medium">Setup</th>
              <th className="px-3 py-2 font-medium">Score</th>
              <th className="px-3 py-2 font-medium">R</th>
              <th className="px-3 py-2 font-medium">Net P&L</th>
              <th className="px-3 py-2 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-3 py-6 text-center text-graphite-500">
                  No trades yet
                </td>
              </tr>
            ) : (
              rows.map((t) => (
                <tr key={t.id} className="border-b border-graphite-800 tabular">
                  <td className="px-3 py-2 text-graphite-400">{fmtTime(t.closed_at)}</td>
                  <td className="px-3 py-2 font-semibold text-gray-200">{t.symbol}</td>
                  <td className={`px-3 py-2 ${t.direction === "BUY" ? "text-mint-400" : "text-crimson-400"}`}>
                    {t.direction}
                  </td>
                  <td className="px-3 py-2 text-graphite-400">{t.setup_type || "—"}</td>
                  <td className="px-3 py-2">{t.score ?? "—"}</td>
                  <td className="px-3 py-2">{t.r_multiple ? `${fmt(t.r_multiple, 2)}R` : "—"}</td>
                  <td className={`px-3 py-2 font-medium ${(t.net_pnl ?? 0) >= 0 ? "text-mint-400" : "text-crimson-400"}`}>
                    {fmt(t.net_pnl)}
                  </td>
                  <td className="px-3 py-2 text-graphite-400">{t.status}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
