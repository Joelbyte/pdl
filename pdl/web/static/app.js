// pdl web - the page: a program's model as pictures beside its source.
// The server (pdl/web/server.py) evaluates a program and says which views suit it
// (pdl/web/views.py); this draws them, keeps the source editor, answers the queries, and
// follows the file (server-sent events): a change on disk evaluates and redraws the page.
"use strict";

const $ = (id) => document.getElementById(id);
const SVGNS = "http://www.w3.org/2000/svg";
// the colours: theme.css's, through vec.js (the phosphor first, then hues that stay apart from it)
const TH = vec.theme().tones;
const PALETTE = vec.theme().series;
const C = { text: TH.text, soft: TH.soft, dim: TH.muted, faint: TH.faint, line: TH.ghost, line2: TH.faint,
            bg: TH.bg, node: "#000000", edge: TH.mid, cell: TH.ghost, glow: TH.line, hi: TH.hi, pale: TH.hot };
const S = { programs: [], name: null, data: null, view: 0, dirty: false, file: "prog", vw: null, progText: null, hits: null, hitPairs: null, version: 0,
            redraw: null, layout: {}, viewName: {}, device: {}, stage: {},
            marks: {}, prev: {}, diff: null, lastGoal: null };   // (marks, prev, diff: debug.js)
const dev = () => S.device[S.name] || null;   // (the device chosen on the page for this program)

// ------------------------------------------------------------------ values
function vtext(v) {
  if (v === null || v === undefined) return "";
  if (typeof v === "number") return String(v);
  if (typeof v === "string") return /^[a-z][A-Za-z0-9_]*$/.test(v) ? v : JSON.stringify(v);
  if ("f" in v) return Number.isInteger(v.f) && Math.abs(v.f) < 1e15 ? v.f.toFixed(1) : String(+v.f.toPrecision(7));
  if ("l" in v) return "[" + v.l.map(vtext).join(",") + (v.tail ? "|" + vtext(v.tail) : "") + "]";
  if ("t" in v) return v.t + "(" + v.a.map(vtext).join(",") + ")";
  return String(v);
}
const key = (v) => typeof v === "object" ? JSON.stringify(v) : (typeof v) + ":" + v;
const num = (v) => typeof v === "number" ? v : (v && typeof v === "object" && "f" in v ? v.f : NaN);
function rel(name) { return S.data.relations.find((r) => r.name === name); }
const colName = (r, c) => (r.columns && r.columns[c]) || `column ${c + 1}`;
function el(tag, attrs = {}, parent = null, ns = null) {
  const e = ns ? document.createElementNS(ns, tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") e.textContent = v; else if (k === "html") e.innerHTML = v; else e.setAttribute(k, v);
  }
  if (parent) parent.appendChild(e);
  return e;
}
const svgEl = (tag, attrs, parent) => el(tag, attrs, parent, SVGNS);
function esc(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }

// ------------------------------------------------------------------ server
// (pdl.js's call: the server's API, or in the static site pdl running in this browser)
async function api(path, body) {
  const [p, qs] = path.split("?");
  return pdl.call(body ? "POST" : "GET", p, Object.fromEntries(new URLSearchParams(qs || "")), body || {});
}
pdl.onstatus = (msg) => {   // (the static site: loading pdl into the browser takes a moment)
  const b = $("banner");
  if (!b) return;
  b.hidden = !msg;
  b.textContent = msg ? msg + " (the first time: pdl is loading into your browser)" : "";
};

async function loadPrograms() {
  const j = await api("/api/programs");
  S.programs = j.programs;
  S.version = j.version;
  const nav = $("programs");
  nav.innerHTML = "";
  let group = null;
  for (const p of S.programs) {
    if (p.group && p.group !== group) { group = p.group; el("div", { class: "group", text: group }, nav); }
    const base = p.name.split("/").pop();
    const m = base.match(/^(\d+)_?(.*)\.\w+$/);
    const a = el("a", { href: "#" + p.name, title: p.title }, nav);
    a.innerHTML = m ? `<b>${m[1]}</b>${esc(p.title.replace(/^\d+\s*[-–]\s*/, ""))}`
                    : `<b>${esc(base.replace(/\.lp$/, ""))}</b>${esc(p.title.slice(0, 60))}`;
    a.onclick = (ev) => { ev.preventDefault(); openProgram(p.name); };
    const next = S.programs[S.programs.indexOf(p) + 1];
    if (p.group === "playground" && (!next || next.group !== "playground") && !pdl.static) {
      const n = el("a", { href: "#", class: "new", title: "a new program in the playground (untitled-N.lp)" }, nav);
      n.innerHTML = "<b>+</b>new program";
      n.onclick = async (ev) => {
        ev.preventDefault();
        try { const r = await api("/api/new", { group: "playground" }); await loadPrograms(); openProgram(r.name); }
        catch (e) { alert("cannot make a new program: " + e.message); }
      };
    }
  }
  const pick = $("pick");   // (narrow windows: a menu instead of the list)
  pick.innerHTML = "";
  for (const p of S.programs) el("option", { value: p.name, text: p.name }, pick);
  pick.onchange = () => openProgram(pick.value);
  markCurrent();
}
function markCurrent() {
  for (const a of $("programs").children) a.classList.toggle("on", a.getAttribute("href") === "#" + S.name);
  if (S.name) $("pick").value = S.name;
}

async function openProgram(name, source = null, keepView = false) {
  if (name !== S.name && (S.dirty || (S.vw && S.vw.text !== S.vw.saved) || sideEdited()) && !confirm("Discard the edits?")) return;
  const same = name === S.name;
  if (!same) { S.file = "prog"; S.vw = null; S.side = null; S.extra = null; S.progText = null; }
  S.name = name;
  history.replaceState(null, "", "#" + name);
  markCurrent();
  $("title").textContent = "evaluating " + name + " …";
  if (!same) { clearView(); el("div", { class: "note", text: "evaluating " + name + " …" }, $("view")); }
  try {
    const d = source === null ? await api("/api/program?name=" + encodeURIComponent(name) + (dev() ? "&device=" + dev() : ""))
                              : await api("/api/run", { name, source, device: dev() });
    show(d, same && keepView, source !== null);
  } catch (e) {
    $("title").textContent = name + ": " + e.message;
  }
}

function show(d, keepView, edited) {
  noteChanges(d);   // (debug.js: what this run changed, against the last one of this program)
  S.data = d;
  S.hits = S.hitPairs = null;
  S.marks = {};
  $("title").textContent = d.title;
  if (!edited) { if (S.file !== "prog") { S.progText = d.source; S.dirty = false; } else setSource(d.source, false); }
  files(d);
  const ev = d.eval_seconds !== undefined ? `, model ${fmt(d.eval_seconds)}` : "";
  const nrows = d.relations.reduce((a, r) => a + r.count, 0);
  $("stats").textContent = `${d.relations.length} relations, ${nrows.toLocaleString()} rows${ev}`;
  const ds = $("device");
  ds.innerHTML = "";
  for (const x of d.devices || [d.device]) el("option", { value: x, text: "on " + x }, ds);
  ds.value = d.device;
  ds.onchange = () => { S.device[d.name] = ds.value; openProgram(d.name, S.dirty ? progText() : null, true); };
  const err = $("error");
  if (d.error) { err.hidden = false; err.textContent = d.error.message; } else err.hidden = true;
  S.marks.warn = new Map((d.warnings || []).map((w) => [w.line, { note: w.message }]));
  highlight();
  queries(d.queries);
  $("answer").textContent = d.note ? "% " + d.note : "";
  // views: keep the one shown (by title) if it is still there
  const want = keepView ? S.viewName[d.name] : null;
  const all = allViews();
  let i = all.findIndex((v) => v.title === want);
  if (i < 0 && d.name.startsWith("playground/") && !d.views.some((v) => v.hinted))
    i = all.findIndex((v) => v.kind === "map");   // (the playground: the program's map first)
  if (i < 0) i = 0;
  tabs(i);
}
const fmt = (s) => s < 1 ? (s * 1000).toFixed(0) + " ms" : s.toFixed(2) + " s";

// ------------------------------------------------------------------ the editor
const src = $("src"), hl = $("hl");
function setSource(text, dirty) {
  src.value = text;
  setDirty(dirty);
  highlight();
}
function setDirty(d) { S.dirty = d; $("dirty").hidden = !d; }
src.addEventListener("input", () => {
  if (S.file !== "prog") { const f = doc(S.file); f.text = src.value; $("dirty").hidden = f.text === f.saved; files(S.data); }
  else setDirty(src.value !== S.data.source);
  highlight();
});
const progText = () => S.file !== "prog" ? S.progText : src.value;   // (the program's text, the view shown or not)

// ---- the files: the program and, when its page is a view (%! app NAME.view), the view's
// rules, and the files of the programs it runs beside (:- program(Name, 'file.lp', ...)) and
// what they include - a tab each over the editor; Run, Save and Revert act on the one shown
// (a file beside: Save, and the page loads it again)
const doc = (k) => k === "view" ? S.vw : S.side && S.side.docs[k.slice(5)];
const dirOf = (n) => n.includes("/") ? n.slice(0, n.lastIndexOf("/") + 1) : "";   // ("games/vaults/vaults.lp" -> "games/vaults/")
function joinPath(dir, rel) {   // (an example's file named from another's: "../fire/terrain.lp")
  const out = [];
  for (const p of (dir + rel).split("/")) { if (p === "..") out.pop(); else if (p && p !== ".") out.push(p); }
  return out.join("/");
}
const sideOpen = () => { if (!S.side) S.side = { names: [], docs: {} }; return S.side; };
const sideEdited = () => !!S.side && Object.values(S.side.docs).some((f) => f.text !== f.saved);
function sideDoc(n, then, show) {   // (a file of the example, or of a program beside: loaded as a tab)
  const side = sideOpen();
  if (n === S.data.name || side.names.includes(n)) { if (show) showFile("side:" + n); return; }
  side.names.push(n);
  side.docs[n] = { saved: null, text: null };
  api("/api/view?name=" + encodeURIComponent(n)).then((r) => {
    const d = S.side && S.side.docs[n];
    if (!d) return;
    d.saved = r.source; if (d.text === null) d.text = r.source;
    d.truncated = !!r.truncated; d.size = r.size;
    if (then) then(r.source);
    files(S.data);
    if (show) showFile("side:" + n);
  }).catch(() => { if (S.side) { S.side.names = S.side.names.filter((x) => x !== n); files(S.data); } });
}
function sideFiles(vn, viewText) {   // (the programs the view runs beside: a tab each; what they include, in the files menu)
  for (const m of viewText.matchAll(/^:-\s*program\(\s*\w+\s*,\s*'([^']+)'/gm))
    if (/\.lp$/.test(m[1])) sideDoc(joinPath(dirOf(vn), m[1]), null);
}
function exampleFiles(d) {   // (the example's other files - its helpers and notes: the files menu)
  if (S.extra && S.extra.name === d.name) return;
  S.extra = { name: d.name, files: [] };
  api("/api/files?name=" + encodeURIComponent(d.name)).then((r) => {
    if (S.extra && S.extra.name === r.name) { S.extra.files = r.files; files(S.data); }
  }).catch(() => {});
}
function viewName(d) {
  const a = d && (d.views || []).find((v) => v.kind === "app" && /\.view$/.test(v.params.src));
  return a ? joinPath(dirOf(d.name), a.params.src) : null;
}
function filesMenu(box, shown) {   // (the rest of the example's files: one menu, a tab when chosen)
  const rest = (S.extra && S.extra.files || []).filter((f) => !shown.has(f.name));
  if (!rest.length) return;
  const sel = el("select", { class: "fmenu", title: "the example's other files: its helpers and notes (a tab when chosen)" }, box);
  el("option", { value: "", text: `files (${rest.length}) ▾` }, sel);
  const dir = dirOf(S.data.name);
  for (const f of rest) {
    const big = f.size > 1500000 ? ` (${Math.round(f.size / 1048576)} MB, first lines)` : "";
    el("option", { value: f.name, text: (f.name.startsWith(dir) ? f.name.slice(dir.length) : f.name) + big }, sel);
  }
  sel.onchange = () => { if (sel.value) sideDoc(sel.value, null, true); };
}
function files(d) {
  const box = $("fname"), vn = viewName(d);
  box.innerHTML = "";
  exampleFiles(d);
  if (!vn && !(S.side && S.side.names.length)) {
    el("span", { class: "ftab on", text: d.name.split("/").pop(), title: d.name }, box);
    filesMenu(box, new Set([d.name]));
    if (S.file !== "prog") showFile("prog");
    return;
  }
  if (vn && (!S.vw || S.vw.name !== vn)) {
    S.vw = { name: vn, saved: null, text: null };
    api("/api/view?name=" + encodeURIComponent(vn)).then((r) => { if (S.vw && S.vw.name === vn) { S.vw.saved = r.source; if (S.vw.text === null) S.vw.text = r.source; sideFiles(vn, r.source); } })
      .catch((e) => { if (S.vw) S.vw.saved = S.vw.text = "% " + e.message; });
  }
  const side = S.side ? S.side.names.filter((n) => S.side.docs[n].text !== null)
    .map((n) => ["side:" + n, n.split("/").pop(), S.side.docs[n].text !== S.side.docs[n].saved]) : [];
  const own = vn ? [["view", vn.split("/").pop(), S.vw.text !== S.vw.saved]] : [];
  const menuAt = 1 + own.length;   // (the files menu after the program and its page: always in sight)
  [["prog", d.name.split("/").pop(), S.dirty], ...own, ...side].forEach(([k, label, edited], i) => {
    if (i === menuAt) filesMenu(box, new Set([d.name, vn, ...(S.side ? S.side.names : [])]));
    const b = el("button", { class: "ftab" + (S.file === k ? " on" : "") + (k.startsWith("side:") ? " side" : ""), text: label + (edited ? " •" : ""),
      title: k === "prog" ? "the program's rules" : k === "view" ? "its page's rules (a view: what is shown, how a touch changes it)"
        : "a file of a program the page runs beside it (Save: the page loads it again)" }, box);
    b.onclick = () => showFile(k);
  });
  if (1 + own.length + side.length <= menuAt) filesMenu(box, new Set([d.name, vn, ...(S.side ? S.side.names : [])]));
}
function showFile(k) {
  if (k === S.file || (k !== "prog" && (!doc(k) || doc(k).text === null))) return;
  if (k !== "prog") {
    if (S.file === "prog") S.progText = src.value;
    S.file = k; src.value = doc(k).text; $("dirty").hidden = doc(k).text === doc(k).saved;
  } else { S.file = "prog"; src.value = S.progText; S.progText = null; setDirty(src.value !== S.data.source); }
  $("run").disabled = k.startsWith("side:");   // (a file beside runs as the page runs it: Save)
  const ro = k !== "prog" && !!(doc(k) && doc(k).truncated);   // (generated data, shown in part: not saved from here)
  src.readOnly = ro; $("save").disabled = ro;
  src.scrollTop = 0;
  highlight(); files(S.data);
}
const ownPage = (v) => !!S.vw && joinPath(dirOf(S.data.name), v.params.src) === S.vw.name;   // (the page whose rules the view tab holds)
function toPage(type, source) {   // (the page shown: the program's or the view's rules, as edited)
  const f = $("view").querySelector("iframe.app");
  const views = allViews(), shown = views[S.view];
  if (f && (type !== "pdl-view" || (shown && shown.kind === "app" && ownPage(shown)))) f.contentWindow.postMessage({ type, source }, location.origin);
  else {   // (none shown, or another part's page (%! app lines, one a part): the view's own page)
    const own = views.findIndex((v) => v.kind === "app" && ownPage(v));
    const i = own >= 0 ? own : views.findIndex((v) => v.kind === "app");
    if (i >= 0) tabs(i);
  }
}
src.addEventListener("scroll", () => { hl.scrollTop = src.scrollTop; hl.scrollLeft = src.scrollLeft; });
src.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); run(); }
  if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); save(); }
  if (e.key === "Tab") { e.preventDefault(); document.execCommand("insertText", false, "    "); }
});
$("run").onclick = run;
$("save").onclick = save;
$("revert").onclick = () => {
  if (S.file.startsWith("side:")) { const f = doc(S.file); f.text = f.saved; src.value = f.saved; $("dirty").hidden = true; highlight(); files(S.data); return; }
  if (S.file === "view" && S.vw) { S.vw.text = S.vw.saved; src.value = S.vw.saved; $("dirty").hidden = true; highlight(); files(S.data); toPage("pdl-view", S.vw.saved); return; }
  if (S.data) { setSource(S.data.source, false); openProgram(S.name, null, true); }
};
function run() {
  if (S.file === "view") { toPage("pdl-view", src.value); return; }
  if (S.name) openProgram(S.name, src.value, true);
}
async function save() {
  if (!S.name) return;
  if (S.file.startsWith("side:")) {
    const n = S.file.slice(5), f = doc(S.file);
    await api("/api/view/save", { name: n, source: src.value });
    f.saved = src.value; $("dirty").hidden = true; files(S.data);
    toPage("pdl-reload", null);   // (the page starts its programs again, from the files)
    return;
  }
  if (S.file === "view") {
    await api("/api/view/save", { name: S.vw.name, source: src.value });
    S.vw.saved = src.value; $("dirty").hidden = true; files(S.data);
    toPage("pdl-view", src.value);   // (the page plays by the saved rules)
    return;
  }
  await api("/api/save", { name: S.name, source: src.value });
  setDirty(false);   // (the file's change event evaluates and redraws it)
}

// the layout: the source's width and the queries' height (splitters), text size, wrapping;
// remembered in this browser
const prefs = (() => { try { return JSON.parse(localStorage.getItem("pdl-layout") || "{}"); } catch (e) { return {}; } })();
function keepPrefs() { try { localStorage.setItem("pdl-layout", JSON.stringify(prefs)); } catch (e) { /* (private window) */ } }
function applyPrefs() {
  const main = document.querySelector("main"), side = $("side");
  if (prefs.side) main.style.setProperty("--side", prefs.side + "px"); else main.style.removeProperty("--side");
  if (prefs.queries) side.style.setProperty("--queries", prefs.queries + "px"); else side.style.removeProperty("--queries");
  $("editor").style.setProperty("--fs", (prefs.fs || 13) + "px");
  $("editor").classList.toggle("wrap", !!prefs.wrap);
  $("wrap").classList.toggle("on", !!prefs.wrap);
}
function splitter(bar, move) {   // drag a splitter: move(pointer event) sets the size
  bar.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    bar.setPointerCapture(e.pointerId);
    bar.classList.add("drag");
    document.body.classList.add("dragging");
    document.body.style.cursor = getComputedStyle(bar).cursor;
    const mv = (ev) => { move(ev); applyPrefs(); highlight(); };
    const up = () => {
      bar.removeEventListener("pointermove", mv); bar.removeEventListener("pointerup", up);
      bar.classList.remove("drag"); document.body.classList.remove("dragging"); document.body.style.cursor = "";
      keepPrefs();
      relayout();
    };
    bar.addEventListener("pointermove", mv);
    bar.addEventListener("pointerup", up);
  });
}
splitter($("vsplit"), (e) => {
  const r = document.querySelector("main").getBoundingClientRect();
  if (innerWidth <= 720) return;   // (a phone: the panes are stacked)
  prefs.side = Math.round(Math.min(r.width - 320, Math.max(280, r.right - e.clientX)));
});
splitter($("hsplit"), (e) => {
  const r = $("side").getBoundingClientRect();
  prefs.queries = Math.round(Math.min(r.height - 120, Math.max(90, r.bottom - e.clientY)));
});
$("vsplit").ondblclick = () => { delete prefs.side; keepPrefs(); applyPrefs(); relayout(); };
$("hsplit").ondblclick = () => { delete prefs.queries; keepPrefs(); applyPrefs(); };
$("smaller").onclick = () => { prefs.fs = Math.max(10, (prefs.fs || 13) - 1); keepPrefs(); applyPrefs(); highlight(); };
$("larger").onclick = () => { prefs.fs = Math.min(22, (prefs.fs || 13) + 1); keepPrefs(); applyPrefs(); highlight(); };
$("wrap").onclick = () => { prefs.wrap = !prefs.wrap; keepPrefs(); applyPrefs(); highlight(); };
applyPrefs();

const HL_LINES = 4000;   // (a large file - llm_weights.lp's 260,000 facts - is coloured to here, the rest plain)
function highlight() {
  const lines = src.value.split("\n");
  const prog = S.file === "prog";   // (the view's rules: no marks of the program's lines)
  const errLine = prog && S.data && S.data.error ? S.data.error.line : null;
  const qLine = prog ? S.qline || null : null;
  const marks = prog ? lineMarks() : new Map();   // (debug.js: rules used, chosen, measured)
  hl.innerHTML = lines.slice(0, HL_LINES).map((ln, i) => {
    const m = marks.get(i + 1);
    const cls = (i + 1 === errLine ? "errline" : i + 1 === qLine ? "qline" : "") + (m ? " " + m.cls : "");
    const note = m && m.note ? ` data-note="${esc(m.note)}"` : "";
    return `<div class="${cls}"${note}>${hlLine(ln) || " "}</div>`;
  }).join("") + (lines.length > HL_LINES ? `<div>${esc(lines.slice(HL_LINES).join("\n"))}</div>` : "");
  hl.scrollTop = src.scrollTop;
}
function hlLine(s) {
  const c = s.indexOf("%");
  let code = s, com = "";
  if (c >= 0 && !inString(s, c)) { code = s.slice(0, c); com = s.slice(c); }
  let out = "", m, head = /^[a-z]/.test(code);
  const re = /("(?:[^"\\]|\\.)*")|(:-|\\\+|\?-|=<|>=|<=|!=|==|\\=)|(#\w+)|(\b\d+(?:\.\d+)?\b)|(\b[A-Z_][A-Za-z0-9_]*\b)|(\b[a-z][A-Za-z0-9_]*\b)(\s*\()?|([^"A-Za-z0-9_#]+|.)/g;
  while ((m = re.exec(code))) {
    if (m[1]) out += `<span class="t-str">${esc(m[1])}</span>`;
    else if (m[2]) { out += `<span class="t-op">${esc(m[2])}</span>`; head = false; }
    else if (m[3]) out += `<span class="t-dir">${esc(m[3])}</span>`;
    else if (m[4]) out += `<span class="t-num">${m[4]}</span>`;
    else if (m[5]) out += `<span class="t-var">${m[5]}</span>`;
    else if (m[6]) {
      const w = m[6];
      const cls = /^(min|max|sum|count|not|mod|div)$/.test(w) ? "t-agg" : m[7] ? (head ? "t-head" : "t-pred") : "";
      out += cls ? `<span class="${cls}">${w}</span>` : w;
      if (m[7]) out += esc(m[7]);
      head = false;
    } else out += esc(m[8]);
  }
  if (com) {
    const cls = /^%!/.test(com) ? "t-hint" : /^% \?-/.test(com) ? "t-q" : "";
    out += `<span class="t-com">${cls ? `<span class="${cls}">${esc(com)}</span>` : esc(com)}</span>`;
  }
  return out;
}
function inString(s, i) { let q = false; for (let k = 0; k < i; k++) if (s[k] === '"' && s[k - 1] !== "\\") q = !q; return q; }

// ------------------------------------------------------------------ queries
function queries(qs) {
  const ul = $("qlist");
  ul.innerHTML = "";
  for (const q of qs) {
    const li = el("li", {}, ul);
    el("span", { class: "mark", text: "?-" }, li);
    el("span", { text: q.goal }, li);
    li.onclick = () => ask(q.goal, li, q);
  }
}
$("goal").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.target.value.trim()) ask(e.target.value.trim().replace(/^\?-\s*/, ""), null, null);
});
async function ask(goal, li, q) {
  S.lastGoal = goal;
  for (const x of $("qlist").children) x.classList.remove("on");
  if (li) li.classList.add("on");
  S.qline = q ? q.line : null;
  highlight();
  if (q) scrollToLine(q.line);
  $("answer").textContent = "?- " + goal + "\n…";
  try {
    const r = await api("/api/query", { name: S.name, source: S.dirty ? progText() : null, goal, device: dev() });
    const text = r.lines.join("\n");
    $("answer").textContent = "?- " + goal + "\n" + text;
    if (q && li) {   // (the answer written in the file under the query)
      const same = q.expected.length && q.expected.join("\n").replace(/\d+\.\d+ sec/g, "") === text.replace(/\d+\.\d+ sec/g, "");
      li.classList.toggle("ok", same); li.classList.toggle("bad", q.expected.length > 0 && !same);
      li.firstChild.textContent = same ? "✓" : q.expected.length ? "≠" : "?-";
    }
    // the answers' values light up in the picture
    S.hits = new Set(); S.hitPairs = new Set();
    for (const row of r.rows) {
      row.forEach((v) => S.hits.add(key(v)));
      if (row.length >= 2) S.hitPairs.add(key(row[0]) + "|" + key(row[1]));
    }
    for (const m of goal.matchAll(/\b([a-z][A-Za-z0-9_]*|\d+)\b(?!\s*\()/g)) S.hits.add(isNaN(m[1]) ? key(m[1]) : key(+m[1]));
    if (S.redraw) S.redraw();
    rulesUsed(goal);   // (debug.js: the rules that answer it, marked in the source)
  } catch (e) {
    $("answer").textContent = "?- " + goal + "\nERROR: " + e.message;
  }
}
function scrollToLine(n) {
  const lh = parseFloat(getComputedStyle(src).lineHeight);
  src.scrollTop = Math.max(0, (n - 4) * lh);
}

// ------------------------------------------------------------------ views
const allViews = () => S.data.views.concat(toolViews());   // (the tools: debug.js)
function tabs(active) {
  const t = $("tabs");
  t.innerHTML = "";
  allViews().forEach((v, i) => {
    const b = el("button", { text: v.title + (v.hinted ? " ✦" : ""), title: v.tip || (v.hinted ? "named in the source (%! view …)" : "inferred from the relations") }, t);
    if (v.tool) b.classList.add("tool");
    if (v.tool && i === S.data.views.length) b.classList.add("first");
    b.onclick = () => select(i);
  });
  if (allViews().length) select(Math.min(active, allViews().length - 1));
  else { clearView(); el("div", { class: "note", text: S.data.error ? "the program did not load" : "nothing to show" }, $("view")); }
}
function clearView() {
  $("view").innerHTML = ""; $("controls").innerHTML = "";
  for (const a of $("tabs").querySelectorAll("a.applink")) a.remove();
  for (const n of $("viewwrap").querySelectorAll(":scope > .note")) n.remove(); $("view").classList.remove("scroll", "app");
  S.redraw = S.play = null;
  if (S.anim) { cancelAnimationFrame(S.anim); S.anim = null; }
  if (S.timer) { clearInterval(S.timer); S.timer = null; }
}
function select(i) {
  S.view = i;
  [...$("tabs").children].forEach((b, k) => b.classList.toggle("on", k === i));
  const v = allViews()[i];
  S.viewName[S.data.name] = v.title;
  if (v.kind === "app" && keepApp(v)) { appLink(v); return; }
  clearView();
  const f = v.tool ? v.draw : { graph: graphView, grid: gridView, chart: chartView, histogram: histView, tree: treeView,
              region: regionView, table: tableView, app: appView, answers: answersView, hasse: hasseView }[v.kind] || tableView;
  try { f(v); } catch (e) { el("div", { class: "note", text: "cannot draw this view: " + e.message }, $("view")); console.error(e); }
  if (S.data.note) el("div", { class: "note", text: S.data.note }, $("viewwrap"));   // (outside the view: it may scroll)
}
function size() { const r = $("view").getBoundingClientRect(); return [Math.max(200, r.width), Math.max(200, r.height)]; }

// ---- app: the program's own page (%! app NAME.html: a game, a tool), playing by its rules.
// The page stays loaded across evaluations: new source (Run, or the file changed) is posted
// to it ({type: "pdl-source", source}), and it reloads its rules (pdl.js) keeping its state.
// (the page is named from the program's own directory - GROUP/NAME/ - as the static site keeps it)
const appUrl = (v) => "app/" + (S.name.includes("/") ? S.name.slice(0, S.name.lastIndexOf("/") + 1) : "") + v.params.src +
                      (v.params.src.endsWith(".view") ? ".html" : "") +   // (a view's page: pdl/view.py)
                      "?program=" + encodeURIComponent(S.name) + (dev() ? "&device=" + dev() : "");
function appView(v) {
  $("view").classList.add("app");
  const f = el("iframe", { class: "app", src: appUrl(v), title: v.title, allow: "fullscreen" }, $("view"));
  f.dataset.url = appUrl(v);
  f.dataset.source = S.data.source;
  f.addEventListener("load", () => {
    f.focus();
    if (S.vw && S.vw.text !== null && S.vw.text !== S.vw.saved && ownPage(v))   // (the view's rules as edited, not as saved)
      setTimeout(() => f.contentWindow.postMessage({ type: "pdl-view", source: S.vw.text }, location.origin), 300);
  });
  appLink(v);
}
function appLink(v) {   // (in the tab row: clear of the page)
  for (const a of $("tabs").querySelectorAll("a.applink")) a.remove();
  el("a", { href: appUrl(v), target: "_blank", class: "applink", text: "open in a window \u2197" }, $("tabs"));
}
function keepApp(v) {   // the same page already shown: give it the new source, do not reload it
  const f = $("view").querySelector("iframe.app");
  if (!f || f.dataset.url !== appUrl(v)) return false;
  const source = S.dirty ? progText() : S.data.source;
  if (source !== f.dataset.source) {
    f.dataset.source = source;
    f.contentWindow.postMessage({ type: "pdl-source", source }, location.origin);
  }
  return true;
}

// ---- graph: nodes from the edge relations' first two columns, a force layout
function graphView(v) {
  const p = v.params || {};
  const rels = (names) => (names || []).map(rel).filter(Boolean);
  const edgeRels = rels(p.edges || v.rels);
  const shown = new Set(p.shown && p.shown.length ? p.shown : edgeRels.slice(0, 1).map((r) => r.name));
  const nodeRels = rels(p.nodes), labelRels = rels(p.labels);
  const onNodes = new Set(nodeRels.slice(0, 1).map((r) => r.name));
  const nodes = new Map();
  const node = (v0) => { const k = key(v0); if (!nodes.has(k)) nodes.set(k, { k, v: v0, x: 0, y: 0, vx: 0, vy: 0 }); return nodes.get(k); };
  const edges = [];
  edgeRels.forEach((r) => r.rows.forEach((row) => {
    edges.push({ r: r.name, a: node(row[0]), b: node(row[1]), w: r.arity === 3 ? row[2] : null });
  }));
  if (nodes.size > 2500) throw new Error(`${nodes.size} nodes: too many to draw (see the relations tab)`);
  const N = [...nodes.values()];
  const [W, H] = size();
  // positions: kept from the last layout of this program (an edit keeps the picture still)
  const saved = S.layout[S.data.name] || {};
  const R = Math.min(W, H) * 0.38;
  N.forEach((n, i) => {
    const s = saved[n.k];
    if (s) { n.x = s[0]; n.y = s[1]; } else { const a = (2 * Math.PI * i) / N.length; n.x = W / 2 + R * Math.cos(a) + Math.random(); n.y = H / 2 + R * Math.sin(a); }
  });
  const color = {}; edgeRels.forEach((r, i) => (color[r.name] = PALETTE[i % PALETTE.length]));
  const ncolor = {}; nodeRels.forEach((r, i) => (ncolor[r.name] = PALETTE[(i + 3) % PALETTE.length]));
  const member = {}; nodeRels.forEach((r) => (member[r.name] = new Set(r.rows.map((row) => key(row[0])))));
  const label = {}; labelRels.forEach((r) => r.rows.forEach((row) => { (label[key(row[0])] ||= []).push(`${r.name} ${vtext(row[1])}`); }));
  const directed = true;
  // layout=columns (%! view graph ... layout=columns): sources (no edge in) left, the rest
  // right, each column ordered by its neighbours in the other (fewer crossings); no forces
  // name=REL (%! view graph ... name=state): a node is shown by its value in REL (a short name
  // for a long term: a configuration by its store), the term itself in its tooltip
  const named = {};
  if (p.name && rel(p.name)) rel(p.name).rows.forEach((row) => { named[key(row[0])] = vtext(row[row.length - 1]); });
  const columns = p.layout === "columns";
  if (columns) {
    const vis = edges.filter((e) => shown.has(e.r));
    const hasIn = new Set(vis.map((e) => e.b.k));
    const L = N.filter((n) => !hasIn.has(n.k)), R = N.filter((n) => hasIn.has(n.k));
    const byName = (a, b) => vtext(a.v).localeCompare(vtext(b.v));
    R.sort(byName);
    const mean = (xs) => xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 1e9;
    for (let pass = 0; pass < 4; pass++) {   // (barycentres, back and forth)
      const ri = new Map(R.map((n, i) => [n.k, i]));
      L.sort((a, b) => mean(vis.filter((e) => e.a === a && ri.has(e.b.k)).map((e) => ri.get(e.b.k))) -
                       mean(vis.filter((e) => e.a === b && ri.has(e.b.k)).map((e) => ri.get(e.b.k))) || byName(a, b));
      const li = new Map(L.map((n, i) => [n.k, i]));
      R.sort((a, b) => mean(vis.filter((e) => e.b === a && li.has(e.a.k)).map((e) => li.get(e.a.k) * R.length / Math.max(1, L.length))) -
                       mean(vis.filter((e) => e.b === b && li.has(e.a.k)).map((e) => li.get(e.a.k) * R.length / Math.max(1, L.length))) || byName(a, b));
    }
    const col = (ns, x) => ns.forEach((n, i) => { n.x = x; n.y = H * 0.08 + (H * 0.84) * (ns.length > 1 ? i / (ns.length - 1) : 0.5); n.left = x < W / 2; });
    col(L, W * 0.3); col(R, W * 0.7);
  }
  // layout=layers: rows by breadth-first distance from the sources (no edge in), top to
  // bottom, each row ordered by where its nodes' predecessors are; no forces
  const layers = p.layout === "layers";
  if (layers) {
    const vis = edges.filter((e) => shown.has(e.r) && e.a !== e.b);
    const pre = new Map(N.map((n) => [n.k, []])), suc = new Map(N.map((n) => [n.k, []]));
    vis.forEach((e) => { suc.get(e.a.k).push(e.b); pre.get(e.b.k).push(e.a); });
    let q = N.filter((n) => !pre.get(n.k).length);
    if (!q.length) q = N.slice(0, 1);
    const depth = new Map(q.map((n) => [n.k, 0]));
    for (let i = 0; i < q.length; i++) {
      for (const m of suc.get(q[i].k)) if (!depth.has(m.k)) { depth.set(m.k, depth.get(q[i].k) + 1); q.push(m); }
    }
    const rows = [];
    N.forEach((n) => (rows[depth.get(n.k) || 0] ||= []).push(n));
    const place = new Map();
    rows.forEach((row) => {
      const at = (n) => { const ps = pre.get(n.k).filter((m) => place.has(m.k)).map((m) => place.get(m.k)); return ps.length ? ps.reduce((a, b) => a + b, 0) / ps.length : 0.5; };
      const nm = (n) => named[n.k] !== undefined ? named[n.k] : vtext(n.v);
      row.sort((a, b) => at(a) - at(b) || nm(a).localeCompare(nm(b), undefined, { numeric: true }));
      row.forEach((n, i) => place.set(n.k, (i + 1) / (row.length + 1)));
    });
    const wide = Math.max(0, ...N.map((n) => (named[n.k] !== undefined ? named[n.k] : vtext(n.v)).length)) * 7;
    rows.forEach((row, d) => row.forEach((n, i) => {
      n.x = W * place.get(n.k); n.y = H * 0.07 + H * 0.84 * (rows.length > 1 ? d / (rows.length - 1) : 0.5);
      n.below = !(W / (row.length + 1) < wide && i % 2);   // (a crowded row: every other name above)
      n.above = !n.below;
    }));
  }
  const still = columns || layers;   // (placed: no forces)

  const svg = svgEl("svg", {}, $("view"));
  const defs = svgEl("defs", {}, svg);
  edgeRels.forEach((r) => {
    const m = svgEl("marker", { id: "ar-" + r.name, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" }, defs);
    svgEl("path", { d: "M0,0 L10,5 L0,10 z", fill: color[r.name] }, m);
  });
  const glow = svgEl("filter", { id: "glow", x: "-50%", y: "-50%", width: "200%", height: "200%" }, defs);
  svgEl("feGaussianBlur", { stdDeviation: 3, result: "b" }, glow);
  const fm = svgEl("feMerge", {}, glow); svgEl("feMergeNode", { in: "b" }, fm); svgEl("feMergeNode", { in: "SourceGraphic" }, fm);
  const world = svgEl("g", {}, svg);
  let zoom = 1, panX = 0, panY = 0;
  // (labels keep their size on screen when the picture is zoomed out: --z, see style.css)
  const applyT = () => { world.setAttribute("transform", `translate(${panX},${panY}) scale(${zoom})`); svg.style.setProperty("--z", Math.min(1, zoom)); };

  // controls: layers
  const ctl = $("controls");
  el("div", { text: "edges", style: "color:var(--dim)" }, ctl);
  edgeRels.forEach((r) => {
    const lab = el("label", {}, ctl);
    const cb = el("input", { type: "checkbox" }, lab); cb.checked = shown.has(r.name);
    el("span", { class: "sw", style: `background:${color[r.name]}` }, lab);
    el("span", { text: `${r.name}/${r.arity}  (${r.count})${r.derived ? "" : " · facts"}` }, lab);
    cb.onchange = () => { cb.checked ? shown.add(r.name) : shown.delete(r.name); draw(); };
  });
  if (nodeRels.length) {
    el("div", { text: "nodes", style: "color:var(--dim);margin-top:4px" }, ctl);
    nodeRels.forEach((r) => {
      const lab = el("label", {}, ctl);
      const cb = el("input", { type: "checkbox" }, lab); cb.checked = onNodes.has(r.name);
      el("span", { class: "sw", style: `background:${ncolor[r.name]};border-radius:50%` }, lab);
      el("span", { text: `${r.name}  (${r.count})` }, lab);
      cb.onchange = () => { cb.checked ? onNodes.add(r.name) : onNodes.delete(r.name); draw(); };
    });
  }

  const gE = svgEl("g", {}, world), gL = svgEl("g", {}, world), gN = svgEl("g", {}, world);
  let eEls = [], nEls = [];
  function draw() {
    gE.innerHTML = ""; gL.innerHTML = ""; gN.innerHTML = "";
    const vis = edges.filter((e) => shown.has(e.r));
    const used = new Set(); vis.forEach((e) => { used.add(e.a.k); used.add(e.b.k); });
    // parallel edges of different relations: bend them apart
    const multi = {};
    eEls = vis.map((e) => {
      const pk = [e.a.k, e.b.k].sort().join("|");
      const i = (multi[pk] = (multi[pk] || 0) + 1) - 1;
      const hit = S.hitPairs && (S.hitPairs.has(e.a.k + "|" + e.b.k));
      const path = svgEl("path", { fill: "none", stroke: color[e.r], "stroke-width": hit ? 2.4 : 1.2, "stroke-opacity": hit ? 1 : 0.85,
        "marker-end": directed ? `url(#ar-${e.r})` : "", filter: hit ? "url(#glow)" : "" }, gE);
      let t = null;
      if (e.w !== null) t = svgEl("text", { class: "halo l11", fill: color[e.r], "text-anchor": "middle", text: vtext(e.w) }, gL);
      return { e, path, t, bend: i };
    });
    const showAll = used.size === 0 || nodeRels.some((r) => onNodes.has(r.name));
    nEls = N.filter((n) => used.has(n.k) || showAll || (S.hits && S.hits.has(n.k))).map((n) => {
      const g = svgEl("g", { style: "cursor:grab" }, gN);
      const memberOf = nodeRels.filter((r) => onNodes.has(r.name) && member[r.name].has(n.k));
      const hit = S.hits && S.hits.has(n.k);
      const fill = memberOf.length ? ncolor[memberOf[0].name] : C.node;
      svgEl("circle", { r: hit ? 9 : 7, fill, "fill-opacity": memberOf.length ? 0.35 : 1, stroke: hit ? C.pale : memberOf.length ? fill : C.glow,
                        "stroke-width": hit ? 2 : 1.3, filter: "url(#glow)" }, g);
      // the name beside the node; its labels (age 42, ...) on a line below, smaller
      const full = vtext(n.v), name = named[n.k] !== undefined ? named[n.k] : full, more = (label[n.k] || []).join("  ·  ");
      const mid = n.below || n.above, lx = mid ? 0 : n.left ? -12 : 12, anchor = mid ? "middle" : n.left ? "end" : "start";
      const nameT = name.length > 40 ? name.slice(0, 38) + "…" : name, moreT = more.length > 44 ? more.slice(0, 42) + "…" : more;
      const tName = svgEl("text", { x: lx, y: n.below ? 24 : n.above ? -15 : 4, "text-anchor": anchor, class: "halo l13", fill: hit ? C.pale : C.text, "font-weight": 500,
                      text: nameT }, g);
      const tMore = more ? svgEl("text", { x: lx, y: n.below ? 24 : 4, dy: "1.45em", "text-anchor": anchor, class: "halo l11", fill: C.hi, text: moreT }, g) : null;
      svgEl("title", { text: (name === full ? name : name + "\n" + full) + (more ? "\n" + more : "") }, g);
      g.addEventListener("mousedown", (ev) => { ev.stopPropagation(); dragNode = n; n.fixed = true; });
      return { n, g, tName, tMore, nameT, moreT, hit };
    });
    place();
    if (!S.anim) relabel();
  }
  const eG = new Map();   // edge -> its curve (x1, y1, control, x2, y2), for the labels
  // the labels clear of everything drawn (vec.placer): edges (each curve as two segments) and
  // nodes first, then each node's name (its labels below it) and each edge's weight at the
  // nearest free place; on a crowded spot, the least covered one, with its halo
  function relabel() {
    if (N.length > 1500) return;   // (too many: the fixed places, see draw)
    const zs = Math.min(1, zoom), P = vec.placer({ cell: 48 / zs });
    for (const { e } of eEls) {
      const q = eG.get(e);
      if (!q) continue;
      const [x1, y1, mx, my, x2, y2] = q, hx = (x1 + 2 * mx + x2) / 4, hy = (y1 + 2 * my + y2) / 4;
      P.blockSeg(x1, y1, hx, hy); P.blockSeg(hx, hy, x2, y2);
    }
    for (const { n } of nEls) P.blockCircle(n.x, n.y, 9);
    // (a layered picture's crowded rows: a name turned a quarter, under its node - between the
    // node's edges down, or under a leaf - when no level place is free)
    const crowded = new Set();   // (rows whose names are wider than the room between their nodes: all turned)
    if (layers) {
      const rows = new Map();
      for (const it of nEls) { const k = Math.round(it.n.y); if (!rows.has(k)) rows.set(k, []); rows.get(k).push(it); }
      for (const row of rows.values()) {
        row.sort((a, b) => a.n.x - b.n.x);
        let room = Infinity;
        for (let i = 1; i < row.length; i++) room = Math.min(room, row[i].n.x - row[i - 1].n.x);
        const wide = Math.max(...row.map((it) => vec.measure(it.nameT, { size: 13 / zs, font: "sans", weight: 500 }).w));
        if (wide + 8 / zs > room) row.forEach((it) => crowded.add(it.n));
      }
    }
    const parents = new Set(eEls.filter(({ e }) => e.a !== e.b).map(({ e }) => e.a));
    const prefer = (n) => layers ? (crowded.has(n) ? (parents.has(n) ? ["nr", "nre", "nrw", "sr", "sre", "srw", "n", "s"]
                                                                      : ["sr", "sre", "srw", "nr", "nre", "nrw", "s", "n"])
                                                   : ["s", "n", "e", "w", "se", "sw", "ne", "nw"])
      : columns ? (n.left ? ["w", "nw", "sw", "n", "s", "e"] : ["e", "ne", "se", "n", "s", "w"])
      : ["e", "w", "s", "n", "ne", "se", "nw", "sw"];
    for (const { n, tName, tMore, nameT, moreT } of nEls) {
      const st = { size: 13 / zs, font: "sans", weight: 500, r: 9, gap: 4 / zs, at: prefer(n), near: layers };
      const p = P.place(nameT, n.x, n.y, st);
      tName.setAttribute("x", p.x - n.x); tName.setAttribute("y", p.y - n.y); tName.setAttribute("text-anchor", p.anchor);
      tName.setAttribute("dominant-baseline", "central");
      if (p.rotate) tName.setAttribute("transform", `rotate(${p.rotate} ${p.x - n.x} ${p.y - n.y})`); else tName.removeAttribute("transform");
      tName.classList.toggle("halo", !p.free);
      if (tMore) tMore.style.display = p.rotate ? "none" : "";   // (turned: the labels are in the node's tooltip)
      if (tMore && !p.rotate) {
        const m = vec.measure(moreT, { size: 11 / zs, font: "sans" });
        tMore.setAttribute("x", p.x - n.x); tMore.setAttribute("y", p.y - n.y + p.box.h * 0.95); tMore.setAttribute("dy", "0");
        tMore.setAttribute("text-anchor", p.anchor); tMore.setAttribute("dominant-baseline", "central");
        const bx = p.anchor === "start" ? p.x : p.anchor === "end" ? p.x - m.w : p.x - m.w / 2;
        P.block(bx, p.y + p.box.h * 0.45, m.w, m.h);
      }
    }
    for (const { e, t } of eEls) {
      const q = eG.get(e);
      if (!t || !q) continue;
      const [x1, y1, mx, my, x2, y2] = q, hx = (x1 + 2 * mx + x2) / 4, hy = (y1 + 2 * my + y2) / 4;
      const p = P.place(t.textContent, hx, hy, { size: 11 / zs, font: "sans", gap: 3 / zs, at: ["n", "s", "ne", "se", "nw", "sw", "e", "w"] });
      t.setAttribute("x", p.x); t.setAttribute("y", p.y); t.setAttribute("text-anchor", p.anchor); t.setAttribute("dominant-baseline", "central");
      t.classList.toggle("halo", !p.free);
    }
  }
  let relabelTimer = null;
  const relabelSoon = () => { clearTimeout(relabelTimer); relabelTimer = setTimeout(relabel, 120); };
  function place() {
    for (const { e, path, t, bend } of eEls) {
      const dx = e.b.x - e.a.x, dy = e.b.y - e.a.y, d = Math.hypot(dx, dy) || 1;
      if (e.a === e.b) {   // a loop
        path.setAttribute("d", `M${e.a.x},${e.a.y - 7} c 18,-30 36,0 7,7`);
        if (t) { t.setAttribute("x", e.a.x + 22); t.setAttribute("y", e.a.y - 18); }
        continue;
      }
      const ux = dx / d, uy = dy / d, x1 = e.a.x + ux * 8, y1 = e.a.y + uy * 8, x2 = e.b.x - ux * 9, y2 = e.b.y - uy * 9;
      let off = (bend ? (bend % 2 ? 1 : -1) * Math.ceil(bend / 2) * 16 : 0) + 6;
      if (columns && Math.abs(dx) < 2) off = (dy > 0 ? -1 : 1) * (24 + Math.abs(dy) * 0.3);   // (within a column: an arc out to the right)
      const mx = (x1 + x2) / 2 - uy * off, my = (y1 + y2) / 2 + ux * off;
      path.setAttribute("d", `M${x1},${y1} Q${mx},${my} ${x2},${y2}`);
      if (t) { t.setAttribute("x", mx); t.setAttribute("y", my - 3); }
      eG.set(e, [x1, y1, mx, my, x2, y2]);
    }
    for (const { n, g } of nEls) g.setAttribute("transform", `translate(${n.x},${n.y})`);
  }
  // force layout (Fruchterman-Reingold): springs along the facts' edges (derived relations,
  // closures especially, would pull everything into one clump), repulsion between all nodes
  const facts = edgeRels.filter((r) => !r.derived);
  const springRels = new Set((facts.length ? facts : edgeRels.filter((r) => shown.has(r.name))).map((r) => r.name));
  const springs = edges.filter((e) => springRels.has(e.r) && e.a !== e.b);
  let temp = Object.keys(saved).length >= N.length ? 3 : Math.min(W, H) / 6;
  const K = Math.max(35, Math.min(N.length < 12 ? 190 : 120, Math.sqrt((W * H) / (N.length + 1)) * 0.75));   // (few nodes: room for their labels)
  function tick() {
    const n = N.length;
    for (const a of N) { a.vx = 0; a.vy = 0; }
    for (let i = 0; i < n; i++) {
      const a = N[i];
      for (let j = i + 1; j < n; j++) {
        const b = N[j];
        const dx = a.x - b.x, dy = a.y - b.y, d = Math.hypot(dx, dy) + 0.01;
        if (d > 3 * K) continue;
        const f = (K * K) / d / d;
        a.vx += dx * f; a.vy += dy * f; b.vx -= dx * f; b.vy -= dy * f;
      }
    }
    for (const e of springs) {
      const dx = e.b.x - e.a.x, dy = e.b.y - e.a.y, d = Math.hypot(dx, dy) + 0.01, f = d / K;
      e.a.vx += dx * f / 1; e.a.vy += dy * f / 1; e.b.vx -= dx * f; e.b.vy -= dy * f;
    }
    for (const a of N) {
      // (gravity: parts stay near; stronger across a narrow pane, so the picture takes its shape)
      a.vx += (W / 2 - a.x) * 0.03 * Math.max(1, H / W); a.vy += (H / 2 - a.y) * 0.03 * Math.max(1, W / H);
      const m = Math.hypot(a.vx, a.vy) || 1, step = Math.min(m, temp);
      if (!a.fixed) { a.x += a.vx / m * step; a.y += a.vy / m * step; }
    }
  }
  function fit() {   // the whole picture in view: nodes and their labels, clear of the controls
    if (!N.length) return;
    let b = null;
    try { b = world.getBBox(); } catch (e) { /* (not laid out yet) */ }
    if (!b || !b.width) {
      const xs = N.map((n) => n.x), ys = N.map((n) => n.y);
      b = { x: Math.min(...xs), y: Math.min(...ys), width: Math.max(...xs) - Math.min(...xs) + 120, height: Math.max(...ys) - Math.min(...ys) };
    }
    const cr = $("controls").getBoundingClientRect(), vr = $("view").getBoundingClientRect();
    const left = cr.width && W - (cr.right - vr.left) > 0.55 * W ? cr.right - vr.left + 8 : 0;   // (beside the controls box)
    const m = 28, x0 = b.x - m, x1 = b.x + b.width + m, y0 = b.y - m, y1 = b.y + b.height + m;
    const w = W - left;
    zoom = Math.min(1.8, Math.min(w / (x1 - x0), H / (y1 - y0)));
    panX = left + (w - (x1 + x0) * zoom) / 2; panY = (H - (y1 + y0) * zoom) / 2;
    applyT();
  }
  let fitted = false;
  function frame() {
    if (!still) for (let k = 0; k < (N.length > 400 ? 1 : 4); k++) { tick(); temp = Math.max(0.5, temp * 0.97); }
    place();
    if (!fitted) fit();
    if ((temp > 0.6 && !still) || dragNode) S.anim = requestAnimationFrame(frame);
    else { S.anim = null; fitted = true; S.layout[S.data.name] = Object.fromEntries(N.map((n) => [n.k, [n.x, n.y]])); relabel(); }
  }
  let dragNode = null, panning = null;
  svg.addEventListener("mousedown", (ev) => { panning = [ev.clientX - panX, ev.clientY - panY]; });
  window.onmousemove = (ev) => {
    if (dragNode) {
      const r = svg.getBoundingClientRect();
      dragNode.x = (ev.clientX - r.left - panX) / zoom; dragNode.y = (ev.clientY - r.top - panY) / zoom;
      if (!S.anim) { fitted = true; temp = Math.max(temp, 4); S.anim = requestAnimationFrame(frame); }
    } else if (panning) { panX = ev.clientX - panning[0]; panY = ev.clientY - panning[1]; applyT(); }
  };
  window.onmouseup = () => { if (dragNode) dragNode.fixed = false; dragNode = null; panning = null; };
  svg.addEventListener("wheel", (ev) => {
    ev.preventDefault();
    const r = svg.getBoundingClientRect(), mx = ev.clientX - r.left, my = ev.clientY - r.top;
    const z = Math.exp(-ev.deltaY * 0.0015), nz = Math.min(6, Math.max(0.15, zoom * z));
    panX = mx - (mx - panX) * (nz / zoom); panY = my - (my - panY) * (nz / zoom); zoom = nz; applyT();
    if (!S.anim) relabelSoon();
  }, { passive: false });
  draw();
  S.redraw = draw;
  S.anim = requestAnimationFrame(frame);
}

// ---- grid: cells (x, y), a value as colour, a stage as a slider
const heat = vec.heat;   // 0..1 -> the phosphor, ghost to white-hot
function gridView(v) {
  const r = rel(v.rels[0]), p = v.params;
  if (!r.count) {   // (a view the source names, of a relation with no rows in this model)
    el("div", { class: "empty", text: `${r.name} has no rows in this model` }, $("view"));
    return;
  }
  // a large relation: its rows come a stage at a time (sliced where they are; fetched ahead
  // while playing), its extent from the whole relation
  const lazy = r.big && r.count > r.rows.length && p.t !== undefined && r.values && r.values[p.t];
  const slices = new Map();
  const ext = (c) => r.ranges && r.ranges[c] ? r.ranges[c] : [Math.min(...r.rows.map((q) => num(q[c]))), Math.max(...r.rows.map((q) => num(q[c])))];
  const [ax0, ax1] = ext(p.x), [ay0, ay1] = ext(p.y);
  const m = ax1 - ax0 < 40 ? 1 : 0;   // (a small picture: a cell of margin)
  const x0 = ax0 - m, x1 = ax1 + m, y0 = ay0 - m, y1 = ay1 + m;
  const nx = x1 - x0 + 1, ny = y1 - y0 + 1;
  const vext = p.value !== undefined ? ext(p.value) : null;
  const vmin = vext ? num(vext[0]) : 0, vmax = vext ? num(vext[1]) : 1;
  const vals = vext;
  // a few integer values (labels, clusters, kinds): a colour each, not a scale
  const cats = p.value !== undefined && r.types[p.value] === "int" && r.distinct[p.value] <= 12
    ? (r.values && r.values[p.value]) || [...new Set(r.rows.map((q) => num(q[p.value])))].sort((a, b) => a - b) : null;
  const rgb = (s) => s.startsWith("#") ? [1, 3, 5].map((i) => parseInt(s.slice(i, i + 2), 16)) : s.match(/\d+/g).map(Number);
  // signed values (weights, gradients): amber above 0, teal below, brighter the larger |v|
  const signed = !cats && vext && vmin < 0 && vmax > 0, vabs = Math.max(-vmin, vmax), TEAL = rgb(vec.series(1));
  const colour = (v) => {
    if (cats) return rgb(PALETTE[Math.max(0, cats.indexOf(v)) % PALETTE.length]);
    if (!signed) return rgb(heat((v - vmin) / (vmax - vmin || 1)));
    const t = Math.sqrt(Math.min(1, Math.abs(v) / vabs));
    return v >= 0 ? rgb(heat(t)) : TEAL.map((k) => Math.round(k * (0.08 + 0.92 * t)));
  };
  const stages = p.t === undefined ? [null] : lazy ? r.values[p.t]
               : [...new Set(r.rows.map((row) => num(row[p.t])))].sort((a, b) => a - b);
  const byStage = new Map();   // (all rows here: per stage, once)
  if (!lazy) for (const row of r.rows) {
    const st = p.t === undefined ? null : num(row[p.t]);
    (byStage.get(st) || byStage.set(st, []).get(st)).push(row);
  }
  const canvas = el("canvas", {}, $("view"));
  const img = document.createElement("canvas");   // one pixel per cell, scaled up when drawn
  img.width = nx; img.height = ny;
  const ig = img.getContext("2d"), data = ig.createImageData(nx, ny);
  const glow = new Float32Array(nx * ny);           // plain cells: their brightness, fading
  const sk = S.data.name + "|" + v.title;   // (the stage shown stays across redraws: a resize)
  let si = Math.min((S.stage[sk] || 0), stages.length - 1), shown = null, playing = false, fps = 8, last = 0;
  const ctl = $("controls");
  el("div", { class: "hd", text: r.name }, ctl);
  el("div", { text: `x = ${colName(r, p.x)}, y = ${colName(r, p.y)}` + (vals ? `, colour = ${colName(r, p.value)} (${vtext(vmin)} … ${vtext(vmax)})` : "") }, ctl);
  let slider = null, lab = null, play = null;
  function rowsAt(st) {   // the rows of a stage, or null while they are fetched
    if (!lazy) return byStage.get(st) || [];
    if (!slices.has(st)) {
      slices.set(st, null);
      api("/api/slice", { name: S.name, source: S.dirty ? progText() : null, device: dev(), rel: r.name, col: p.t, value: st })
        .then((res) => { slices.set(st, res.rows); if (stages[si] === st && shown !== si) draw(); })
        .catch(() => slices.delete(st));
    }
    return slices.get(st);
  }
  const ahead = () => { for (let k = 1; k <= 6 && lazy; k++) rowsAt(stages[(si + k) % stages.length]); };
  if (stages.length > 1) {
    const row = el("div", { class: "row" }, ctl);
    play = el("button", { text: "▶", title: "play (space)" }, row);
    slider = el("input", { type: "range", min: 0, max: stages.length - 1, value: si }, row);
    const speed = el("select", { title: "stages per second" }, row);
    for (const f of [2, 4, 8, 15, 30, 60]) el("option", { value: f, text: f + "/s" }, speed);
    speed.value = fps;
    speed.onchange = () => { fps = +speed.value; };
    lab = el("div", { class: "lab" }, ctl);
    slider.oninput = () => { si = +slider.value; draw(); };
    S.play = () => play.click();
    play.onclick = () => {
      playing = !playing; play.textContent = playing ? "❚❚" : "▶";
      if (playing) { last = 0; S.anim = requestAnimationFrame(tick); } else if (S.anim) { cancelAnimationFrame(S.anim); S.anim = null; }
    };
  }
  function tick(now) {   // playing: the next stage when it is due and here (never a blank one)
    if (!playing) return;
    ahead();
    if (now - last >= 1000 / fps) {
      const nxt = (si + 1) % stages.length;
      if (rowsAt(stages[nxt]) !== null) { si = nxt; slider.value = si; last = now; draw(true); }
    }
    S.anim = requestAnimationFrame(tick);
  }
  function draw(stepped = false) {
    const [W, H] = size(), dpr = devicePixelRatio || 1;
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); }
    const g = canvas.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, W, H);
    // the picture beside the controls box or below it, whichever leaves it larger
    const pad = 28, cr = ctl.getBoundingClientRect(), vr = $("view").getBoundingClientRect();
    const cw = cr.width ? cr.right - vr.left : 0, chh = cr.height ? cr.bottom - vr.top : 0;
    const cell = (w, h) => Math.max(0.5, Math.min((w - 2 * pad) / nx, (h - 2 * pad) / ny));
    const [bx, by, bw, bh] = cell(W - cw, H) >= cell(W, H - chh) ? [cw, 0, W - cw, H] : [0, chh, W, H - chh];
    const c = cell(bw, bh);
    const ox = bx + (bw - c * nx) / 2, oy = by + (bh - c * ny) / 2;
    const st = stages[si];
    S.stage[sk] = si;
    const rows = rowsAt(st);
    if (rows === null && shown === null) return;   // (the first stage is still coming)
    if (rows !== null) {   // the cells into the image (one pixel each)
      const d = data.data;
      if (!vals) {
        const fade = stepped && shown !== null;
        if (fade) for (let i = 0; i < glow.length; i++) glow[i] *= 0.42; else glow.fill(0);
        for (const row of rows) glow[(num(row[p.y]) - y0) * nx + num(row[p.x]) - x0] = 1;
        for (let i = 0, j = 0; i < glow.length; i++, j += 4) {   // 1: amber; fading: ember red, then dark
          const t = glow[i];
          if (t < 0.03) { d[j + 3] = 0; continue; }
          d[j] = 255; d[j + 1] = Math.round(70 + 110 * t * t); d[j + 2] = Math.round(30 + 50 * t * t * t); d[j + 3] = Math.round(255 * Math.min(1, 0.25 + t));
        }
      } else {
        d.fill(0);
        for (const row of rows) {
          const j = ((num(row[p.y]) - y0) * nx + num(row[p.x]) - x0) * 4, [cr, cg, cb] = colour(num(row[p.value]));
          d[j] = cr; d[j + 1] = cg; d[j + 2] = cb; d[j + 3] = 255;
        }
      }
      ig.putImageData(data, 0, 0);
      shown = si;
    }
    g.fillStyle = C.cell; g.fillRect(ox, oy, c * nx, c * ny);
    g.imageSmoothingEnabled = false;
    g.drawImage(img, ox, oy, c * nx, c * ny);
    // the plasma's glow: the cells again, blurred, added
    g.save(); g.globalCompositeOperation = "lighter"; g.globalAlpha = 0.55; g.filter = `blur(${Math.max(2, c * 0.9)}px)`;
    g.drawImage(img, ox, oy, c * nx, c * ny); g.restore();
    if (c >= 6) {   // (cells apart: thin lines between them)
      g.strokeStyle = C.bg; g.lineWidth = Math.min(2, c / 8);
      g.beginPath();
      for (let i = 0; i <= nx; i++) { g.moveTo(ox + i * c, oy); g.lineTo(ox + i * c, oy + c * ny); }
      for (let j = 0; j <= ny; j++) { g.moveTo(ox, oy + j * c); g.lineTo(ox + c * nx, oy + j * c); }
      g.stroke();
    }
    let n = 0;
    for (const row of rows || []) {
      n++;
      const x = num(row[p.x]) - x0, y = num(row[p.y]) - y0;
      if (S.hits && S.hits.has(key(row[p.x])) && S.hits.has(key(row[p.y]))) {
        g.strokeStyle = "#fff"; g.lineWidth = 2; g.strokeRect(ox + x * c + 1, oy + y * c + 1, c - 2, c - 2);
      }
      if (vals && c >= 26) {
        g.fillStyle = C.bg; g.font = `${Math.min(13, c / 2.6)}px ${getComputedStyle(document.body).getPropertyValue("--mono")}`; g.textAlign = "center";
        g.fillText(vtext(row[p.value]), ox + (x + 0.5) * c, oy + (y + 0.62) * c);
      }
    }
    g.strokeStyle = C.line2; g.lineWidth = 1; g.strokeRect(ox - 0.5, oy - 0.5, c * nx + 1, c * ny + 1);
    g.fillStyle = C.dim; g.font = "11px " + getComputedStyle(document.body).getPropertyValue("--mono"); g.textAlign = "left";
    g.fillText(`x ${x0}…${x1}`, ox, oy + c * ny + 16);
    g.textAlign = "right"; g.fillText(`y ${y0}…${y1}`, ox + c * nx, oy - 8);
    if (lab) lab.textContent = `${p.t !== undefined ? colName(r, p.t) : "stage"} = ${st}` + (rows ? `   ·   ${n.toLocaleString()} cells` : "   ·   …");
  }
  draw();
  ahead();
  S.redraw = () => draw();
}

// ---- charts: series over an integer column; several keys: one line each
function bloomGroup(svg) {   // a group whose strokes glow (vec.js's bloom, as an SVG filter)
  const id = "bloom" + Math.random().toString(36).slice(2, 7);
  const defs = svgEl("defs", {}, svg), f = svgEl("filter", { id, x: "-20%", y: "-20%", width: "140%", height: "140%" }, defs);
  svgEl("feGaussianBlur", { in: "SourceGraphic", stdDeviation: vec.theme().bloom * 0.8, result: "b" }, f);
  const m = svgEl("feMerge", {}, f); svgEl("feMergeNode", { in: "b" }, m); svgEl("feMergeNode", { in: "SourceGraphic" }, m);
  return svgEl("g", { filter: `url(#${id})` }, svg);
}
function niceTicks(lo, hi, n = 5) {   // round steps (1, 2, 5 x 10^k) across [lo, hi]
  if (!(hi > lo)) return [lo];
  const raw = (hi - lo) / n, k = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / k;
  const step = (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * k;
  const out = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toPrecision(12));
  return out;
}
function tickText(v) {   // short: 1,250 · 0.25 · 6e7
  const a = Math.abs(v);
  if (a >= 1e6) return v.toExponential(a / Math.pow(10, Math.floor(Math.log10(a))) % 1 ? 1 : 0).replace("e+", "e");
  if (a && a < 1e-3) return v.toExponential(1);
  return (+v.toPrecision(6)).toLocaleString("en-US", { maximumFractionDigits: 4 });
}
function axes(svg, W, H, pad, xr, yr, xl, yl) {
  const xt = niceTicks(xr[0], xr[1]), yt = niceTicks(yr[0], yr[1]);
  const left = Math.max(pad, 16 + Math.max(...yt.map((v) => vec.measure(tickText(v), { size: 11 }).w)));   // (room for the numbers)
  const X = (x) => left + (x - xr[0]) / (xr[1] - xr[0] || 1) * (W - left - pad);
  const Y = (y) => H - pad - (y - yr[0]) / (yr[1] - yr[0] || 1) * (H - 2 * pad);
  svgEl("line", { x1: left, y1: H - pad, x2: W - pad, y2: H - pad, stroke: C.edge }, svg);
  svgEl("line", { x1: left, y1: pad, x2: left, y2: H - pad, stroke: C.edge }, svg);
  for (const yv of yt) {
    svgEl("text", { x: left - 8, y: Y(yv) + 4, fill: C.dim, "font-size": 11, "text-anchor": "end", text: tickText(yv) }, svg);
    svgEl("line", { x1: left, y1: Y(yv), x2: W - pad, y2: Y(yv), stroke: C.line2, "stroke-dasharray": "2 4" }, svg);
  }
  for (const xv of xt) {
    svgEl("text", { x: X(xv), y: H - pad + 16, fill: C.dim, "font-size": 11, "text-anchor": "middle", text: tickText(xv) }, svg);
    svgEl("line", { x1: X(xv), y1: H - pad, x2: X(xv), y2: H - pad + 4, stroke: C.edge }, svg);
  }
  svgEl("text", { x: W - pad, y: H - pad + 34, fill: C.soft, "font-size": 12, "text-anchor": "end", text: xl }, svg);
  svgEl("text", { x: left, y: pad - 12, fill: C.soft, "font-size": 12, text: yl }, svg);
  return [X, Y];
}
function chartView(v) {
  const r = rel(v.rels[0]), p = v.params;
  const [W, H] = size(), pad = 56;
  const svg = svgEl("svg", {}, $("view"));
  const series = new Map();
  r.rows.forEach((row) => {
    const k = p.key !== undefined ? key(row[p.key]) : "";
    if (!series.has(k)) series.set(k, { name: p.key !== undefined ? vtext(row[p.key]) : r.name, pts: [] });
    series.get(k).pts.push([num(row[p.x]), num(row[p.y]), row]);
  });
  const all = [...series.values()].flatMap((s) => s.pts);
  const xr = [Math.min(...all.map((q) => q[0])), Math.max(...all.map((q) => q[0]))];
  const yr = [Math.min(0, ...all.map((q) => q[1])), Math.max(...all.map((q) => q[1]))];
  function draw() {
    svg.innerHTML = "";
    const [X, Y] = axes(svg, W, H, pad, xr, yr, `${r.name}: ${colName(r, p.x)}`, colName(r, p.y));
    const lit = bloomGroup(svg);
    const P = vec.placer();
    const all = [...series.values()];
    all.forEach((s) => { s.pts.sort((a, b) => a[0] - b[0]); P.blockPoints(s.pts.map((q) => [X(q[0]), Y(q[1])])); });
    all.forEach((s, i) => {
      const c = PALETTE[i % PALETTE.length];
      svgEl("polyline", { points: s.pts.map((q) => `${X(q[0])},${Y(q[1])}`).join(" "), fill: "none", stroke: c, "stroke-width": 1.6, "stroke-linejoin": "round" }, lit);
      for (const q of s.pts) {
        const hit = S.hits && q[2].some((x) => S.hits.has(key(x))) && S.hits.has(key(q[2][p.x]));
        const dot = svgEl("circle", { cx: X(q[0]), cy: Y(q[1]), r: hit ? 5 : 2.2, fill: hit ? C.pale : "#000", stroke: hit ? C.pale : c, "stroke-width": 1.2 }, lit);
        svgEl("title", { text: `${r.name}(${q[2].map(vtext).join(", ")})` }, dot);
      }
      if (series.size > 1 && s.pts.length) {   // (named at its end, clear of the other lines)
        const q = s.pts[s.pts.length - 1];
        const at = P.place(s.name, X(q[0]), Y(q[1]), { size: 12, font: "sans", gap: 6, at: ["e", "ne", "se", "n", "s", "nw", "sw", "w"] });
        svgEl("text", { x: at.x, y: at.y, "text-anchor": at.anchor, "dominant-baseline": "central", fill: c, "font-size": 12,
                        class: at.free ? "" : "halo", text: s.name }, svg);
      }
    });
  }
  draw();
  S.redraw = draw;
}
function histView(v) {
  const r = rel(v.rels[0]), c = v.params.col;
  const counts = new Map();
  const full = r.counts && r.counts[c];   // (counted by the server over all rows)
  if (full) full.forEach(([x, k]) => counts.set(x, k));
  else r.rows.forEach((row) => { const x = num(row[c]); counts.set(x, (counts.get(x) || 0) + 1); });
  const xs = [...counts.keys()].sort((a, b) => a - b);
  const [W, H] = size(), pad = 56;
  const svg = svgEl("svg", {}, $("view"));
  const ymax = Math.max(...counts.values());
  const [X, Y] = axes(svg, W, H, pad, [xs[0] - 0.5, xs[xs.length - 1] + 0.5], [0, ymax], `${r.name}: ${colName(r, c)}`, "rows");
  const bw = Math.max(1, (W - 2 * pad) / (xs[xs.length - 1] - xs[0] + 1) - 2);
  xs.forEach((x) => {
    const b = svgEl("rect", { x: X(x) - bw / 2, y: Y(counts.get(x)), width: bw, height: H - pad - Y(counts.get(x)), fill: C.glow, "fill-opacity": 0.16,
                              stroke: C.glow, "stroke-width": 1.2 }, svg);
    svgEl("title", { text: `${x}: ${counts.get(x)} rows` }, b);
  });
  if (!full && r.count > r.rows.length) svgEl("text", { x: W - pad, y: pad - 10, fill: C.hi, "font-size": 12, "text-anchor": "end", text: `the first ${r.rows.length} of ${r.count} rows` }, svg);
  else svgEl("text", { x: W - pad, y: pad - 10, fill: C.dim, "font-size": 12, "text-anchor": "end", text: `${r.count.toLocaleString()} rows` }, svg);
}

// ---- trees: a compound term drawn as a tree (lists flattened); a relation, then a row
function relSelect(names, onchange) {
  const ctl = $("controls");
  if (names.length < 2) return () => names[0];
  const sel = el("select", {}, ctl);
  names.forEach((n) => el("option", { value: n, text: `${n}/${rel(n).arity}  (${rel(n).count})` }, sel));
  const k = "rel:" + S.data.name + ":" + names.join(",");
  if (S.viewName[k] && names.includes(S.viewName[k])) sel.value = S.viewName[k];
  sel.onchange = () => { S.viewName[k] = sel.value; onchange(); };
  return () => sel.value;
}
function treeView(v) {
  const ctl = $("controls");
  const which = relSelect(v.rels, () => { fill(); draw(); });
  const sel = el("select", { style: "max-width:520px" }, ctl);
  const svg = svgEl("svg", {}, $("view"));
  let r = null, rows = [], col = 0;
  function fill() {
    r = rel(which());
    col = v.params.col !== undefined && v.rels.length === 1 ? v.params.col : Math.max(0, r.types.lastIndexOf("term"));
    rows = r.rows.slice(0, 2000);
    sel.innerHTML = "";
    rows.forEach((row, i) => el("option", { value: i, text: `${r.name}(${row.map(vtext).join(", ")})`.slice(0, 120) }, sel));
    // first shown: the row with the largest term (the first rows are often [] or a leaf)
    const sizeOf = (t) => !t || typeof t !== "object" ? 1 : "l" in t ? 1 + t.l.reduce((a, x) => a + sizeOf(x), 0) + sizeOf(t.tail)
                          : "a" in t ? 1 + t.a.reduce((a, x) => a + sizeOf(x), 0) : 1;
    let best = 0, bs = -1;
    rows.forEach((row, i) => { const z = sizeOf(row[col]); if (z > bs) { bs = z; best = i; } });
    sel.value = best;
  }
  // a nested list whose items start with a name is a tree written as [label, child, ...]
  // (parse trees); other lists are lists
  const isList = (t) => t && typeof t === "object" && "l" in t;
  const lispy = (t) => isList(t) && typeof t.l[0] === "string" && t.l.slice(1).some(isList);
  let lisp = false;
  function children(t) {
    if (isList(t) && lisp && typeof t.l[0] === "string" && t.l.length > 1) return { label: t.l[0], kids: t.l.slice(1) };
    if (isList(t)) return { label: "[ ]", kids: t.l.concat(t.tail ? [t.tail] : []) };
    if (t && typeof t === "object" && "t" in t) return { label: t.t, kids: t.a };
    return { label: vtext(t), kids: [] };
  }
  function draw() {
    svg.innerHTML = "";
    if (!rows.length) return;
    const [W, H] = size();
    const term = rows[+sel.value || 0][col];
    lisp = lispy(term);
    let leaf = 0, depth = 0;
    const lay = (t, d) => {
      const { label, kids } = children(t);
      depth = Math.max(depth, d);
      const ks = kids.map((k) => lay(k, d + 1));
      const x = ks.length ? (ks[0].x + ks[ks.length - 1].x) / 2 : leaf++;
      return { label, x, d, ks, t };
    };
    const root = lay(term, 0);
    const sx = Math.min(90, (W - 80) / Math.max(1, leaf - 1)), sy = Math.min(80, (H - 120) / Math.max(1, depth));
    const ox = (W - sx * Math.max(0, leaf - 1)) / 2, oy = 90;
    const g = bloomGroup(svg);
    const walk = (n) => {
      for (const k of n.ks) {
        svgEl("line", { x1: ox + n.x * sx, y1: oy + n.d * sy, x2: ox + k.x * sx, y2: oy + k.d * sy, stroke: C.edge, "stroke-width": 1.1 }, g);
        walk(k);
      }
      const hit = S.hits && S.hits.has(key(n.t));
      const leafNode = !n.ks.length;
      svgEl("circle", { cx: ox + n.x * sx, cy: oy + n.d * sy, r: leafNode ? 4 : 6, fill: hit ? C.pale : "#000", "fill-opacity": hit ? 0.3 : 1,
                        stroke: hit ? C.pale : leafNode ? C.hi : C.glow, "stroke-width": hit ? 2 : 1.3 }, g);
      svgEl("text", { x: ox + n.x * sx, y: oy + n.d * sy + (leafNode ? 20 : -12), fill: leafNode ? C.pale : C.text,
                      "font-size": 12, "text-anchor": "middle", text: n.label }, g);
    };
    walk(root);
  }
  sel.onchange = draw;
  fill(); draw();
  S.redraw = draw;
}

// ---- hasse: an order's covers (lower, upper) as a Hasse diagram, the larger above. The other
// relations named in the view, told apart by their columns: (element, number) its level,
// (element, text) its label, (element, x, y) its place. Without a level, an element's is the
// longest chain below it; each level ordered to keep edges short. Pointing at an element lights
// its down-set and its up-set.
function hasseView(v) {
  const cov = rel(v.rels[0]);
  if (!cov || !cov.rows.length) { el("div", { class: "empty", text: `${v.rels[0]} has no rows` }, $("view")); return; }
  const extra = v.rels.slice(1).map(rel).filter(Boolean);
  const numeric = (t) => t === "int" || t === "float";
  const posR = extra.find((r) => r.arity === 3 && numeric(r.types[1]) && numeric(r.types[2]));
  const rankR = extra.find((r) => r.arity === 2 && numeric(r.types[1]));
  const labR = extra.find((r) => r.arity === 2 && !numeric(r.types[1]));
  const nodes = new Map(), up = new Map(), down = new Map();
  const node = (x) => { const k = key(x); if (!nodes.has(k)) { nodes.set(k, { k, v: x }); up.set(k, []); down.set(k, []); } return k; };
  const edges = cov.rows.map(([a, b]) => { const ka = node(a), kb = node(b); up.get(ka).push(kb); down.get(kb).push(ka); return [ka, kb]; });
  const lab = new Map(labR ? labR.rows.map((r) => [key(r[0]), vtext(r[1]).replace(/^"|"$/g, "")]) : []);
  const text = (k) => lab.get(k) || vtext(nodes.get(k).v);
  let P = new Map();
  if (posR) {
    for (const [e, x, y] of posR.rows) if (nodes.has(key(e))) P.set(key(e), [num(x), -num(y)]);
  } else {
    const level = new Map(rankR ? rankR.rows.map((r) => [key(r[0]), num(r[1])]) : []);
    const lv = (k) => {   // (no level given: the longest chain below)
      if (!level.has(k)) { level.set(k, 0); level.set(k, Math.max(0, ...down.get(k).map((d) => lv(d) + 1))); }
      return level.get(k);
    };
    const rows = [];
    for (const k of nodes.keys()) (rows[lv(k)] = rows[lv(k)] || []).push(k);
    const at = new Map();
    rows.forEach((r) => r && r.sort((a, b) => text(a).localeCompare(text(b), undefined, { numeric: true })).forEach((k, i) => at.set(k, i - (r.length - 1) / 2)));
    for (let sweep = 0; sweep < 8; sweep++) {   // (barycenters, up then down)
      const order = sweep % 2 ? rows.slice().reverse() : rows;
      for (const r of order) {
        if (!r) continue;
        const bc = (k) => { const n = (sweep % 2 ? up : down).get(k); return n.length ? n.reduce((a, d) => a + at.get(d), 0) / n.length : at.get(k); };
        r.sort((a, b) => bc(a) - bc(b)).forEach((k, i) => at.set(k, i - (r.length - 1) / 2));
      }
    }
    for (const k of nodes.keys()) P.set(k, [at.get(k), lv(k)]);
  }
  const svg = svgEl("svg", {}, $("view"));
  let hot = null;
  function draw() {
    svg.innerHTML = "";
    const [W, H] = size(), pad = 46;
    const xs = [...P.values()].map((p) => p[0]), ys = [...P.values()].map((p) => p[1]);
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const sx = (W - 2 * pad) / Math.max(1e-9, x1 - x0), sy = (H - 2 * pad) / Math.max(1e-9, y1 - y0);
    const s = posR ? Math.min(sx, sy) : null;
    const X = (k) => posR ? W / 2 + (P.get(k)[0] - (x0 + x1) / 2) * s : (x1 === x0 ? W / 2 : pad + (P.get(k)[0] - x0) * sx);
    const Y = (k) => posR ? H / 2 - (P.get(k)[1] - (y0 + y1) / 2) * s : H - pad - (P.get(k)[1] - y0) * (y1 === y0 ? 0 : sy);
    // the element pointed at: its down-set and up-set
    const below = new Set(), above = new Set();
    const walk = (k, m, seen) => { if (seen.has(k)) return; seen.add(k); for (const n of m.get(k)) walk(n, m, seen); };
    if (hot) { walk(hot, down, below); walk(hot, up, above); }
    const on = (k) => !hot || below.has(k) || above.has(k);
    const g = bloomGroup(svg);
    for (const [a, b] of edges) {
      const both = hot && ((below.has(a) && below.has(b)) || (above.has(a) && above.has(b)));
      svgEl("line", { x1: X(a), y1: Y(a), x2: X(b), y2: Y(b), stroke: both ? C.pale : C.edge, "stroke-width": both ? 1.8 : 1.1,
                      opacity: hot && !both ? 0.18 : 0.9 }, g);
    }
    for (const k of nodes.keys()) {
      const x = X(k), y = Y(k), hit = S.hits && S.hits.has(k);
      const c = svgEl("circle", { cx: x, cy: y, r: k === hot ? 7 : 5, fill: "#000", stroke: hit || k === hot ? C.pale : C.glow,
                                  "stroke-width": k === hot ? 2.2 : 1.5, opacity: on(k) ? 1 : 0.25 }, g);
      c.style.cursor = "pointer";
      c.onmouseenter = () => { hot = k; draw(); };
      c.onmouseleave = () => { hot = null; draw(); };
      svgEl("text", { x: x + 9, y: y + 4, fill: on(k) ? (k === hot ? C.pale : C.text) : C.dim, "font-size": 12, class: "halo", text: text(k) }, svg);
    }
  }
  draw();
  S.redraw = draw;
}

// ---- regions: the integer points of a constrained relation over two variables
function regionView(v) {
  const which = relSelect(v.rels, draw);
  const svg = svgEl("svg", {}, $("view"));
  el("div", { text: "integer points of each stored constraint" }, $("controls"));
  function draw() {
    svg.innerHTML = "";
    const r = rel(which()), pts = r.points || [], m = r.m;
    const [W, H] = size(), pad = 56;
    const groups = new Map();
    pts.forEach((row) => { const k = row.slice(0, m).map(vtext).join(","); (groups.get(k) || groups.set(k, []).get(k)).push(row); });
    let [lo, hi] = r.point_range;
    if (pts.length) {   // (the extent of the points, a little more)
      const vs = pts.flatMap((row) => [num(row[m]), num(row[m + 1])]);
      lo = Math.max(lo, Math.min(...vs) - 2); hi = Math.min(hi, Math.max(...vs) + 2);
    }
    const nm = (c, d) => (r.columns && r.columns[c]) || d;
    const [X, Y] = axes(svg, W, H, pad, [lo, hi], [lo, hi], `${r.name}: ${nm(m, "X1")}`, nm(m + 1, "X2"));
    const step = (W - 2 * pad) / (hi - lo + 1), stepY = (H - 2 * pad) / (hi - lo + 1);
    [...groups.entries()].forEach(([k, rows], i) => {
      const c = PALETTE[i % PALETTE.length];
      rows.forEach((row) => svgEl("rect", { x: X(num(row[m])) - step / 2, y: Y(num(row[m + 1])) - stepY / 2, width: step, height: stepY, fill: c, "fill-opacity": 0.45 }, svg));
      svgEl("text", { x: W - pad, y: pad + 16 * i, fill: c, "font-size": 12, "text-anchor": "end", text: `${r.name}(${k}${k ? "; " : ""}X1, X2)` }, svg);
    });
    if (!pts.length) svgEl("text", { x: W / 2, y: H / 2, fill: C.dim, "text-anchor": "middle", text: `no integer points in ${lo}…${hi}` }, svg);
  }
  draw();
  S.redraw = draw;
}

// ---- answers: a program evaluated on demand has no model to draw; the answers of the queries
// written in its file are its pictures. Lists are rows of cells; a list that is a permutation of
// 0..n-1 (a placement of n queens, one per row) is drawn as a board too.
const isBoard = (v) => v && typeof v === "object" && "l" in v && !v.tail && v.l.length >= 4 &&
  v.l.every((x) => Number.isInteger(x) && x >= 0 && x < v.l.length) && new Set(v.l).size === v.l.length;
function valueEl(v) {
  if (v && typeof v === "object" && "l" in v) {
    const s = el("span", { class: "cells" + (v.l.length ? "" : " empty") });
    if (!v.l.length) el("span", { class: "c", text: "[ ]" }, s);
    v.l.forEach((x) => el("span", { class: "c", text: vtext(x) }, s));
    if (v.tail) el("span", { class: "tail", text: "| " + vtext(v.tail) }, s);
    return s;
  }
  return el("span", { class: typeof v === "number" || (v && typeof v === "object" && "f" in v) ? "num" : "atom", text: vtext(v) });
}
function boardEl(v, caption) {
  const n = v.l.length, c = Math.max(14, Math.min(26, Math.floor(200 / n)));
  const b = el("div", { class: "board" });
  const svg = svgEl("svg", { width: n * c + 2, height: n * c + 2, viewBox: `-1 -1 ${n * c + 2} ${n * c + 2}` }, b);
  for (let r = 0; r < n; r++) for (let k = 0; k < n; k++)
    svgEl("rect", { x: k * c, y: r * c, width: c, height: c, fill: (r + k) % 2 ? "#2a1a0d" : "#3a2512" }, svg);
  svgEl("rect", { x: 0, y: 0, width: n * c, height: n * c, fill: "none", stroke: C.line2 }, svg);
  v.l.forEach((x, r) => {
    svgEl("circle", { cx: x * c + c / 2, cy: r * c + c / 2, r: c * 0.36, fill: "#ff8a1c44" }, svg);
    svgEl("circle", { cx: x * c + c / 2, cy: r * c + c / 2, r: c * 0.24, fill: C.hi, stroke: C.pale, "stroke-width": 1 }, svg);
  });
  el("span", { class: "cap", text: caption }, b);
  return b;
}
function answersView() {
  const view = $("view");
  view.classList.add("scroll");
  const box = el("div", { class: "answers" }, view);
  for (const a of S.data.answers || []) {
    const card = el("div", { class: "acard", title: "ask it (the answer below the queries)" }, box);
    card.style.cursor = "pointer";
    card.onclick = () => { const li = [...$("qlist").children].find((x) => x.lastChild.textContent === a.goal); if (li) li.click(); };
    const h = el("h4", {}, card);
    if (a.rows.length) el("span", { class: "count", text: `${a.count} answer${a.count === 1 ? "" : "s"}` }, h);
    el("span", { class: "q", text: "?-" }, h);
    h.append(a.goal);
    if (!a.names.length || !a.rows.length) {   // (yes / no, a count printed, or an error)
      el("div", { class: "none", text: a.lines.filter((x) => !/^\s*$/.test(x)).join("  ") || "no answers" }, card);
      continue;
    }
    const boards = a.rows.every((row) => row.some(isBoard));
    const list = el("div", { class: "alist" + (boards ? " boards" : "") }, card);
    if (boards) card.classList.add("wide");
    for (const row of a.rows.slice(0, boards ? 40 : 60)) {
      if (boards) {
        const i = row.findIndex(isBoard);
        list.appendChild(boardEl(row[i], row.map((x, k) => `${a.names[k]} = ${vtext(x)}`).filter((_, k) => k !== i).join(", ") || vtext(row[i])));
        continue;
      }
      const r = el("div", { class: "arow" }, list);
      row.forEach((x, k) => {
        const bd = el("span", { class: "abind" }, r);
        el("span", { class: "v", text: a.names[k] }, bd);
        el("span", { class: "eq", text: "=" }, bd);
        bd.appendChild(valueEl(x));
      });
    }
    if (a.count > (boards ? 40 : 60)) el("div", { class: "none", text: `… and ${a.count - (boards ? 40 : 60)} more` }, card);
  }
}

// ---- tables: every relation
function tableView(v) {
  const view = $("view");
  view.classList.add("scroll");
  const box = el("div", { class: "tables" }, view);
  const ctl = $("controls");
  const filt = el("input", { placeholder: "filter…", style: "width:200px" }, ctl);
  function draw() {
    box.innerHTML = "";
    const f = filt.value.trim().toLowerCase();
    for (const name of v.rels) {
      const r = rel(name);
      if (!r) continue;
      const h = el("h3", { text: `${r.name}/${r.arity}` }, box);
      el("span", { text: `${r.count} rows${r.derived ? "" : " · facts"}${r.constrained ? " · constrained (" + r.domain + ")" : ""}` }, h);
      const t = el("table", { class: "rel" }, box);
      const head = el("tr", {}, t);
      r.types.forEach((ty, i) => el("th", { text: `${(r.columns && r.columns[i]) || i + 1}: ${ty}` }, head));
      let shown = 0;
      for (const row of r.rows) {
        const txt = row.map(vtext);
        if (f && !txt.join(" ").toLowerCase().includes(f)) continue;
        if (++shown > 400) break;
        const tr = el("tr", { title: "why does this tuple hold? (click)" }, t);
        tr.onclick = () => openWhy({ pred: r.name, row });
        if (S.hits && row.length && row.every((x) => S.hits.has(key(x)))) tr.className = "hit";
        txt.forEach((x) => el("td", { text: x }, tr));
      }
      if (shown > 400 || r.count > r.rows.length) el("div", { class: "more", text: `(showing the first rows of ${r.count})` }, box);
    }
  }
  filt.oninput = draw;
  draw();
  S.redraw = draw;
}

// ------------------------------------------------------------------ the file follows the page
function listen() {
  if (pdl.static) {   // (no server: no files to follow, nothing to save)
    $("live").hidden = true;
    $("save").hidden = true;
    $("run").title = "evaluate the edited source in your browser (Ctrl/⌘-Enter)";
    return;
  }
  const es = new EventSource("api/events?since=" + S.version);
  es.addEventListener("changed", async (ev) => {
    const msg = JSON.parse(ev.data);
    S.version = msg.version;
    const live = $("live");
    live.classList.add("flash"); setTimeout(() => live.classList.remove("flash"), 600);
    await loadPrograms();
    if (msg.names.includes(S.name)) {
      if (S.dirty) {
        const b = $("banner");
        b.hidden = false;
        b.textContent = `${S.name} changed on disk - Revert to load it`;
        setTimeout(() => (b.hidden = true), 6000);
      } else {
        openProgram(S.name, null, true);
      }
    }
  });
  es.onopen = () => $("live").classList.remove("off");
  es.onerror = () => $("live").classList.add("off");
}
document.addEventListener("keydown", (e) => {   // (space: play / pause a picture with stages)
  if (e.key === " " && S.play && !/^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(document.activeElement.tagName)) { e.preventDefault(); S.play(); }
});
let relayoutT = null;
function relayout() {   // the picture drawn again for the view's new size (a graph keeps its places)
  clearTimeout(relayoutT);
  relayoutT = setTimeout(() => { if (S.data && allViews().length && !(allViews()[S.view] || {}).keep) select(S.view); }, 120);
}
window.addEventListener("resize", relayout);

(async function main() {
  await loadPrograms();
  const want = decodeURIComponent(location.hash.slice(1));
  const first = S.programs.find((p) => p.name === want) || S.programs[0];
  if (first) await openProgram(first.name);
  listen();
  window.addEventListener("hashchange", () => {   // (a link to another program: #dir/name.lp)
    const name = decodeURIComponent(location.hash.slice(1));
    if (name !== S.name && S.programs.some((p) => p.name === name)) openProgram(name);
  });
})();
