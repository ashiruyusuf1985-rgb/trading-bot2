import React from "react";

const GATE_LABELS = {
  broker: "BROKER",
  news: "NEWS",
  spread: "SPREAD",
  session: "SESSION",
  rollover: "ROLLOVER",
};

function Led({ state }) {
  // state: "ok" | "warn" | "blocked" | "unknown"
  const color =
    state === "ok"
      ? { bg: "#3ECF8E", shadow: "rgba(62,207,142,0.65)" }
      : state === "warn"
      ? { bg: "#E8A33D", shadow: "rgba(232,163,61,0.65)" }
      : state === "blocked"
      ? { bg: "#E5484D", shadow: "rgba(229,72,77,0.65)" }
      : { bg: "#3A434F", shadow: "rgba(58,67,79,0.4)" };

  return (
    <span
      className="inline-block w-2.5 h-2.5 rounded-[2px]"
      style={{
        backgroundColor: color.bg,
        boxShadow: `0 0 7px 1px ${color.shadow}`,
      }}
    />
  );
}

function Gate({ id, state, detail }) {
  return (
    <div className="flex items-center gap-2 px-2 sm:px-3 py-1.5 border-r border-graphite-700 last:border-r-0">
      <Led state={state} />
      <div className="flex flex-col leading-tight">
        <span className="eyebrow !text-[0.55rem] text-graphite-500/0 sm:!text-graphite-500" />
        <span className="eyebrow">{GATE_LABELS[id]}</span>
        {detail ? (
          <span className="text-[0.6rem] text-graphite-500 tabular hidden sm:block">{detail}</span>
        ) : null}
      </div>
    </div>
  );
}

export default function StatusStrip({ status, serverTimeUtc }) {
  const connected = status?.connected ?? false;

  const gates = {
    broker: connected ? "ok" : "blocked",
    news: status?.news_ok ? "ok" : status?.news_ok === false ? "blocked" : "unknown",
    spread: status?.spread_ok === false ? "blocked" : status?.spread_ok ? "ok" : "warn",
    session: status?.session_allowed ? "ok" : "blocked",
    rollover: status?.rollover_blackout ? "blocked" : "ok",
  };

  return (
    <div className="sticky top-0 z-20">
      {!connected && (
        <div className="bg-crimson-500/15 border-b border-crimson-500/40 text-crimson-400 text-center py-1.5 text-xs font-semibold tracking-wide led-pulse">
          WAITING FOR BROKER CONNECTION
        </div>
      )}
      <div className="panel border-x-0 border-t-0 flex items-stretch overflow-x-auto">
        <div className="flex items-center px-3 sm:px-4 gap-2 border-r border-graphite-700">
          <span className="text-amber-500 font-bold text-sm tracking-tight">MT5</span>
          <span className="eyebrow hidden sm:inline">LIVE TERMINAL</span>
        </div>
        <Gate id="broker" state={gates.broker} />
        <Gate id="news" state={gates.news} />
        <Gate id="spread" state={gates.spread} />
        <Gate id="session" state={gates.session} detail={status?.session_label || "—"} />
        <Gate id="rollover" state={gates.rollover} />
        <div className="flex items-center px-3 sm:px-4 ml-auto gap-3 text-[0.65rem] text-graphite-500 tabular">
          <span>{serverTimeUtc || "--:--:--"} UTC</span>
        </div>
      </div>
    </div>
  );
}
