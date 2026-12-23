import React, { useEffect, useRef, useState } from "react";

// The hub's home: deep space, a core in the middle, and every agent as its own star cluster. A cluster is dim while its
// agent rests. When the agent works, the cluster lights up, pulses, and streams light into the core.
const WHITE = "#dfefff";
const PLACES = [[-0.72, -0.63], [0.72, -0.63], [1.04, 0.02], [0.72, 0.84], [-0.72, 0.84], [-1.04, 0.02]]; // clockwise from the top left, in the order work flows

function layout(w, h, n) {
  if (w < 760) {
    const at = [...Array(n)].map((_, i) => ({ x: w * (i % 2 ? 0.74 : 0.26), y: 372 + Math.floor(i / 2) * 176 }));
    return { core: { x: w / 2, y: 148, r: 104 }, at, r: 54 };
  }
  const r = Math.min(w * 0.075, h * 0.108);
  const cy = h * 0.43;
  return { core: { x: w / 2, y: cy, r: Math.min(w * 0.12, h * 0.175) }, at: PLACES.slice(0, n).map(([x, y]) => ({ x: w / 2 + x * Math.min(w * 0.37, 720), y: cy + y * h * 0.32 + r * 0.05 })), r };
}

function random(seed) {
  let s = seed;
  return () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
}

// Each agent has its own shape of cluster, so you know it by sight. Points sit in a circle of radius 1.
const SHAPES = {
  spiral: (r, i) => { const t = r() ** 0.7; const a = t * 4.4 + (i % 2) * Math.PI; return [Math.cos(a) * t + (r() - 0.5) * 0.16, Math.sin(a) * t + (r() - 0.5) * 0.16]; },
  ring: (r) => { const a = r() * 6.283; const t = 0.78 + (r() - 0.5) * 0.24; return r() < 0.22 ? [(r() - 0.5) * 0.4, (r() - 0.5) * 0.4] : [Math.cos(a) * t, Math.sin(a) * t * 0.72]; },
  globe: (r) => { const a = r() * 6.283; const t = r() ** 1.3; return [Math.cos(a) * t, Math.sin(a) * t]; },
  bar: (r, i) => { if (i % 3) { const x = (r() - 0.5) * 1.2; return [x, (r() - 0.5) * 0.2]; } const a = r() * 1.7; const s = r() < 0.5 ? 1 : -1; return [s * (0.6 * Math.cos(a) + 0.02), s * 0.8 * Math.sin(a) + (r() - 0.5) * 0.12]; },
  burst: (r, i) => { const a = (i % 7) * 0.8976 + (r() - 0.5) * 0.14; const t = r() ** 0.8; return [Math.cos(a) * t, Math.sin(a) * t]; },
  twin: (r, i) => { const a = r() * 6.283; const t = r() ** 1.2 * 0.5; const s = i % 2 ? 1 : -1; return [s * 0.45 + Math.cos(a) * t, s * 0.22 + Math.sin(a) * t]; },
};

function cluster(shape, seed) {
  const r = random(seed);
  const stars = [...Array(230)].map((_, i) => { const [x, y] = SHAPES[shape](r, i); return { x, y, size: 0.55 + r() ** 5 * 2.6, phase: r() * 6.283, white: r() < 0.2 }; });
  const bright = stars.slice().sort((a, b) => b.size - a.size).slice(0, 8).sort((a, b) => Math.atan2(a.y, a.x) - Math.atan2(b.y, b.x));
  return { stars, bright };
}

const sprites = new Map();
function glow(color) {
  if (sprites.has(color)) return sprites.get(color);
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d");
  const f = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  f.addColorStop(0, "#fff"); f.addColorStop(0.12, color); f.addColorStop(0.4, `${color}44`); f.addColorStop(1, `${color}00`);
  g.fillStyle = f;
  g.fillRect(0, 0, 64, 64);
  sprites.set(color, c);
  return c;
}

// The still sky: nebula clouds and a few thousand distant stars, drawn once per window size.
function sky(w, h, tint) {
  const c = document.createElement("canvas");
  c.width = w + 60; c.height = h + 60;
  const g = c.getContext("2d");
  const r = random(77);
  g.fillStyle = "#02040c";
  g.fillRect(0, 0, c.width, c.height);
  g.globalCompositeOperation = "lighter";
  for (let i = 0; i < 26; i += 1) {
    const t = i / 25; // clouds follow a band across the sky, like the Milky Way
    const x = t * w + (r() - 0.5) * 260; const y = h * (0.82 - t * 0.62) + (r() - 0.5) * h * 0.34; const size = (0.16 + r() * 0.26) * Math.max(w, h);
    const f = g.createRadialGradient(x, y, 0, x, y, size);
    f.addColorStop(0, `${[tint, "#2b4fd8", "#6a35c9", "#0f7f9c"][i % 4]}1c`); f.addColorStop(1, "#00000000");
    g.fillStyle = f;
    g.fillRect(0, 0, c.width, c.height);
  }
  for (let i = 0; i < (w * h) / 700; i += 1) {
    const inBand = r() < 0.55; const x = r() * c.width;
    const y = inBand ? h * (0.82 - (x / w) * 0.62) + (r() + r() + r() - 1.5) * h * 0.3 : r() * c.height;
    g.globalAlpha = 0.12 + r() ** 3 * 0.8;
    g.fillStyle = r() < 0.8 ? WHITE : r() < 0.5 ? "#ffd9b0" : "#a9c8ff";
    const s = r() < 0.985 ? 0.6 + r() * 0.7 : 1.8;
    g.fillRect(x, y, s, s);
  }
  return c;
}

function drawCore(g, core, color, busy, t) {
  const { x, y, r } = core;
  const beat = busy ? 0.5 + 0.5 * Math.sin(t * 2.6) : 0.25 + 0.1 * Math.sin(t * 0.8);
  g.save();
  g.translate(x, y);
  g.globalCompositeOperation = "lighter";
  g.globalAlpha = 0.22 + beat * 0.3;
  g.drawImage(glow(color), -r * 2.1, -r * 2.1, r * 4.2, r * 4.2);
  g.strokeStyle = color;
  const ring = (radius, width, alpha, dashes, spin) => {
    g.save(); g.rotate(t * spin); g.globalAlpha = alpha; g.lineWidth = width; g.setLineDash(dashes.map((d) => d * radius)); g.beginPath(); g.arc(0, 0, radius, 0, 6.2832); g.stroke(); g.restore();
  };
  const pace = busy ? 2.4 : 1;
  ring(r * 1.0, 2.5, 0.9, [1.7, 0.25, 0.5, 0.25], 0.12 * pace);
  ring(r * 1.1, 7, 0.32, [0.035, 0.0698], -0.05 * pace);
  ring(r * 1.22, 1.5, 0.6, [2.6, 0.5], -0.16 * pace);
  ring(r * 1.32, 4, 0.55, [0.5, 1.6, 0.25, 1.0], 0.22 * pace);
  ring(r * 0.9, 1, 0.4, [0.02, 0.05], 0.09 * pace);
  ring(r * 1.46, 1, 0.22, [], 0);
  g.restore();
}

function drawNode(g, node, form, at, r, t, core) {
  const on = node.state === "working"; const alert = node.state === "alert";
  const color = alert ? "#ff5f78" : node.color;
  const beat = on ? 0.5 + 0.5 * Math.sin(t * 3.4) : alert ? 0.5 + 0.5 * Math.sin(t * 5) : 0;
  const level = on ? 0.85 + beat * 0.15 : alert ? 0.75 : node.state === "off" ? 0.22 : 0.62;
  g.save();
  g.globalCompositeOperation = "lighter";
  if (on) { // light streaming into the core
    const dx = core.x - at.x; const dy = core.y - at.y; const d = Math.hypot(dx, dy); const reach = d - core.r * 1.5; const start = r * 0.9;
    const px = (s) => at.x + (dx / d) * s; const py = (s) => at.y + (dy / d) * s;
    const f = g.createLinearGradient(px(start), py(start), px(reach), py(reach));
    f.addColorStop(0, `${color}cc`); f.addColorStop(1, `${color}22`);
    g.strokeStyle = f; g.lineWidth = 1.5; g.beginPath(); g.moveTo(px(start), py(start)); g.lineTo(px(reach), py(reach)); g.stroke();
    for (let i = 0; i < 7; i += 1) { const k = (t * 0.45 + i / 7) % 1; const s = start + (reach - start) * k; g.globalAlpha = Math.sin(k * Math.PI); g.drawImage(glow(color), px(s) - 9, py(s) - 9, 18, 18); }
    for (let i = 0; i < 2; i += 1) { const k = (t * 0.4 + i / 2) % 1; g.globalAlpha = (1 - k) * 0.6; g.strokeStyle = color; g.lineWidth = 2; g.beginPath(); g.arc(at.x, at.y, r * (0.7 + k * 0.6), 0, 6.2832); g.stroke(); }
  }
  g.globalAlpha = on ? 0.5 + beat * 0.45 : alert ? 0.35 + beat * 0.3 : 0.26 * (level / 0.62);
  const halo = r * (on ? 2.5 + beat * 0.5 : 2);
  g.drawImage(glow(color), at.x - halo, at.y - halo, halo * 2, halo * 2);
  const scale = r * (on ? 1.06 + beat * 0.1 : 1); const spin = t * (on ? 0.22 : 0.035); const cos = Math.cos(spin); const sin = Math.sin(spin);
  const place = (s) => [at.x + (s.x * cos - s.y * sin) * scale, at.y + (s.x * sin + s.y * cos) * scale];
  g.globalAlpha = level * 0.4; g.strokeStyle = color; g.lineWidth = 1; g.beginPath();
  form.bright.forEach((s, i) => { const [x, y] = place(s); if (i) g.lineTo(x, y); else g.moveTo(x, y); });
  g.closePath(); g.stroke();
  form.stars.forEach((s) => {
    const [x, y] = place(s); const size = (3 + s.size * 5) * (on ? 1.25 + beat * 0.25 : 1);
    g.globalAlpha = level * (0.6 + 0.4 * Math.sin(t * (on ? 3 : 1.1) + s.phase));
    g.drawImage(glow(s.white ? WHITE : color), x - size / 2, y - size / 2, size, size);
  });
  if (on && node.progress > 0) {
    g.globalAlpha = 0.95; g.strokeStyle = color; g.lineWidth = 4; g.lineCap = "round"; g.beginPath(); g.arc(at.x, at.y, r * 1.18, -1.5708, -1.5708 + 6.2832 * node.progress); g.stroke();
  }
  g.restore();
}

export default function Space({ nodes, busy, color, onPick, children, hushed }) {
  const box = useRef(null);
  const canvas = useRef(null);
  const live = useRef({});
  const [size, setSize] = useState(null);
  live.current = { nodes, busy, color, hushed };
  useEffect(() => {
    const watch = new ResizeObserver(([e]) => setSize({ w: Math.round(e.contentRect.width), h: Math.round(e.contentRect.height) }));
    setSize({ w: box.current.clientWidth, h: box.current.clientHeight });
    watch.observe(box.current);
    return () => watch.disconnect();
  }, []);

  useEffect(() => {
    if (!size) return undefined;
    const { w, h } = size;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const el = canvas.current;
    el.width = w * dpr; el.height = h * dpr;
    const g = el.getContext("2d");
    const back = sky(w, h, color);
    const forms = nodes.map((n, i) => cluster(n.shape, 311 + i * 97));
    const place = layout(w, h, nodes.length);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const drift = { x: 0, y: 0, tx: 0, ty: 0 };
    const move = (e) => { drift.tx = (e.clientX / window.innerWidth - 0.5) * -24; drift.ty = (e.clientY / window.innerHeight - 0.5) * -24; };
    let frame; let last = 0;
    const draw = (ms) => {
      if (!still) frame = requestAnimationFrame(draw);
      if (ms - last < (live.current.hushed ? 90 : 24)) return; // plenty smooth, and easy on the Mac while it renders video
      last = ms;
      const t = still ? 0 : ms / 1000;
      drift.x += (drift.tx - drift.x) * 0.05; drift.y += (drift.ty - drift.y) * 0.05;
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
      g.drawImage(back, drift.x - 30, drift.y - 30);
      g.strokeStyle = "#8fc6ff"; g.globalAlpha = 0.13; g.lineWidth = 1; g.beginPath();
      if (w >= 760) g.ellipse(place.core.x, place.core.y, Math.abs(place.at[2]?.x - place.core.x) || 1, h * 0.36, 0, 0, 6.2832);
      g.stroke();
      drawCore(g, place.core, live.current.color, live.current.busy, t);
      live.current.nodes.forEach((n, i) => forms[i] && drawNode(g, n, forms[i], place.at[i], place.r, t + i * 1.7, place.core));
    };
    window.addEventListener("pointermove", move);
    if (still) draw(1000); else frame = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(frame); window.removeEventListener("pointermove", move); };
  }, [size, color, nodes.map((n) => n.id).join(), window.matchMedia("(prefers-reduced-motion: reduce)").matches && JSON.stringify(nodes)]);

  const at = size && layout(size.w, size.h, nodes.length);
  return (
    <div className="space" ref={box}>
      <canvas ref={canvas} aria-hidden="true" />
      {at && <div className="core" style={{ left: at.core.x, top: at.core.y, width: at.core.r * 1.7 }}>{children}</div>}
      {at && nodes.map((n, i) => (
        <button key={n.id} className={`cluster ${n.state}`} onClick={() => onPick(n.id)}
          style={{ left: at.at[i].x, top: at.at[i].y - at.r * 1.35, width: Math.max(at.r * 2.9, 150), paddingTop: at.r * 2.4, "--agent": n.state === "alert" ? "#ff8a9d" : n.color }}>
          <b>{n.label}</b>{n.note && <span>{n.note}</span>}
        </button>
      ))}
    </div>
  );
}
