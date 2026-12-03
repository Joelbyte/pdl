// pdl.js - run a pdl program from a web page: <script src="static/pdl.js"> (relative to the site
// root: a program's page in app/DIR/ loads ../../static/pdl.js).
//
//   const rules = await pdl.open("games/siege/siege.lp");          // compiled once, on the server
//   const a = await rules.run({ piece: [[0, "king", 7, 7]], enemy: [] },   // replace these facts
//                             ["move", "go"]);                // and read these relations
//   a.move  -> [[0, 6, 7], ...]      a.ms -> { set, run, read, total }
//
// A simulation keeps its state in the engine: options carry {state: "next_state"} (after each
// run the derived next state becomes the state's facts), steps (runs per call), once (facts
// that hold for the first run only: a spark, a click), columns (answers as typed arrays:
// a.u -> {n, cols: [Int32Array | Float32Array | [symbol values]]}, for large fields):
//   const sim = await pdl.open("simulation/fire/fire.lp");
//   const a = await sim.run({ spark: [[40, 3, 1.0]] }, ["u", "amount"],
//                           { carry: { f: "f1", g: "g1", fuel: "fuel1" }, steps: 2, once: ["spark"], columns: true });
//
// Values: numbers are integers (or floats), strings are symbols (atoms), and come back the
// same way (a string "text" as its text; terms as {t: functor, a: [args]}, lists as
// {l: [items]}). A run recomputes only what depends on facts that changed (relations given
// with the same rows again are free).
// pdl.view("algebra/02_post/post.view") opens a view (an app's page as rules, pdl/view.py; static/view.js
// draws it). rules.reload(source) compiles new source text (null: the file again), keeping the session's
// place; a session the server forgot (it restarted) is opened again on the next run.
//
// Where pdl runs: served by pdl web, on the server (HTTP, pdl/web/server.py: api()). In the
// static site (pdl web --export: GitHub Pages), window.PDL_STATIC is set (static/site.js) and the
// same api() runs in the browser: static/worker.js loads Pyodide, pdl and the example files, with
// pdl/numpy_torch.py for PyTorch. pdl.call(method, path, query, body) is that API for both; the
// pages of pdl web (app.js) use it too. pdl.onstatus(message) hears how loading goes.
"use strict";
(function () {
  const script = document.currentScript ? new URL(document.currentScript.src, location.href) : new URL(location.href);
  const ROOT = new URL("..", script).href;   // (the site root: static/..)
  const STATIC = window.PDL_STATIC || null;
  let worker = null, ready = null, seq = 0;
  const waiting = new Map();
  const status = (msg) => { try { (window.pdl && window.pdl.onstatus || (() => {}))(msg); } catch (e) { /* (a page's hook) */ } };

  function startWorker() {   // (the static site: pdl in the browser, loaded once, on first use)
    if (ready) return ready;
    worker = new Worker(ROOT + "static/worker.js");
    ready = new Promise((resolve, reject) => {
      worker.onmessage = (e) => {
        const m = e.data;
        if (m.status) return status(m.status);
        if (m.ready) { status(null); return resolve(); }
        if (m.failed) return reject(new Error(m.failed));
        const w = waiting.get(m.id);
        waiting.delete(m.id);
        if (w) w(m);
      };
      worker.onerror = (e) => reject(new Error(e.message || "the worker failed to start"));
    });
    worker.postMessage({ init: { root: ROOT, pyodide: STATIC.pyodide, roots: STATIC.roots } });
    return ready;
  }
  const json = async (url) => {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${url}: ${r.status}`);
    return r.json();
  };
  const fileName = (name) => name.replace(/[^A-Za-z0-9_.-]/g, "--") + ".json";

  async function call(method, path, query = {}, body = {}) {
    if (!STATIC) {
      const qs = new URLSearchParams(query).toString();
      const r = await fetch(ROOT + path.slice(1) + (qs ? "?" + qs : ""), method === "GET" ? {} :
        { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const j = await r.json();
      if (!r.ok || (j.error && typeof j.error === "string")) throw new Error(j.error || r.statusText);
      return j;
    }
    // the static site: what was computed when it was built, else pdl in the browser
    if (method === "GET" && path === "/api/programs") return json(ROOT + "programs.json");
    if (method === "GET" && path === "/api/program" && !query.device) return json(ROOT + "programs/" + fileName(query.name));
    if (path === "/api/save") throw new Error("this page runs in your browser: edits are not saved (copy the source)");
    await startWorker();
    const id = ++seq;
    const tSent = performance.now();
    const m = await new Promise((resolve) => { waiting.set(id, resolve); worker.postMessage({ id, method, path, query, body }); });
    if (m.t && m.body && typeof m.body === "object")   // (the worker's times, and the round trip to it: ?perf=1)
      Object.defineProperty(m.body, "__t", { value: Object.assign({ roundtrip: performance.now() - tSent }, m.t) });
    if (m.code !== 200) {
      if (m.body && m.body.trace) console.warn("pdl:", m.body.trace);
      throw new Error((m.body && m.body.error) || `error ${m.code}`);
    }
    return m.body;
  }
  const post = (path, body) => call("POST", path, {}, body);

  function bytes(b64) {
    const s = atob(b64), a = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) a[i] = s.charCodeAt(i);
    return a.buffer;
  }
  const TYPED = { f32: Float32Array, f64: Float64Array, i8: Int8Array, i16: Int16Array, i32: Int32Array, u8: Uint8Array, u16: Uint16Array };
  function columns(c) {   // {n, columns: [{t, b64, values, ix}]} -> {n, cols: [typed arrays | value lists]}
    const cols = c.columns.map((x) => {
      if (x.t !== "sym") return new TYPED[x.t](bytes(x.b64));
      const ix = new TYPED[x.ix || "i32"](bytes(x.b64));
      return Array.from(ix, (i) => x.values[i]);
    });
    return { n: c.n, cols };
  }
  const isCols = (x) => x && !Array.isArray(x) && Array.isArray(x.columns);

  class Session {
    constructor(name, opts) {
      this.name = name;
      this.source = opts.source || null;
      this.device = opts.device || null;
      this.view = !!opts.view;   // (a view, NAME.view: its includes' texts in sources)
      this.sources = opts.sources || null;
      this.id = null;
      this.info = null;
      this.runs = 0;
    }
    async open() {
      this.info = this.view ? await post("/api/view/open", { name: this.name, sources: this.sources, device: this.device, keep: this.keep })
        : await post("/api/session/open", { name: this.name, source: this.source, device: this.device });
      this.id = this.info.id;
      return this;
    }
    async reload(source = null) {   // new rules (on an error the old session stays); a view: {file: text}
      const keep = [this.source, this.sources, this.id, this.info];
      if (this.view) { this.sources = source; this.keep = this.id; } else this.source = source;   // (a view's state goes on)
      try { await this.open(); } catch (e) { [this.source, this.sources, this.id, this.info] = keep; throw e; }
      return this;
    }
    async run(facts = {}, want = [], opts = {}) {
      const t0 = performance.now();
      const body = Object.assign({ id: this.id, facts, want }, opts);
      let r;
      try {
        r = await post("/api/session/run", body);
      } catch (e) {
        if (!/no such session/.test(e.message)) throw e;
        await this.open();   // (the server forgot it: a fresh session - a simulation starts over)
        body.id = this.id;
        r = await post("/api/session/run", body);
      }
      this.runs++;
      const out = r.answers;
      for (const k of Object.keys(out))   // (answers sent as columns: all of them, or those named in columns)
        if (isCols(out[k])) out[k] = columns(out[k]);
        else if (out[k] && out[k].diff) for (const d of ["add", "del"]) if (isCols(out[k][d])) out[k][d] = columns(out[k][d]);
      out.ms = Object.assign({ total: performance.now() - t0 }, r.ms, r.__t ? { worker: r.__t } : {});
      if (r.later) out.later = true;   // (a view's program beside left a long run for the next request)
      return out;
    }
  }

  window.pdl = Object.assign(window.pdl || {}, {
    async open(name, opts = {}) { return new Session(name, opts).open(); },
    // a view (pdl/view.py): its session's info has state {p: next} and events; a step is
    // run(events, scene, {settle: info.state, once: info.events})
    async view(name, opts = {}) { return new Session(name, Object.assign({}, opts, { view: true })).open(); },
    call,
    static: !!STATIC,
    root: ROOT,
  });
})();
