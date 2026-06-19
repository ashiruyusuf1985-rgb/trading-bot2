const BASE = import.meta.env.VITE_API_BASE || "/api";

async function request(path) {
  const res = await fetch(`${BASE}${path}`);
  if (res.status === 503) {
    const body = await res.json().catch(() => ({ detail: "Waiting for Broker Connection" }));
    const err = new Error(body.detail || "Waiting for Broker Connection");
    err.code = 503;
    throw err;
  }
  if (!res.ok) {
    throw new Error(`Request failed: ${res.status}`);
  }
  return res.json();
}

export const api = {
  status: () => request("/status"),
  account: () => request("/broker/account"),
  positions: () => request("/broker/positions"),
  tick: (symbol) => request(`/broker/tick?symbol=${symbol}`),
  candles: (symbol, timeframe, count = 300) =>
    request(`/broker/candles?symbol=${symbol}&timeframe=${timeframe}&count=${count}`),
  trades: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return request(`/trading/trades${qs ? `?${qs}` : ""}`);
  },
  signals: (params = {}) => {
    const qs = new URLSearchParams(params).toString();
    return request(`/trading/signals${qs ? `?${qs}` : ""}`);
  },
  analyticsSummary: () => request("/analytics/summary"),
  reportsDaily: () => request("/reports/daily"),
  reportsWeekly: () => request("/reports/weekly"),
  reportsMonthly: () => request("/reports/monthly"),
};

export function wsUrl() {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const base = import.meta.env.VITE_WS_BASE || `${proto}://${window.location.host}/ws`;
  return base;
}
