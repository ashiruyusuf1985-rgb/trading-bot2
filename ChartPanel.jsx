import React, { useEffect, useRef, useState } from "react";
import { createChart, ColorType } from "lightweight-charts";
import { api } from "../api.js";

const SYMBOLS = ["XAUUSD", "GBPJPY", "BTCUSD", "ETHUSD"];
const TIMEFRAMES = ["M1", "M15", "H1"];

export default function ChartPanel({ symbol, onSymbolChange, connected }) {
  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const seriesRef = useRef(null);
  const [timeframe, setTimeframe] = useState("M15");
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!containerRef.current) return;

    const chart = createChart(containerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "#12161B" },
        textColor: "#7C8898",
        fontFamily: "IBM Plex Mono, monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "#1B2128" },
        horzLines: { color: "#1B2128" },
      },
      timeScale: { borderColor: "#222831", timeVisible: true, secondsVisible: false },
      rightPriceScale: { borderColor: "#222831" },
      crosshair: { mode: 0 },
      autoSize: true,
    });

    const series = chart.addCandlestickSeries({
      upColor: "#3ECF8E",
      downColor: "#E5484D",
      borderUpColor: "#3ECF8E",
      borderDownColor: "#E5484D",
      wickUpColor: "#2BB37B",
      wickDownColor: "#E5484D",
    });

    chartRef.current = chart;
    seriesRef.current = series;

    return () => chart.remove();
  }, []);

  useEffect(() => {
    if (!connected || !seriesRef.current) return;
    let cancelled = false;

    async function load() {
      try {
        setError(null);
        const data = await api.candles(symbol, timeframe, 300);
        if (cancelled || !seriesRef.current) return;
        const formatted = (data.candles || data || []).map((c) => ({
          time: Math.floor(new Date(c.time).getTime() / 1000),
          open: c.open,
          high: c.high,
          low: c.low,
          close: c.close,
        }));
        seriesRef.current.setData(formatted);
      } catch (e) {
        if (!cancelled) setError(e.message);
      }
    }

    load();
    const interval = setInterval(load, 5000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [symbol, timeframe, connected]);

  return (
    <div className="panel overflow-hidden flex flex-col h-[420px]">
      <div className="px-3 py-2 border-b border-graphite-700 flex items-center justify-between flex-wrap gap-2">
        <div className="flex gap-1">
          {SYMBOLS.map((s) => (
            <button
              key={s}
              onClick={() => onSymbolChange(s)}
              className={`px-2 py-1 text-xs rounded-sm border ${
                symbol === s
                  ? "border-amber-500 text-amber-400 bg-amber-500/10"
                  : "border-graphite-700 text-graphite-500 hover:text-gray-300"
              }`}
            >
              {s}
            </button>
          ))}
        </div>
        <div className="flex gap-1">
          {TIMEFRAMES.map((tf) => (
            <button
              key={tf}
              onClick={() => setTimeframe(tf)}
              className={`px-2 py-1 text-xs rounded-sm border ${
                timeframe === tf
                  ? "border-mint-500 text-mint-400 bg-mint-500/10"
                  : "border-graphite-700 text-graphite-500 hover:text-gray-300"
              }`}
            >
              {tf}
            </button>
          ))}
        </div>
      </div>
      <div className="relative flex-1">
        {!connected ? (
          <div className="absolute inset-0 flex items-center justify-center text-graphite-500 text-sm">
            Waiting for broker connection
          </div>
        ) : error ? (
          <div className="absolute inset-0 flex items-center justify-center text-crimson-400 text-sm px-4 text-center">
            {error}
          </div>
        ) : null}
        <div ref={containerRef} className="absolute inset-0" />
      </div>
    </div>
  );
}
