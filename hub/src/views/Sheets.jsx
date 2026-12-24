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

// Every idea is its own world, and always the same one.
const WORLDS = [["#7fe3ff", "#1c6fd6"], ["#ffd08a", "#c8562b"], ["#ff9fcb", "#8a3fd1"], ["#a4f5b8", "#138a72"], ["#c9c2ff", "#4b45c9"], ["#ffe9a8", "#a8762a"]];

function Planet({ idea, size }) {
  const [light, deep] = WORLDS[(idea.id * 5) % WORLDS.length];
  return <span className={`world kind-${idea.id % 4}`} aria-hidden="true" style={{ "--size": `${size}px`, "--light": light, "--deep": deep, "--tilt": `${(idea.id * 37) % 50 - 25}deg`, "--wait": `${-(idea.id * 1.3) % 7}s` }}><i /></span>;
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
  const shown = all ? ideas : ideas.slice(0, 8);
  const [top, low] = [ideas[0]?.score ?? 0, ideas.at(-1)?.score ?? 0];
  const picked = ideas.find((t) => t.id === open);
  if (picked) {
    return (
      <div className="orbit-view">
        <Planet idea={picked} size={250} />
        <div>
          <p className="kicker">{picked.series}{picked.score != null && <>, score <b>{picked.score}</b></>}</p>
          <h2>{picked.title}</h2>
          <p>{picked.visuals}</p>
          {error && <p className="error">{error}</p>}
          <div className="actions"><StartButtons live={live} onStart={(format) => run(post("/api/jobs", { topic_id: picked.id, format }).then(onStarted))} /><button className="btn" autoFocus onClick={() => setOpen(null)}>Back</button></div>
        </div>
      </div>
    );
  }
  return (
    <>
      {error && <p className="error">{error}</p>}
      <ol className="worlds">
        {shown.map((t) => (
          <li key={t.id}>
            <button onClick={() => setOpen(t.id)}>
              <Planet idea={t} size={top > low && t.score != null ? 62 + 50 * ((t.score - low) / (top - low)) : 88} />
              <b>{t.title}</b>{t.score != null && <span>{t.score}</span>}
            </button>
          </li>
        ))}
      </ol>
      <div className="actions center">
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
  const [near, setNear] = useState(null);
  const winners = found?.winners.slice(0, 10) || [];
  const best = Math.max(...winners.map((v) => v.ratio), 1);
  const spot = (v, i) => { // the bigger the hit, the closer to us
    const reach = 45 - 33 * Math.sqrt(v.ratio / best); const a = i * 2.4 + 0.6;
    return { left: `${50 + Math.cos(a) * reach}%`, top: `${50 + Math.sin(a) * reach}%` };
  };
  return (
    <div className="scope-view">
      <div>
        <div className={`scope ${data?.running ? "fast" : ""}`} aria-hidden="true">
          <u />{winners.map((v, i) => <i key={v.id} className={near === v.id ? "on" : ""} style={spot(v, i)} onMouseEnter={() => setNear(v.id)} onMouseLeave={() => setNear(null)} />)}
        </div>
        <div className="actions center"><button className="btn" disabled={data?.running} onClick={scan}>{data?.running ? "Scanning…" : found ? "Scan again, free" : "Scan rivals, free"}</button>{found && <span className="muted">{ago(found.at)}</span>}</div>
      </div>
      <div>
        <p className="lead">Hits that beat their own channel's normal.</p>
        {data?.error && <p className="error">{data.error}</p>}
        <ol className="big-list">
          {winners.map((v) => (
            <li key={v.id} className={near === v.id ? "near" : ""} onMouseEnter={() => setNear(v.id)} onMouseLeave={() => setNear(null)}>
              <a className="line" href={v.url} target="_blank" rel="noreferrer" onFocus={() => setNear(v.id)} onBlur={() => setNear(null)}><span className="num">{v.ratio}×</span><b>{v.title}<small>{v.channel}, {compact.format(v.views)} views</small></b></a>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

const needsYou = (j, manual) => j.status === "blocked" || (j.status === "active" && (["awaiting_approval", "qa_video"].includes(j.stage) || (manual && j.stage === "scripted")));

// A video's trip from idea to upload: the stop is lit once the stage in it is reached.
const STOPS = [["Research", "research", "researched"], ["Script", "script", "scripted"], ["Checks", "qa", "qa_script"], ["Studio", "studio", "qa_video"], ["Titles", "packaging", "awaiting_approval"], ["Ready", "publisher", "scheduled"]];
const arc = (x) => 78 - 56 * Math.sin((x / 100) * Math.PI); // the path's height, in percent, at x percent across

function Flight({ job, order, agent }) {
  const reached = STOPS.filter(([, , stage]) => order.indexOf(job.stage) >= order.indexOf(stage)).length;
  const inside = job.working && agent ? Math.min(agent.progress || 0, 0.95) : 0;
  const spot = (i) => 6 + i * 17.6;
  const ship = reached === 0 ? 1 + inside * 4 : Math.min(spot(reached - 1) + inside * 17.6, 94);
  const line = (to) => `M${[...Array(41)].map((_, i) => { const x = (to * i) / 40; return `${x},${arc(x)}`; }).join("L")}`;
  return (
    <span className="flight" aria-hidden="true">
      <svg viewBox="0 0 100 100" preserveAspectRatio="none"><path d={line(100)} /><path className="flown" d={line(ship)} /></svg>
      {STOPS.map(([label, who], i) => <i key={who} className={i < reached ? "done" : i === reached && job.working ? "now" : ""} style={{ left: `${spot(i)}%`, top: `${arc(spot(i))}%`, "--agent": `var(--c-${who})` }}><small>{label}</small></i>)}
      <u className={job.working ? "moving" : ""} style={{ left: `${ship}%`, top: `${arc(ship)}%` }} />
    </span>
  );
}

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
      <div className="flights">
        {list.map((j) => (
          <button key={j.id} className={`trip ${j.status}`} onClick={() => openJob(j.id)}>
            <span className="trip-head"><b>{j.title}{j.format === "short" && <small> Short</small>}</b><em>{j.working ? state.agents[j.working]?.task || "Working" : say(j)}</em></span>
            {!["failed", "done"].includes(j.status) && <Flight job={j} order={order} agent={state.agents[j.working]} />}
          </button>
        ))}
      </div>
    </section>
  );
  return (
    <>
      {jobs.length === 0 && <div className="blank"><span className="calm" /><p>No videos yet.</p><button className="btn go" onClick={() => goTo("ideas")}>Pick an idea</button></div>}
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
      <ol className="log beam">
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
          <ul className="parts pods">
            <li><b>Claude Opus 5.6</b><span>{state.mode === "live" ? "Paid" : "Off"}</span></li>
            {PARTS.map(([k, label, name]) => <li key={k} className={machine?.[k] === false ? "bad" : "ok"}><b>{label}, {(k === "voice_model" && machine?.voice_name) || (k === "image_model" && machine?.image_name) || name}</b><span>{machine == null ? "…" : machine[k] ? "Ready" : "Missing"}</span></li>)}
          </ul>
        </>
      )}
      {part === "limits" && <Health state={state} />}
      {part === "playbook" && <Playbook />}
    </>
  );
}

// One agent, up close: what it's doing, on which video, and a way to stop it.
export function AgentCard({ agent, name, color, onClose, openJob }) {
  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  const working = agent.status === "working";
  return (
    <aside className="agent-pop" role="dialog" aria-label={name} style={{ "--agent": color }}>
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
