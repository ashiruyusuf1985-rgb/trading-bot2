import React from "react";

const SYMBOLS = ["XAUUSD", "GBPJPY", "BTCUSD", "ETHUSD"];

function fmt(n, digits = 5) {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export default function SymbolStatusTable({ ticks, spreadStats, activeSymbol, onSelect }) {
  return (
    <div className="panel overflow-hidden">
      <div className="px-3 py-2 border-b border-graphite-700 eyebrow">Instruments</div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-graphite-500 text-left border-b border-graphite-700">
              <th className="px-3 py-2 font-medium">Symbol</th>
              <th className="px-3 py-2 font-medium">Bid</th>
              <th className="px-3 py-2 font-medium">Ask</th>
              <th className="px-3 py-2 font-medium">Spread</th>
              <th className="px-3 py-2 font-medium">Avg 15m</th>
              <th className="px-3 py-2 font-medium">Ratio</th>
            </tr>
          </thead>
          <tbody>
            {SYMBOLS.map((sym) => {
              const tick = ticks?.[sym];
              const stat = spreadStats?.[sym];
              const ratio = stat?.ratio;
              const ratioColor =
                ratio === undefined || ratio === null
                  ? "text-graphite-500"
                  : ratio > 1.5
                  ? "text-crimson-400"
                  : ratio > 1.2
                  ? "text-amber-400"
                  : "text-mint-400";

              return (
                <tr
                  key={sym}
                  onClick={() => onSelect?.(sym)}
                  className={`border-b border-graphite-800 tabular cursor-pointer hover:bg-graphite-800/60 ${
                    activeSymbol === sym ? "bg-graphite-800/80" : ""
                  }`}
                >
                  <td className="px-3 py-2 font-semibold text-gray-200">{sym}</td>
                  <td className="px-3 py-2">{fmt(tick?.bid)}</td>
                  <td className="px-3 py-2">{fmt(tick?.ask)}</td>
                  <td className="px-3 py-2">{fmt(tick?.spread_points, 1)}</td>
                  <td className="px-3 py-2">{fmt(stat?.avg_15m, 1)}</td>
                  <td className={`px-3 py-2 font-medium ${ratioColor}`}>
                    {ratio !== undefined && ratio !== null ? fmt(ratio, 2) : "warming up"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
