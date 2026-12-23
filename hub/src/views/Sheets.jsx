import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Ring } from "../Shell.jsx";
import { get, post } from "../api.js";
import { ago, money, useNow } from "../util.js";
import Health from "./Health.jsx";
import Playbook from "./Playbook.jsx";

const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });

// What research costs for each format, from the forecast the server guards the budget with.
export function useCosts() {
  const [costs, setCosts] = useState({});
  useEffect(() => {
    ["long", "short"].forEach((f) => get(`/api/forecast?format=${f}`).then((r) => setCosts((c) => ({ ...c, [f]: r.steps.find((s) => s.key === "brief")?.expected }))).catch(() => {}));
  }, []);
  return costs;
}

// Two big buttons that start a video and say what research will cost.
export function StartButtons({ live, onStart, busy }) {
  const costs = useCosts();
  const price = (f) => (live && costs[f] != null ? ` ${money(costs[f])}` : "");
  return (
    <>
      <button type="button" className="btn go" disabled={busy} title="Starts paid research" onClick={() => onStart("long")}>Long video{price("long")}</button>
      <button type="button" className="btn" disabled={busy} title="Starts paid research" onClick={() => onStart("short")}>Short{price("short")}</button>
    </>
  );
}

export function Ideas({ state, onStarted }) {
  const [topics, setTopics] = useState(null);
  const [open, setOpen] = useState(null);
  const [all, setAll] = useState(false);
  const [ask, setAsk] = useState(false);
  const [error, setError] = useState(null);
  const live = state.mode === "live";
  const thinking = state.agents.research?.status === "working";
  useEffect(() => { get("/api/topics").then(setTopics).catch((e) => setError(e.message)); }, [thinking]);
  const ideas = useMemo(() => (topics || []).filter((t) => t.status === "backlog").sort((a, b) => (b.score ?? 0) - (a.score ?? 0) || a.id - b.id), [topics]);
  const run = (p) => { setError(null); return p.catch((e) => setError(e.message)); };
  return (
    <>
      {error && <p className="error">{error}</p>}
      <ol className="big-list">
        {(all ? ideas : ideas.slice(0, 8)).map((t) => (
          <li key={t.id} className={open === t.id ? "open" : ""}>
            <button className="line" aria-expanded={open === t.id} onClick={() => setOpen(open === t.id ? null : t.id)}>
              {t.score != null && <span className="num">{t.score}</span>}<b>{t.title}</b>
            </button>
            {open === t.id && <div className="actions"><p>{t.visuals}</p><StartButtons live={live} onStart={(format) => run(post("/api/jobs", { topic_id: t.id, format }).then(onStarted))} /></div>}
          </li>
        ))}
      </ol>
      <div className="actions">
        {ideas.length > 8 && !all && <button className="btn" onClick={() => setAll(true)}>All {ideas.length}</button>}
        {state.features?.topic_scores && live && (ask
          ? <><button className="btn go" onClick={() => { setAsk(false); run(post("/api/topics/generate", {})); }}>Yes, about 15¢</button><button className="btn" onClick={() => setAsk(false)}>Cancel</button></>
          : <button className="btn" disabled={thinking} onClick={() => setAsk(true)}>{thinking ? "Thinking…" : "Get 8 new ideas"}</button>)}
      </div>
    </>
  );
}

export function Rivals() {
  const [data, setData] = useState(null);
  const load = useCallback(() => get("/api/radar").then(setData).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!data?.running) return undefined;
    const id = setInterval(load, 2000);
    return () => clearInterval(id);
  }, [data?.running, load]);
  const scan = () => post("/api/radar/refresh", {}).then(setData).catch((e) => setData((d) => ({ ...d, error: e.message })));
  const found = data?.found;
  return (
    <>
      <p className="lead">Rival videos beating their own channel's normal.</p>
      {data?.error && <p className="error">{data.error}</p>}
      <ol className="big-list">
        {found?.winners.slice(0, 10).map((v) => (
          <li key={v.id}><a className="line" href={v.url} target="_blank" rel="noreferrer"><span className="num">{v.ratio}×</span><b>{v.title}<small>{v.channel}, {compact.format(v.views)} views</small></b></a></li>
        ))}
      </ol>
      <div className="actions"><button className="btn" disabled={data?.running} onClick={scan}>{data?.running ? "Scanning…" : found ? "Scan again, free" : "Scan rivals, free"}</button>{found && <span className="muted">{ago(found.at)}</span>}</div>
    </>
  );
}

const needsYou = (j, manual) => j.status === "blocked" || (j.status === "active" && (["awaiting_approval", "qa_video"].includes(j.stage) || (manual && j.stage === "scripted")));

export function Videos({ state, openJob, goTo }) {
  const [old, setOld] = useState(false);
  const order = state.stages.map((s) => s.id);
  const labels = Object.fromEntries(state.stages.map((s) => [s.id, s.label]));
  const jobs = Object.values(state.jobs).sort((a, b) => (b.updated_at || "").localeCompare(a.updated_at || ""));
  const manual = state.settings.manual_script_review;
  const mine = jobs.filter((j) => needsYou(j, manual));
  const ready = jobs.filter((j) => j.status === "active" && j.stage === "scheduled");
  const making = jobs.filter((j) => j.status === "active" && !mine.includes(j) && !ready.includes(j));
  const rest = jobs.filter((j) => j.status === "failed" || j.status === "done");
  const say = (j) => (j.status === "blocked" ? "Stuck" : j.stage === "qa_video" ? "Watch the preview" : j.stage === "scripted" && manual ? "Read the script" : j.stage === "awaiting_approval" ? "Approve it" : j.stage === "scheduled" ? "Upload it" : j.working ? "Working" : labels[j.stage]);
  const group = (name, list) => list.length > 0 && (
    <section key={name} className="group">
      <h2>{name} <span>{list.length}</span></h2>
      <div className="cards">
        {list.map((j) => (
          <button key={j.id} className={`card ${j.status}`} onClick={() => openJob(j.id)}>
            <b>{j.title}</b><span>{j.format === "short" ? "Short" : "Long"}<em>{say(j)}</em></span>
            <i><u style={{ width: `${((order.indexOf(j.stage) + 1) / order.length) * 100}%` }} /></i>
          </button>
        ))}
      </div>
    </section>
  );
  return (
    <>
      {jobs.length === 0 && <div className="blank"><p>No videos yet.</p><button className="btn go" onClick={() => goTo("ideas")}>Pick an idea</button></div>}
      {group("Needs you", mine)}{group("Being made", making)}{group("Ready to upload", ready)}
      {rest.length > 0 && (old ? group("Finished or rejected", rest) : <button className="btn" onClick={() => setOld(true)}>Older, {rest.length}</button>)}
    </>
  );
}

const QUIET = new Set(["progress", "cost", "tool_call", "output"]);

export function Log({ events, openJob }) {
  const now = useNow(5000);
  const [detail, setDetail] = useState(false);
  const shown = events.filter((e) => detail || !QUIET.has(e.type)).filter((e, i, all) => e.message !== all[i + 1]?.message).slice(-120).reverse();
  return (
    <>
      <label className="switch"><input type="checkbox" checked={detail} onChange={(e) => setDetail(e.target.checked)} /> Every step and cost</label>
      <ol className="log">
        {shown.map((e) => (
          <li key={e.id} className={`sev-${e.severity}`} style={{ "--agent": `var(--c-${e.agent}, var(--muted))` }}>
            <i /><button disabled={!e.job_id} onClick={() => openJob(e.job_id)}>{e.message}</button><time>{ago(e.ts, now)}</time>
          </li>
        ))}
        {shown.length === 0 && <li>Quiet so far.</li>}
      </ol>
    </>
  );
}

export function useMachine() {
  const [machine, setMachine] = useState(null);
  useEffect(() => {
    const load = () => get("/api/system").then(setMachine).catch(() => {});
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, []);
  return machine;
}

const PARTS = [["image_model", "Pictures", "FLUX"], ["voice_model", "Voice", "Kokoro"], ["caption_model", "Captions", "Whisper"]];
export const missingParts = (m) => (m ? PARTS.filter(([k]) => m[k] === false).map(([, label]) => label) : []);

export function Setup({ state, machine }) {
  const [part, setPart] = useState("machine");
  const h = state.health;
  return (
    <>
      <div className="seg large" role="group" aria-label="Setup section">
        {[["machine", "Machine"], ["limits", "Limits and costs"], ["playbook", "Playbook"]].map(([id, label]) => <button key={id} className={part === id ? "active" : ""} onClick={() => setPart(id)}>{label}</button>)}
      </div>
      {part === "machine" && (
        <>
          <div className="rings">
            <Ring label="CPU" value={machine?.cpu} /><Ring label="Memory" value={machine?.memory} />
            <Ring label="Disk" value={machine?.disk} note={machine && `${machine.disk_free_gb} GB free`} />
            <Ring label="Today" value={h.daily_budget ? Math.round((h.spent_today / h.daily_budget) * 100) : 0} note={`${money(h.spent_today)} of ${money(h.daily_budget)}`} />
          </div>
          <ul className="parts">
            <li><b>Claude Opus 5.6</b><span>{state.mode === "live" ? "Paid" : "Off"}</span></li>
            {PARTS.map(([k, label, name]) => <li key={k} className={machine?.[k] === false ? "bad" : "ok"}><b>{label}, {(k === "voice_model" && machine?.voice_name) || name}</b><span>{machine == null ? "…" : machine[k] ? "Ready" : "Missing"}</span></li>)}
          </ul>
        </>
      )}
      {part === "limits" && <Health state={state} />}
      {part === "playbook" && <Playbook />}
    </>
  );
}

// One agent, up close: what it's doing, on which video, and a way to stop it.
export function AgentCard({ side, agent, name, color, onClose, openJob }) {
  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  const working = agent.status === "working";
  return (
    <aside className={`agent-pop ${side}`} role="dialog" aria-label={name} style={{ "--agent": color }}>
      <button className="close" onClick={onClose} aria-label="Close">✕</button>
      <h2>{name}</h2>
      <p>{agent.paused ? "Paused by you" : agent.task || (working ? "Working" : "Resting")}</p>
      {working && <i className="track"><u style={{ width: `${Math.round((agent.progress || 0) * 100)}%` }} /></i>}
      <p className="muted">{money(agent.cost_today)} today</p>
      <div className="actions">
        {agent.job_id && <button className="btn go" onClick={() => openJob(agent.job_id)}>Open video</button>}
        <button className="btn" onClick={() => post(`/api/agents/${agent.name}/${agent.paused ? "resume" : "pause"}`)}>{agent.paused ? "Resume" : "Pause"}</button>
      </div>
    </aside>
  );
}
