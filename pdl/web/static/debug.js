// pdl web's tools for debugging any program (after the program's own views, in every tab row;
// the playground opens with the first):
//   program map    the predicates and which feed which (rules' bodies to heads): negation
//                  dashed, aggregates marked, recursion in its own colour, each predicate's rows;
//                  an empty derived one red - click it to ask why
//   rule profile   each rule's work in the model: the tuples it derives, those only it derives
//                  (a rule that never fires, or adds nothing the others do not), beside the source
//   why · why not  a query's answers, each with its proof: the rules (lines) and bindings that
//                  derive it, down to the facts; the rules used are marked in the source. No
//                  answer: for each rule, the first literal that fails, and why that is
//   changes        what the last Run changed: each relation's new and lost tuples
//   + view         a picture of any relation, chosen here and written into the source (%! view)
// The server explains (pdl/explain.py: /api/why, /api/whynot, /api/explain, /api/profile); the
// map comes with the program's data (data.program).
"use strict";

const TOOL_TIPS = {
  map: "the predicates and which rules connect them (click a predicate)",
  rules: "what each rule derives in the model: rules that never fire, rules that add nothing",
  why: "why a tuple or an answer holds - the rules and facts that derive it - and why another does not",
  diff: "what the last run changed: tuples gained and lost",
  build: "a picture of a relation: choose it here, and it is written into the source",
};
function toolViews() {
  if (!S.data || S.data.error || !S.data.program) return [];
  const t = [
    { kind: "map", title: "program map", draw: mapView },
    { kind: "rules", title: "rule profile", draw: rulesView, keep: true },
    { kind: "why", title: "why · why not", draw: whyView, keep: true },
  ];
  if (S.diff && S.diff.name === S.data.name && S.diff.rels.length)
    t.push({ kind: "diff", title: `changes ${S.diff.added ? "+" + S.diff.added : ""}${S.diff.removed ? " −" + S.diff.removed : ""}`.trim(), draw: diffView, keep: true });
  t.push({ kind: "build", title: "+ view", draw: buildView, keep: true });
  return t.map((v) => Object.assign(v, { tool: true, tip: TOOL_TIPS[v.kind] }));
}
const selectTool = (kind) => { const i = allViews().findIndex((v) => v.kind === kind); if (i >= 0) select(i); };
const req = (extra) => Object.assign({ name: S.name, source: S.dirty ? src.value : null, device: dev() }, extra);
const shown = (t) => String(t).replace(/\n/g, "↵");

// ------------------------------------------------------------------ marks in the source
// layers: used (the rules of the last explanation), sel (a predicate or node chosen), prof
function lineMarks() {
  const m = new Map();
  const put = (layer, cls) => {
    for (const [line, v] of S.marks[layer] || []) {
      const was = m.get(line) || { cls: "", note: "" };
      m.set(line, { cls: (was.cls + " " + cls + (v.cls ? " " + v.cls : "")).trim(),
                    note: [was.note, v.note].filter(Boolean).join(" · ") });
    }
  };
  put("warn", "mk-warn"); put("prof", "mk-prof"); put("used", "mk-used"); put("sel", "mk-sel");
  return m;
}
function mark(layer, lines, opts = {}) {   // lines: Map line -> {note, cls} | [line, ...]
  S.marks[layer] = lines instanceof Map ? lines : new Map((lines || []).map((l) => [l, opts]));
  highlight();
}
function flashLine(n) {
  if (!n) return;
  scrollToLine(n);
  mark("sel", [n]);
}

// ------------------------------------------------------------------ queries: the rules used
let usedSeq = 0;
async function rulesUsed(goal) {
  // the rules that answer a query, marked in the source (not for large models: a proof each)
  const me = ++usedSeq;
  const rows = S.data && S.data.relations ? S.data.relations.reduce((a, r) => a + r.count, 0) : 0;
  if (!S.data || S.data.demand || S.data.error || rows > 200000 || /\.pl$/.test(S.name)) return;
  try {
    const r = await api("/api/explain", req({ goal }));
    if (me !== usedSeq) return;
    S.explained = { goal, r, data: S.data };
    const used = new Map(Object.entries(r.used).map(([l, n]) => [+l, { note: `used ×${n}` }]));
    mark("used", used);
    const lines = [...used.keys()];
    const a = $("answer");
    if (lines.length) a.textContent += `\n% rules used: line${lines.length > 1 ? "s" : ""} ${lines.join(", ")}  (why · why not: the proofs)`;
    else if (!r.count && r.why_not) a.textContent += "\n% no answers - why not: see the tab why · why not";
    if (allViews()[S.view] && allViews()[S.view].kind === "why") whyView();
  } catch (e) { /* (a goal the explainer cannot take: the answer stands alone) */ }
}

// ------------------------------------------------------------------ program map
function mapView() {
  const g = S.data.program, view = $("view");
  if (!g || !g.preds.length) { el("div", { class: "empty", text: "no predicates" }, view); return; }
  const by = new Map(g.preds.map((p) => [p.pred, p]));
  const edges = g.edges.filter((e) => by.has(e.from) && by.has(e.to));
  // layers: a predicate right of those it is made from (a recursion: one column)
  const layer = new Map(g.preds.map((p) => [p.pred, 0]));
  for (let it = 0; it <= g.preds.length; it++) {
    let ch = false;
    for (const e of edges) {
      if (by.get(e.from).component === by.get(e.to).component) continue;
      if (layer.get(e.from) + 1 > layer.get(e.to)) { layer.set(e.to, layer.get(e.from) + 1); ch = true; }
    }
    if (!ch) break;
  }
  const comps = new Map();
  for (const p of g.preds) comps.set(p.component, Math.max(comps.get(p.component) || 0, layer.get(p.pred)));
  for (const p of g.preds) layer.set(p.pred, comps.get(p.component));
  const cols = [];
  for (const p of g.preds) (cols[layer.get(p.pred)] = cols[layer.get(p.pred)] || []).push(p);
  for (let k = 0; k < cols.length; k++) cols[k] = cols[k] || [];
  // order within a column: the mean place of what feeds it and what it feeds (a few sweeps)
  const pos = new Map();
  const place = () => cols.forEach((c) => c.forEach((p, i) => pos.set(p.pred, i)));
  place();
  for (let sweep = 0; sweep < 6; sweep++) {
    const ks = sweep % 2 ? [...cols.keys()].reverse() : [...cols.keys()];
    for (const k of ks) {
      const bc = (p) => {
        const nb = edges.filter((e) => (e.to === p.pred && layer.get(e.from) !== k) || (e.from === p.pred && layer.get(e.to) !== k))
          .map((e) => pos.get(e.to === p.pred ? e.from : e.to));
        return nb.length ? nb.reduce((a, b) => a + b, 0) / nb.length : pos.get(p.pred);
      };
      cols[k].sort((a, b) => bc(a) - bc(b));
      place();
    }
  }
  // sizes
  const label = (p) => p.name + (p.arity !== undefined && p.arity !== null ? "/" + p.arity : "");
  const sub = (p) => p.count === undefined ? (p.rules ? `${p.rules} rule${p.rules > 1 ? "s" : ""}` : `${p.facts} facts`)
    : p.count === 0 ? (p.rules ? "empty" : "no rows") : `${p.count.toLocaleString()} row${p.count === 1 ? "" : "s"}`;
  const W = (p) => Math.max(96, 7.4 * Math.max(label(p).length, sub(p).length) + 26), H = 42;
  const colW = cols.map((c) => Math.max(96, ...c.map(W)));
  const gapX = 86, gapY = 22, pad = 30, top = 150;   // (top: room for the legend)
  const xs = []; let x = pad;
  colW.forEach((w, k) => { xs[k] = x; x += w + gapX; });
  const totalH = Math.max(...cols.map((c) => c.length * (H + gapY))) + 2 * pad + 40 + top;
  const totalW = x - gapX + pad + 60;
  const at = new Map();
  cols.forEach((c, k) => {
    const h = c.length * (H + gapY) - gapY, y0 = top + (totalH - top - h) / 2;
    c.forEach((p, i) => at.set(p.pred, { x: xs[k] + (colW[k] - W(p)) / 2, y: y0 + i * (H + gapY), w: W(p), h: H }));
  });
  // fitted to the view, but never so small that it cannot be read: then it scrolls
  const [VW, VH] = size(), sc = Math.min(1.3, Math.max(0.55, Math.min(VW / totalW, VH / totalH)));
  const svg = svgEl("svg", { viewBox: `0 0 ${totalW} ${totalH}`, class: "map" }, view);
  svg.style.width = Math.max(VW, totalW * sc) + "px";
  svg.style.height = Math.max(VH, totalH * sc) + "px";
  if (totalW * sc > VW || totalH * sc > VH) view.classList.add("scroll");
  const defs = svgEl("defs", {}, svg);
  for (const [id, col] of [["arr", C.edge], ["arr-rec", PALETTE[1]], ["arr-hi", C.pale]]) {
    const m = svgEl("marker", { id, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" }, defs);
    svgEl("path", { d: "M0,0 L10,5 L0,10 z", fill: col }, m);
  }
  const eg = svgEl("g", {}, svg), ng = svgEl("g", {}, svg);
  const els = [];
  for (const e of edges) {
    const a = at.get(e.from), b = at.get(e.to);
    let d;
    if (e.from === e.to) {   // (a predicate made from itself)
      const cx = a.x + a.w - 18, cy = a.y;
      d = `M${cx - 10},${cy} C${cx - 18},${cy - 34} ${cx + 30},${cy - 34} ${cx + 8},${cy}`;
    } else if (layer.get(e.to) > layer.get(e.from)) {
      const x1 = a.x + a.w, y1 = a.y + a.h / 2, x2 = b.x - 2, y2 = b.y + b.h / 2, mx = (x1 + x2) / 2;
      d = `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`;
    } else {   // (back, or within a column: around the right)
      const x1 = a.x + a.w, y1 = a.y + a.h / 2 + 6, x2 = b.x + b.w + 2, y2 = b.y + b.h / 2 - 6;
      const bend = 40 + Math.abs(y2 - y1) * 0.25;
      d = `M${x1},${y1} C${x1 + bend},${y1} ${x2 + bend},${y2} ${x2},${y2}`;
    }
    const col = e.recursive ? PALETTE[1] : C.edge;
    const path = svgEl("path", { d, fill: "none", stroke: col, "stroke-width": 1.4, "stroke-dasharray": e.neg ? "5 4" : null,
                                 "marker-end": `url(#${e.recursive ? "arr-rec" : "arr"})`, opacity: 0.85 }, eg);
    const t = el("title", { text: `${by.get(e.from).name} → ${by.get(e.to).name}${e.neg ? " (negated)" : ""}${e.agg ? " (through an aggregate)" : ""}, line${e.lines.length > 1 ? "s" : ""} ${e.lines.join(", ")}` }, null, SVGNS);
    path.appendChild(t);
    path.style.cursor = "pointer";
    path.onclick = () => { flashLine(e.lines[0]); mark("sel", e.lines); };
    if (e.neg || e.agg) {
      const len = path.getTotalLength ? path.getTotalLength() : 0, p = len ? path.getPointAtLength(len * (e.neg ? 0.82 : 0.5)) : null;
      if (p) svgEl("text", { x: p.x, y: p.y - 5, "text-anchor": "middle", class: "elab", fill: e.neg ? C.pale : C.hi, text: (e.neg ? "¬" : "") + (e.agg ? " Σ" : "") }, eg);
    }
    els.push({ e, path });
  }
  for (const p of g.preds) {
    const b = at.get(p.pred), empty = p.count === 0 && p.rules > 0, base = p.rules === 0;
    const grp = svgEl("g", { class: "pnode", transform: `translate(${b.x},${b.y})` }, ng);
    const stroke = empty ? "#ff6f7d" : base ? C.dim : C.glow;
    svgEl("rect", { width: b.w, height: b.h, rx: 9, fill: "#000", stroke, "stroke-width": 1.5 }, grp);
    if (p.recursive) svgEl("rect", { x: 3, y: 3, width: b.w - 6, height: b.h - 6, rx: 7, fill: "none", stroke: PALETTE[1], "stroke-width": 0.8, opacity: 0.8 }, grp);
    svgEl("text", { x: b.w / 2, y: 17, "text-anchor": "middle", fill: base ? C.soft : C.pale, "font-size": 12.5, "font-weight": 600, class: "mono", text: label(p) }, grp);
    svgEl("text", { x: b.w / 2, y: 32, "text-anchor": "middle", fill: empty ? "#ff6f7d" : C.dim, "font-size": 11, text: sub(p) }, grp);
    grp.appendChild(el("title", { text: `${label(p)}: ${p.facts} fact${p.facts === 1 ? "" : "s"}, ${p.rules} rule${p.rules === 1 ? "" : "s"}${p.recursive ? ", recursive" : ""} (lines ${p.lines.join(", ")})` }, null, SVGNS));
    grp.style.cursor = "pointer";
    grp.onmouseenter = () => { for (const x of els) x.path.style.opacity = x.e.from === p.pred || x.e.to === p.pred ? 1 : 0.18; mark("sel", p.lines); };
    grp.onmouseleave = () => { for (const x of els) x.path.style.opacity = 0.85; mark("sel", chosen ? chosen.lines : []); };
    grp.onclick = () => choose(p);
  }
  // the legend, and the predicate chosen
  let chosen = null;
  const ctl = $("controls");
  function legend() {
    ctl.innerHTML = "";
    el("div", { class: "hd", text: "program map" }, ctl);
    el("div", { class: "legend", html: `<span><i class="lg amber"></i>derived</span><span><i class="lg dim"></i>facts only</span>` +
      `<span><i class="lg red"></i>derived, empty</span><span><i class="lg teal"></i>recursion</span>` +
      `<span>– – negated</span><span>Σ aggregate</span>` }, ctl);
    if (!chosen) { el("div", { class: "hint", text: "click a predicate: its rules in the source, its rows, why" }, ctl); return; }
    const p = chosen;
    el("div", { class: "lab", text: `${label(p)} · ${sub(p)}` }, ctl);
    const lines = el("div", { class: "row" }, ctl);
    el("span", { text: "lines" }, lines);
    for (const l of p.lines) { const b = el("button", { text: String(l) }, lines); b.onclick = () => flashLine(l); }
    const r = rel(p.name) || rel(p.pred);
    if (p.count === 0 && p.rules > 0) {
      const b = el("button", { text: `why is ${p.name} empty?` }, ctl);
      b.onclick = () => openWhy({ whynot: `${p.name}(${Array(p.arity || 0).fill("_").join(", ")})` });
    } else if (r && r.rows.length) {
      const t = el("div", { class: "rows" }, ctl);
      for (const row of r.rows.slice(0, 10)) {
        const a = el("button", { class: "rowbtn", title: "why does it hold?", text: `${p.name}(${row.map(vtext).join(", ")})` }, t);
        a.onclick = () => openWhy({ pred: r.name, row });
      }
      if (r.count > 10) el("div", { class: "hint", text: `… ${r.count - 10} more (the relations table: click a row for its why)` }, ctl);
    }
  }
  function choose(p) {
    chosen = chosen === p ? null : p;
    for (const n of ng.children) n.classList.remove("on");
    if (chosen) ng.children[g.preds.indexOf(p)].classList.add("on");
    mark("sel", chosen ? chosen.lines : []);
    if (chosen && chosen.lines.length) scrollToLine(chosen.lines[0]);
    legend();
  }
  legend();
}

// ------------------------------------------------------------------ rule profile
async function rulesView() {
  const view = $("view");
  view.classList.add("scroll");
  const box = el("div", { class: "tool-page" }, view);
  el("h2", { text: "Rule profile" }, box);
  el("p", { class: "lead", text: "What each rule derives in the model: its body evaluated again, the tuples of its head " +
    "it gives (groups, for an aggregate), and how many of them no other rule of the predicate gives. A rule that " +
    "never fires, or adds nothing the others do not, is often a bug." }, box);
  const status = el("p", { class: "hint", text: "measuring the rules…" }, box);
  let r = S.profile && S.profile.data === S.data ? S.profile.r : null;
  try {
    if (!r) { r = await api("/api/profile", req({})); S.profile = { data: S.data, r }; }
  } catch (e) { status.textContent = "cannot measure: " + e.message; return; }
  if (!box.isConnected) return;
  status.textContent = `${r.rules.length} rules, measured in ${fmt(r.seconds)}`;
  const t = el("table", { class: "rel prof" }, box);
  const h = el("tr", {}, t);
  for (const x of ["line", "rule", "tuples", "only it", ""]) el("th", { text: x }, h);
  const max = Math.max(1, ...r.rules.map((x) => x.tuples || 0));
  const notes = new Map();
  for (const x of r.rules) {
    const tr = el("tr", {}, t);
    tr.onclick = () => flashLine(x.line);
    el("td", { class: "ln", text: x.line || "" }, tr);
    el("td", { class: "rt", text: x.rule }, tr);
    if (x.error || x.skipped) {
      el("td", { colspan: 3, class: "dimmed", text: x.skipped ? "not measured (time)" : "not measured: " + x.error }, tr);
      continue;
    }
    el("td", { class: "num", text: x.tuples.toLocaleString() }, tr);
    el("td", { class: "num", text: x.only.toLocaleString() }, tr);
    const flag = el("td", { class: "bar" }, tr);
    el("span", { class: "b", style: `width:${Math.max(x.tuples ? 2 : 0, 120 * x.tuples / max)}px` }, flag);
    let note = `${x.tuples} tuple${x.tuples === 1 ? "" : "s"}`;
    if (x.tuples === 0) { el("span", { class: "flag bad", text: "never fires" }, flag); tr.classList.add("dead"); note = "never fires"; }
    else if (x.only === 0) { el("span", { class: "flag", text: "adds nothing new" }, flag); note += ", none only here"; }
    if (x.line) notes.set(x.line, { note, cls: x.tuples === 0 ? "mk-dead" : "" });
  }
  mark("prof", notes);
}

// ------------------------------------------------------------------ why · why not
// S.why: what is asked - {goal} (a query: its answers and proofs), {pred, row} or {atom} (a
// tuple's proof), {whynot: atom} - with a trail back to what led here
function openWhy(target) {
  S.why = { target, trail: [] };
  selectTool("why");
}
async function whyView() {
  const view = $("view");
  view.innerHTML = "";
  view.classList.add("scroll");
  const box = el("div", { class: "tool-page why" }, view);
  const bar = el("div", { class: "whybar" }, box);
  el("span", { class: "q", text: "?-" }, bar);
  const inp = el("input", { placeholder: "a goal - path(a, X) - or a tuple to explain", spellcheck: "false" }, bar);
  const go = el("button", { text: "why" }, bar);
  const no = el("button", { text: "why not", title: "for a tuple (or a pattern with _) that is not derived" }, bar);
  if (!S.why) S.why = { target: S.lastGoal ? { goal: S.lastGoal } : null, trail: [] };
  const t = S.why.target;
  inp.value = t ? (t.goal || t.atom || t.whynot || (t.pred ? `${t.pred.split("/")[0]}(${t.row.map(vtext).join(", ")})` : "")) : "";
  go.onclick = () => { S.why = { target: { goal: inp.value.trim().replace(/\.$/, "") }, trail: [] }; whyView(); };
  no.onclick = () => { S.why = { target: { whynot: inp.value.trim().replace(/\.$/, "") }, trail: [] }; whyView(); };
  inp.onkeydown = (e) => { if (e.key === "Enter") go.click(); };
  if (S.why.trail.length) {
    const tr = el("div", { class: "trail" }, box);
    S.why.trail.forEach((x, i) => {
      const a = el("button", { text: "← " + (x.goal || x.atom || x.whynot || "") }, tr);
      a.onclick = () => { S.why = { target: x, trail: S.why.trail.slice(0, i) }; whyView(); };
    });
  }
  const out = el("div", {}, box);
  if (!t) {
    el("p", { class: "lead", text: "Ask a query (below the source, or here): its answers, each with the rules and " +
      "facts that derive it. Or click a row of a relation (the relations tab, the program map) for its proof." }, out);
    return;
  }
  el("p", { class: "hint", text: "explaining…" }, out);
  try {
    if (t.goal) {
      const cached = S.explained && S.explained.goal === t.goal && S.explained.data === S.data ? S.explained.r : null;
      const r = cached || await api("/api/explain", req({ goal: t.goal }));
      S.explained = { goal: t.goal, r, data: S.data };
      out.innerHTML = "";
      queryAnswers(out, r);
    } else if (t.whynot) {
      const r = await api("/api/whynot", req({ atom: t.whynot }));
      out.innerHTML = "";
      whyNotEl(out, r);
    } else {
      const r = await api("/api/why", req(t.atom ? { atom: t.atom } : { pred: t.pred, row: t.row }));
      out.innerHTML = "";
      proofCard(out, r, "why");
      usedOf(r);
    }
  } catch (e) { out.innerHTML = ""; el("p", { class: "err", text: e.message }, out); }
}
function follow(target) {   // (a step deeper: the trail keeps the way back)
  S.why.trail.push(S.why.target);
  S.why.target = target;
  whyView();
}
function usedOf(proof) {   // the lines a proof uses, marked
  const m = new Map();
  const walk = (n) => { if (n.line && n.kind !== "test") m.set(n.line, { note: "used" }); (n.children || []).forEach(walk); };
  walk(proof);
  mark("used", m);
}
function queryAnswers(out, r) {
  const h = el("div", { class: "qhead" }, out);
  el("span", { text: r.count ? `${r.count} answer${r.count === 1 ? "" : "s"}` : "no answers" }, h);
  const lines = Object.keys(r.used || {});
  if (lines.length) {
    el("span", { class: "dimmed", text: " · rules used:" }, h);
    for (const l of lines) { const b = el("button", { class: "lnk", text: `line ${l} ×${r.used[l]}` }, h); b.onclick = () => flashLine(+l); }
  }
  mark("used", new Map(lines.map((l) => [+l, { note: `used ×${r.used[l]}` }])));
  if (!r.count) { if (r.why_not) whyNotEl(out, r.why_not); return; }
  const wrap = el("div", { class: "split2" }, out);
  const list = el("div", { class: "alist2" }, wrap);
  const pane = el("div", { class: "pane" }, wrap);
  const pick = (a, b) => {
    for (const x of list.children) x.classList.remove("on");
    b.classList.add("on");
    pane.innerHTML = "";
    proofCard(pane, a.proof, r.names.length ? r.names.map((n, k) => `${n} = ${vtext(a.row[k])}`).join(", ") : "true");
  };
  r.answers.forEach((a, i) => {
    const b = el("button", { class: "ans", text: r.names.length ? r.names.map((n, k) => `${n} = ${vtext(a.row[k])}`).join(", ") : "true" }, list);
    b.onclick = () => pick(a, b);
    if (i === 0) pick(a, b);
  });
  if (r.count > r.answers.length) el("div", { class: "hint", text: `… the first ${r.answers.length} of ${r.count} explained` }, list);
}
const KIND = { fact: "fact", given: "given", not: "not derivable", test: "", aggregate: "", more: "", cut: "cut short", absent: "not in the model", rule: "", query: "" };
function proofCard(out, proof, caption) {
  const card = el("div", { class: "proof" }, out);
  if (caption) el("div", { class: "cap", text: caption }, card);
  if (proof.kind === "absent") {
    el("p", { text: `${proof.atom} is not in the model.` }, card);
    const b = el("button", { text: `why not ${proof.atom}?` }, card);
    b.onclick = () => follow({ whynot: proof.atom });
    return;
  }
  if (proof.rule) {   // the rule at the root, with its bindings: the first thing to check
    const rb = el("div", { class: "rulebox" }, card);
    if (proof.line) { const b = el("button", { class: "lnk", text: `line ${proof.line}` }, rb); b.onclick = () => flashLine(proof.line); }
    el("code", { text: proof.kind === "query" ? "?- " + proof.atom : proof.rule }, rb);
    const bs = Object.entries(proof.bind || {});
    if (bs.length) {
      const ex = el("div", { class: "exs" }, rb);
      for (const [k, v] of bs) el("span", { class: "chip", text: `${k} = ${v}` }, ex);
    }
    if (proof.line) scrollToLine(proof.line);
  }
  const ul = el("ul", { class: "ptree" }, card);
  ul.appendChild(proofEl(proof, 0));
}
function proofEl(n, depth) {
  const li = el("li", { class: "k-" + n.kind });
  const row = el("div", { class: "pr" }, li);
  const kids = n.children || [];
  const caret = el("span", { class: "caret", text: kids.length ? "▾" : "·" }, row);
  el("span", { class: "pa", text: shown(n.atom) }, row);
  if (KIND[n.kind]) el("span", { class: "kb", text: KIND[n.kind] }, row);
  if (n.note) el("span", { class: "kb", text: n.note }, row);
  if (n.line) { const b = el("button", { class: "lnk", text: `line ${n.line}` }, row); b.onclick = (e) => { e.stopPropagation(); flashLine(n.line); }; }
  if (n.kind === "not" && n.pattern) {
    const b = el("button", { class: "lnk", text: "why not?" }, row);
    b.onclick = (e) => { e.stopPropagation(); follow({ whynot: n.pattern.text }); };
  }
  if (n.rule) {
    const bind = n.bind && Object.keys(n.bind).length ? "\n" + Object.entries(n.bind).map(([k, v]) => `${k} = ${v}`).join(", ") : "";
    row.title = n.rule + bind;
  }
  row.onmouseenter = () => { if (n.line) mark("sel", [n.line]); };
  if (kids.length) {
    const ul = el("ul", {}, li);
    for (const k of kids) ul.appendChild(proofEl(k, depth + 1));
    if (depth >= 7) { ul.hidden = true; caret.textContent = "▸"; }
    caret.onclick = () => { ul.hidden = !ul.hidden; caret.textContent = ul.hidden ? "▸" : "▾"; };
    caret.style.cursor = "pointer";
  }
  return li;
}
// a rule's funnel: literal by literal, the bindings that get past it, and those it drops - each
// with the question that explains why (why not the atom it needed; why its negated atom holds)
function funnel(c, steps) {
  const f = el("div", { class: "funnel" }, c);
  const top = Math.max(1, ...steps.map((s) => s.count || 0), ...steps.map((s) => s.before || 0));
  for (const st of steps) {
    const row = el("div", { class: "fstep" + (st.count === 0 ? " zero" : "") }, f);
    el("code", { class: "flit", text: st.literal }, row);
    const bar = el("span", { class: "fbar" }, row);
    if (st.count === null) { el("span", { class: "dimmed", text: "(checked with the next literal)" }, bar); continue; }
    el("span", { class: "fb", style: `width:${Math.max(st.count ? 3 : 0, 120 * st.count / top)}px` }, bar);
    el("span", { class: "fn", text: `${st.count} binding${st.count === 1 ? "" : "s"}` + (st.dropped && st.dropped.length ? `, ${st.dropped.length + (st.more || 0)} dropped` : "") }, bar);
    if (st.dropped && st.dropped.length) {
      const d = el("div", { class: "drops" }, f);
      for (const x of st.dropped) {
        const q = x.why ? { atom: x.why } : x.whynot ? { whynot: x.whynot } : null;
        const b = el("button", { class: "drop", title: Object.entries(x.bind).map(([k, v]) => `${k} = ${v}`).join(", "),
                                 text: x.why ? `why ${x.why}?` : x.whynot ? `why not ${x.whynot}?` : x.instance }, d);
        if (q) b.onclick = () => follow(q); else b.disabled = true;
      }
      if (st.more) el("span", { class: "dimmed", text: `… ${st.more} more` }, d);
    }
  }
}
function whyNotEl(out, r) {
  const card = el("div", { class: "whynot" }, out);
  const h = el("h3", {}, card);
  h.append("why not ");
  el("code", { text: r.atom }, h);
  el("span", { text: "?" }, h);
  if (r.holds) {
    el("p", { text: "It holds." }, card);
    const b = el("button", { text: "why?" }, card);
    b.onclick = () => follow({ atom: r.atom });
    return;
  }
  if (r.note) el("p", { class: "lead", text: r.note + "." }, card);
  if (r.facts) el("p", { class: "dimmed", text: `It has ${r.facts.count} fact${r.facts.count === 1 ? "" : "s"} (line${r.facts.lines.length > 1 ? "s" : ""} ${r.facts.lines.join(", ")}), but not this one.` }, card);
  const marks = new Map();
  for (const x of r.rules) {
    const c = el("div", { class: "wrule" }, card);
    const top = el("div", { class: "wtop" }, c);
    if (x.line) { const b = el("button", { class: "lnk", text: `line ${x.line}` }, top); b.onclick = () => flashLine(x.line); marks.set(x.line, { note: "no solution here", cls: "mk-dead" }); }
    el("code", { class: "rt", text: x.rule }, top);
    if (x.fails !== undefined && x.fails !== null && x.fails < 0) { el("p", { class: "dimmed", text: x.reason }, c); continue; }
    if (x.steps && x.steps.length) funnel(c, x.steps);
    if (x.fails === undefined || x.fails === null) { el("p", { class: "dimmed", text: x.reason }, c); continue; }
    const p = el("p", {}, c);
    p.append(x.fails === 0 ? "Its first literal fails: " : `It gets as far as literal ${x.fails}, then `);
    el("code", { class: "fail", text: x.instance }, p);
    p.append(` - ${x.reason}.`);
    if (x.examples && x.examples.length) {
      const ex = el("div", { class: "exs" }, c);
      el("span", { class: "dimmed", text: "with, e.g.," }, ex);
      for (const b of x.examples) el("span", { class: "chip", text: Object.entries(b).map(([k, v]) => `${k} = ${v}`).join(", ") }, ex);
    }
    if (x.pattern) {
      const b = el("button", { text: `why not ${x.pattern.text}?` }, c);
      b.onclick = () => follow({ whynot: x.pattern.text });
    }
    if (x.holds_pattern) {
      const b = el("button", { text: `why ${x.holds_pattern.text}?` }, c);
      b.onclick = () => follow({ atom: x.holds_pattern.text });
    }
  }
  mark("used", marks);
  if (marks.size) scrollToLine(Math.min(...marks.keys()));
}

// ------------------------------------------------------------------ changes
function noteChanges(d) {
  // what a new evaluation of the program shown changed, relation by relation
  const prev = S.prev[d.name];
  if (!d.error) S.prev[d.name] = d;
  if (!prev || prev === d || d.error || prev.error) { if (!prev) S.diff = null; return; }
  const rels = [];
  let added = 0, removed = 0;
  const byName = new Map(prev.relations.map((r) => [r.name, r]));
  const names = new Set([...prev.relations.map((r) => r.name), ...d.relations.map((r) => r.name)]);
  for (const n of names) {
    const a = byName.get(n), b = d.relations.find((r) => r.name === n);
    const ka = new Map((a ? a.rows : []).map((row) => [JSON.stringify(row), row]));
    const kb = new Map((b ? b.rows : []).map((row) => [JSON.stringify(row), row]));
    const plus = [...kb.keys()].filter((k) => !ka.has(k)).map((k) => kb.get(k));
    const minus = [...ka.keys()].filter((k) => !kb.has(k)).map((k) => ka.get(k));
    const partial = (a && a.rows.length < a.count) || (b && b.rows.length < b.count);
    const ca = a ? a.count : 0, cb = b ? b.count : 0;
    if (!plus.length && !minus.length && ca === cb) continue;
    rels.push({ name: n, plus, minus, before: ca, after: cb, partial, gone: !b, fresh: !a });
    added += plus.length; removed += minus.length;
  }
  S.diff = { name: d.name, rels, added, removed };
}
function diffView() {
  const view = $("view");
  view.classList.add("scroll");
  const box = el("div", { class: "tool-page" }, view);
  el("h2", { text: "What the last run changed" }, box);
  el("p", { class: "lead", text: "Each relation's tuples gained (+) and lost (−) against the run before it. Click a gained tuple for its proof." }, box);
  for (const r of S.diff.rels) {
    const h = el("h3", { text: r.name }, box);
    el("span", { text: `${r.before} → ${r.after} rows${r.fresh ? " (new)" : r.gone ? " (gone)" : ""}${r.partial ? " (large: only the rows sent compared)" : ""}` }, h);
    const t = el("table", { class: "rel diff" }, box);
    for (const row of r.plus.slice(0, 60)) {
      const tr = el("tr", { class: "plus", title: "why?" }, t);
      el("td", { class: "sg", text: "+" }, tr);
      row.forEach((x) => el("td", { text: vtext(x) }, tr));
      tr.onclick = () => openWhy({ pred: r.name, row });
    }
    for (const row of r.minus.slice(0, 60)) {
      const tr = el("tr", { class: "minus", title: "why not, now?" }, t);
      el("td", { class: "sg", text: "−" }, tr);
      row.forEach((x) => el("td", { text: vtext(x) }, tr));
      tr.onclick = () => openWhy({ whynot: `${r.name.split("/")[0]}(${row.map(vtext).join(", ")})` });
    }
    const more = r.plus.length + r.minus.length - Math.min(60, r.plus.length) - Math.min(60, r.minus.length);
    if (more > 0) el("div", { class: "more", text: `… ${more} more` }, box);
  }
}

// ------------------------------------------------------------------ + view: a picture, written into the source
const BUILD = {
  graph: { tip: "the first two columns as edges between nodes", cols: [] },
  grid: { tip: "a cell per row at (x, y), coloured by a value; t: a slider", cols: ["x", "y", "value?", "t?"] },
  chart: { tip: "a line per key: y over x", cols: ["x", "y", "key?"] },
  histogram: { tip: "how often each value of a column occurs", cols: ["col"] },
  tree: { tip: "a term column drawn as a tree", cols: ["col?"] },
  table: { tip: "the rows", cols: [] },
};
function buildView() {
  const view = $("view");
  view.classList.add("scroll");
  const box = el("div", { class: "tool-page" }, view);
  el("h2", { text: "A new picture" }, box);
  el("p", { class: "lead", text: "Choose a kind and a relation, and which columns go where. Add writes it into the source " +
    "as a %! view line and runs the program: the picture is then a tab of its own, and the source says what it shows." }, box);
  const rels = S.data.relations.filter((r) => r.count > 0);
  if (!rels.length) { el("p", { class: "hint", text: "no relation has rows yet" }, box); return; }
  const form = el("div", { class: "form" }, box);
  const row = (label) => { const r = el("label", {}, form); el("span", { text: label }, r); return r; };
  const kind = el("select", {}, row("kind"));
  for (const k of Object.keys(BUILD)) el("option", { value: k, text: k }, kind);
  const relSel = el("select", {}, row("relation"));
  for (const r of rels) el("option", { value: r.name, text: `${r.name}/${r.arity} (${r.count} rows)` }, relSel);
  const colsBox = el("div", { class: "cols" }, form);
  const tip = el("p", { class: "hint" }, form);
  const preview = el("code", { class: "preview" }, form);
  const add = el("button", { class: "primary", text: "Add to the program" }, form);
  const pick = {};
  function cols() {
    colsBox.innerHTML = "";
    const r = rel(relSel.value), spec = BUILD[kind.value];
    tip.textContent = spec.tip;
    for (const c of spec.cols) {
      const opt = c.endsWith("?"), name = c.replace("?", "");
      const s = el("select", {}, (() => { const l = el("label", {}, colsBox); el("span", { text: name + (opt ? " (optional)" : "") }, l); return l; })());
      if (opt) el("option", { value: "", text: "-" }, s);
      r.types.forEach((ty, i) => el("option", { value: i + 1, text: `${i + 1}: ${colName(r, i)} (${ty})` }, s));
      // sensible starting choices: x, y the first numeric columns, value the last, key a symbol
      const nums = r.types.map((ty, i) => ty === "int" || ty === "float" ? i + 1 : 0).filter(Boolean);
      const guess = { x: nums[0] || 1, y: nums[1] || 2, value: opt ? "" : r.arity, col: r.arity, t: "", key: "" }[name];
      if (guess !== undefined && [...s.options].some((o) => o.value === String(guess))) s.value = String(guess);
      if (name === "value" && r.arity >= 3) s.value = String(r.arity);
      pick[name] = s;
      s.onchange = text;
    }
    for (const k of Object.keys(pick)) if (!spec.cols.some((c) => c.replace("?", "") === k)) delete pick[k];
    text();
  }
  function line() {
    const parts = ["%! view", kind.value, relSel.value.split("/")[0]];
    for (const [k, s] of Object.entries(pick)) if (s.value) parts.push(`${k}=${s.value}`);
    return parts.join(" ");
  }
  function text() { preview.textContent = line(); }
  kind.onchange = cols; relSel.onchange = cols;
  cols();
  add.onclick = () => {
    const l = line(), lines = src.value.split("\n");
    let at = 0;   // (after the leading comments and any other %! lines)
    while (at < lines.length && /^\s*%/.test(lines[at])) at++;
    lines.splice(at, 0, l);
    setSource(lines.join("\n"), true);
    S.viewName[S.name] = `${kind.value}: ${relSel.value.split("/")[0]}`;
    run();
  };
}
