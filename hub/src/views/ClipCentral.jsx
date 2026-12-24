import React, { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { del, get, post } from "../api.js";
import { money, useNow } from "../util.js";
import Shell, { Ring, useWings, WINGS } from "../Shell.jsx";
import Space from "../Space.jsx";

const MOMENT_LABELS = { glitch_chaos: "Glitch & chaos", clueless: "Clueless", funny: "Funny", big_play: "Crazy play", chase_shootout: "Chase & shootout",
  reaction: "Reaction", story_reveal: "Story & reveal", informative: "Informative", other: "Other" };
const PLATFORM = { twitch: "Twitch", youtube: "YouTube", kick: "Kick" };

// The clipper's steps are the clusters, in the order a stream moves through them. The worker's own task says which is lit.
const CREW = [
  ["record", "Record", "#ff7a8f", "ring", "sources"],
  ["listen", "Listen", "#58b7ff", "bar", "transcribed"],
  ["find", "Find", "#5ff0b4", "spiral", "found"],
  ["judge", "Judge", "#c39bff", "globe", "kept"],
  ["edit", "Edit", "#ffae5c", "burst", "edited"],
  ["post", "Posted", "#f2ec8a", "twin", "posted"],
];
const STEPS = { listen: /Transcribing/, find: /Finding/, judge: /judging/, edit: /Editing/ };

// GTA 6 Clip Central, in the same space as the studios.
export default function ClipCentral() {
  const [state, setState] = useState(null);
  const [offline, setOffline] = useState(false);
  const wings = useWings();
  const [tab, setTab] = useState("space");
  const refresh = useCallback(() => get("/api/state").then((s) => { setState(s); setOffline(false); }).catch(() => setOffline(true)), []);
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 3000);
    return () => clearInterval(timer);
  }, [refresh]);
  if (!state) return <div className="boot"><p>Connecting to GTA 6 Clip Central…</p></div>;


  const count = Object.fromEntries(state.stages.map((x) => [x.id, x.count]));
  const doing = /Error|Stopped/.test(state.task) ? "alert" : Object.keys(STEPS).find((k) => STEPS[k].test(state.task));
  const nodes = CREW.map(([id, label, color, shape, stage]) => ({ id, label, color, shape, progress: 0,
    state: id === "record" && state.recordings.length ? "working" : id === doing ? "working" : "idle",
    note: id === "record" && state.recordings.length ? `${state.recordings.length} live` : id === doing ? "Working" : count[stage] ? count[stage].toLocaleString() : null }));
  const busy = nodes.some((n) => n.state === "working");
  const waiting = count.waiting || 0;
  const dock = [["space", "Space"], ["review", "Clips", waiting], ["live", "Live"], ["wins", "Wins"], ["setup", "Setup"]];
  return (
    <Shell workspace="clips" channel={state.channel} workspaces={state.workspaces} wings={wings} dock={dock} tab={tab} onTab={setTab}
      right={(
        <>
          {offline && <span className="alarm">Reconnecting</span>}
          {doing === "alert" && <span className="alarm" title={state.task}>{state.task.slice(0, 60)}</span>}
          <span className="money"><b>{money(state.spend.month)}</b> of {money(state.spend.cap)}</span>
        </>
      )}
      scene={(
        <>
          <Space nodes={nodes} busy={busy} color={WINGS.clips.color} hushed={tab !== "space"} away={tab !== "space"} onPick={(id) => setTab(id === "record" ? "live" : id === "post" ? "wins" : "review")}>
            <h1>GTA 6 Clips</h1>
            <p>{state.recordings.length ? `Recording ${state.recordings.length}` : busy ? "Working" : "Standing by"}</p>
          </Space>
          {tab === "space" && waiting > 0 && <div className="launch"><div className="calls"><button className="call" onClick={() => setTab("review")}><b>{waiting}</b> need you</button></div></div>}
        </>
      )}>
      {tab === "review" && <MomentsPanel state={state} onChange={setState} />}
      {tab === "live" && <LivePanel state={state} onChange={setState} />}
      {tab === "wins" && <WinningPanel />}
      {tab === "setup" && <><SystemPanel state={state} /><SchedulePanel state={state} /></>}
    </Shell>
  );
}

function Panel({ area, title, extra, children }) {
  return (
    <section className={`cc-panel gc-${area}`} aria-label={title}>
      <h2 className="cc-title"><span>{title}</span>{extra}</h2>
      {children}
    </section>
  );
}

function LivePanel({ state, onChange }) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const act = async (path, body) => {
    setBusy(true);
    setError(null);
    try { onChange(await post(path, body)); return true; } catch (e) { setError(e.message); return false; } finally { setBusy(false); }
  };
  const toggle = () => act("/api/clips/automation", { on: !state.automation });
  const record = async (e) => {
    e.preventDefault();
    if (url.trim() && (await act("/api/clips/record", { url: url.trim() }))) setUrl("");
  };
  return (
    <Panel area="live" title="Record" extra={state.recordings.length > 0 && <span className="cc-live">REC {state.recordings.length}</span>}>
      <Recordings state={state} busy={busy} act={act} />
      <div className="gc-auto">
        <span title="Records watched creators when they go live with GTA">Watch list <b className={state.automation ? "on" : ""}>{state.automation ? "on" : "off"}</b></span>
        <button className={`btn ${state.automation ? "stop" : "go"}`} onClick={toggle} disabled={busy}>{state.automation ? "Turn off" : "Turn on"}</button>
      </div>
      <ul className="gc-creators">
        {state.creators.map((c) => {
          const status = c.recording ? ["rec", "Recording"] : c.live ? [c.gta ? "live" : "idle", c.gta ? "Live with GTA" : "Live, not GTA"]
            : c.live === false ? ["idle", "Offline"] : [c.watch ? "idle" : "off", c.watch ? (state.automation ? "Checking…" : "Watched") : "Not watched"];
          return (
            <li key={c.id}>
              <i className={`gc-dot ${status[0]}`} aria-hidden="true" />
              <div>
                <a href={c.url} target="_blank" rel="noreferrer">{c.name}</a>
                <small>{PLATFORM[c.platform] || c.platform} · {status[1]}</small>
              </div>
              <div className="gc-creator-set">
                <select value={c.permission} disabled={busy} aria-label={`Permission to clip ${c.name}`}
                  className={c.permission === "permitted" ? "ok" : "warn"} onChange={(e) => act(`/api/creators/${c.id}`, { permission: e.target.value })}>
                  <option value="permitted">Permitted</option>
                  <option value="unknown">No permission</option>
                  <option value="refused">Refused</option>
                </select>
                <button className={`gc-watch ${c.watch ? "on" : ""}`} disabled={busy} aria-pressed={c.watch}
                  title={c.watch ? "Watched: recorded when live with GTA" : "Not watched"} onClick={() => act(`/api/creators/${c.id}`, { watch: !c.watch })}>
                  {c.watch ? "Watched" : "Watch"}
                </button>
                {!c.recording && (
                  <button className="gc-watch rec" disabled={busy} title={`Record ${c.name} now, if live, and clip it as it goes`}
                    onClick={() => act("/api/clips/record", { url: c.url })}>● Record</button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      <form className="gc-record" onSubmit={record}>
        <label htmlFor="gc-url">Record any live stream</label>
        <div>
          <input id="gc-url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="twitch.tv/… or a YouTube or Kick link" />
          <button className="btn" disabled={busy || !url.trim()}>Record</button>
        </div>
      </form>
      {error && <p className="gc-error" role="alert">{error}</p>}
      <VodForm state={state} onChange={onChange} />
    </Panel>
  );
}

// Paste a finished stream (a VOD) and, if you like, the part to take. It downloads and clips in the background.
function VodForm({ state, onChange }) {
  const [url, setUrl] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [error, setError] = useState(null);
  const [sent, setSent] = useState(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setSent(null);
    try {
      onChange(await post("/api/clips/vod", { url: url.trim(), start: start.trim() || null, end: end.trim() || null }));
      setSent(start.trim() || end.trim() ? `Taking ${start.trim() || "the start"} to ${end.trim() || "the end"}.` : "Taking the whole video.");
      setUrl(""); setStart(""); setEnd("");
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  };
  return (
    <>
      <form className="gc-record gc-vod" onSubmit={submit}>
        <label htmlFor="gc-vod-url">Clip a VOD</label>
        <input id="gc-vod-url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="A finished stream: YouTube, Twitch or Kick link" />
        <div>
          <input aria-label="From" value={start} onChange={(e) => setStart(e.target.value)} placeholder="From 1:20:00" />
          <input aria-label="To" value={end} onChange={(e) => setEnd(e.target.value)} placeholder="To 4:20:00" />
          <button className="btn" disabled={busy || !url.trim()}>{busy ? "Checking…" : "Clip it"}</button>
        </div>
        <small className="gc-days-note">Leave the times blank for the whole video. About 1.9 GB and 20¢ of judging an hour.</small>
      </form>
      {error && <p className="gc-error" role="alert">{error}</p>}
      {sent && <p className="gc-days-note">{sent} It shows below as it goes.</p>}
      {state.vods?.length > 0 && (
        <ul className="gc-vods">
          {state.vods.map((v) => (
            <li key={v.id} className={v.done ? "done" : ""}>
              <b>{v.creator}: {v.title}</b>
              <small className="mono">{v.from} to {v.to || "end"} · {v.stage}{v.picks ? ` · ${v.picks} picks, ${v.clips} clips` : ""}</small>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

const clockOf = (seconds) => {
  const t = Math.max(Math.round(seconds), 0);
  const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), sec = t % 60;
  return `${h ? `${h}:` : ""}${String(m).padStart(h ? 2 : 1, "0")}:${String(sec).padStart(2, "0")}`;
};

// What's being recorded right now, however it was started, each with its Stop button. Clips come out as it goes.
function Recordings({ state, busy, act }) {
  const now = useNow();
  if (!state.recordings.length) return <p className="gc-not-rec"><i className="gc-dot off" aria-hidden="true" /> Not recording</p>;
  return (
    <ul className="gc-recs">
      {state.recordings.map((r) => (
        <li key={r.id}>
          <i className="gc-dot rec" aria-hidden="true" />
          <div>
            <b>{r.creator || r.url}</b>
            <small className="mono">REC {clockOf(now / 1000 - r.started)} · {r.pieces} pieces · {r.chat.toLocaleString()} chat</small>
          </div>
          {r.stopping ? <button className="btn stop small" disabled>Stopping…</button> : (
            <ConfirmButton className="btn stop small" disabled={busy} confirm="Sure? Stop"
              title="What's recorded so far still gets clipped" onConfirm={() => act(`/api/sources/${r.id}/stop`)}>Stop</ConfirmButton>
          )}
        </li>
      ))}
    </ul>
  );
}

// A button that asks for a second click instead of a browser pop-up: the app's browser pane closes pop-ups as "Cancel"
// at once, so window.confirm() made Stop and Delete for good do nothing (2026-11-18).
function ConfirmButton({ className, disabled, confirm, onConfirm, children, title }) {
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    if (!armed) return;
    const t = setTimeout(() => setArmed(false), 4000);
    return () => clearTimeout(t);
  }, [armed]);
  return (
    <button className={`${className} ${armed ? "armed" : ""}`} disabled={disabled} title={armed ? confirm : title}
      onClick={() => { if (armed) { setArmed(false); onConfirm(); } else setArmed(true); }}>
      {armed ? confirm : children}
    </button>
  );
}

const CLIP_STATUS = { edited: ["Waiting for you", "wait"], approved: ["Approved", "ok"], rejected: ["Rejected", "no"], uploaded: ["Posted", "ok"] };

// Picked holds what still needs you (waiting or approved); posting a clip moves it to Uploaded, rejecting it to Rejected.
const TABS = [
  ["picked", "Picked", (m) => m.kept && (!m.clip || m.clip.status === "edited" || m.clip.status === "approved")],
  ["uploaded", "Uploaded", (m) => m.clip?.status === "uploaded"],
  ["rejected", "Rejected", (m) => m.clip?.status === "rejected"],
  ["all", "All", () => true],
];

// The day a moment was found, on this computer's calendar (YYYY-MM-DD).
const dayOf = (iso) => (iso ? new Date(iso).toLocaleDateString("en-CA") : "");
const dayLabel = (day) => new Date(`${day}T12:00`).toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" });

function MomentsPanel({ state, onChange }) {
  const [tab, setTab] = useState("picked");
  const [day, setDay] = useState(null);  // null: the latest day with picks; "all": every day
  const [playing, setPlaying] = useState(null);
  const [busy, setBusy] = useState(false);
  const kept = state.moments.filter((m) => m.kept);
  const inTab = state.moments.filter(TABS.find((t) => t[0] === tab)[2]);
  const days = [...new Set(inTab.map((m) => dayOf(m.found)).filter(Boolean))].sort();
  const pickDay = tab === "picked" ? (day === "all" ? "all" : day || days[days.length - 1] || "all") : "all";
  const shown = pickDay === "all" ? inTab : inTab.filter((m) => dayOf(m.found) === pickDay);
  const step = (by) => {
    const i = days.indexOf(pickDay);
    const next = days[i === -1 ? (by < 0 ? days.length - 1 : 0) : i + by];
    if (next) setDay(next);
  };
  const passed = state.moments.length - kept.length;
  const open = playing && state.moments.find((m) => m.id === playing);  // kept fresh as the page refreshes
  const purge = async () => {
    setBusy(true);
    try { onChange(await post("/api/clips/delete-rejected")); } finally { setBusy(false); }
  };
  return (
    <Panel area="moments" title="Top moments" extra={
      <div className="seg small" role="group" aria-label="Which moments">
        {TABS.map(([id, label, test]) => (
          <button key={id} className={tab === id ? "active" : ""} onClick={() => setTab(id)}>{label} {state.moments.filter(test).length}</button>
        ))}
      </div>}>
      {tab === "picked" && days.length > 0 && (
        <div className="gc-days" role="group" aria-label="Which day">
          <button className="btn small" onClick={() => step(-1)} disabled={pickDay !== "all" && days.indexOf(pickDay) <= 0} aria-label="Day before">‹</button>
          <input type="date" value={pickDay === "all" ? "" : pickDay} min={days[0]} max={days[days.length - 1]}
            onChange={(e) => setDay(e.target.value || "all")} aria-label="Show clips found on" />
          <button className="btn small" onClick={() => step(1)} disabled={pickDay === "all" || days.indexOf(pickDay) >= days.length - 1} aria-label="Day after">›</button>
          <span className="gc-days-note">{pickDay === "all" ? `All days · ${shown.length}` : `${dayLabel(pickDay)} · ${shown.length} clip${shown.length === 1 ? "" : "s"}`}</span>
          <button className={`btn small ${pickDay === "all" ? "active" : ""}`} onClick={() => setDay(pickDay === "all" ? null : "all")}>
            {pickDay === "all" ? "Latest day" : "All days"}</button>
        </div>
      )}
      {tab === "rejected" && shown.length > 0 && (
        <div className="gc-bulk"><ConfirmButton className="btn stop small" disabled={busy} onConfirm={purge}
          confirm={`Sure? ${shown.length} videos are deleted for good, not moved to the Trash`}>{busy ? "Deleting…" : `Delete all ${shown.length} for good`}</ConfirmButton></div>
      )}
      {!shown.length ? (
        <div className="gc-empty">
          <p>{tab === "picked" && pickDay !== "all" && inTab.length ? `No picks found on ${dayLabel(pickDay)}.`
            : tab === "uploaded" ? "Nothing marked uploaded yet. Open an approved clip and press Mark uploaded once you've posted it."
            : tab === "rejected" ? "No rejected clips."
            : passed ? `No clips waiting. Claude passed on ${passed} moment${passed === 1 ? "" : "s"}.` : "No moments yet. They show up here as streams are processed."}</p>
          {tab === "picked" && passed > 0 && <button className="btn" onClick={() => setTab("all")}>See why</button>}
        </div>
      ) : (
        <ol className="gc-list">
          {shown.map((m) => (
            <li key={m.id} className={`${m.kept ? "" : "passed"} ${m.clip ? "has-clip" : ""}`}>
              <b className="gc-score mono" title="Claude's judgement and the signals combined, out of 10">{m.score?.toFixed(1)}</b>
              {m.clip && (
                <button className="gc-poster" onClick={() => setPlaying(m.id)} aria-label={`Review the clip: ${m.title}`}>
                  <img src={m.clip.poster} alt="" />
                  <span aria-hidden="true">▶</span>
                </button>
              )}
              <div>
                <p className="gc-title">{m.title}</p>
                <p className="gc-meta">
                  {m.creator} · at {m.at} · {Math.round(m.length)} s · {MOMENT_LABELS[m.moment] || m.moment}
                  {!m.kept && <> · <span className="gc-passed">passed</span></>}
                  {m.clip && <> · <span className={`gc-chip ${CLIP_STATUS[m.clip.status][1]}`}>{CLIP_STATUS[m.clip.status][0]}</span></>}
                  {!m.permitted && <> · <span className="gc-warn">No permission</span></>}
                </p>
                <p className="gc-reason">{m.reason}</p>
              </div>
            </li>
          ))}
        </ol>
      )}
      {/* On the page itself: the panels' blur would otherwise pin a fixed overlay to the panel, not the window */}
      {open?.clip && createPortal(<Review moment={open} onChange={onChange} onClose={() => setPlaying(null)} />, document.body)}
    </Panel>
  );
}

// One clip, to approve, reject, trim or fix. Making it again takes about ten seconds.
function Review({ moment, onChange, onClose }) {
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const [fixing, setFixing] = useState(false);
  useEffect(() => {
    const key = (e) => e.key === "Escape" && !busy && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose, busy]);
  const c = moment.clip;
  const act = async (label, path, body) => {
    setBusy(label);
    setError(null);
    try { onChange(await post(path, body)); } catch (e) { setError(e.message); } finally { setBusy(null); }
  };
  const nudge = (start_by, end_by) => act("Making the clip again…", `/api/clips/${c.id}/trim`, { start_by, end_by });
  return (
    <div className="gc-player" role="dialog" aria-modal="true" aria-label={moment.title} onClick={() => !busy && onClose()}>
      <div className="gc-review" onClick={(e) => e.stopPropagation()}>
        {fixing ? (
          <FacecamEditor clipId={c.id} onCancel={() => setFixing(false)}
            onSave={async (box) => { await act("Making this clip again…", `/api/clips/${c.id}/facecam`, { box }); setFixing(false); }} busy={busy} />
        ) : (
          <video key={c.video} src={c.video} poster={c.poster} controls autoPlay playsInline />
        )}
        <div className="gc-review-side">
          <span className={`gc-chip ${CLIP_STATUS[c.status][1]}`}>{CLIP_STATUS[c.status][0]}</span>
          <h3>{moment.title}</h3>
          <p>{moment.caption}</p>
          <p className="gc-tags">{moment.hashtags.join(" ")}</p>
          <p className="gc-meta">{moment.creator} · {c.duration.toFixed(1)} s · {c.layout === "stack" ? "facecam over gameplay" : "gameplay over blur"} · {c.lufs} LUFS</p>
          {!moment.permitted && <p className="gc-warn-line">{moment.creator} hasn't given permission. Uploading it is your call.</p>}

          <div className="gc-decide">
            {c.status === "edited" && (
              <>
                <button className="btn go" disabled={!!busy} onClick={() => act("Saving…", `/api/clips/${c.id}/review`, { decision: "approved" })}>Approve</button>
                <button className="btn stop" disabled={!!busy} onClick={() => act("Saving…", `/api/clips/${c.id}/review`, { decision: "rejected" })}>Reject</button>
              </>
            )}
            {c.status === "approved" && (
              <>
                <button className="btn go" disabled={!!busy} onClick={() => act("Saving…", `/api/clips/${c.id}/review`, { decision: "uploaded" })}>Mark uploaded</button>
                <button className="btn" disabled={!!busy} onClick={() => act("Saving…", `/api/clips/${c.id}/review`, { decision: "edited" })}>Undo approval</button>
              </>
            )}
            {c.status === "uploaded" && (
              <button className="btn" disabled={!!busy} onClick={() => act("Saving…", `/api/clips/${c.id}/review`, { decision: "approved" })}>Undo uploaded</button>
            )}
            {c.status === "rejected" && (
              <>
                <button className="btn" disabled={!!busy} onClick={() => act("Saving…", `/api/clips/${c.id}/review`, { decision: "edited" })}>Undo rejection</button>
                <ConfirmButton className="btn stop" disabled={!!busy} confirm="Sure? It's deleted for good"
                  onConfirm={async () => {
                    setBusy("Deleting…");
                    try { onChange(await del(`/api/clips/${c.id}`)); onClose(); } catch (e) { setError(e.message); } finally { setBusy(null); }
                  }}>Delete for good</ConfirmButton>
              </>
            )}
          </div>

          <fieldset className="gc-trim" disabled={!!busy || c.status === "uploaded"}>
            <legend>Trim</legend>
            <div><span>Start</span><button className="btn small" onClick={() => nudge(-1, 0)}>1 s earlier</button><button className="btn small" onClick={() => nudge(1, 0)}>1 s later</button></div>
            <div><span>End</span><button className="btn small" onClick={() => nudge(0, -1)}>1 s earlier</button><button className="btn small" onClick={() => nudge(0, 1)}>1 s later</button></div>
          </fieldset>
          {!fixing && <button className="btn ghost" disabled={!!busy} onClick={() => setFixing(true)}>Fix the facecam box</button>}
          {busy && <p className="gc-busy" role="status">{busy}</p>}
          {error && <p className="gc-error" role="alert">{error}</p>}
          <button className="btn" disabled={!!busy} onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  );
}

// Drag on the frame to draw where the streamer's camera is. Saving makes this clip again; the stream's other clips keep theirs.
function FacecamEditor({ clipId, onSave, onCancel, busy }) {
  const [box, setBox] = useState(null);
  const [drag, setDrag] = useState(null);
  useEffect(() => { get(`/api/clips/${clipId}/facecam`).then((f) => setBox(f.box)).catch(() => {}); }, [clipId]);
  const at = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    return [Math.min(Math.max((e.clientX - r.left) / r.width, 0), 1), Math.min(Math.max((e.clientY - r.top) / r.height, 0), 1)];
  };
  const down = (e) => { e.currentTarget.setPointerCapture(e.pointerId); const p = at(e); setDrag(p); setBox([p[0], p[1], p[0], p[1]]); };
  const move = (e) => { if (!drag) return; const p = at(e); setBox([Math.min(drag[0], p[0]), Math.min(drag[1], p[1]), Math.max(drag[0], p[0]), Math.max(drag[1], p[1])]); };
  const big = box && box[2] - box[0] > 0.03 && box[3] - box[1] > 0.03;
  return (
    <div className="gc-cam">
      <p>Drag over the streamer's camera. Only this clip changes.</p>
      <div className="gc-cam-frame" onPointerDown={down} onPointerMove={move} onPointerUp={() => setDrag(null)}>
        <img src={`/api/clips/${clipId}/frame`} alt="A frame from this clip" draggable="false" />
        {box && <i style={{ left: `${box[0] * 100}%`, top: `${box[1] * 100}%`, width: `${(box[2] - box[0]) * 100}%`, height: `${(box[3] - box[1]) * 100}%` }} />}
      </div>
      <div className="gc-cam-actions">
        <button className="btn go" disabled={!big || !!busy} onClick={() => onSave(box)}>Save box</button>
        <button className="btn" disabled={!!busy} onClick={() => onSave(null)}>No facecam</button>
        <button className="btn ghost" disabled={!!busy} onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}

function SystemPanel({ state }) {
  const spentPct = Math.round((state.spend.month / state.spend.cap) * 100);
  return (
    <Panel area="system" title="Budget & disk">
      <div className="cc-rings gc-rings">
        <Ring label="Claude" value={spentPct} note={`${money(state.spend.month)} of ${money(state.spend.cap)}`} />
        <Ring label="Disk" value={state.disk.used_pct} note={`${Math.round(state.disk.available_gb)} GB available · ${Math.round(state.disk.free_gb)} free now`} />
      </div>
    </Panel>
  );
}

// GTA 6 Shorts that beat their own channel's normal views this month: a free read of YouTube, refreshed daily.
function WinningPanel() {
  const [data, setData] = useState(null);
  useEffect(() => {
    let alive = true;
    const load = () => get("/api/clips/research").then((d) => alive && setData(d)).catch(() => {});
    load();
    const timer = setInterval(load, 20000);
    return () => { alive = false; clearInterval(timer); };
  }, []);
  const shorts = data?.shorts || [];
  return (
    <Panel area="winning" title="Winning GTA Shorts" extra={<span className="gc-task">{data?.checking ? "Checking YouTube…" : "this month · free"}</span>}>
      <p className="gc-days-note">Shorts that beat their own channel's normal views. Ratio, not raw views: a big channel's average Short proves nothing.</p>
      {!shorts.length && <p className="gc-empty-line">{data?.checking ? "Reading YouTube for the first time (a few minutes)." : data?.error ? `Couldn't read YouTube: ${data.error}` : "Nothing beat its channel this month."}</p>}
      <ul className="gc-vods">
        {shorts.map((v) => (
          <li key={v.id}>
            <b><a href={v.url} target="_blank" rel="noreferrer">{v.title}</a></b>
            <small className="mono">{v.ratio}× its normal · {v.views.toLocaleString()} views · {v.channel}</small>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function SchedulePanel({ state }) {
  return (
    <Panel area="schedule" title="Today's schedule">
      {state.schedule.length ? null : <p className="gc-empty-line">Nothing scheduled. Post approved clips yourself, then mark them uploaded.</p>}
    </Panel>
  );
}
