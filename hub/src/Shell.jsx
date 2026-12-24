import React, { useEffect, useState } from "react";
import { get } from "./api.js";

// The frame every channel shares: the channels as planets up top, space in the middle, and a dock of big buttons below.
// Anything with more to read opens as a sheet over the stars.
export const WINGS = {
  whatif: { short: "Unknown Variable", color: "#58d6ff" },
  slop: { short: "Game Day", color: "#b29bff" },
  clips: { short: "GTA Clips", color: "#ff86c1" },
  archive: { short: "Archive", color: "#ffcf70" },
};

export function useWings() {
  const [wings, setWings] = useState(null);
  useEffect(() => {
    const load = () => get("/api/wings").then(setWings).catch(() => {});
    load();
    const id = setInterval(load, 10000);
    return () => clearInterval(id);
  }, []);
  return wings;
}

const ICONS = {
  space: <><circle cx="12" cy="12" r="3.5" /><path d="M4 16.5c-4-6 12-15 16-9s-12 15-16 9z" /></>,
  ideas: <path d="M12 3l2.4 6.1L21 12l-6.6 2.9L12 21l-2.4-6.1L3 12l6.6-2.9z" />,
  videos: <><rect x="3" y="5" width="18" height="14" rx="3" /><path d="M10 9.2v5.6l5-2.8z" /></>,
  review: <path d="M4 12.5l5.2 5.2L20 6.5" />,
  rivals: <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="4" /><path d="M12 12l6-6" /></>,
  log: <path d="M4 6h16M4 12h16M4 18h10" />,
  setup: <><path d="M4 7h9M18 7h2M4 17h2M11 17h9" /><circle cx="15.5" cy="7" r="2.3" /><circle cx="8.5" cy="17" r="2.3" /></>,
  live: <><circle cx="12" cy="12" r="3" /><path d="M6.5 6.5a8 8 0 0 0 0 11M17.5 6.5a8 8 0 0 1 0 11" /></>,
  wins: <path d="M5 20V11M12 20V4M19 20v-6" />,
};

export default function Shell({ workspace, channel, wings, workspaces, dock, tab, onTab, right, scene, children }) {
  useEffect(() => {
    document.body.dataset.wing = workspace;
    document.title = channel;
  }, [workspace, channel]);
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && !document.querySelector(".drawer, .gc-player") && onTab("space");
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onTab]);
  const list = wings || workspaces;
  const title = dock.find(([id]) => id === tab)?.[1];
  return (
    <div className={`shell ${tab !== "space" ? "reading" : ""}`}>
      {scene}
      <header className="sky-bar">
        <nav className="planets" aria-label="Channels">
          {list.map((w) => {
            const waits = w.online ? w.waiting + w.blocked : 0;
            const inside = <><i style={{ "--planet": WINGS[w.id].color }} className={w.online === false ? "off" : ""} /><span>{WINGS[w.id].short}</span>{waits > 0 && <em aria-label={`${waits} need you`}>{waits}</em>}</>;
            return w.current ? <span key={w.id} className="planet here" aria-current="page">{inside}</span> : <a key={w.id} className="planet" href={w.url} title={w.online === false ? "Not running" : undefined}>{inside}</a>;
          })}
        </nav>
        <div className="sky-right">{right}</div>
      </header>
      {tab !== "space" && (
        <section className={`sheet at-${tab}`} key={tab} aria-label={title}>
          <header><h1>{title}</h1><button className="close" onClick={() => onTab("space")} aria-label="Back to space">✕</button></header>
          <div className="sheet-body">{children}</div>
        </section>
      )}
      <nav className="dock" aria-label="Menu">
        {dock.map(([id, label, count]) => (
          <button key={id} className={tab === id ? "on" : ""} aria-current={tab === id ? "page" : undefined} onClick={() => onTab(tab === id ? "space" : id)}>
            <svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[id]}</svg><span>{label}</span>{count > 0 && <em>{count}</em>}
          </button>
        ))}
      </nav>
    </div>
  );
}

export function Ring({ label, value, note }) {
  const c = 2 * Math.PI * 30;
  const v = value == null ? 0 : Math.min(value, 100);
  return (
    <figure className={`ring ${v >= 85 ? "hot" : ""}`}>
      <svg viewBox="0 0 80 80" role="img" aria-label={`${label} ${value ?? "unknown"}%`}>
        <circle cx="40" cy="40" r="37" className="ring-ticks" />
        <circle cx="40" cy="40" r="30" className="ring-track" />
        <circle cx="40" cy="40" r="30" className="ring-fill" strokeDasharray={`${(v / 100) * c} ${c}`} transform="rotate(-90 40 40)" />
        <circle cx="40" cy="40" r="23.5" className="ring-inner" />
        <text x="40" y="46" textAnchor="middle">{value == null ? "—" : `${value}%`}</text>
      </svg>
      <figcaption>{label}{note && <small>{note}</small>}</figcaption>
    </figure>
  );
}
