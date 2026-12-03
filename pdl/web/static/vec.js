// vec.js - pdl's vector drawing: one small engine for pdl web's pictures and the programs' own
// pages (games, simulations), so that they look alike and share their parts.
//
//   <link rel="stylesheet" href="../../static/theme.css">   (the colours and fonts: vec reads them)
//   <script src="../../static/vec.js"></script>
//
//   const pen = vec.canvas(document.getElementById("stage"));   // a scene that moves: canvas
//   const pen = vec.svg(container);                             // a picture: SVG (same calls)
//   pen.frame((t, dt) => {                                      // (canvas) once per display frame
//     pen.clear();
//     pen.box(10, 10, 200, 120, { r: 8 });                      // outlines glow; fills are tints
//     pen.line(20, 30, 180, 90, { tone: "mid", dash: [4, 4] });
//     pen.glyph("knight", 60, 60, 28, { tone: "hi" });
//     pen.label("12 ms", 180, 90, { tone: "dim" });             // placed clear of lines and labels
//     pen.touch("start", { x: 10, y: 10, w: 200, h: 120 });     // pen.hit(x, y) -> "start"
//   });
//
// Style (the last argument of every call): tone (a theme tone - hot hi line mid dim faint ghost
// text soft muted ok bad - a series s0..s6, or any CSS colour), fill (a tone or colour: a tint,
// fillAlpha .16 unless given), width (px, default 1.25), dash ([on, off]), alpha, glow (default
// on for lines and shapes, off for text but hot and hi text), cap / join. Text: size (px), font
// (title | sans | mono, default mono), weight, anchor (start | middle | end), base (alphabetic |
// middle | top | hanging), halo (a dark outline behind the text: legible over lines).
//
// Labels never land on what is drawn: every line, shape and label the pen draws is noted (a
// spatial hash), and pen.label(text, x, y, style) tries positions around (x, y) - right, above,
// left, below and the corners, at style.gap from it (or from a circle of radius style.r) - and
// takes the first that is free, else the least covered one, with a halo (a label given a key keeps
// its last spot while that stays free: no jumping between frames). vec.placer() is the
// same thing for drawings made without a pen (pdl web's SVG views).
//
// vec.theme() (the tones, series and fonts, read from CSS), vec.series(i), vec.heat(t) (0..1:
// ghost to white-hot), vec.GLYPHS (the glyph library: SVG path data in a 24-unit box centred on
// 0; add more with vec.glyph(name, d)).
"use strict";
(function () {
  const vec = {};
  const NS = "http://www.w3.org/2000/svg";

  // ------------------------------------------------------------------ theme
  let THEME = null;
  vec.theme = function (refresh) {
    if (THEME && !refresh) return THEME;
    const cs = getComputedStyle(document.documentElement);
    const v = (n, d) => (cs.getPropertyValue(n) || "").trim() || d;
    THEME = {
      tones: {
        hot: v("--p-hot", "#fff1dc"), hi: v("--p-hi", "#ffc98a"), line: v("--p", "#ff9f45"), mid: v("--p-mid", "#cf7426"),
        dim: v("--p-dim", "#8c4c17"), faint: v("--p-faint", "#47260c"), ghost: v("--p-ghost", "#1d1005"),
        text: v("--text", "#ffe6c7"), soft: v("--soft", "#e9bd8c"), muted: v("--dim", "#a9784a"),
        ok: v("--ok", "#9be87f"), bad: v("--bad", "#ff6f7d"), bg: v("--bg", "#000000"),
        quest: v("--quest", "#33e8d8"),   // (a quest's things: a cold verdigris, apart from the ambers, ok's green and bad's red)
      },
      series: [v("--p", "#ff9f45"), v("--teal", "#62e3c9"), v("--sky", "#7cc4ff"), v("--rose", "#ff7d8c"),
               v("--lime", "#c3ea72"), v("--lilac", "#c8a9ff"), v("--sand", "#f0d39a")],
      fonts: { title: v("--title", "Space Grotesk, sans-serif"), sans: v("--sans", "Space Grotesk, sans-serif"),
               mono: v("--mono", "IBM Plex Mono, monospace") },
      bloom: parseFloat(v("--bloom", "3px")) || 3,
      bloomAlpha: parseFloat(v("--bloom-alpha", ".75")) || 0.75,
    };
    return THEME;
  };
  vec.color = function (c, fallback) {
    if (c == null) return fallback;
    const T = vec.theme();
    if (T.tones[c]) return T.tones[c];
    const m = /^s(\d+)$/.exec(c);
    if (m) return vec.series(+m[1]);
    return c;
  };
  vec.series = (i) => { const s = vec.theme().series; return s[((i % s.length) + s.length) % s.length]; };
  const HEAT = [[29, 16, 5], [71, 38, 12], [140, 76, 23], [207, 116, 38], [255, 159, 69], [255, 201, 138], [255, 241, 220]];
  vec.heat = function (t) {   // 0..1 -> the phosphor's intensities, ghost to white-hot
    t = Math.min(1, Math.max(0, t || 0)) * (HEAT.length - 1);
    const i = Math.min(HEAT.length - 2, Math.floor(t)), f = t - i, a = HEAT[i], b = HEAT[i + 1];
    return `rgb(${a.map((x, k) => Math.round(x + (b[k] - x) * f)).join(",")})`;
  };
  const font = (st) => {
    const T = vec.theme();
    return `${st.weight || (st.font === "title" ? 500 : 400)} ${st.size || 12}px ${T.fonts[st.font || "mono"] || st.font}`;
  };

  // ------------------------------------------------------------------ text measure
  let measureCtx = null;
  vec.measure = function (s, st = {}) {
    measureCtx = measureCtx || document.createElement("canvas").getContext("2d");
    measureCtx.font = font(st);
    const m = measureCtx.measureText(String(s));
    return { w: m.width, h: (st.size || 12) * 1.15 };
  };

  // ------------------------------------------------------------------ glyphs
  vec.GLYPHS = {
    king: "M-8 10H8M-6 10L-7 2H7L6 10M-7 2L-9 -5L-4 -1L0 -7L4 -1L9 -5L7 2M0 -11V-7M-2 -9H2",
    queen: "M-8 10H8M-6 10L-7 2H7L6 10M-7 2L-10 -6L-4 -1L0 -9L4 -1L10 -6L7 2",
    rook: "M-8 10H8M-6 10V-1H6V10M-7 -1V-8H-4V-5H-1.5V-8H1.5V-5H4V-8H7V-1",
    bishop: "M-8 10H8M-5 10C-6 4 -7 -1 0 -9C7 -1 6 4 5 10M0 -9V-11M1 -3L4 -6M-5 4H5",
    knight: "M-8 10H8M-6 10C-6 3 1 1 -2 -4L-8 -1L-9 -5L-1 -11C8 -10 9 2 7 10M-3 -7L-3 -7",
    pawn: "M-7 10H7M-5 10C-5 5 -3 3 -2 1H2C3 3 5 5 5 10M-3 1H3M4 -5A4 4 0 1 1 -4 -5A4 4 0 1 1 4 -5",
    enemy: "M0 -10L10 0L0 10L-10 0ZM-4 0H4",
    flag: "M-6 11V-11M-6 -10L8 -6L-6 -2",
    tower: "M-8 11V-4H8V11ZM-8 -4V-9H-5V-6H-2V-9H2V-6H5V-9H8V-4M-2 11V5H2V11",
    tree: "M0 11V5M-8 5L0 -11L8 5Z",
    flame: "M0 11C-7 11 -8 4 -5 -1C-4 2 -2 2 -2 2C-3 -4 0 -8 2 -11C2 -5 8 -3 7 4C7 8 4 11 0 11Z",
    drop: "M0 -11C4 -4 7 0 7 4A7 7 0 0 1 -7 4C-7 0 -4 -4 0 -11Z",
    person: "M3 -7A3 3 0 1 1 -3 -7A3 3 0 1 1 3 -7M0 -4V4M-7 -1H7M0 4L-5 11M0 4L5 11",
    monster: "M-7 10V0C-7 -6 -4 -9 0 -9C4 -9 7 -6 7 0V10L4 7L2 10L0 7L-2 10L-4 7ZM-3 -3L-3 -3M3 -3L3 -3",
    star: "M0 -11L3 -3.5L11 -3.4L4.7 1.6L7 9.5L0 4.8L-7 9.5L-4.7 1.6L-11 -3.4L-3 -3.5Z",
    heart: "M0 10C-12 2 -10 -9 -4 -9C-1 -9 0 -6 0 -5C0 -6 1 -9 4 -9C10 -9 12 2 0 10Z",
    gem: "M-9 -3L-5 -9H5L9 -3L0 10ZM-9 -3H9M-5 -9L-2 -3L0 10M5 -9L2 -3L0 10",
    cube: "M0 -10L9 -5V5L0 10L-9 5V-5ZM-9 -5L0 0L9 -5M0 0V10",
    skull: "M-8 0C-8 -7 -4 -10 0 -10C4 -10 8 -7 8 0C8 3 6 4 5 5V9H-5V5C-6 4 -8 3 -8 0ZM-4 -1L-4 -1M4 -1L4 -1M-2 9V6M2 9V6",
    house: "M-9 -1L0 -10L9 -1M-7 -3V10H7V-3M-2 10V4H2V10",
    sword: "M9 -9L-4 4M-7 1L-1 7M-5 5L-9 9",
    shield: "M0 -10L8 -7V0C8 5 4 9 0 11C-4 9 -8 5 -8 0V-7Z",
    arrow: "M-9 0H9M4 -5L9 0L4 5",
    plus: "M0 -8V8M-8 0H8",
    cross: "M-7 -7L7 7M7 -7L-7 7",
    target: "M9 0A9 9 0 1 1 -9 0A9 9 0 1 1 9 0M1 0A1 1 0 1 1 -1 0A1 1 0 1 1 1 0",
    sun: "M4 0A4 4 0 1 1 -4 0A4 4 0 1 1 4 0M0 -11V-7M0 7V11M-11 0H-7M7 0H11M-8 -8L-5 -5M5 5L8 8M8 -8L5 -5M-5 5L-8 8",
    key: "M-3 0A4 4 0 1 1 -11 0A4 4 0 1 1 -3 0M-3 0H10M6 0V4M9 0V3",
  };
  const P2D = {};
  vec.glyph = (name, d) => { vec.GLYPHS[name] = d; delete P2D[name]; };

  // ------------------------------------------------------------------ geometry
  function segHitsBox(x1, y1, x2, y2, b) {   // (Liang-Barsky)
    let t0 = 0, t1 = 1;
    const dx = x2 - x1, dy = y2 - y1;
    const p = [-dx, dx, -dy, dy], q = [x1 - b.x, b.x + b.w - x1, y1 - b.y, b.y + b.h - y1];
    for (let i = 0; i < 4; i++) {
      if (p[i] === 0) { if (q[i] < 0) return false; continue; }
      const r = q[i] / p[i];
      if (p[i] < 0) { if (r > t1) return false; if (r > t0) t0 = r; } else { if (r < t0) return false; if (r < t1) t1 = r; }
    }
    return true;
  }
  const overlap = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) *
                            Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

  // ------------------------------------------------------------------ the label placer
  vec.placer = function (opts = {}) {
    const C = opts.cell || 48;
    const cells = new Map();
    let items = [];
    let chose = new Map(), chosePrev = new Map();   // (st.key -> the spot taken: kept next time while it stays clear)
    const key = (i, j) => i * 100003 + j;
    const put = (k, it) => { const a = cells.get(k); if (a) a.push(it); else cells.set(k, [it]); };
    function add(it) {
      const b = it.box;
      items.push(it);
      const i0 = Math.floor(b.x / C), i1 = Math.floor((b.x + b.w) / C), j0 = Math.floor(b.y / C), j1 = Math.floor((b.y + b.h) / C);
      if (it.seg && (i1 - i0 + 1) * (j1 - j0 + 1) > 4) {   // (a long slanted line: only the cells it crosses, not its bounding box's)
        const [x1, y1, x2, y2] = it.seg, n = Math.ceil(Math.hypot(x2 - x1, y2 - y1) / (C / 4));
        let pi = Math.floor(x1 / C), pj = Math.floor(y1 / C);
        put(key(pi, pj), it);
        for (let s = 1; s <= n; s++) {
          const i = Math.floor((x1 + (x2 - x1) * s / n) / C), j = Math.floor((y1 + (y2 - y1) * s / n) / C);
          if (i === pi && j === pj) continue;
          if (i !== pi && j !== pj) { put(key(i, pj), it); put(key(pi, j), it); }   // (a corner cut between samples)
          put(key(i, j), it); pi = i; pj = j;
        }
        return;
      }
      for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) put(key(i, j), it);
    }
    function near(b) {
      const out = new Set();
      for (let i = Math.floor(b.x / C); i <= Math.floor((b.x + b.w) / C); i++)
        for (let j = Math.floor(b.y / C); j <= Math.floor((b.y + b.h) / C); j++)
          for (const it of cells.get(key(i, j)) || []) out.add(it);
      return out;
    }
    function cost(b) {
      let c = 0;
      for (const it of near(b)) {
        if (it.seg) { if (segHitsBox(it.seg[0], it.seg[1], it.seg[2], it.seg[3], b)) c += b.w * b.h * 0.35; }
        else c += overlap(b, it.box);
      }
      return c;
    }
    const P = {
      clear() { cells.clear(); items = []; chosePrev = chose; chose = new Map(); },
      block(x, y, w, h) { add({ box: { x, y, w, h } }); },
      blockSeg(x1, y1, x2, y2) {
        add({ seg: [x1, y1, x2, y2], box: { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) + .01, h: Math.abs(y2 - y1) + .01 } });
      },
      blockPoints(pts, close) {
        for (let i = 1; i < pts.length; i++) P.blockSeg(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
        if (close && pts.length > 2) P.blockSeg(pts[pts.length - 1][0], pts[pts.length - 1][1], pts[0][0], pts[0][1]);
      },
      blockCircle(x, y, r) { P.block(x - r, y - r, 2 * r, 2 * r); },
      // where text of style st goes near (x, y): {x, y, anchor, base, box, free}. Optional:
      // st.below [w, h] - a block under the text that goes with it (a second line: placed as one);
      // st.within {x, y, w, h} - where it must stay (spots that stick out are not clear);
      // st.key - the same label from frame to frame: its last spot is kept while it stays clear
      place(text, x, y, st = {}) {
        const m = vec.measure(text, st), w = m.w + 4, h = m.h, g = (st.gap == null ? 5 : st.gap) + (st.r || 0);
        const dirs = st.at && st.at.length ? st.at : ["e", "ne", "n", "nw", "w", "sw", "s", "se"];
        const lo = st.below, bw = lo ? Math.max(w, lo[0] + 4) : w, bh = lo ? h + lo[1] : h;
        const ring = (g) => {
          const d = g * 0.72;
          return dirs.map((k) => ({
            e: [x + g, y - h / 2, "start"], w: [x - g - w, y - h / 2, "end"], n: [x - w / 2, y - g - h, "middle"],
            s: [x - w / 2, y + g, "middle"], ne: [x + d, y - d - h, "start"], nw: [x - d - w, y - d - h, "end"],
            se: [x + d, y + d, "start"], sw: [x - d - w, y + d, "end"], c: [x - w / 2, y - h / 2, "middle"],
            // turned a quarter, read top to bottom: below the point, or above it (a crowded row)
            sr: [x - h / 2, y + g, "start", true], nr: [x - h / 2, y - g - w, "end", true],
            sre: [x + 2, y + g, "start", true], srw: [x - h - 2, y + g, "start", true],     // (beside an edge)
            nre: [x + 2, y - g - w, "end", true], nrw: [x - h - 2, y - g - w, "end", true],
          }[k]));
        };
        // (the near ring first; then one farther out, still close enough to read as the same thing's)
        const cands = ring(g).concat(st.near ? [] : ring(g + h * 1.1));
        const within = st.within, outside = (b) => within ? b.w * b.h - overlap(b, within) : 0;
        const boxOf = (i) => {
          const [bx, by, anchor, turned] = cands[i];
          if (turned) return lo ? null : { x: bx, y: by, w: h, h: w };
          if (!lo) return { x: bx, y: by, w, h };
          const up = dirs[i % dirs.length][0] === "n";   // (above the point: the block under the text too)
          return { x: anchor === "start" ? bx : anchor === "end" ? bx + w - bw : bx + (w - bw) / 2, y: up ? by - lo[1] : by, w: bw, h: bh };
        };
        const costAt = (b) => { const o = outside(b); return cost(b) + (o > 0.5 ? o : 0); };
        let best = null;
        const kept = st.key != null ? chosePrev.get(st.key) : undefined;
        if (kept != null && kept < cands.length) {
          const box = boxOf(kept), c = box ? costAt(box) : 1;
          if (c < 1) best = { c, box, anchor: cands[kept][2], turned: cands[kept][3], i: kept };
        }
        if (!best) for (let i = 0; i < cands.length; i++) {   // (the first clear spot, else the least covered)
          const box = boxOf(i);
          if (!box) continue;
          const c = costAt(box) + i * 0.01;   // (ties: the earlier position)
          if (!best || c < best.c) best = { c, box, anchor: cands[i][2], turned: cands[i][3], i };
          if (c < 1) break;
        }
        if (!best) best = { c: 1e9, box: { x: x - bw / 2, y: y + g, w: bw, h: bh }, anchor: "middle", i: -1 };   // (only turned spots asked for, and a block under)
        if (st.key != null) chose.set(st.key, best.i);
        const b = best.box;
        add({ box: b, label: text });
        if (best.turned)   // (the text's start below the point, or its end above it; turned 90 degrees)
          return { x: b.x + b.w / 2, y: best.anchor === "start" ? b.y + 2 : b.y + b.h - 2, anchor: best.anchor, base: "middle",
                   rotate: 90, box: b, free: best.c < 1 };
        const tx = best.anchor === "start" ? b.x + 2 : best.anchor === "end" ? b.x + b.w - 2 : b.x + b.w / 2;
        return { x: tx, y: b.y + h / 2, anchor: best.anchor, base: "middle", box: b, free: best.c < 1 };
      },
      get size() { return items.length; },
    };
    return P;
  };

  // ------------------------------------------------------------------ pens
  function base(st, glowDefault) {
    const s = Object.assign({ width: 1.25, glow: glowDefault }, st || {});
    s.stroke = s.tone === "none" ? null : vec.color(s.tone || s.stroke, vec.theme().tones.line);
    return s;
  }

  // an SVG pen: draws into an <svg> (made in parent, or the given svg element)
  vec.svg = function (parent, opts = {}) {
    const svg = parent instanceof SVGSVGElement ? parent : parent.appendChild(document.createElementNS(NS, "svg"));
    if (opts.viewBox) svg.setAttribute("viewBox", opts.viewBox);
    const id = "vb" + Math.random().toString(36).slice(2, 8);
    const T = vec.theme();
    const mk = (tag, attrs, into) => {
      const e = document.createElementNS(NS, tag);
      for (const k in attrs) if (attrs[k] != null) e.setAttribute(k, attrs[k]);
      (into || svg).appendChild(e);
      return e;
    };
    const defs = mk("defs", {});
    const f = mk("filter", { id, x: "-30%", y: "-30%", width: "160%", height: "160%" }, defs);
    mk("feGaussianBlur", { in: "SourceGraphic", stdDeviation: T.bloom * 0.8, result: "b" }, f);
    const ct = mk("feComponentTransfer", { in: "b", result: "c" }, f);
    mk("feFuncA", { type: "linear", slope: T.bloomAlpha }, ct);
    const fm = mk("feMerge", {}, f); mk("feMergeNode", { in: "c" }, fm); mk("feMergeNode", { in: "SourceGraphic" }, fm);
    let root, under, lit, over;
    const P = vec.placer();
    let targets = [];
    const pen = {
      svg, kind: "svg", placer: P, bloomId: id,
      clear() {
        if (root) root.remove();
        root = mk("g", {}); under = mk("g", {}, root); lit = mk("g", { filter: opts.bloom === false ? null : `url(#${id})` }, root);
        over = mk("g", {}, root); P.clear(); targets = [];
        return pen;
      },
      get root() { return root; },
      el(tag, attrs, layer) { return mk(tag, attrs, layer === "under" ? under : layer === "over" ? over : lit); },
      _shape(tag, attrs, st, glowDefault, block) {
        const s = base(st, glowDefault);
        const a = Object.assign({}, attrs, {
          fill: s.fill ? vec.color(s.fill) : "none", "fill-opacity": s.fill ? (s.fillAlpha == null ? .16 : s.fillAlpha) : null,
          stroke: s.stroke || "none", "stroke-width": s.width, "stroke-dasharray": s.dash ? s.dash.join(" ") : null,
          "stroke-linecap": s.cap || "round", "stroke-linejoin": s.join || "round", opacity: s.alpha,
          "vector-effect": s.scale ? null : "non-scaling-stroke",
        });
        const e = mk(tag, a, s.glow ? lit : (s.layer === "under" ? under : over));
        if (block && s.block !== false) block();
        if (s.title) { const t = mk("title", {}, e); t.textContent = s.title; }
        return e;
      },
      line(x1, y1, x2, y2, st) { return pen._shape("line", { x1, y1, x2, y2 }, st, true, () => P.blockSeg(x1, y1, x2, y2)); },
      poly(pts, st = {}) {
        const d = pts.map((p, i) => (i ? "L" : "M") + (+p[0]).toFixed(2) + " " + (+p[1]).toFixed(2)).join("") + (st.close ? "Z" : "");
        return pen._shape("path", { d }, st, true, () => P.blockPoints(pts, st.close));
      },
      path(d, st = {}) { return pen._shape("path", { d }, st, true, st.points ? () => P.blockPoints(st.points, st.close) : null); },
      circle(cx, cy, r, st) { return pen._shape("circle", { cx, cy, r }, st, true, () => P.blockCircle(cx, cy, r)); },
      box(x, y, w, h, st = {}) {
        return pen._shape("rect", { x, y, width: w, height: h, rx: st.r || 0 }, st, true,
          () => st.solid ? P.block(x, y, w, h) : P.blockPoints([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], true));
      },
      glyph(name, x, y, size, st = {}) {
        const k = size / 24;
        const e = pen._shape("path", { d: vec.GLYPHS[name] || vec.GLYPHS.target, transform: `translate(${x},${y}) rotate(${st.rotate || 0}) scale(${k})` },
          Object.assign({ width: (st.width || 1.4) }, st, { scale: false }), true, () => P.block(x - size / 2, y - size / 2, size, size));
        return e;
      },
      text(x, y, s, st = {}) {
        const tone = st.tone || "text";
        const glow = st.glow != null ? st.glow : tone === "hot" || tone === "hi";
        const T2 = vec.theme();
        const e = mk("text", {
          x, y, fill: vec.color(tone), "font-family": T2.fonts[st.font || "mono"] || st.font, "font-size": st.size || 12,
          "font-weight": st.weight || (st.font === "title" ? 500 : 400), "text-anchor": st.anchor || "start",
          "dominant-baseline": { middle: "central", top: "hanging", hanging: "hanging" }[st.base] || null,
          "letter-spacing": st.spacing, opacity: st.alpha,
          class: st.halo ? "vec-halo" : null,
          style: st.halo ? `paint-order: stroke; stroke: ${vec.color("bg")}; stroke-width: 4px; stroke-linejoin: round` : null,
        }, glow ? lit : over);
        e.textContent = s;
        if (st.block !== false) {
          const m = vec.measure(s, st), a = st.anchor || "start";
          const bx = a === "middle" ? x - m.w / 2 : a === "end" ? x - m.w : x;
          const by = st.base === "middle" ? y - m.h / 2 : st.base === "top" || st.base === "hanging" ? y : y - m.h * 0.8;
          P.block(bx, by, m.w, m.h);
        }
        return e;
      },
      label(s, x, y, st = {}) {
        const p = P.place(s, x, y, st);
        const e = pen.text(p.x, p.y, s, Object.assign({ tone: "soft" }, st, { anchor: p.anchor, base: "middle", block: false,
          halo: st.halo != null ? st.halo : !p.free }));
        if (p.rotate) e.setAttribute("transform", `rotate(${p.rotate} ${p.x} ${p.y})`);
        return e;
      },
      touch(id, shape) { targets.push({ id, shape }); },
      hit(x, y) { return hitTest(targets, x, y); },
    };
    pen.clear();
    return pen;
  };

  function hitTest(targets, x, y) {
    for (let i = targets.length - 1; i >= 0; i--) {
      const s = targets[i].shape;
      if (s.r != null ? (x - s.x) ** 2 + (y - s.y) ** 2 <= s.r * s.r : x >= s.x && x <= s.x + s.w && y >= s.y && y <= s.y + s.h)
        return targets[i].id;
    }
    return null;
  }

  // a canvas pen: two canvases in a box that fills the container - the drawing, and under it
  // the same strokes blurred by CSS (the bloom: the compositor's work, not the frame loop's)
  vec.canvas = function (container, opts = {}) {
    const T = vec.theme();
    const box = document.createElement("div");
    box.className = "vec-box";
    box.style.cssText = "position:relative;width:100%;height:100%;overflow:hidden;" + (opts.style || "");
    const glowC = document.createElement("canvas"), main = document.createElement("canvas");
    const full = "position:absolute;inset:0;width:100%;height:100%;display:block;";
    glowC.style.cssText = full + `filter:blur(${T.bloom}px);opacity:${T.bloomAlpha};pointer-events:none;`;
    main.style.cssText = full;
    box.append(glowC, main);
    container.appendChild(box);
    const g = main.getContext("2d"), q = glowC.getContext("2d");
    const P = vec.placer();
    let targets = [], W = 0, H = 0, dpr = 1, bloom = opts.bloom !== false;
    function resize() {
      const r = box.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, opts.maxDpr || 2);
      W = Math.max(1, r.width); H = Math.max(1, r.height);
      for (const [c, x, k] of [[main, g, dpr], [glowC, q, dpr * 0.5]]) {
        c.width = Math.round(W * k); c.height = Math.round(H * k); x.setTransform(k, 0, 0, k, 0, 0);
      }
    }
    resize();
    new ResizeObserver(() => { resize(); if (pen.onresize) pen.onresize(W, H); }).observe(box);
    function stroke(build, st, glowDefault, fillable) {
      const s = base(st, glowDefault);
      const ctxs = s.glow && bloom ? [g, q] : [g];
      for (const c of ctxs) {
        c.save();
        if (s.alpha != null) c.globalAlpha = s.alpha;
        c.beginPath(); build(c);
        if (fillable && s.fill) { c.fillStyle = vec.color(s.fill); const a = c.globalAlpha; c.globalAlpha = a * (s.fillAlpha == null ? .16 : s.fillAlpha); c.fill(); c.globalAlpha = a; }
        if (s.stroke) {
          c.strokeStyle = s.stroke; c.lineWidth = s.width; c.lineCap = s.cap || "round"; c.lineJoin = s.join || "round";
          c.setLineDash(s.dash || []); c.stroke();
        }
        c.restore();
      }
      return s;
    }
    const pen = {
      kind: "canvas", canvas: main, box, placer: P, ctx: g, glowCtx: q,
      get W() { return W; }, get H() { return H; },
      resize,
      clear(bg) {
        for (const [c] of [[g], [q]]) { c.save(); c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, c.canvas.width, c.canvas.height); c.restore(); }
        if (bg) { g.fillStyle = vec.color(bg); g.fillRect(0, 0, W, H); }
        P.clear(); targets = [];
        return pen;
      },
      line(x1, y1, x2, y2, st = {}) {
        stroke((c) => { c.moveTo(x1, y1); c.lineTo(x2, y2); }, st, true, false);
        if (st.block) P.blockSeg(x1, y1, x2, y2);
      },
      poly(pts, st = {}) {
        if (!pts.length) return;
        stroke((c) => { c.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) c.lineTo(pts[i][0], pts[i][1]); if (st.close) c.closePath(); }, st, true, true);
        if (st.block) P.blockPoints(pts, st.close);
      },
      path(d, st = {}) {
        const p2 = typeof d === "string" ? new Path2D(d) : d;
        const s = base(st, true);
        for (const c of (s.glow && bloom ? [g, q] : [g])) {
          c.save(); if (s.alpha != null) c.globalAlpha = s.alpha;
          if (st.transform) c.transform(...st.transform);
          if (s.fill) { c.fillStyle = vec.color(s.fill); const a = c.globalAlpha; c.globalAlpha = a * (s.fillAlpha == null ? .16 : s.fillAlpha); c.fill(p2); c.globalAlpha = a; }
          if (s.stroke) { c.strokeStyle = s.stroke; c.lineWidth = s.width / (st.transform ? Math.hypot(st.transform[0], st.transform[1]) : 1); c.lineCap = s.cap || "round"; c.lineJoin = s.join || "round"; c.setLineDash(s.dash || []); c.stroke(p2); }
          c.restore();
        }
      },
      circle(x, y, r, st = {}) {
        stroke((c) => c.arc(x, y, Math.max(0, r), 0, Math.PI * 2), st, true, true);
        if (st.block) P.blockCircle(x, y, r);
      },
      box(x, y, w, h, st = {}) {
        stroke((c) => { if (st.r) c.roundRect(x, y, w, h, st.r); else c.rect(x, y, w, h); }, st, true, true);
        if (st.block) P.block(x, y, w, h);
      },
      glyph(name, x, y, size, st = {}) {
        if (!P2D[name]) P2D[name] = new Path2D(vec.GLYPHS[name] || vec.GLYPHS.target);
        const k = size / 24, a = (st.rotate || 0) * Math.PI / 180, c = k * Math.cos(a), s = k * Math.sin(a);   // (rotate: degrees)
        pen.path(P2D[name], Object.assign({ width: 1.4 }, st, { transform: [c, s, -s, c, x, y] }));
        if (st.block !== false) P.block(x - size / 2, y - size / 2, size, size);
      },
      text(x, y, s, st = {}) {
        const tone = st.tone || "text";
        const glow = (st.glow != null ? st.glow : tone === "hot" || tone === "hi") && bloom;
        for (const c of glow ? [g, q] : [g]) {
          c.save();
          if (st.alpha != null) c.globalAlpha = st.alpha;
          c.font = font(st); c.textAlign = { middle: "center", end: "right", start: "left" }[st.anchor || "start"];
          c.textBaseline = st.base || "alphabetic";
          if (st.spacing && "letterSpacing" in c) c.letterSpacing = st.spacing + "px";
          if (st.rotate) { c.translate(x, y); c.rotate(st.rotate * Math.PI / 180); c.translate(-x, -y); }
          if (st.halo && c === g) { c.strokeStyle = vec.color("bg"); c.lineWidth = 4; c.lineJoin = "round"; c.strokeText(s, x, y); }
          c.fillStyle = vec.color(tone); c.fillText(s, x, y);
          c.restore();
        }
        if (st.block) {
          const m = vec.measure(s, st), a = st.anchor || "start";
          P.block(a === "middle" ? x - m.w / 2 : a === "end" ? x - m.w : x, st.base === "middle" ? y - m.h / 2 : y - m.h * 0.8, m.w, m.h);
        }
      },
      label(s, x, y, st = {}) {
        const p = P.place(s, x, y, st);
        pen.text(p.x, p.y, s, Object.assign({ tone: "soft" }, st, { anchor: p.anchor, base: "middle", block: false,
          rotate: p.rotate, halo: st.halo != null ? st.halo : !p.free }));
        return p;
      },
      // (canvas: a shape is noted for labels only with {block: true}, since scenes redraw
      // every frame; label() and pen.placer.block(...) are the cheap way to keep text clear)
      touch(id, shape) { targets.push({ id, shape }); },
      hit(x, y) { return hitTest(targets, x, y); },
      at(ev) { const r = main.getBoundingClientRect(); return [ev.clientX - r.left, ev.clientY - r.top]; },
      frame(fn) {   // fn(seconds, dt) once per display frame; returns stop()
        let last = null, live = true;
        const step = (t) => {
          if (!live) return;
          const s = t / 1000, dt = last == null ? 0 : Math.min(0.1, s - last);
          last = s; fn(s, dt); requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
        return () => { live = false; };
      },
    };
    return pen;
  };

  window.vec = vec;
})();
