import React, { useEffect, useRef, useState } from "react";

// The hub's home: deep space, a core in the middle, and every agent as its own star cluster. A cluster is dim while its
// agent rests. When the agent works, the cluster lights up, pulses, and streams light into the core.
const WHITE = "#dfefff";
const ALERT = "#ff5f78";
const LAP_SECONDS = 130;
const GAP = 26; // between an agent and the pop-up that follows it

// The agents ride one tilted ring around the core: far and small across the top, close and large along the bottom.
function layout(w, h) {
  if (w < 760) return { core: { x: w / 2, y: 400, r: 88 }, rx: w / 2 - 62, ry: 262, r: 42, far: 0.92, near: 1.06 };
  const r = Math.min(w * 0.058, h * 0.086); const far = 0.78; const near = 1.12;
  const top = 88 + r * far; const bottom = h - 194 - r * near - 56; // clear of the bar above, and of the pitch box with the names below each agent
  const ry = Math.max((bottom - top) / 2, h * 0.16);
  return { core: { x: w / 2, y: top + ry, r: Math.min(w * 0.11, h * 0.15) }, rx: Math.min(w * 0.4, 860), ry, r, far, near };
}

function seat(place, turn, i, n) {
  const a = turn + (i / n) * 6.2832; const depth = Math.sin(a); // -1 is the far side, 1 the near side
  return { x: place.core.x + Math.cos(a) * place.rx, y: place.core.y + depth * place.ry, depth, scale: place.far + ((depth + 1) / 2) * (place.near - place.far) };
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

// Each cluster is drawn once into three layers of stars that twinkle in turn, so a frame costs 3 pictures instead of 230.
const LAYERS = 3; const REACH = 1.45; // how far past its radius a cluster's glow can spread
function paintCluster(form, color, r, dpr) {
  const px = Math.ceil(r * REACH * 2 * dpr);
  return [...Array(LAYERS)].map((_, layer) => {
    const c = document.createElement("canvas");
    c.width = c.height = px;
    const g = c.getContext("2d");
    g.translate(px / 2, px / 2); g.scale(dpr, dpr); g.globalCompositeOperation = "lighter";
    if (!layer) {
      g.globalAlpha = 0.4; g.strokeStyle = color; g.lineWidth = 1; g.beginPath();
      form.bright.forEach((s, i) => (i ? g.lineTo(s.x * r, s.y * r) : g.moveTo(s.x * r, s.y * r)));
      g.closePath(); g.stroke();
    }
    form.stars.forEach((s, i) => {
      if (i % LAYERS !== layer) return;
      const size = 3 + s.size * 5;
      g.globalAlpha = 0.55 + 0.45 * Math.abs(Math.sin(s.phase));
      g.drawImage(glow(s.white ? WHITE : color), s.x * r - size / 2, s.y * r - size / 2, size, size);
    });
    return c;
  });
}

function drawNode(g, node, layers, at, r, t, core) {
  const on = node.state === "working"; const alert = node.state === "alert";
  const color = alert ? ALERT : node.color;
  const beat = on ? 0.5 + 0.5 * Math.sin(t * 3.4) : alert ? 0.5 + 0.5 * Math.sin(t * 5) : 0;
  const level = (on ? 0.85 + beat * 0.15 : alert ? 0.75 : node.state === "off" ? 0.22 : 0.62) * (0.86 + at.depth * 0.14);
  g.save();
  g.globalCompositeOperation = "lighter";
  if (on) { // light streaming into the core
    const dx = core.x - at.x; const dy = core.y - at.y; const d = Math.hypot(dx, dy); const reach = d - core.r * 1.1; const start = r * 0.9;
    const px = (s) => at.x + (dx / d) * s; const py = (s) => at.y + (dy / d) * s;
    if (reach > start) {
      const f = g.createLinearGradient(px(start), py(start), px(reach), py(reach));
      f.addColorStop(0, `${color}cc`); f.addColorStop(1, `${color}22`);
      g.strokeStyle = f; g.lineWidth = 1.5; g.beginPath(); g.moveTo(px(start), py(start)); g.lineTo(px(reach), py(reach)); g.stroke();
      for (let i = 0; i < 7; i += 1) { const k = (t * 0.45 + i / 7) % 1; const s = start + (reach - start) * k; g.globalAlpha = Math.sin(k * Math.PI); g.drawImage(glow(color), px(s) - 9, py(s) - 9, 18, 18); }
    }
    for (let i = 0; i < 2; i += 1) { const k = (t * 0.4 + i / 2) % 1; g.globalAlpha = (1 - k) * 0.6; g.strokeStyle = color; g.lineWidth = 2; g.beginPath(); g.arc(at.x, at.y, r * (0.7 + k * 0.6), 0, 6.2832); g.stroke(); }
  }
  g.globalAlpha = on ? 0.5 + beat * 0.45 : alert ? 0.35 + beat * 0.3 : 0.42 * level;
  const halo = r * (on ? 2.5 + beat * 0.5 : 2);
  g.drawImage(glow(color), at.x - halo, at.y - halo, halo * 2, halo * 2);
  if (on && node.progress > 0) {
    g.globalAlpha = 0.95; g.strokeStyle = color; g.lineWidth = 4; g.lineCap = "round"; g.beginPath(); g.arc(at.x, at.y, r * 1.18, -1.5708, -1.5708 + 6.2832 * node.progress); g.stroke();
  }
  const half = r * REACH * (on ? 1.06 + beat * 0.1 : 1);
  g.translate(at.x, at.y); g.rotate(t * (on ? 0.22 : 0.035));
  layers.forEach((c, i) => { g.globalAlpha = level * (0.72 + 0.28 * Math.sin(t * (on ? 3 : 1.1) + i * 2.094)); g.drawImage(c, -half, -half, half * 2, half * 2); });
  g.restore();
}

// `popup` is { id, content }: it rides along beside that agent.
export default function Space({ nodes, busy, color, onPick, children, hushed, away, popup }) {
  const box = useRef(null);
  const canvas = useRef(null);
  const live = useRef({});
  const buttons = useRef({});
  const pop = useRef(null);
  const turn = useRef(-2.09); // kept here, so a resize never makes the agents jump
  const held = useRef(false); // the pointer is on an agent or the pop-up: the ring eases to a stop so it's easy to click
  const [size, setSize] = useState(null);
  live.current = { nodes, busy, color, hushed, away, popup: popup?.id };
  useEffect(() => { held.current = false; }, [popup?.id]); // a pop-up that closes under the pointer never reports it leaving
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
    const place = layout(w, h);
    const painted = new Map();
    const layersOf = (n, i) => {
      const c = n.state === "alert" ? ALERT : n.color; const key = `${n.id}${c}`;
      if (!painted.has(key)) painted.set(key, paintCluster(forms[i], c, place.r * place.near, dpr));
      return painted.get(key);
    };
    let pace = 1; const card = { x: null, y: 0, vx: 0, vy: 0, side: 0, id: null };
    // Names and the pop-up are ordinary page elements, moved with the same numbers as the drawing so nothing drifts apart.
    const carry = (at, dt) => {
      live.current.nodes.forEach((n, i) => {
        const b = buttons.current[n.id]; const s = at[i];
        if (!b || !s) return;
        b.style.transform = `translate3d(${s.x}px, ${s.y - place.r * 1.35 * s.scale}px, 0) translateX(-50%) scale(${s.scale})`;
        const z = s.depth > 0 ? "2" : "0"; if (b.style.zIndex !== z) b.style.zIndex = z;
      });
      const el = pop.current; const who = live.current.nodes.findIndex((n) => n.id === live.current.popup);
      if (!el || who < 0 || w < 560) { card.x = null; card.id = null; return null; }
      const s = at[who]; const cw = el.offsetWidth; const ch = el.offsetHeight; const off = place.r * s.scale * 1.25 + GAP;
      const fits = (side, spare = 16) => (side < 0 ? s.x - off - cw >= spare : s.x + off + cw <= w - spare);
      const outer = s.x > w / 2 ? 1 : -1; // the side away from the core, so the channel name stays readable
      if (card.id !== live.current.popup) { card.side = outer; card.x = null; card.id = live.current.popup; }
      if (!fits(card.side) && fits(-card.side)) card.side = -card.side; // out of room: glide over to the other side
      else if (card.side !== outer && fits(outer, 70) && Math.abs(s.x - w / 2) > off) card.side = outer;
      const x = Math.min(Math.max(card.side < 0 ? s.x - off - cw : s.x + off, 16), w - cw - 16);
      const y = Math.min(Math.max(s.y - ch / 2, 92), Math.max(h - 112 - ch, 92));
      if (card.x === null) Object.assign(card, { x, y, vx: 0, vy: 0 });
      else { // a soft spring: it eases in and out of every move
        card.vx += (36 * (x - card.x) - 12 * card.vx) * dt; card.vy += (36 * (y - card.y) - 12 * card.vy) * dt;
        card.x += card.vx * dt; card.y += card.vy * dt;
      }
      el.style.transform = `translate3d(${card.x}px, ${card.y}px, 0)`; el.style.visibility = "visible";
      return { from: s, color: live.current.nodes[who].color, x: card.side < 0 ? card.x + cw : card.x, y: Math.min(Math.max(s.y, card.y + 30), card.y + ch - 30) };
    };
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const drift = { x: 0, y: 0, tx: 0, ty: 0 };
    const move = (e) => { drift.tx = (e.clientX / window.innerWidth - 0.5) * -24; drift.ty = (e.clientY / window.innerHeight - 0.5) * -24; };
    let frame; let last = 0; let zoom = live.current.away ? 1 : 0; // 0 is home; 1 is flown past the clusters into open sky
    const draw = (ms) => {
      if (!still) frame = requestAnimationFrame(draw);
      const target = live.current.away ? 1 : 0; const flying = target !== zoom;
      const dt = Math.min((ms - last) / 1000, 0.1); // after a pause the ring carries on from where it was
      const step = (ms - last) / 450; // by the clock, so a busy Mac skips frames instead of flying slowly
      last = ms;
      if (still) zoom = target; else if (flying) zoom = target > zoom ? Math.min(1, zoom + step) : Math.max(0, zoom - step);
      const eased = zoom * zoom * (3 - 2 * zoom);
      const t = still ? 0 : ms / 1000;
      drift.x += (drift.tx - drift.x) * 0.05; drift.y += (drift.ty - drift.y) * 0.05;
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
      const far = 1 + eased * 0.35;
      const paintSky = () => g.drawImage(back, w / 2 + (drift.x - 30 - w / 2) * far, h / 2 + (drift.y - 30 - h / 2) * far, back.width * far, back.height * far);
      paintSky();
      if (zoom === 1) return;
      pace += ((held.current ? 0 : 1) - pace) * (1 - Math.exp(-dt * 4));
      if (!still) turn.current = (turn.current + (dt * pace * 6.2832) / LAP_SECONDS) % 6.2832;
      const at = live.current.nodes.map((_, i) => seat(place, turn.current, i, live.current.nodes.length));
      const tether = carry(at, dt);
      const near = 1 + eased * 2.4;
      g.setTransform(dpr * near, 0, 0, dpr * near, (dpr * w * (1 - near)) / 2, dpr * place.core.y * (1 - near));
      g.strokeStyle = "#8fc6ff"; g.globalAlpha = 0.13; g.lineWidth = 1; g.beginPath();
      g.ellipse(place.core.x, place.core.y, place.rx, place.ry, 0, 0, 6.2832);
      g.stroke();
      const paint = (front) => live.current.nodes.forEach((n, i) => forms[i] && at[i].depth > 0 === front && drawNode(g, n, layersOf(n, i), at[i], place.r * at[i].scale, t + i * 1.7, place.core));
      paint(false); // the far half passes behind the core, the near half in front
      drawCore(g, place.core, live.current.color, live.current.busy, t);
      paint(true);
      if (tether) { // a thin line from the agent to its pop-up
        const edge = Math.sign(tether.x - tether.from.x) * place.r * tether.from.scale * 1.25;
        g.globalCompositeOperation = "lighter"; g.globalAlpha = 0.8; g.strokeStyle = tether.color; g.lineWidth = 1.5; g.beginPath(); g.moveTo(tether.from.x + edge, tether.from.y); g.lineTo(tether.x, tether.y); g.stroke();
      }
      if (zoom > 0) { g.setTransform(dpr, 0, 0, dpr, 0, 0); g.globalCompositeOperation = "source-over"; g.globalAlpha = eased; paintSky(); }
    };
    window.addEventListener("pointermove", move);
    if (still) draw(1000); else frame = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(frame); window.removeEventListener("pointermove", move); };
  }, [size, color, nodes.map((n) => n.id).join(), window.matchMedia("(prefers-reduced-motion: reduce)").matches && JSON.stringify([nodes, away, popup?.id])]);

  const at = size && layout(size.w, size.h);
  const hold = { onPointerEnter: (e) => { if (e.pointerType === "mouse") held.current = true; }, onPointerLeave: () => { held.current = false; }, onFocus: (e) => { if (e.target.matches(":focus-visible")) held.current = true; }, onBlur: () => { held.current = false; } };
  return (
    <div className="space" ref={box}>
      <canvas ref={canvas} aria-hidden="true" />
      {at && <div className="core" style={{ left: at.core.x, top: at.core.y, width: at.core.r * 1.7 }}>{children}</div>}
      {at && nodes.map((n) => (
        <button key={n.id} ref={(el) => { buttons.current[n.id] = el; }} className={`cluster ${n.state}`} onClick={() => onPick(n.id)} {...hold}
          style={{ width: Math.max(at.r * 2.9, 130), paddingTop: at.r * 2.4, "--agent": n.state === "alert" ? "#ff8a9d" : n.color }}>
          <b>{n.label}</b>{n.note && <span>{n.note}</span>}
        </button>
      ))}
      {popup && <div className="follower" ref={pop} {...hold}>{popup.content}</div>}
    </div>
  );
}
