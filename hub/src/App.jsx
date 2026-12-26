import React, { useCallback, useState } from "react";
import { post } from "./api.js";
import Shell, { useWings, WINGS } from "./Shell.jsx";
import Space from "./Space.jsx";
import { useStudio } from "./store.js";
import { money } from "./util.js";
import Approvals from "./views/Approvals.jsx";
import JobDrawer from "./views/JobDrawer.jsx";
import { AgentCard, Ideas, Log, missingParts, Rivals, Setup, StartButtons, useMachine, Videos } from "./views/Sheets.jsx";

// The showrunner is the core. The other six are the clusters, in the order work flows.
const CREW = [
  ["research", "Research", "#58b7ff", "spiral", "Researching"],
  ["script", "Script", "#c39bff", "burst", "Writing"],
  ["qa", "Checks", "#ff8db0", "ring", "Checking"],
  ["studio", "Studio", "#5ff0b4", "globe", "Building"],
  ["packaging", "Titles", "#ffae5c", "twin", "Titling"],
  ["publisher", "Publish", "#f2ec8a", "bar", "Exporting"],
];

// Redrawing a finished storyboard reports its pictures only in the log, so the studio's count comes from there.
// Rule: the log is only a backup. A first drawing logs every tenth step, so an older log line must never replace a newer live count.
function withPictureCount(state, events) {
  const a = state?.agents.studio;
  if (a?.status !== "working") return state;
  const last = events.findLast((e) => e.agent === "studio" && e.type === "progress");
  const count = /^Drew picture (\d+) of (\d+)$/.exec(last?.message || "");
  if (!count || last.ts < a.started_at || +count[1] >= +count[2]) return state;
  const now = /^Drawing pictures: (\d+) of (\d+)$/.exec(a.task || "");
  if (now && +now[1] >= +count[1]) return state;
  return { ...state, agents: { ...state.agents, studio: { ...a, task: `Drawing pictures: ${count[1]} of ${count[2]}`, progress: count[1] / count[2] } } };
}

export default function App() {
  const studio = useStudio();
  const wings = useWings();
  const machine = useMachine();
  const [tab, setTab] = useState("space");
  const [openJob, setOpenJob] = useState(null);
  const [agent, setAgent] = useState(null);
  const closeAgent = useCallback(() => setAgent(null), []);
  const goTo = useCallback((id) => { setAgent(null); setTab(id); }, []);
  const { connected, events } = studio;
  const state = withPictureCount(studio.state, events);
  if (!state) return <div className="boot"><p>Waking the core…</p></div>;

  const jobs = Object.values(state.jobs);
  const waiting = jobs.filter((j) => j.status === "active" && (j.stage === "awaiting_approval" || (j.stage === "scripted" && state.settings.manual_script_review))).length;
  const open = waiting + jobs.filter((j) => j.status === "blocked" || (j.status === "active" && j.stage === "qa_video")).length;
  const paused = state.settings.paused;
  const h = state.health;
  const live = state.mode === "live";
  const working = CREW.filter(([id]) => state.agents[id]?.status === "working");
  const lost = missingParts(machine);
  const nodes = CREW.filter(([id]) => state.agents[id]).map(([id, label, color, shape, verb]) => {
    const a = state.agents[id];
    const count = /(\d+) of (\d+)/.exec(a.task || "");
    const on = a.status === "working";
    const stuck = a.status === "blocked" || a.status === "error";
    return { id, label, color, shape, progress: a.progress, state: on ? "working" : stuck ? "alert" : a.paused || paused ? "off" : "idle",
      note: on ? (count ? `${count[1]} of ${count[2]}` : verb) : stuck ? "Needs you" : a.paused ? "Paused" : null };
  });
  const dock = [["space", "Space"], ["ideas", "Ideas"], ["videos", "Videos", open - waiting], ["review", "Review", waiting], ...(state.features?.radar ? [["rivals", "Rivals"]] : []), ["log", "Log"], ["setup", "Setup"]];

  return (
    <Shell workspace={state.workspace} channel={state.channel} workspaces={state.workspaces} wings={wings} dock={dock} tab={tab} onTab={goTo}
      right={(
        <>
          {!connected && <span className="alarm">Reconnecting</span>}
          <span className="money" title={live ? "Real spending today" : "Practice mode, nothing is spent"}><b>{money(h.spent_today)}</b> of {money(h.daily_budget)}{!live && ", practice"}</span>
          <button className={`btn ${paused ? "go" : ""}`} onClick={() => post(`/api/control/${paused ? "resume" : "pause"}`)}>{paused ? "Resume" : "Pause"}</button>
        </>
      )}
      scene={(
        <>
          <Space nodes={nodes} busy={working.length > 0 && !paused} color={WINGS[state.workspace].color} onPick={setAgent} hushed={tab !== "space" || openJob} away={tab !== "space"}
            popup={agent && tab === "space" && state.agents[agent] ? { id: agent, content: <AgentCard agent={state.agents[agent]} name={CREW.find(([id]) => id === agent)[1]} color={CREW.find(([id]) => id === agent)[2]} onClose={closeAgent} openJob={setOpenJob} /> } : null}>
            <h1>{state.channel}</h1>
            <p>{paused ? "Paused" : working.length ? `${working.length} working` : "Standing by"}</p>
          </Space>
          {tab === "space" && (
            <div className="launch">
              {(open > 0 || lost.length > 0) && (
                <div className="calls">
                  {open > 0 && <button className="call" onClick={() => goTo(waiting ? "review" : "videos")}><b>{open}</b> need{open === 1 ? "s" : ""} you</button>}
                  {lost.length > 0 && <button className="call bad" onClick={() => goTo("setup")}>{lost.join(" and ")} missing</button>}
                </div>
              )}
              {live && <Pitch workspace={state.workspace} onStarted={(j) => j?.id && setOpenJob(j.id)} />}
            </div>
          )}
          {openJob && <JobDrawer jobId={openJob} studio={studio} onClose={() => setOpenJob(null)} />}
        </>
      )}>
      {tab === "ideas" && <Ideas state={state} onStarted={(j) => { goTo("space"); setOpenJob(j.id); }} />}
      {tab === "videos" && <Videos state={state} openJob={setOpenJob} goTo={goTo} />}
      {tab === "review" && <Approvals state={state} openJob={setOpenJob} />}
      {tab === "rivals" && <Rivals />}
      {tab === "log" && <Log events={events} openJob={setOpenJob} />}
      {tab === "setup" && <Setup state={state} machine={machine} />}
    </Shell>
  );
}

const PROMPTS = { whatif: "What if…", slop: "Why do fans…", archive: "The game where…" };

// Pitch a video in one line. The buttons that spend money appear only once there's an idea, with the price on them.
function Pitch({ workspace, onStarted }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const start = (format) => {
    setBusy(true);
    post("/api/ideas", { title: text.trim(), notes: "", format }).then((j) => { setText(""); setError(null); onStarted(j); }).catch((e) => setError(e.message)).finally(() => setBusy(false));
  };
  return (
    <form className="pitch" onSubmit={(e) => e.preventDefault()}>
      <input value={text} aria-label="Pitch a video" placeholder={PROMPTS[workspace]} maxLength={120} onChange={(e) => setText(e.target.value)} />
      {text.trim() && <StartButtons live busy={busy} onStart={start} />}
      {error && <p className="error">{error}</p>}
    </form>
  );
}
