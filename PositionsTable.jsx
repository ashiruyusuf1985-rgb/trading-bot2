import React from "react";

function fmt(n, digits = 2) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export default function PositionsTable({ positions, connected }) {
  const rows = positions || [];

  return (
    <div className="panel overflow-hidden">
      <div className="px-3 py-2 border-b border-graphite-700 eyebrow">Open Positions</div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-graphite-500 text-left border-b border-graphite-700">
              <th className="px-3 py-2 font-medium">Symbol</th>
              <th className="px-3 py-2 font-medium">Side</th>
              <th className="px-3 py-2 font-medium">Volume</th>
              <th className="px-3 py-2 font-medium">Entry</th>
              <th className="px-3 py-2 font-medium">SL</th>
              <th className="px-3 py-2 font-medium">TP</th>
              <th className="px-3 py-2 font-medium">P&L</th>
            </tr>
          </thead>
          <tbody>
            {!connected ? (
              <tr>
                <td colSpan={7} className="px-3 py-6 text-center text-graphite-500">
                  Waiting for broker connection
                </td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-3 py-6 text-center text-graphite-500">
                  No open positions
                </td>
              </tr>
            ) : (
              rows.map((p) => (
                <tr key={p.ticket} className="border-b border-graphite-800 tabular">
                  <td className="px-3 py-2 font-semibold text-gray-200">{p.symbol}</td>
                  <td className={`px-3 py-2 ${p.type === "BUY" ? "text-mint-400" : "text-crimson-400"}`}>
                    {p.type}
                  </td>
                  <td className="px-3 py-2">{fmt(p.volume, 2)}</td>
                  <td className="px-3 py-2">{fmt(p.price_open, 5)}</td>
                  <td className="px-3 py-2">{fmt(p.sl, 5)}</td>
                  <td className="px-3 py-2">{fmt(p.tp, 5)}</td>
                  <td className={`px-3 py-2 ${(p.profit ?? 0) >= 0 ? "text-mint-400" : "text-crimson-400"}`}>
                    {fmt(p.profit)}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
