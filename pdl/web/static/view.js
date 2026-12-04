// view.js - the page of a view (NAME.view: an app's page as rules, pdl/view.py). It knows
// nothing of any one app: it runs the view, draws the scene the rules derive (with vec.js, in
// the view's theme), and sends what the user does back as events.
//
// The scene (relations of the view; Id: any value, R: a region; Text: an atom, string, number
// or list - a list is shown joined by ", ", join(Sep, List) by Sep; O and I: any values, sorted):
//   page     title(T)  subtitle(T)  status(T)  theme(Name)  theme_token(Var, Value)  tween(Ms) (how long a
//            point takes to its new place)  tween_ease(out) (a move off at once and settling, else
//            eased in and out)
//            Themes: pdl (the default: theme.css), plato, and plato1 (plato in one bit: every dot
//            lit or dark - rasters dithered, series as fill patterns and dashes; see oneBitPen); a
//            token sets a theme.css variable (theme_token('p-hi', "#ffd9a0"), theme_token(mono, "...")).
//   regions  region(R, X0, Y0, X1, Y1)  region_order(R, O)  (none given: main, 0..1000 both ways;
//            Y1 < Y0: y up). Regions share the stage in rows (or columns), in their order, as fits best.
//            camera(R, X, Y, W, H): R shows a W x H window around (X, Y), kept inside R and
//            following it smoothly; camera_on(R, Id): the window round point Id as it is drawn (as it
//            moves, not where it is going); point_size(R, D): a point of size 1 in R is D wide (its units);
//            region_scale(R, F): R's place on the stage F times the usual size;
//            region_overlay(R): R over the others, alone and large in the stage's middle, and
//            the rest out of focus behind it (an inventory, a map unfolded)
//   points   node(Id, X, Y) (in main), node(R, Id, X, Y), layer(Id, Y, Hint) / layer(R, Id, Y, Hint)
//            (on the row Y, the rows in Hint's order, then evened towards their neighbours),
//            with(Id, Other) (at Other's place); foresee(Key, Id, X, Y): on Key, Id is to be at
//            X, Y - the page sets it off there at once, the step's answer then carrying it on from
//            where it is (or back: a step foreseen wrongly is a bump); foresee_play(Key, Id, Seq) and
//            foresee_effect(Key, Kind, Id): on Key, Id plays the move Seq (fig_seq), or shows the
//            effect Kind, at once - the answer's own of the same, while that one is under way,
//            is it (a blow: the swing at once, what it does with the answer). Their looks: label(Id, T)  sublabel(Id, T) (a second,
//            smaller line under the label)  size(Id, S)
//            shape(Id, Shape)  color(Id, Col)  glyph(Id, Name) (vec.GLYPHS, or glyph_path(Name,
//            SvgPathData): one of the view's own, in a 24-unit box centred on 0; or dots(Name, Row,
//            Text): a picture of plasma dots, a row of text a row of dots, '#' lit - PLATO's own
//            characters, filling the box)  fill(Id)  dim(Id)
//            halo(Id)  dot(Id)  mark(Id, T)  hide(Id) (drawn only while it moves); marks
//            cursor(Id)  pulse(Id)  frame(Id)  flash(Id) (when a move ends)
//            countdown(Id, T0, T1) (an arc running out from time T0 to T1, page ms)
//   edges    edge(A, B) between points, edge_style(A, B, lit | dotted | straight | arrow),
//            edge_mark(A, B, T); an edge that would pass through a point is bent around it
//            (straight: never)
//   shapes   line(R, Id, X1, Y1, X2, Y2)  polyline(R, Id, I, X, Y) (closed(Id): a polygon)
//            curve(R, Id, X1, Y1, X2, Y2, Bow)  arc(R, Id, X, Y, Rad, A0, A1) (degrees)
//            box(R, Id, X0, Y0, X1, Y1)  text(R, Id, X, Y, T)  arrow(Id) (a head at the end)
//   3-D      view3(R, Yaw, Pitch): R's polygons are in space (x right, y up, z towards you, around
//            R's middle), seen turned Yaw then Pitch degrees; a drag in R turns them about (unless
//            pointer(R)), a double click turns them back. poly3(R, Id, I, X, Y, Z): a polygon, its
//            corners in I's order (drawn only from the side where they go counter-clockwise);
//            solid(Id, S): its solid (solids are drawn far to near, each one's polygons together;
//            else every polygon is one); style: tone, fill, fill_alpha, width, alpha, lit (true:
//            brighter where the light falls). turn3(Key, S, AX, AY, AZ, Deg, Ms): once, when Key
//            first appears, solid S comes to its place turning Deg degrees about the axis
//            (AX, AY, AZ) through R's middle, in Ms ms
//   cells    cells(R, Layer, X, Y, V): a raster, cell (X, Y) covering X..X+1, Y..Y+1; V a
//            number through ramp(Layer, heat | signed | glow | tint(Tone)) (heat: 0..1;
//            signed: -1..1; glow: heat's colour, as much light as V; tint: the tone, V its
//            alpha), or a colour. style(Layer, blend, add): added as light; smooth: scaled
//            smoothly; soften (R, in cells): sampled finer and blurred, light's gradients and soft
//            shadows with no cells' squares; fade: one picture eases into the next; flicker (0..1): its strength
//            wavers as firelight does (still, if the reader asks for less motion)
//   slides   slide(R, Id, X0, Y0, X1, Y1, File): a picture (beside the view) behind the panel's
//            drawing, filling X0..X1, Y0..Y1 of R; style alpha, shade (0..1: darkened, still
//            opaque), layer (a number: higher ones over lower; none: 0), and hum (a strength,
//            1 the usual): projected live - the lamp breathing and now and then fluttering, its
//            hot spot drifting, a faint bar of mains hum rolling down (still, if the reader
//            asks for less motion); blood (0..1): a red wash and rim beating lub-dub with the
//            music's heartbeat (pdlSound.pulse()), or every beat ms (style beat) with no music;
//            wave (0..1): a curve running along the slide's foot, beating with the heartbeat - a
//            sine at 1 (all is well), a sawtooth at 0 (all is not), jittering as it goes bad;
//            wave_level (1..8: its colour, cold red to warm white), wave_shift (a new value: the
//            curve throbs - positive, warm and swelling; negative, red and jagged)
//   curtains curtain(R, Id, X0, Y, X1, H): an aurora's light - thin rays from the line Y (X0..X1),
//            H high, swaying and brightening in waves (style tone: the foot's colour, tone2: the
//            top's, alpha, speed); drawn frame by frame, added as light
//   swarms   swarm(R, Id, Max): up to Max particles in R, carried by swarm_field(Id, X, Y, VX, VY)
//            (cell X, Y; units a second; between cells, bilinear); swarm_source(Id, X, Y, W):
//            where they appear (W a second, or, without swarm_life, a weight); swarm_sink(Id,
//            X, Y): where they end (as at a cell without a field); swarm_life(Id, S): they age
//            out after about S s (else there are Max of them, appearing again at a source);
//            swarm_drift(Id, VX, VY), swarm_jitter(Id, J), swarm_wrap(Id) (across x);
//            swarm_still(Id): they stay where they are (a paused simulation). Drawn as streaks
//            along their flight (style: tone, width)
//   style    style(Id, Key, Value) for points, edges (Id: e(A, B)), shapes and layers: tone
//            (hot hi line mid dim faint ghost text soft muted ok bad s0..s6, or "#rrggbb"),
//            width, dash (a list), fill, fill_alpha, alpha, size, glow (true | false), round,
//            anchor, font, appear (Ms: a shape or point new to the scene fades in, a shape gone
//            fades out), z (a point drawn under those of a higher z; else 0); and for points
//            that move: hop (a hop on each move, its height in the point's sizes), trail (N
//            afterimages along a move), dust (a puff where it set off); spin (a glyph turning,
//            degrees a second), shimmer (a picture of dots: a gleam crossing it now and then)
//   effects  effect(Key, Kind, Id): once, when Key first appears; at a place: effect(Key, Kind, R,
//            X, Y). Kinds: burst (a ring), shake, float(T) (rising words), slash / slash(Tone) /
//            slash(Tone, Delay) (an arc swept across it: a blow), zap(X, Y) / zap(X, Y, Delay) (a
//            flickering bolt from it to X, Y in its region), ring(Tone) (rings and rising sparks:
//            healing), block (a shield's outline, flashing), lunge(X, Y) (the point leans towards
//            X, Y of its region and back: a blow, a bump), rays(Tone) (rays and a square flung
//            out: a reward), guard(DX, DY) (a shield's curve raised on that side), spark (a blow
//            turned), streak(DX, DY) (speed lines: flung that way), missile(X, Y) (an orb flying
//            from it to X, Y, a starburst there), arc(X, Y) (a leap's high arc of embers from it to
//            X, Y, dust at both ends), whirl (blades of light spinning round it). Delay: ms after it appears
//   panels   panel(P, Title, Order)  bar(P) (in the header)  card(P) (over the stage)
//            each panel's lines by O, each line's pieces by I:
//            span(P, O, I, Style, T)   Style: plain key strong big note hot cursor (T, then a glowing
//                                      cursor: someone is answering), mark (a word marked: glowing,
//                                      underlined) mark_told (marked, quieter), mark_locked (marked, a padlock: not yet), or a tone (bad, ok, ...);
//                                      a line with a mark flows as text (its pieces with no gap between)
//            tag(P, O, I, T, on | off)  icon(P, O, I, Shape, Col)  link(P, O, I, Id, T)
//            button(P, O, I, Id, Label)  cell(P, O, I, Id, Top, Big)  option(P, O, Id, T)
//            field(P, O, I, Id, Hint) (a text field; field_clear(P, Id): emptied after Enter)  range(P, O, I, Id, Min, Max, Value)
//            meter(P, O, I, Fraction, Tone) (a bar, filled by Fraction)
//            on(P, Id) (a button lit, the option chosen)  off(P, Id) (disabled)
//            button_note(P, Id, T)  tip(P, Id or I, T)
//   input    key(K) (the keys the view takes, atoms: g, 'G', space, arrowleft, enter, escape,
//            'alt+u', ...)  pointer(R) (presses and drags in R are events)  hover(R) (so is the
//            pointer's place)
//   time     timer(Id, Ms): ticked(Id) every Ms ms while it holds; alarm(Id, T): rang(Id) once,
//            at the page's time T (ms, as now/1 gives it)
//   sound    sound(Key, Name) / sound(Key, Name, Delay): a sound, when Key appears (Delay ms on);
//            music(Mood) the music while it holds; music_level(Name, V) how things stand, 0..1,
//            as the music follows them - made in the browser by static/sound.js (its names, moods
//            and levels are listed there); a ♪ button and a volume slider in the header
// Events: clicked(P, Id) - a button, cell or link of panel P; clicked(node, Id) a point
// (clicked(node, none): away from any); chose(P, Id) an option; typed(P, Id, Text) (enter in a
// field: Text a string); slid(P, Id, V) (a range); pressed(K) a key (an atom, as in key/1); down(R, X, Y), drag(R, X, Y) (every
// point since the last step: one row each), up(R, X, Y), point(R, X, Y) (region coordinates);
// ticked(Id), rang(Id). Every step also gives now(T) (the page's clock, ms) and seed(S) (a
// random number). Events wait their turn, one step each, in order (a timer's tick, the
// pointer's place and a drag's points, while one waits, are one).
"use strict";

const $ = (id) => document.getElementById(id);
const Q = new URLSearchParams(location.search);
const NAME = decodeURIComponent(location.href.slice(pdl.root.length).split(/[?#]/)[0].replace(/^app\//, "").replace(/\.html$/, ""));
const PROGRAM = Q.get("program");   // (the program the editor shows: its text in place of the include)
const SCENE = ["theme/1", "theme_token/2", "tween/1", "timer/2", "alarm/2", "key/1", "pointer/1", "hover/1",
  "title/1", "subtitle/1", "status/1", "region/5", "region_order/2", "region_scale/2", "region_overlay/1", "camera/5", "camera_on/2", "point_size/2", "tween_ease/1",
  "view3/3", "poly3/6", "solid/2", "turn3/7", "glyph_path/2", "dots/3", "fig_grid/2", "fig_part/4", "fig_limb/9", "fig_bend/10", "fig_oval/6",
  "fig_pt/5", "fig_round/3", "fig_line/3", "fig_fine/2", "fig_gap/2", "fig_dots/2", "fig_ghost/2", "fig_seq/4", "foresee/4", "foresee_play/3", "foresee_effect/3", "meter/5",
  "node/3", "node/4", "layer/3", "layer/4", "with/2", "label/2", "sublabel/2", "size/2", "shape/2", "color/2", "glyph/2", "fill/1",
  "dim/1", "halo/1", "dot/1", "mark/2", "hide/1", "cursor/1", "pulse/1", "frame/1", "flash/1", "countdown/3",
  "edge/2", "edge_style/3", "edge_mark/3", "line/6", "polyline/5", "closed/1", "curve/7", "arc/7", "box/6", "text/5",
  "arrow/1", "cells/5", "ramp/2", "slide/7", "style/3", "effect/3", "effect/5", "swarm/3", "swarm_field/5", "swarm_source/4",
  "swarm_sink/3", "swarm_life/2", "swarm_drift/3", "swarm_jitter/2", "swarm_wrap/1", "swarm_still/1", "curtain/6",
  "panel/3", "bar/1", "card/1", "span/5", "tag/5", "icon/5", "link/5", "button/5", "cell/6", "option/4", "field/5", "field_clear/2",
  "range/7", "on/2", "off/2", "button_note/3", "tip/3", "sound/2", "sound/3", "music/1", "music_level/2"];   // (with arities: a program may use a name otherwise)
const COLUMNS = ["cells/5", "swarm_field/5", "swarm_source/4"];   // (sent as typed columns: rasters and fields are large)

// ------------------------------------------------------------------ values
const K = (v) => JSON.stringify(v && typeof v === "object" && "f" in v && Number.isInteger(v.f) ? v.f : v);   // (2.0 is 2)
const num = (v) => typeof v === "number" ? v : v && typeof v === "object" && "f" in v ? v.f : NaN;
const numText = (x) => Number.isInteger(x) ? String(x) : String(parseFloat(x.toPrecision(7)));   // (float32: no noise)
function txt(v) {
  if (v == null) return "";
  if (typeof v === "number") return numText(v);
  if (typeof v !== "object") return String(v);
  if ("f" in v) return numText(v.f);
  if ("l" in v) return v.l.map(txt).join(", ");
  if (v.t === "join" && v.a.length === 2) return (v.a[1].l || [v.a[1]]).map(txt).join(txt(v.a[0]));
  return `${v.t}(${v.a.map(txt).join(", ")})`;
}
function cmp(a, b) {   // (the standard order of terms, nearly: numbers, then atoms, then terms)
  const rank = (v) => typeof v === "number" || (v && typeof v === "object" && "f" in v) ? 0 : typeof v === "string" ? 1 : 2;
  const ra = rank(a), rb = rank(b);
  if (ra !== rb) return ra - rb;
  if (ra === 0) return num(a) - num(b);
  if (ra === 1) return a < b ? -1 : a > b ? 1 : 0;
  const la = a.l || a.a || [], lb = b.l || b.a || [];
  if (la.length !== lb.length) return la.length - lb.length;
  if ((a.t || "") !== (b.t || "")) return (a.t || "") < (b.t || "") ? -1 : 1;
  for (let i = 0; i < la.length; i++) { const c = cmp(la[i], lb[i]); if (c) return c; }
  return 0;
}
const plain = (v) => v && typeof v === "object" ? ("f" in v ? v.f : "l" in v ? v.l.map(plain) : v) : v;
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ------------------------------------------------------------------ themes
const MONO = "IBM Plex Mono, ui-monospace, SF Mono, Menlo, monospace";
const PLATO = "#ff9a1f";   // (PLATO IV's orange: the plato themes' line - theme.css's --p, #ff9f45, is pdl's own amber)
const THEMES = {
  pdl: {},   // (theme.css as it is)
  plato: { "p-hot": "#fff3dc", "p-hi": "#ffd9a0", p: PLATO, "p-mid": "#c9700f", "p-dim": "#8a4a0c", "p-faint": "#3d1d06",
           "p-ghost": "#2a1404", text: "#ffd9a0", soft: "#ff9a1f", dim: "#8a4a0c", faint: "#5a300a", line: "#2a1404",
           line2: "#4a2708", panel: "#000000", title: MONO, sans: MONO, bloom: "2.5px", "bloom-alpha": ".85", radius: "0px",
           // (one orange: the other phosphors - the series s1..s6, ok, bad - as brightnesses of it; in one bit
           // the series are patterns instead, see SERIES_FILLS)
           teal: "#ffd9a0", sky: "#c9700f", rose: "#fff3dc", lime: "#8a4a0c", lilac: "#e8a85a", sand: "#a85c10",
           ok: "#ffd9a0", bad: "#fff3dc" },
};
const ONE_BIT = { plato1: "plato" };   // (a theme in one bit: its base theme's look, each dot lit or dark)
let themeKey = null, ONEBIT = false;
function applyTheme(S) {   // true: a new theme (the pens are made again)
  const key = K([S.theme, S.bits, [...S.tokens]]);
  if (key === themeKey) return false;
  themeKey = key;
  ONEBIT = S.bits === 1; bitPatterns.clear();
  if (ONEBIT) document.body.dataset.bits = "1"; else delete document.body.dataset.bits;
  const root = document.documentElement;
  for (const p of [...root.style]) if (p.startsWith("--")) root.style.removeProperty(p);
  for (const [k, v] of Object.entries(THEMES[S.theme] || {})) root.style.setProperty("--" + k, v);
  for (const [k, v] of S.tokens) root.style.setProperty("--" + k, v);
  document.body.dataset.theme = S.theme;
  vec.theme(true);
  return true;
}
const colour = (c) => vec.color(c == null || c === "plasma" || c === "orange" || (ONEBIT && SERIES.test(c)) ? "line" : c);   // (plasma: the theme's line; one bit: a series too)

// ------------------------------------------------------------------ the scene, from the view's answers
function rowsOf(a) {   // (rows, or columns turned back to rows)
  if (!a) return [];
  if (Array.isArray(a)) return a;
  const out = [];
  for (let i = 0; i < a.n; i++) out.push(a.cols.map((c) => c[i]));
  return out;
}
const BASES = SCENE.map((p) => p.split("/")[0]);
const keyOf = (r) => {   // (an answer's key: its name, or name/n where two arities are asked)
  const [b, n] = r.split("/"), twice = BASES.filter((x) => x === b).length > 1;
  return !twice ? b : n ? r : SCENE.find((p) => p.startsWith(b + "/"));
};
const FIG_RELS = ["fig_grid", "fig_part", "fig_limb", "fig_bend", "fig_oval", "fig_pt", "fig_round", "fig_line", "fig_fine", "fig_gap",
                  "fig_dots", "fig_ghost"];   // (all that readFigs reads)
let figMemo = null;
function build(A) {
  const rows = (r) => rowsOf(A[keyOf(r)]);
  const one = (r) => rows(r).length ? rows(r)[0][0] : null;
  const th = txt(one("theme") || "pdl");
  const S = { theme: ONE_BIT[th] || th, bits: ONE_BIT[th] ? 1 : 0, tokens: new Map(rows("theme_token").map(([k, v]) => [txt(k), txt(v)])),
    tween: one("tween") != null ? num(one("tween")) : 1500, title: one("title") != null ? txt(one("title")) : null,
    subtitle: txt(one("subtitle")), status: txt(one("status")), regions: new Map(), nodes: new Map(), edges: new Map(),
    shapes: [], cells: new Map(), effects: [], keys: new Set(rows("key").map(([k]) => txt(k))),
    pointer: new Set(rows("pointer").map(([r]) => K(r))), hover: new Set(rows("hover").map(([r]) => K(r))), panels: new Map() };
  for (const [r, x0, y0, x1, y1] of rows("region")) S.regions.set(K(r), { r, k: K(r), x0: num(x0), y0: num(y0), x1: num(x1), y1: num(y1), o: r });
  for (const [r, o] of rows("region_order")) { const R = S.regions.get(K(r)); if (R) R.o = o; }
  for (const [r, x, y, w, h] of rows("camera")) { const R = S.regions.get(K(r)); if (R) R.cam = { x: num(x), y: num(y), w: num(w), h: num(h) }; }
  for (const [r, id] of rows("camera_on")) { const R = S.regions.get(K(r)); if (R) R.camOn = K(id); }
  S.easeOut = txt(one("tween_ease")) === "out";
  for (const [r, d] of rows("point_size")) { const R = S.regions.get(K(r)); if (R) R.ps = num(d); }
  for (const [r, f] of rows("region_scale")) { const R = S.regions.get(K(r)); if (R) R.scale = num(f); }
  for (const [r] of rows("region_overlay")) { const R = S.regions.get(K(r)); if (R) R.over = true; }
  for (const [r, yaw, pitch] of rows("view3")) { const R = S.regions.get(K(r)); if (R) R.v3 = { yaw: num(yaw), pitch: num(pitch) }; }
  for (const [g, d] of rows("glyph_path")) if (vec.GLYPHS[txt(g)] !== txt(d)) vec.glyph(txt(g), txt(d));
  S.dots = new Map();
  for (const [g, i, t] of rows("dots").slice().sort((a, b) => num(a[1]) - num(b[1]))) {
    if (!S.dots.has(txt(g))) S.dots.set(txt(g), []);
    S.dots.get(txt(g)).push(txt(t));
  }
  {   // (the figures: read again only when one of their relations is new - they are tens of thousands of
      // rows, unchanged from step to step: a delta leaves the same answer in place)
    const ins = FIG_RELS.map((r) => A[keyOf(r)]);
    if (!figMemo || ins.some((x, i) => x !== figMemo.ins[i])) figMemo = { ins, figs: readFigs(rows) };
    S.figs = figMemo.figs;
  }
  S.foresee = new Map();   // (key -> the points it sets off at once: [{k, x, y}])
  for (const [key, id, x, y] of rows("foresee")) { const q = txt(key); if (!S.foresee.has(q)) S.foresee.set(q, []); S.foresee.get(q).push({ k: K(id), x: num(x), y: num(y) }); }
  S.foreseePlay = new Map(); S.foreseeFx = new Map();   // (key -> [{k, seq}], [{k, kind}])
  for (const [key, id, q] of rows("foresee_play")) { const k = txt(key); if (!S.foreseePlay.has(k)) S.foreseePlay.set(k, []); S.foreseePlay.get(k).push({ k: K(id), seq: txt(q) }); }
  S.figSeq = new Map();   // (fig_seq(Seq, Step, Pose, Ms): a blow, a pose at a time - the figure G shown as G_Pose for Ms)
  for (const [q, i, p, ms] of rows("fig_seq").slice().sort((a, b) => num(a[1]) - num(b[1]))) {
    if (!S.figSeq.has(txt(q))) S.figSeq.set(txt(q), []);
    S.figSeq.get(txt(q)).push([txt(p), num(ms)]);
  }
  const region = (r) => {
    if (!S.regions.has(K(r))) S.regions.set(K(r), { r, k: K(r), x0: 0, y0: 0, x1: 1000, y1: 1000, o: r });
    return K(r);
  };
  // style/3: by id, for anything drawn
  const styles = new Map();
  for (const [id, k, v] of rows("style")) { const m = styles.get(K(id)) || {}; m[txt(k)] = plain(v); styles.set(K(id), m); }
  S.style = (id) => styles.get(K(id)) || {};
  const node = (id, r) => { const k = K(id); if (!S.nodes.has(k)) S.nodes.set(k, { id, k, r: region(r), size: 1 }); return S.nodes.get(k); };
  for (const [id, x, y] of rows("node")) Object.assign(node(id, "main"), { x: num(x), y: num(y) });
  for (const [r, id, x, y] of rows("node/4")) Object.assign(node(id, r), { x: num(x), y: num(y) });
  for (const [id, y, h] of rows("layer")) Object.assign(node(id, "main"), { layer: num(y), hint: h });
  for (const [r, id, y, h] of rows("layer/4")) Object.assign(node(id, r), { layer: num(y), hint: h });
  for (const [id, o] of rows("with")) { const n = S.nodes.get(K(id)) || node(id, "main"); n.with = K(o); }
  for (const n of S.nodes.values()) if (n.with && S.nodes.has(n.with)) n.r = S.nodes.get(n.with).r;
  const known = (id) => S.nodes.get(K(id));
  const set = (r, f) => { for (const row of rows(r)) { const n = known(row[0]); if (n) f(n, row); } };
  set("label", (n, [, t]) => { n.label = txt(t); });
  set("sublabel", (n, [, t]) => { n.sub = txt(t); });
  set("size", (n, [, s]) => { n.size = num(s); });
  set("shape", (n, [, s]) => { n.shape = txt(s); });
  set("color", (n, [, c]) => { n.color = S.bits && SERIES.test(txt(c)) ? txt(c) : colour(txt(c)); });   // (one bit: a series kept by name, a pattern)
  set("glyph", (n, [, g]) => { n.glyph = txt(g); });
  set("mark", (n, [, t]) => { n.mark = txt(t); });
  set("countdown", (n, [, a, b]) => { n.countdown = [num(a), num(b)]; });
  for (const f of ["fill", "dim", "halo", "dot", "hide", "cursor", "pulse", "frame", "flash"]) set(f, (n) => { n[f] = true; });
  for (const n of S.nodes.values()) n.st = S.style(n.id);
  S.nodeList = [...S.nodes.values()].sort((m, n) => (+m.st.z || 0) - (+n.st.z || 0));   // (style z: drawn in its order, lower first; else as given)
  for (const [x, y] of rows("edge")) S.edges.set(K(x) + ">" + K(y), { a: K(x), b: K(y), style: new Set(), st: S.style({ t: "e", a: [x, y] }) });
  for (const [x, y, s] of rows("edge_style")) { const e = S.edges.get(K(x) + ">" + K(y)); if (e) e.style.add(txt(s)); }
  for (const [x, y, t] of rows("edge_mark")) { const e = S.edges.get(K(x) + ">" + K(y)); if (e) e.mark = txt(t); }
  S.placing = [...S.nodes.values()].some((n) => n.label) || [...S.edges.values()].some((e) => e.mark);   // (labels to place: what is drawn is noted)
  // shapes, each in its region, styled by its id
  const arrows = new Set(rows("arrow").map(([id]) => K(id))), closed = new Set(rows("closed").map(([id]) => K(id)));
  const shape = (kind, r, id, data) => S.shapes.push(Object.assign({ kind, r: region(r), id, st: S.style(id), head: arrows.has(K(id)) }, data));
  for (const [r, id, x1, y1, x2, y2] of rows("line")) shape("line", r, id, { pts: [[num(x1), num(y1)], [num(x2), num(y2)]] });
  const polys = new Map();
  for (const [r, id, i, x, y] of rows("polyline")) {
    const k = K([r, id]);
    if (!polys.has(k)) polys.set(k, { r, id, pts: [] });
    polys.get(k).pts.push([i, num(x), num(y)]);
  }
  for (const p of polys.values()) shape("poly", p.r, p.id, { pts: p.pts.sort((a, b) => cmp(a[0], b[0])).map(([, x, y]) => [x, y]), close: closed.has(K(p.id)) });
  for (const [r, id, x1, y1, x2, y2, bow] of rows("curve")) shape("curve", r, id, { pts: [[num(x1), num(y1)], [num(x2), num(y2)]], bow: num(bow) });
  for (const [r, id, x, y, rad, a0, a1] of rows("arc")) shape("arc", r, id, { pts: [[num(x), num(y)]], rad: num(rad), a0: num(a0), a1: num(a1) });
  for (const [r, id, x0, y0, x1, y1] of rows("box")) shape("box", r, id, { pts: [[num(x0), num(y0)], [num(x1), num(y1)]] });
  for (const [r, id, x, y, t] of rows("text")) shape("text", r, id, { pts: [[num(x), num(y)]], text: txt(t) });
  // 3-D: polygons in space, by solid
  const solidOf = new Map(rows("solid").map(([id, sd]) => [K(id), sd]));
  const p3 = new Map();
  for (const [r, id, i, x, y, z] of rows("poly3")) {
    const k = K([r, id]);
    if (!p3.has(k)) p3.set(k, { r: region(r), id, st: S.style(id), pts: [] });
    p3.get(k).pts.push([i, num(x), num(y), num(z)]);
  }
  S.solids = new Map();   // K(solid) -> {r, s, polys}
  for (const p of p3.values()) {
    p.pts = p.pts.sort((a, b) => cmp(a[0], b[0])).map(([, x, y, z]) => [x, y, z]);
    const sd = solidOf.has(K(p.id)) ? solidOf.get(K(p.id)) : p.id, k = K([p.r, sd]);
    if (!S.solids.has(k)) S.solids.set(k, { r: p.r, s: sd, polys: [] });
    S.solids.get(k).polys.push(p);
  }
  S.turns = rows("turn3").map(([key, sd, ax, ay, az, deg, ms]) => ({ key: K([key, sd]), s: K(sd), axis: [num(ax), num(ay), num(az)], deg: num(deg), ms: num(ms) }));
  // slides: pictures projected behind the panel, as PLATO's microfiche selector did
  S.slides = rows("slide").map(([r, id, x0, y0, x1, y1, f]) => ({ r: region(r), k: K(id), x0: num(x0), y0: num(y0), x1: num(x1), y1: num(y1),
                                                                    src: txt(f), st: S.style(id) }));
  S.slides.sort((a, b) => (+a.st.layer || 0) - (+b.st.layer || 0));   // (a layer over the plate under it)
  // rasters: a layer's cells (as columns when large)
  const ramps = new Map(rows("ramp").map(([l, m]) => [K(l), m && typeof m === "object" && m.t ? { kind: m.t, tone: txt(m.a[0]) } : { kind: txt(m) }]));
  for (const [r, l, x, y, v] of rows("cells")) {
    const k = K([r, l]);
    if (!S.cells.has(k)) S.cells.set(k, { r: region(r), layer: l, ramp: ramps.get(K(l)) || { kind: "heat" }, st: S.style(l), xs: [], ys: [], vs: [] });
    const c = S.cells.get(k); c.xs.push(num(x)); c.ys.push(num(y)); c.vs.push(typeof v === "string" ? v : num(v));
  }
  const kindOf = (kind) => ({ kind: typeof kind === "object" && kind.t ? kind.t : txt(kind), text: typeof kind === "object" && kind.a ? txt(kind.a[0]) : "",
                              args: typeof kind === "object" && kind.a ? kind.a : [] });
  for (const [key, kind, id] of rows("effect/3")) S.effects.push(Object.assign({ key: K(key), id: K(id) }, kindOf(kind)));
  S.sounds = [...rows("sound/2"), ...rows("sound/3")].map(([k, n, d]) => [K(k), txt(n), d == null ? 0 : num(d)]);
  S.music = rows("music/1").map(([m]) => [txt(m)]);
  S.levels = rows("music_level").map(([n, v]) => [txt(n), num(v)]);
  for (const [key, kind, r, x, y] of rows("effect/5")) S.effects.push(Object.assign({ key: K(key), at: [K(r), num(x), num(y)] }, kindOf(kind)));
  for (const [key, kind, id] of rows("foresee_effect")) { const k = txt(key); if (!S.foreseeFx.has(k)) S.foreseeFx.set(k, []); S.foreseeFx.get(k).push(Object.assign({ k: K(id) }, kindOf(kind))); }
  // swarms: particles the page moves along a field (frame by frame: too fast for steps)
  S.swarms = new Map();
  for (const [r, id, n] of rows("swarm")) S.swarms.set(K(id), { r: region(r), id, max: num(n), field: new Map(), src: [], sinks: new Set(),
    life: 0, drift: [0, 0], jitter: 0, wrap: false, st: S.style(id) });
  const sw = (id) => S.swarms.get(K(id));
  for (const [id, x, y, vx, vy] of rows("swarm_field")) { const w = sw(id); if (w) w.field.set(num(x) * 65536 + num(y), [num(vx), num(vy)]); }
  for (const [id, x, y, wt] of rows("swarm_source")) { const w = sw(id); if (w) w.src.push([num(x), num(y), num(wt)]); }
  for (const [id, x, y] of rows("swarm_sink")) { const w = sw(id); if (w) w.sinks.add(num(x) * 65536 + num(y)); }
  for (const [id, t] of rows("swarm_life")) { const w = sw(id); if (w) w.life = num(t); }
  for (const [id, vx, vy] of rows("swarm_drift")) { const w = sw(id); if (w) w.drift = [num(vx), num(vy)]; }
  for (const [id, j] of rows("swarm_jitter")) { const w = sw(id); if (w) w.jitter = num(j); }
  for (const [id] of rows("swarm_wrap")) { const w = sw(id); if (w) w.wrap = true; }
  for (const [id] of rows("swarm_still")) { const w = sw(id); if (w) w.still = true; }
  // curtains: an aurora's light - rays hanging from a waving line, drawn and moved frame by frame
  S.curtains = rows("curtain/6").map(([r, id, x0, y, x1, h]) => ({ r: region(r), k: K(id), x0: num(x0), y: num(y), x1: num(x1), h: num(h), st: S.style(id) }));
  if (!S.regions.size) region("main");
  // the panels: their lines, each line's pieces
  for (const [p, title, o] of rows("panel")) S.panels.set(K(p), { p, title: txt(title), o, place: "side", lines: new Map() });
  for (const [p] of rows("bar")) { const P = S.panels.get(K(p)); if (P) P.place = "bar"; }
  for (const [p] of rows("card")) { const P = S.panels.get(K(p)); if (P) P.place = "card"; }
  const flag = (r) => new Set(rows(r).map(([p, id]) => K(p) + " " + K(id)));
  const ons = flag("on"), offs = flag("off");
  const notes = new Map(rows("button_note").map(([p, id, t]) => [K(p) + " " + K(id), txt(t)]));
  const tips = new Map(rows("tip").map(([p, id, t]) => [K(p) + " " + K(id), txt(t)]));
  const put = (p, o, i, piece) => {
    const P = S.panels.get(K(p));
    if (!P) return;
    if (!P.lines.has(K(o))) P.lines.set(K(o), { o, pieces: [] });
    piece.i = i; piece.p = p;
    const key = K(p) + " " + K(piece.id !== undefined ? piece.id : i);
    piece.on = ons.has(key); piece.off = offs.has(key); piece.note = notes.get(key); piece.tip = tips.get(key);
    P.lines.get(K(o)).pieces.push(piece);
  };
  for (const [p, o, i, style, t] of rows("span")) put(p, o, i, { kind: "span", style, text: txt(t) });
  for (const [p, o, i, t, st] of rows("tag")) put(p, o, i, { kind: "tag", text: txt(t), dim: st === "off" });
  for (const [p, o, i, sh, c] of rows("icon")) put(p, o, i, { kind: "icon", shape: txt(sh), color: colour(S.bits && SERIES.test(txt(c)) ? "line" : txt(c)) });
  for (const [p, o, i, id, t] of rows("link")) put(p, o, i, { kind: "link", id, text: txt(t) });
  for (const [p, o, i, id, t] of rows("button")) put(p, o, i, { kind: "button", id, text: txt(t) });
  for (const [p, o, i, id, top, big] of rows("cell")) put(p, o, i, { kind: "cell", id, top: txt(top), text: txt(big) });
  for (const [p, o, id, t] of rows("option")) put(p, o, id, { kind: "option", id, text: txt(t) });
  for (const [p, o, i, id, hint] of rows("field")) put(p, o, i, { kind: "field", id, text: txt(hint) });
  S.clears = new Set(rows("field_clear").map(([p, id]) => K([p, id])));   // (fields emptied after Enter: a chat's)
  for (const [p, o, i, id, lo, hi, v] of rows("range")) put(p, o, i, { kind: "range", id, lo: num(lo), hi: num(hi), value: num(v) });
  for (const [p, o, i, f, t] of rows("meter")) put(p, o, i, { kind: "meter", value: num(f), tone: txt(t) });
  return S;
}

// ------------------------------------------------------------------ regions and places
// A region's own space: its data box, kept in proportion, its long side 512 units (with a
// margin) - the old panel's units, so sizes and the edge bending read the same at any size.
const UNIT = 512, MARGIN = 16;
function space(R) {
  const dx = Math.abs(R.x1 - R.x0) || 1, dy = Math.abs(R.y1 - R.y0) || 1, k = (UNIT - 2 * MARGIN) / Math.max(dx, dy);
  const sx = R.x1 >= R.x0 ? 1 : -1, sy = R.y1 >= R.y0 ? 1 : -1;
  return { k, W: dx * k + 2 * MARGIN, H: dy * k + 2 * MARGIN,
    x: (x) => MARGIN + (x - R.x0) * sx * k, y: (y) => MARGIN + (y - R.y0) * sy * k,
    ix: (u) => R.x0 + (u - MARGIN) / (sx * k), iy: (u) => R.y0 + (u - MARGIN) / (sy * k) };
}
function places(S) {   // node -> [u, v] in its region's units
  const P = new Map();
  for (const R of S.regions.values()) {
    const sp = R.sp = space(R);
    const mine = [...S.nodes.values()].filter((n) => n.r === R.k);
    // the layers: each row spread out in its hints' order, then evened (8 sweeps, down and up)
    const lay = mine.filter((n) => n.layer !== undefined && n.x === undefined), X = new Map(), rows = new Map();
    for (const n of lay) { if (!rows.has(n.layer)) rows.set(n.layer, []); rows.get(n.layer).push(n.k); }
    const hint = new Map(lay.map((n) => [n.k, n.hint])), mid = (R.x0 + R.x1) / 2, w = Math.abs(R.x1 - R.x0);
    const spread = (row) => { const m = row.length, gap = Math.min(0.24 * w, 0.9 * w / Math.max(1, m)); row.forEach((k, i) => X.set(k, mid + (i - (m - 1) / 2) * gap)); };
    for (const row of rows.values()) { row.sort((a, b) => cmp(hint.get(a), hint.get(b))); spread(row); }
    const nb = new Map(lay.map((n) => [n.k, []]));
    for (const e of S.edges.values()) if (nb.has(e.a) && nb.has(e.b)) { nb.get(e.a).push(e.b); nb.get(e.b).push(e.a); }
    const ys = [...rows.keys()].sort((a, b) => a - b);
    for (let sweep = 0; sweep < 8 && lay.length; sweep++) {
      for (const y of sweep % 2 ? ys.slice().reverse() : ys) {
        const row = rows.get(y), bc = (k) => nb.get(k).length ? nb.get(k).reduce((t, q) => t + X.get(q), 0) / nb.get(k).length : X.get(k);
        const key = new Map(row.map((k) => [k, bc(k)]));
        row.sort((a, b) => key.get(a) - key.get(b) || cmp(hint.get(a), hint.get(b))); spread(row);
      }
    }
    for (const n of mine) {
      if (n.x !== undefined) P.set(n.k, [sp.x(n.x), sp.y(n.y)]);
      else if (X.has(n.k)) P.set(n.k, [sp.x(X.get(n.k)), sp.y(n.layer)]);
    }
  }
  for (const n of S.nodes.values()) if (n.with && P.has(n.with) && !P.has(n.k)) P.set(n.k, P.get(n.with));
  return P;
}
function layoutRegions(S, W, H) {   // each region's rectangle on the stage: in rows (or columns), as fits best
  const all = [...S.regions.values()].sort((a, b) => cmp(a.o, b.o)), gap = 10;
  for (const R of all) {   // (a camera: its window)
    R.fw = (R.cam ? R.cam.w * R.sp.k : R.sp.W) * (R.scale || 1); R.fh = (R.cam ? R.cam.h * R.sp.k : R.sp.H) * (R.scale || 1);
  }
  for (const R of all) if (R.over) {   // (an overlay: alone, as large as the stage lets it, in its middle)
    const u = Math.max(0.05, Math.min(W * 0.94 / R.fw, H * 0.94 / R.fh)), w = R.fw * u, h = R.fh * u;
    R.box = { x: (W - w) / 2, y: (H - h) / 2, w, h, u: u * (R.scale || 1) };
  }
  const rs = all.filter((R) => !R.over), n = rs.length;
  if (!n) return;
  const key = [W, H, ...rs.map((R) => R.k + ":" + R.fw.toFixed(1) + "x" + R.fh.toFixed(1))].join(" ");
  let best = layoutCache.get(key);
  if (!best) {   // (every split of the regions, in order, into rows - or into columns: the largest drawing)
    best = { u: -1 };
    for (const across of [true, false]) for (let cuts = 0; cuts < 1 << Math.max(0, n - 1); cuts++) {
      const groups = [[rs[0]]];
      for (let i = 1; i < n; i++) if (cuts >> (i - 1) & 1) groups.push([rs[i]]); else groups[groups.length - 1].push(rs[i]);
      const along = (R) => across ? R.fw : R.fh, side = (R) => across ? R.fh : R.fw, [L, M] = across ? [W, H] : [H, W];
      let u = (M - gap * (groups.length + 1)) / groups.reduce((t, g) => t + Math.max(...g.map(side)), 0);
      for (const g of groups) u = Math.min(u, (L - gap * (g.length + 1)) / g.reduce((t, R) => t + along(R), 0));
      if (u > best.u * 1.02 || (u > best.u && groups.length <= best.groups.length)) best = { u, across, groups };
    }
    best.sizes = best.groups.map((g) => g.length);   // (kept as sizes: the next scene's regions are new objects)
    if (layoutCache.size > 64) layoutCache.clear();
    layoutCache.set(key, best);
  }
  const u = Math.max(0.05, best.u), across = best.across, groups = [];
  for (let i = 0, j = 0; j < best.sizes.length; i += best.sizes[j++]) groups.push(rs.slice(i, i + best.sizes[j]));
  const thick = (g) => Math.max(...g.map((R) => (across ? R.fh : R.fw))) * u;
  let at = ((across ? H : W) - groups.reduce((t, g) => t + thick(g), 0) - gap * (groups.length - 1)) / 2;
  for (const g of groups) {
    const t = thick(g), len = g.reduce((s2, R) => s2 + (across ? R.fw : R.fh), 0) * u + gap * (g.length - 1);
    let pos = ((across ? W : H) - len) / 2;
    for (const R of g) {
      const w = R.fw * u, h = R.fh * u, k = u * (R.scale || 1);   // (region_scale: its units larger or smaller too)
      R.box = across ? { x: pos, y: at + (t - h) / 2, w, h, u: k } : { x: at + (t - w) / 2, y: pos, w, h, u: k };
      pos += (across ? w : h) + gap;
    }
    at += t + gap;
  }
}
const layoutCache = new Map();
const cams = new Map();   // (each camera's place now: it follows its target)
function aim(S, dt) {   // where each region's window is now, in its own units (no camera: all of it)
  for (const R of S.regions.values()) {
    R.f = R.ps ? R.ps * R.sp.k / 22 : 1;   // (point_size: a point's 22 units, D of the region's)
    if (!R.cam) { R.view = { ox: 0, oy: 0 }; continue; }
    const sp = R.sp, w = R.cam.w * sp.k, h = R.cam.h * sp.k;
    const fit = (c, v, lo, hi) => (v >= hi - lo ? (lo + hi) / 2 : Math.min(hi - v / 2, Math.max(lo + v / 2, c)));
    const on = R.camOn && P.has(R.camOn) ? placeOf(R.camOn, performance.now()) : null;   // (camera_on: the point as drawn)
    const want = [fit(on ? on[0] : sp.x(R.cam.x), w, MARGIN, sp.W - MARGIN), fit(on ? on[1] : sp.y(R.cam.y), h, MARGIN, sp.H - MARGIN)];
    const was = cams.get(R.k), k = Math.min(1, dt * (on ? 12 : 7));
    const c = !was || Math.hypot(was[0] - want[0], was[1] - want[1]) > 3 * Math.max(w, h) ? want
      : [was[0] + (want[0] - was[0]) * k, was[1] + (want[1] - was[1]) * k];
    cams.set(R.k, c);
    R.view = { ox: c[0] - w / 2, oy: c[1] - h / 2 };
  }
}

// an edge whose line would pass through a point is bent: a quadratic curve, its middle `bow`
// units to the side, the least bow that clears every point, the side and amount with the
// fewest crossings (and near-parallel runs) with the lines and curves so far
const ctrl = (pa, pb, bow) => {   // (the control point: the curve's middle is half way to it)
  const dx = pb[0] - pa[0], dy = pb[1] - pa[1], n = Math.hypot(dx, dy) || 1;
  return [(pa[0] + pb[0]) / 2 - dy / n * 2 * bow, (pa[1] + pb[1]) / 2 + dx / n * 2 * bow];
};
function curvePts(pa, pb, bow, n = 14) {
  if (!bow) return [pa, pb];
  const c = ctrl(pa, pb, bow), pts = [];
  for (let i = 0; i <= n; i++) { const t = i / n, u = 1 - t; pts.push([u * u * pa[0] + 2 * t * u * c[0] + t * t * pb[0], u * u * pa[1] + 2 * t * u * c[1] + t * t * pb[1]]); }
  return pts;
}
function segDist(p, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy;
  const t = l ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l)) : 0;
  return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy);
}
function crosses(A, B) {
  const o = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
  let k = 0;
  for (let i = 0; i + 1 < A.length; i++) for (let j = 0; j + 1 < B.length; j++)
    if (o(B[j], B[j + 1], A[i]) * o(B[j], B[j + 1], A[i + 1]) < 0 && o(A[i], A[i + 1], B[j]) * o(A[i], A[i + 1], B[j + 1]) < 0) k++;
  return k;
}
function bends(S, P) {
  const CLEAR = 6.2, out = new Map(), byRegion = new Map();
  for (const n of S.nodes.values()) if (!n.hide && P.has(n.k)) {
    if (!byRegion.has(n.r)) byRegion.set(n.r, new Map());
    byRegion.get(n.r).set(P.get(n.k).join(), P.get(n.k));
  }
  for (const [r, spotMap] of byRegion) {
    const spots = [...spotMap.values()];
    const E = [...S.edges.entries()].filter(([, e]) => !e.style.has("straight") && P.has(e.a) && P.has(e.b) && S.nodes.get(e.a).r === r)
      .map(([k, e]) => ({ k, a: P.get(e.a), b: P.get(e.b) }));
    const clear = (pts, e) => {   // (the nearest point, not an end)
      let d = 1e9;
      for (const s of spots) {
        if (Math.hypot(s[0] - e.a[0], s[1] - e.a[1]) < 0.5 || Math.hypot(s[0] - e.b[0], s[1] - e.b[1]) < 0.5) continue;
        for (let i = 0; i + 1 < pts.length; i++) d = Math.min(d, segDist(s, pts[i], pts[i + 1]));
      }
      return d;
    };
    const near = (A, B) => A.slice(2, -2).filter((p) => B.some((q, i) => i + 1 < B.length && segDist(p, q, B[i + 1]) < 3)).length;
    const path = new Map(E.map((e) => [e.k, [e.a, e.b]]));
    const len = (e) => Math.hypot(e.a[0] - e.b[0], e.a[1] - e.b[1]);
    const need = E.filter((e) => clear([e.a, e.b], e) < CLEAR).sort((x, y) => len(y) - len(x));
    for (const e of need) {
      const apart = (f) => f.a !== e.a && f.a !== e.b && f.b !== e.a && f.b !== e.b;
      let best = null;
      for (let b0 = 4.8; b0 <= 0.15 * len(e) + 9.6; b0 += 2.4) for (const s of [1, -1]) {
        const pts = curvePts(e.a, e.b, s * b0);
        if (clear(pts, e) < CLEAR) continue;
        let sc = b0 / 6;
        for (const f of E) if (f !== e) { const B = path.get(f.k); if (apart(f)) sc += crosses(pts, B); sc += 0.3 * near(pts, B); }
        if (!best || sc < best.sc) best = { sc, bow: s * b0, pts };
      }
      if (best) { out.set(e.k, best.bow); path.set(e.k, best.pts); }
    }
  }
  // (A->B and B->A on one line: the same bow for both, which bends them to opposite sides - unless
  // either was bent around a point already, or is drawn straight)
  for (const [k, e] of S.edges) {
    const rk = e.b + ">" + e.a, f = S.edges.get(rk);
    if (e.a === e.b || !f || out.get(k) || out.get(rk) || e.style.has("straight") || f.style.has("straight")) continue;
    out.set(k, 7.2); out.set(rk, 7.2);
  }
  return out;
}

// ------------------------------------------------------------------ shapes
function shapeD(shape, x, y, r) {   // an SVG path (for the panel, and the icons)
  const poly = (n, rot, rr = r) => Array.from({ length: n }, (_, i) => {
    const a = rot + i * 2 * Math.PI / n; return `${i ? "L" : "M"}${(x + rr * Math.cos(a)).toFixed(2)},${(y + rr * Math.sin(a)).toFixed(2)}`;
  }).join("") + "Z";
  const circle = (rr) => `M${x - rr},${y}a${rr},${rr} 0 1,0 ${2 * rr},0a${rr},${rr} 0 1,0 ${-2 * rr},0Z`;
  switch (shape) {
    case "triangle": return poly(3, -Math.PI / 2, r * 1.25);
    case "diamond": return poly(4, -Math.PI / 2, r * 1.2);
    case "square": case "square_open": return poly(4, Math.PI / 4, r * 1.25);
    case "hexagon": return poly(6, 0, r * 1.1);
    case "octagon": return poly(8, Math.PI / 8, r * 1.15);
    case "cross": return `M${x - r},${y - r}L${x + r},${y + r}M${x + r},${y - r}L${x - r},${y + r}`;
    case "star": return Array.from({ length: 10 }, (_, i) => {
      const a = -Math.PI / 2 + i * Math.PI / 5, rr = i % 2 ? r * 0.55 : r * 1.35;
      return `${i ? "L" : "M"}${(x + rr * Math.cos(a)).toFixed(2)},${(y + rr * Math.sin(a)).toFixed(2)}`; }).join("") + "Z";
    case "dot": return circle(r * 0.6);
    default: return circle(r);
  }
}
const filled = (shape) => shape !== "ring" && shape !== "square_open" && shape !== "cross";
const icon = (sh, col) => `<svg class="icon" width="14" height="14" viewBox="0 0 14 14"><path d="${shapeD(sh, 7, 7, 4.3)}" fill="${filled(sh) ? col : "none"}" stroke="${col}" stroke-width="1.2"/></svg>`;
const rgbOf = (c) => {   // (a colour, #rrggbb or rgb(...), as numbers)
  const m = /^#([0-9a-f]{6})$/i.exec(c);
  if (m) { const n = parseInt(m[1], 16); return [n >> 16, (n >> 8) & 255, n & 255]; }
  const r = /rgba?\(([^)]+)\)/.exec(c);
  return r ? r[1].split(",").slice(0, 3).map(Number) : [255, 159, 69];
};
function rampRGBA(ramp, v) {   // [r, g, b, a] (0..255)
  if (typeof v === "string") return [...rgbOf(vec.color(v)), 255];
  if (ramp.kind === "signed") {   // (-1..1: teal below 0, amber above, brighter the larger)
    const t = Math.min(1, Math.abs(v)), c = v < 0 ? [98, 227, 201] : [255, 159, 69];
    return [...c.map((x) => Math.round(x * (0.12 + 0.88 * t))), 255];
  }
  if (ramp.kind === "tint") return [...rgbOf(vec.color(ramp.tone)), 255 * Math.max(0, Math.min(1, v))];
  if (ramp.kind === "glow") return [...rgbOf(vec.heat(v)), 255 * Math.max(0, Math.min(1, v * 4))];
  return [...rgbOf(vec.heat(v)), 255];
}

// ------------------------------------------------------------------ one bit (theme(plato1))
// PLATO IV's panel had no greys: a dot was lit or it was not. In one bit (a theme in ONE_BIT) the
// page keeps to that. A raster's value is ordered dither (Bayer 8 x 8) of the line's orange on
// black, as many dots lit as the value says, the dots square and crisp, the pattern fixed to the
// page so that neighbouring cells join; signed: dots above 0, lines (dashes growing into rows)
// below. A series s0..s6 in a fill is a fill pattern, as MacPaint's (solid, checker, the two
// diagonal hatches, rows, columns, sparse dots); in a stroke a dash; in text, an outline or a
// panel, the plain orange. Any other fill, a tint, is the dither of its strength (fill_alpha x
// brightness). Left as they are: strokes and text in the theme's tones, the bloom, slides,
// figures, swarms and curtains. Nothing here runs unless ONEBIT.
const SERIES = /^s(\d+)$/;
const BIT_DOT = 2;   // (a plasma dot, CSS px: rounded to whole device pixels)
const BIT_RANKS = (() => {   // (the order the dots of a tile light in: 0..63, one each)
  const dots = [], lines = [], rev = [0, 4, 2, 6, 1, 5, 3, 7];
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
    let v = 0;
    for (let i = 0; i < 3; i++) { const xb = (x >> i) & 1, yb = (y >> i) & 1; v |= (((xb ^ yb) << 1) | xb) << (2 * (2 - i)); }
    dots.push(v);                  // (Bayer: dispersed dots)
    lines.push(rev[y] * 8 + x);    // (a row at a time, spread out; in a row from the left: dashes)
  }
  return { dots, lines };
})();
const SERIES_FILLS = [   // (each series' tile, 8 x 8 dots)
  () => true,                                                              // s0 solid
  (x, y) => (x + y) % 2 === 0,                                             // s1 a checker
  (x, y) => (x + y) % 4 === 0,                                             // s2 hatched /
  (x, y) => (x - y + 8) % 4 === 0,                                         // s3 hatched \
  (x, y) => y % 4 === 0,                                                   // s4 rows
  (x, y) => x % 4 === 0,                                                   // s5 columns
  (x, y) => (x % 4 === 0 && y % 4 === 0) || (x % 4 === 2 && y % 4 === 2),  // s6 sparse dots
];
const SERIES_DASHES = [null, [6, 3], [0.5, 3], [8, 3, 0.5, 3], [14, 4], [0.5, 2.5, 0.5, 6], [8, 3, 0.5, 3, 0.5, 3]];   // (x the line's width)
const bitPatterns = new Map();   // (made again with the theme: key -> a CanvasPattern)
const bitDpr = () => Math.min(window.devicePixelRatio || 1, 2);   // (as vec.canvas's)
function bitPattern(key, lit, opaque) {   // a tile of 8 x 8 dots, lit(x, y) the orange, else black (opaque) or nothing
  const dpr = bitDpr(), d = Math.max(1, Math.round(BIT_DOT * dpr)), k = key + "|" + d + "|" + !!opaque;
  let p = bitPatterns.get(k);
  if (p) return p;
  const cv = document.createElement("canvas"), g = cv.getContext("2d");
  cv.width = cv.height = 8 * d;
  if (opaque) { g.fillStyle = vec.color("bg"); g.fillRect(0, 0, 8 * d, 8 * d); }
  g.fillStyle = vec.color("line");
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) if (lit(x, y)) g.fillRect(x * d, y * d, d, d);
  p = pen.ctx.createPattern(cv, "repeat");
  p.setTransform(new DOMMatrix().scale(1 / dpr));   // (a pixel of the tile a device pixel: crisp, and fixed to the page)
  bitPatterns.set(k, p);
  return p;
}
const wrap7 = (i) => ((i % 7) + 7) % 7;
const bitSeries = (i, opaque = true) => bitPattern("s" + wrap7(i), SERIES_FILLS[wrap7(i)], opaque);
function bitShade(f, kind = "dots", opaque = false) {   // f (0..1) of the dots lit; null: none (and not opaque)
  const level = Math.round(Math.max(0, Math.min(1, f || 0)) * 64);
  if (!level) return opaque ? vec.color("bg") : null;
  if (level === 64) return vec.color("line");
  const rank = BIT_RANKS[kind];
  return bitPattern(kind + level, (x, y) => rank[y * 8 + x] < level, opaque);
}
const bright = (c) => Math.max(...rgbOf(c)) / 255;   // (how much light a colour is: its brightest channel)
function bitCell(ramp, v, mul) {   // a cell's pattern (or colour), or null
  if (typeof v === "string") { const m = SERIES.exec(v); return m ? bitSeries(+m[1]) : bitShade(bright(vec.color(v)) * mul); }
  if (ramp.kind === "signed") return bitShade(Math.min(1, Math.abs(v)) * mul, v < 0 ? "lines" : "dots");
  return bitShade(Math.max(0, Math.min(1, v)) * mul);
}
function bitStyle(st) {   // a pen's style in one bit (see above)
  if (!st) return st;
  const o = Object.assign({}, st), filled = typeof o.fill === "string" && o.fill !== "none" && o.fill !== "bg";
  if (filled) {
    const m = SERIES.exec(o.fill), a = o.fillAlpha == null ? 0.16 : +o.fillAlpha;
    o.fill = m ? bitSeries(+m[1]) : bitShade(a * bright(vec.color(o.fill)), "dots", a >= 1);
    o.fillAlpha = 1;
    if (!o.fill) delete o.fill;
  }
  const t = typeof o.tone === "string" && SERIES.exec(o.tone);
  if (t) {
    o.tone = "line";
    if (!filled && o.dash == null && SERIES_DASHES[wrap7(+t[1])]) {
      const w = Math.max(1, o.width != null ? +o.width : 1.25);
      o.dash = SERIES_DASHES[wrap7(+t[1])].map((x) => x * w);
    }
  }
  return o;
}
function oneBitPen(p) {   // the pen's strokes, fills and text, their styles in one bit
  for (const [m, at] of [["line", 4], ["poly", 1], ["path", 1], ["circle", 3], ["box", 4], ["text", 3]]) {
    const f = p[m];
    p[m] = (...a) => { a[at] = bitStyle(a[at]); return f(...a); };
  }
}
function drawCellsOneBit() {   // (each layer's cells as dither, the cells' edges on the dots' grid)
  const dpr = bitDpr(), grid = Math.max(1, Math.round(BIT_DOT * dpr)) / dpr, snap = (v) => Math.round(v / grid) * grid;
  const now = performance.now();
  for (const [k, c] of S.cells) {
    const R = S.regions.get(c.r);
    if (!R || !R.box || !c.xs.length) continue;
    const fl = c.st.flicker && !lessMotion.matches ? flickerAt(+c.st.flicker, now / 1000, k) : 1;
    const mul = fl * (c.st.alpha != null ? +c.st.alpha : 1);
    const [ox, oy] = toPx(R, [R.sp.x(0), R.sp.y(0)]), [ex, ey] = toPx(R, [R.sp.x(1), R.sp.y(1)]), sx = ex - ox, sy = ey - oy;
    const groups = new Map();
    for (let i = 0; i < c.xs.length; i++) {
      const pat = bitCell(c.ramp, c.vs[i], mul);
      if (!pat) continue;
      const x0 = snap(ox + c.xs[i] * sx), y0 = snap(oy + c.ys[i] * sy);
      let x1 = snap(ox + (c.xs[i] + 1) * sx), y1 = snap(oy + (c.ys[i] + 1) * sy);
      if (x1 === x0) x1 = x0 + (sx < 0 ? -grid : grid);   // (a cell smaller than a dot: still a dot - else a 256 board in a small window loses cells)
      if (y1 === y0) y1 = y0 + (sy < 0 ? -grid : grid);
      let path = groups.get(pat);
      if (!path) groups.set(pat, path = new Path2D());
      path.rect(Math.min(x0, x1), Math.min(y0, y1), Math.abs(x1 - x0), Math.abs(y1 - y0));
    }
    for (const g of c.st.blend === "add" ? [pen.ctx, pen.glowCtx] : [pen.ctx]) {   // (light: blooming, but not added - a dot is lit or not)
      g.save(); g.imageSmoothingEnabled = false;
      for (const [pat, path] of groups) { g.fillStyle = pat; g.fill(path); }
      g.restore();
    }
  }
}

// ------------------------------------------------------------------ drawing
// ?perf=1: a meter in the corner - frames a second, ms a frame drawing (and the worst), and where
// they go: slides (the plates), cells (light and curtains), points (the figures, with their copies
// onto the page), effects; and how many figures, how many rendered on the GPU, drawn from a still
// picture, fields made, batches copied. ?bloom=0: the page without its bloom (the blurred canvas
// under the drawing), to see what that costs - the browser's compositor, not the frame's script.
// The meter also times the steps (the rules' answers to keys, clicks and the clock), over the last
// 20 of each kind: how long one waited in the queue, its round trip, and where that went - Python's
// run (set, run, read), its answer made JSON and read back, the hand-over to the browser's worker
// (the static site) or the network (a server), and the page's own build of the scene. Every step's
// times are kept in window.pdlSteps too (the last 500: copy(pdlSteps) in the console).
const NOBLOOM = Q.get("bloom") === "0";
const perf = {
  on: Q.get("perf") === "1", n: { figs: 0, gl: 0, still: 0, fields: 0, flushes: 0, copy: 0 }, ms: {}, frames: 0, worst: 0, gapWorst: 0,
  since: performance.now(), el: null, t: 0, steps: [], queued: new WeakMap(),
  step(rec) {   // (a step's times, from pump)
    if (!this.on) return;
    this.steps.push(rec);
    if (this.steps.length > 500) this.steps.shift();
    window.pdlSteps = this.steps;
  },
  stepText() {
    const now = performance.now(), last = this.steps.filter((r) => now - r.at < 10000), out = [];
    const env = (pdl.static ? "in this browser (Pyodide)" : "on a server") + ` · ${navigator.hardwareConcurrency || "?"} cores` +
      (navigator.deviceMemory ? ` · ${navigator.deviceMemory} GB` : "");
    out.push(`steps ${(last.length / 10).toFixed(1)}/s (last 10 s)   queue ${queue.length}   pdl ${env}`);
    for (const kind of ["pressed", "ticked", "rest", "other"]) {
      const rs = this.steps.filter((r) => r.kind === kind).slice(-20);
      if (!rs.length) continue;
      const m = (f) => (rs.reduce((a, r) => a + (f(r) || 0), 0) / rs.length).toFixed(0);
      const w = rs[0].worker;
      out.push(`${kind.padEnd(7)} n ${String(rs.length).padStart(2)}  wait ${m((r) => r.wait)}  total ${m((r) => r.total)} ms = ` +
        `python ${m((r) => r.python)} (set ${m((r) => r.set)} run ${m((r) => r.run)} read ${m((r) => r.read)})` +
        (w ? ` + json ${m((r) => r.worker && r.worker.dumps + r.worker.parse)} + hand-over ${m((r) => r.worker && r.worker.roundtrip - r.worker.handle)}` :
             ` + network ${m((r) => r.total - r.python)}`) +
        ` + page ${m((r) => r.page)}   worst ${Math.max(...rs.map((r) => r.total + r.page)).toFixed(0)}`);
    }
    return out.join("\n");
  },
  add(k, t0) { const t = performance.now(); if (this.on) this.ms[k] = (this.ms[k] || 0) + t - t0; return t; },
  frame(now, gap) { this.t = now; if (this.frames) this.gapWorst = Math.max(this.gapWorst, gap); },
  done(t0) {
    if (!this.on) { for (const k in this.n) this.n[k] = 0; return; }
    const ms = performance.now() - t0;
    this.frames++; this.worst = Math.max(this.worst, ms); this.ms.frame = (this.ms.frame || 0) + ms;
    const el = performance.now() - this.since;
    if (el < 500) return;
    if (!this.el) { this.el = document.createElement("div"); document.body.appendChild(this.el);
      this.el.style.cssText = "position:fixed;left:6px;bottom:6px;z-index:99999;pointer-events:none;font:11px/1.35 ui-monospace,Menlo,monospace;" +
        "color:#ffd08a;background:rgba(0,0,0,.72);padding:4px 7px;border-radius:4px;white-space:pre"; }
    const f = this.frames, r = (v) => (v / f).toFixed(1), nn = this.n;
    this.el.textContent = `${(1000 * f / el).toFixed(0)} fps   draw ${r(this.ms.frame)} ms (worst ${this.worst.toFixed(1)}, gap worst ${this.gapWorst.toFixed(0)})` +
      `\nslides ${r(this.ms.slides || 0)}  cells ${r(this.ms.cells || 0)}  points ${r(this.ms.points || 0)} (copies ${r(nn.copy)})  effects ${r(this.ms.effects || 0)}` +
      `\nfigures ${r(nn.figs)}: gpu ${r(nn.gl)}, still ${r(nn.still)}; batches ${r(nn.flushes)}; fields made ${nn.fields}   bloom ${NOBLOOM ? "off" : "on"}` +
      "\n" + this.stepText();
    this.frames = 0; this.worst = 0; this.gapWorst = 0; this.ms = {}; for (const k in nn) nn[k] = 0; this.since = performance.now();
  },
};
let pen = null, S = null, P = new Map(), B = new Map(), anim = null, flashes = [], hover = null, T0 = performance.now();
let lastMove = -1e9, lastPress = -1e9;   // (when the last scene that moved nodes came: moves in a row glide on, linearly)
let message = "loading", shake = 0;
const played = new Set();
function makePen() {
  const stage = $("stage");
  if (pen) { pen.stop(); pen.canvas.parentElement.remove(); }
  pen = vec.canvas(stage, { bloom: !NOBLOOM });
  if (ONEBIT) oneBitPen(pen);
  if (NOBLOOM) pen.glowCtx.canvas.style.display = "none";   // (?bloom=0: no bloom, to see what it costs)
  stage.insertBefore(pen.canvas.parentElement, $("cards"));   // (the cards over it)
  pen.stop = pen.frame(draw);
  pen.canvas.addEventListener("pointermove", onMove);
  pen.canvas.addEventListener("pointerdown", onDown);
  pen.canvas.addEventListener("pointerup", onUp);
  pen.canvas.addEventListener("dblclick", (ev) => {   // (a 3-D region: turned back, smoothly)
    const [x, y] = pen.at(ev), R = regionAt(x, y), o = R && orbits.get(R.k);
    if (!o) return;
    const t0 = performance.now(), k = R.k, back = (now) => {
      const e = 1 - Math.pow(1 - Math.min(1, (now - t0) / 400), 3);
      orbits.set(k, { yaw: o.yaw * (1 - e), pitch: o.pitch * (1 - e) });
      if (e < 1 && !orbiting) requestAnimationFrame(back);
    };
    requestAnimationFrame(back);
  });
  pen.canvas.addEventListener("pointerleave", () => { hover = null; });
}
const ease = (t) => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const easeOut = (t) => 1 - Math.pow(1 - t, 3);
function animAt(now) {   // (the move under way: how far through its time, and along its way)
  const k = Math.min(1, (now - anim.t0) / anim.dur);
  return [k, anim.linear ? k : anim.out ? easeOut(k) : ease(k)];
}
function placeOf(key, now) {   // a point's place as it is drawn now (moving: on its way)
  const p1 = P.get(key);
  if (!anim || !p1) return p1;
  const p0 = anim.from.get(key) || p1, e = animAt(now)[1];
  return [p0[0] + (p1[0] - p0[0]) * e, p0[1] + (p1[1] - p0[1]) * e];
}
// what comes and goes softly (style appear): when each point and shape came, the shapes going
const nodeBorn = new Map(), shapeBorn = new Map();
let shapesNow = new Map(), shapesGone = [];
const shapeKey = (s) => s.kind + "|" + s.r + "|" + K(s.id) + "|" + JSON.stringify(s.pts) + "|" + (s.text || "");
function appearing(next, now) {
  for (const [k, n] of next.nodes) if (n.st.appear != null && (!S || !S.nodes.has(k))) nodeBorn.set(k, now);
  const fresh = new Map();
  for (const sh of next.shapes) if (sh.st.appear != null) { sh.key = shapeKey(sh); fresh.set(sh.key, sh); }
  for (const [k] of fresh) if (!shapesNow.has(k)) shapeBorn.set(k, now);
  for (const [k, sh] of shapesNow) if (!fresh.has(k)) { shapesGone.push({ s: sh, t0: now, ms: +sh.st.appear }); shapeBorn.delete(k); }
  shapesNow = fresh;
}
const bornAlpha = (born, k, ms, now) => { const t = born.get(k); if (t == null) return 1; const a = (now - t) / Math.max(1, ms); if (a >= 1) born.delete(k); return Math.max(0, Math.min(1, a)); };
// a point's unit in pixels: steady on screen (within 0.85-1.5), or the region's own with point_size
const pointU = (R) => R.ps ? R.box.u * R.f : Math.max(0.85, Math.min(1.5, R.box.u));
const toPx = (R, p) => [R.box.x + (p[0] - R.view.ox) * R.box.u, R.box.y + (p[1] - R.view.oy) * R.box.u];
function style(st, base) {   // (style/3's keys onto vec.js's; sizes in the region's units)
  const o = Object.assign({}, base), u = base.u || 1;
  delete o.u;
  if (st.tone != null) o.tone = String(st.tone);
  if (st.fill != null) { o.fill = String(st.fill); o.fillAlpha = st.fill_alpha != null ? +st.fill_alpha : undefined; }
  if (st.alpha != null) o.alpha = +st.alpha;
  if (st.width != null) o.width = +st.width * u;
  if (st.dash != null) o.dash = (Array.isArray(st.dash) ? st.dash : [3, 3]).map((x) => +x * u);
  if (st.glow != null) o.glow = st.glow === true || st.glow === "true";
  if (st.size != null) o.size = +st.size * u;
  return o;
}
// labels clear of what is drawn: while a scene has names or edge marks to place, each pass notes its
// edges, lines, polylines, curves, arcs, boxes' and polygons' outlines and text/5 (rasters, slides
// and solids are ground: not noted). The lines are kept as numbers while drawing, and only those
// near a label's spots go to the placer (noteNear): thousands of lines and a few labels stay cheap.
// Past NOTE_MAX segments a pass the rest are not noted - those labels placed as before.
let noting = false, noted = 0;
const segBuf = [], curveBuf = [], edgeMarks = [];   // (x1 y1 x2 y2 each; curves: kind and six numbers; the pass's edge marks)
const NOTE_MAX = 50000;
function noteSeg(x1, y1, x2, y2) { if (noting && noted++ < NOTE_MAX) segBuf.push(x1, y1, x2, y2); }
function notePts(pts, close) {
  if (!noting) return;
  for (let i = 1; i < pts.length; i++) noteSeg(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
  if (close && pts.length > 2) noteSeg(pts[pts.length - 1][0], pts[pts.length - 1][1], pts[0][0], pts[0][1]);
}
function noteQuad(x0, y0, cx, cy, x1, y1) { if (noting && (noted += 8) < NOTE_MAX) curveBuf.push(0, x0, y0, cx, cy, x1, y1); }
function noteArc(x, y, r, a0, a1) { if (noting && (noted += 8) < NOTE_MAX) curveBuf.push(1, x, y, r, a0, a1, 0); }
function noteNear(spots) {   // spots: [x, y, reach] - the lines within reach of one go to the placer
  if (!segBuf.length && !curveBuf.length) return;
  const P = pen.placer, Z = 32, gw = Math.ceil(pen.W / Z) + 1, gh = Math.ceil(pen.H / Z) + 1, grid = new Uint8Array(gw * gh);
  const ci = (v) => Math.max(0, Math.min(gw - 1, Math.floor(v / Z))), cj = (v) => Math.max(0, Math.min(gh - 1, Math.floor(v / Z)));
  for (const [x, y, e] of spots) for (let i = ci(x - e); i <= ci(x + e); i++) for (let j = cj(y - e); j <= cj(y + e); j++) grid[j * gw + i] = 1;
  // (a box over a cell marked; a large one: within reach of a spot, by its own distance - or, many
  // spots, taken as it is)
  const near = (x0, y0, x1, y1, far) => {
    const i0 = ci(x0), i1 = ci(x1), j0 = cj(y0), j1 = cj(y1);
    if ((i1 - i0 + 1) * (j1 - j0 + 1) > 16) return spots.length > 32 || spots.some(([x, y, e]) => far(x, y) <= e * 1.42);
    for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) if (grid[j * gw + i]) return true;
    return false;
  };
  for (let k = 0; k < segBuf.length; k += 4) {
    const a = segBuf[k], b = segBuf[k + 1], c = segBuf[k + 2], d = segBuf[k + 3];
    if (near(Math.min(a, c), Math.min(b, d), Math.max(a, c), Math.max(b, d), (x, y) => segDist([x, y], [a, b], [c, d]))) P.blockSeg(a, b, c, d);
  }
  for (let k = 0; k < curveBuf.length; k += 7) {
    const q = curveBuf.slice(k + 1, k + 7), pts = [];
    if (curveBuf[k] === 0) {   // (a quadratic curve, as 8 segments)
      const [x0, y0, cx, cy, x1, y1] = q;
      for (let i = 0; i <= 8; i++) { const t = i / 8, a = (1 - t) * (1 - t), b = 2 * t * (1 - t), c = t * t; pts.push([a * x0 + b * cx + c * x1, a * y0 + b * cy + c * y1]); }
      if (!near(Math.min(x0, cx, x1), Math.min(y0, cy, y1), Math.max(x0, cx, x1), Math.max(y0, cy, y1),
        (x, y) => Math.min(...pts.slice(1).map((p, i) => segDist([x, y], pts[i], p))))) continue;
    } else {   // (an arc, a segment each sixteenth of a turn)
      const [x, y, r, a0, a1] = q;
      if (!near(x - r, y - r, x + r, y + r, (px, py) => Math.abs(Math.hypot(px - x, py - y) - r))) continue;
      if (r < 6) { P.block(x - r, y - r, 2 * r, 2 * r); continue; }   // (a dot: its box)
      const n = Math.max(2, Math.ceil(Math.abs(a1 - a0) / (Math.PI / 8)));
      for (let i = 0; i <= n; i++) { const a = a0 + (a1 - a0) * i / n; pts.push([x + r * Math.cos(a), y + r * Math.sin(a)]); }
    }
    P.blockPoints(pts);
  }
}
// the look of points and their names: pdl's as its built-in graph draws them - rings and names of a
// steady size on screen, whatever the region's scale - or PLATO's, smaller and bold
const look = () => S.theme === "plato" ? { r: 3.4, halo: 4.6, w: 0.9, font: undefined, size: 9.5, weight: 700 }
  : { r: 5.2, halo: 6.2, w: 1.3, font: "sans", size: 12.5, weight: 500 };
function pointRad(n, R) {   // a point's drawn radius, px (as drawPass draws it: its glyph's box, its shape, its ring and halo)
  const u = pointU(R), s = n.size || 1, L = look();
  if (n.glyph) return 11 * s * u;
  if (n.shape || n.color) return (n.halo ? 7.2 : 4.2) * s * u;
  return (n.mark !== undefined ? Math.max(5, L.r) : n.halo ? L.halo : L.r) * s * u + (n.halo ? 2.6 * u : 0);
}
function arrowHead(a, b, u, st) {
  const ang = Math.atan2(b[1] - a[1], b[0] - a[0]), L = 6 * u;
  for (const s of [-1, 1]) {
    const x = b[0] - L * Math.cos(ang + s * 0.45), y = b[1] - L * Math.sin(ang + s * 0.45);
    pen.line(b[0], b[1], x, y, st); noteSeg(b[0], b[1], x, y);
  }
}
function drawEdges(scene, bent, pos, alpha, reveal, only) {
  if (alpha <= 0) return;
  for (const [k, e] of scene.edges) {
    if (only && !only(k)) continue;
    const na = scene.nodes.get(e.a), R = na && S.regions.get(na.r);
    const pa = pos.get(e.a), pb = pos.get(e.b);
    if (!R || !R.box || !pa || !pb) continue;
    const u = R.box.u, lit = e.style.has("lit") && scene === S, dotted = e.style.has("dotted");
    // (plotting: an edge appears as the sweep passes its upper end, and is drawn in from there)
    const [up, lo] = pa[1] <= pb[1] ? [pa, pb] : [pb, pa];
    const part = reveal >= 1.25 ? 1 : Math.max(0, Math.min(1, (reveal - up[1] / R.sp.H) * 4));
    if (part <= 0) continue;
    const bow = (bent.get(k) || 0) * (up === pb ? 1 : -1), c = ctrl(lo, up, bow), t = part;
    const q = [up[0] + (c[0] - up[0]) * t, up[1] + (c[1] - up[1]) * t];
    const r = [q[0] + (c[0] + (lo[0] - c[0]) * t - q[0]) * t, q[1] + (c[1] + (lo[1] - c[1]) * t - q[1]) * t];
    let [X0, Y0] = toPx(R, up), [RX, RY] = toPx(R, r);
    const [QX, QY] = toPx(R, q), arrow = e.style.has("arrow") && part >= 1, nb = arrow && scene.nodes.get(e.b);
    let tip = null, from = null;
    if (arrow) {   // (a head at B's end: on B's rim, not under its point - the line ends there too)
      from = toPx(R, bow ? c : pa);
      const [TX, TY] = toPx(R, pb), d = Math.hypot(TX - from[0], TY - from[1]) || 1;
      const rim = nb && !nb.hide && (nb.size || 1) > 0 ? Math.min(pointRad(nb, R) + 0.8 * u, 0.45 * d) : 0;
      tip = [TX - (TX - from[0]) / d * rim, TY - (TY - from[1]) / d * rim];
      if (up === pb) [X0, Y0] = tip; else [RX, RY] = tip;
    }
    const st = style(e.st, { u, tone: lit ? "hot" : dotted ? "dim" : "line", width: (lit ? 1.1 : 0.7) * u,
      alpha: alpha * (lit ? 1 : 0.85), dash: dotted && !lit ? [1 * u, 3 * u] : null });
    pen.path(bow ? `M${X0} ${Y0}Q${QX} ${QY} ${RX} ${RY}` : `M${X0} ${Y0}L${RX} ${RY}`, st);
    if (bow) noteQuad(X0, Y0, QX, QY, RX, RY); else noteSeg(X0, Y0, RX, RY);
    if (arrow) arrowHead(from, tip, u, st);
    if (e.mark && part >= 1) {   // (placed with the names, after the points: beside its edge, by the curve's middle)
      const [MX, MY] = toPx(R, [(up[0] + 2 * c[0] + lo[0]) / 4, (up[1] + 2 * c[1] + lo[1]) / 4]), [LX, LY] = toPx(R, lo);
      edgeMarks.push({ k, text: e.mark, x: MX, y: MY, dx: LX - X0, dy: LY - Y0, u, R, alpha });
    }
  }
}
function drawShapes(now) {
  shapesGone = shapesGone.filter((g) => now - g.t0 < g.ms);
  for (const g of shapesGone) drawShape(g.s, 1 - (now - g.t0) / g.ms);
  for (const s of S.shapes) drawShape(s, s.key ? bornAlpha(shapeBorn, s.key, +s.st.appear, now) : 1);
}
function drawShape(s, mul) {
  {
    const R = S.regions.get(s.r);
    if (!R || !R.box || mul <= 0) return;
    const u = R.box.u, px = (p) => toPx(R, [R.sp.x(p[0]), R.sp.y(p[1])]), st = style(s.st, { u, tone: "line", width: 1 * u });
    if (mul < 1) st.alpha = (st.alpha != null ? st.alpha : 1) * mul;
    if (s.kind === "line" || s.kind === "poly") {
      const pts = s.pts.map(px);
      pen.poly(pts, Object.assign(st, { close: s.close }));
      notePts(pts, s.close);
      if (s.head && pts.length > 1) arrowHead(pts[pts.length - 2], pts[pts.length - 1], u, st);
    } else if (s.kind === "curve") {
      const a = R.sp, pa = [a.x(s.pts[0][0]), a.y(s.pts[0][1])], pb = [a.x(s.pts[1][0]), a.y(s.pts[1][1])];
      const c = ctrl(pa, pb, s.bow * a.k), [X0, Y0] = toPx(R, pa), [CX, CY] = toPx(R, c), [X1, Y1] = toPx(R, pb);
      pen.path(`M${X0} ${Y0}Q${CX} ${CY} ${X1} ${Y1}`, st);
      noteQuad(X0, Y0, CX, CY, X1, Y1);
      if (s.head) arrowHead([CX, CY], [X1, Y1], u, st);
    } else if (s.kind === "arc") {
      const [X, Y] = px(s.pts[0]), rr = s.rad * R.sp.k * u, a0 = s.a0 * Math.PI / 180, a1 = s.a1 * Math.PI / 180;
      pen.path(`M${X + rr * Math.cos(a0)} ${Y + rr * Math.sin(a0)}A${rr} ${rr} 0 ${Math.abs(a1 - a0) > Math.PI ? 1 : 0} ${a1 > a0 ? 1 : 0} ${X + rr * Math.cos(a1)} ${Y + rr * Math.sin(a1)}`, st);
      noteArc(X, Y, rr, a0, a1);
    } else if (s.kind === "box") {
      const [X0, Y0] = px(s.pts[0]), [X1, Y1] = px(s.pts[1]);
      const bx = Math.min(X0, X1), by = Math.min(Y0, Y1), bw = Math.abs(X1 - X0), bh = Math.abs(Y1 - Y0);
      pen.box(bx, by, bw, bh, Object.assign(st, { r: (+s.st.round || 0) * u }));
      notePts([[bx, by], [bx + bw, by], [bx + bw, by + bh], [bx, by + bh]], true);
    } else if (s.kind === "text") {
      const [X, Y] = px(s.pts[0]);
      pen.text(X, Y, s.text, Object.assign({ tone: "soft", size: 10 * u, anchor: s.st.anchor || "start", base: "middle", font: s.st.font }, st, { block: noting }));
    }
  }
}
const slideImages = new Map();   // (a slide's picture, by its file: loaded once, drawn when it has come)
const lessMotion = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };
const flutters = new Map();      // (a lamp's flutter: when it ends, by the slide's file)
// a slide as if projected now: over the picture, the lamp's light as it is this moment - k its
// strength; x, y, w, h where it is drawn; seed apart for each picture, so no two breathe together
function hum(g, k, x, y, w, h, key) {
  let seed = 0;
  for (let i = 0; i < key.length; i++) seed = (seed * 31 + key.charCodeAt(i)) % 9973;
  const t = lessMotion.matches ? 0 : performance.now() / 1000 + seed, still = lessMotion.matches;
  let f = flutters.get(key) || 0;
  if (!still && performance.now() > f + 400 && Math.random() < 0.004) flutters.set(key, f = performance.now() + 60 + Math.random() * 90);
  const breath = 0.022 * Math.sin(t * 2.3) + 0.012 * Math.sin(t * 7.9 + 1.7) + (still ? 0 : 0.007 * (Math.random() - 0.5))
    - (performance.now() < f ? 0.05 : 0);
  g.save();
  g.beginPath(); g.rect(x, y, w, h); g.clip();
  g.globalCompositeOperation = "lighter";
  // (the hot spot: warm, wandering a little round the middle)
  const cx = x + w * (0.5 + 0.025 * Math.sin(t * 0.43)), cy = y + h * (0.46 + 0.02 * Math.cos(t * 0.31));
  const spot = g.createRadialGradient(cx, cy, 0, cx, cy, Math.max(w, h) * 0.55);
  spot.addColorStop(0, `rgba(255, 176, 96, ${k * Math.max(0, 0.07 + breath)})`);
  spot.addColorStop(1, "rgba(255, 140, 60, 0)");
  g.fillStyle = spot; g.fillRect(x, y, w, h);
  // (the hum: a soft bright bar rolling down, once in seven seconds)
  const by = y - h * 0.3 + ((t / 7) % 1) * h * 1.6, bh = h * 0.22;
  const bar = g.createLinearGradient(0, by - bh, 0, by + bh);
  bar.addColorStop(0, "rgba(255, 190, 120, 0)"); bar.addColorStop(0.5, `rgba(255, 190, 120, ${0.035 * k})`); bar.addColorStop(1, "rgba(255, 190, 120, 0)");
  g.fillStyle = bar; g.fillRect(x, by - bh, w, bh * 2);
  // (the lamp low a moment: a breath out, a flutter)
  if (breath < 0) { g.globalCompositeOperation = "source-over"; g.fillStyle = `rgba(0, 0, 0, ${-breath * k * 1.4})`; g.fillRect(x, y, w, h); }
  g.restore();
}
// blood over a slide (style blood: 0..1, how badly hurt): a red wash and a dark red rim, beating
// lub-dub with the music's heartbeat (pdlSound.pulse(): {at, period} in performance.now() ms),
// or, with no music, on its own clock (style beat: ms a beat)
function bleed(g, k, x, y, w, h, beat) {
  const p = window.pdlSound && window.pdlSound.pulse ? window.pdlSound.pulse() : null, now = performance.now();
  const period = p && p.period > 0 ? p.period : beat > 0 ? beat : 900, at = p ? p.at : 0;
  const ph = ((((now - at) % period) + period) % period) / period;
  const env = lessMotion.matches ? 0.5 : Math.exp(-ph * 9) + (ph >= 0.25 ? 0.6 * Math.exp(-(ph - 0.25) * 9) : 0);
  g.save();
  g.beginPath(); g.rect(x, y, w, h); g.clip();
  g.globalCompositeOperation = "multiply";
  g.fillStyle = `rgba(255, ${Math.round(150 - 110 * k)}, ${Math.round(140 - 110 * k)}, 1)`;
  g.globalAlpha = Math.min(1, k * (0.4 + 0.6 * env)); g.fillRect(x, y, w, h);
  g.globalCompositeOperation = "source-over"; g.globalAlpha = 1;
  const rim = g.createRadialGradient(x + w / 2, y + h / 2, Math.min(w, h) * (0.45 - 0.18 * env), x + w / 2, y + h / 2, Math.max(w, h) * 0.72);
  rim.addColorStop(0, "rgba(90, 0, 0, 0)"); rim.addColorStop(1, `rgba(110, 0, 0, ${Math.min(0.85, k * (0.35 + 0.55 * env))})`);
  g.fillStyle = rim; g.fillRect(x, y, w, h);
  g.restore();
}
// a curve along a slide's foot: how a conversation goes (style wave, 0..1), beating with the music's
// heartbeat; smooth eased in time, a throb when wave_shift takes a new value (not the first seen)
const waves = new Map();   // (per slide: smooth now, the last shift, a throb's start and way)
function mix(a, b, t) {   // (two colours, t of the way from a to b: [r, g, b])
  const A = Array.isArray(a) ? a : rgbOf(String(a).trim()), B = Array.isArray(b) ? b : rgbOf(String(b).trim());
  return A.map((x, i) => Math.round(x + (B[i] - x) * t));
}
function wave(g, x, y, w, h, st, key) {
  const now = performance.now(), T = vec.theme().tones;
  let o = waves.get(key);
  const fresh = !o || now - o.seen > 1500;
  if (fresh) o = { s: +st.wave, shift: st.wave_shift, throb: 0, dir: 0 };
  o.seen = now;
  if (!fresh && st.wave_shift != null && st.wave_shift !== o.shift) { o.throb = now; o.dir = +st.wave_shift >= 0 ? 1 : -1; }
  o.shift = st.wave_shift;
  o.s += (+st.wave - o.s) * Math.min(1, 0.025 + (lessMotion.matches ? 1 : 0));   // (eased: a change seen happening)
  waves.set(key, o);
  const s = Math.max(0, Math.min(1, o.s)), bad = 1 - s, lv = +st.wave_level || 4;
  const p = window.pdlSound && window.pdlSound.pulse ? window.pdlSound.pulse() : null;
  const period = p && p.period > 0 ? p.period : 900, ph = ((((now - (p ? p.at : 0)) % period) + period) % period) / period;
  const beat = lessMotion.matches ? 0.5 : Math.exp(-ph * 8) + (ph >= 0.25 ? 0.55 * Math.exp(-(ph - 0.25) * 8) : 0);
  const th = o.throb && now - o.throb < 2800 ? (now - o.throb) / 2800 : 1, throbbing = th < 1;
  const swell = throbbing ? Math.sin(th * Math.PI * 7) * (1 - th) : 0;   // (the throb: seven swells, dying)
  // the colour: the level's (cold red at enemy, amber neutral, warm white at best friend), and in a throb
  // towards warm white (up) or red (down)
  const ladder = [T.bad, T.bad, T.mid, T.line, T.line, T.hi, T.hi, T.hot, T.hot];
  let col = mix(ladder[Math.max(1, Math.min(8, lv)) - 1], ladder[Math.max(1, Math.min(8, lv))], 0.35);
  if (throbbing) col = mix(col, o.dir > 0 ? T.hot : T.bad, Math.abs(swell) * 0.9 + 0.1 * (1 - th));
  const t = lessMotion.matches ? 0 : now / 1000, cycles = 3.2, speed = 0.55 + 0.5 * bad;
  const cy = y + h * 0.87, amp = h * (0.05 + 0.025 * beat + (throbbing ? 0.03 * Math.abs(swell) : 0)) * (o.dir < 0 && throbbing ? 1.3 : 1);
  g.save();
  g.beginPath(); g.rect(x, y, w, h); g.clip();
  // (the band it runs in: darker, a faint centre line - a trace on the microfiche)
  const band = g.createLinearGradient(0, cy - h * 0.1, 0, cy + h * 0.1);
  band.addColorStop(0, "rgba(0, 0, 0, 0)"); band.addColorStop(0.5, "rgba(0, 0, 0, 0.45)"); band.addColorStop(1, "rgba(0, 0, 0, 0)");
  g.fillStyle = band; g.fillRect(x, cy - h * 0.1, w, h * 0.2);
  g.globalAlpha = 0.25; g.strokeStyle = `rgb(${col.join(",")})`; g.lineWidth = 0.6;
  g.beginPath(); g.moveTo(x + w * 0.06, cy); g.lineTo(x + w * 0.94, cy); g.stroke();
  // (the curve: a sine bending into a sawtooth as it goes badly, with a jitter that grows faster)
  g.globalCompositeOperation = "lighter"; g.globalAlpha = 0.9;
  g.shadowColor = `rgb(${col.join(",")})`; g.shadowBlur = (4 + 6 * beat + (throbbing ? 10 * Math.abs(swell) : 0)) * (w / 160);
  g.strokeStyle = `rgb(${col.join(",")})`; g.lineWidth = Math.max(1, w / 140) * (1 + (throbbing ? 0.6 * Math.abs(swell) : 0));
  g.beginPath();
  const n = Math.max(60, Math.round(w / 1.5));
  // (the shape: neutral and better a clean sine; below, the sawtooth comes in, and under a third a jitter)
  const sk = Math.pow(Math.max(0, Math.min(1, (0.62 - s) / 0.62)), 1.1), jt = Math.pow(Math.max(0, (0.38 - s) / 0.38), 2) * 0.8;
  for (let i = 0; i <= n; i++) {
    const u = i / n, X = x + w * (0.06 + 0.88 * u), f = (u * cycles - t * speed) % 1, phs = f < 0 ? f + 1 : f;
    const sine = Math.sin(phs * 2 * Math.PI), saw = 2 * phs - 1, k = sk;
    const jit = jt * (Math.sin(u * 91 + t * 23) * 0.3 + Math.sin(u * 37 - t * 41) * 0.2 + (Math.random() - 0.5) * 0.3 * (lessMotion.matches ? 0 : 1));
    const edge = Math.min(1, u * 12, (1 - u) * 12);   // (fading in and out at the ends)
    const Y = cy - amp * edge * ((1 - k) * sine + k * saw + jit);
    if (i) g.lineTo(X, Y); else g.moveTo(X, Y);
  }
  g.stroke();
  g.restore();
}
function drawSlides() {
  for (const s of S.slides || []) {
    const R = S.regions.get(s.r);
    if (!R || !R.box) continue;
    let im = slideImages.get(s.src);
    if (!im) { im = new Image(); im.src = s.src; slideImages.set(s.src, im); }
    if (!im.complete || !im.naturalWidth) continue;
    const [ax, ay] = toPx(R, [R.sp.x(s.x0), R.sp.y(s.y0)]), [bx, by] = toPx(R, [R.sp.x(s.x1), R.sp.y(s.y1)]);
    const g = pen.ctx;
    g.save(); g.globalAlpha = s.st.alpha != null ? +s.st.alpha : 1; g.imageSmoothingEnabled = true;
    g.drawImage(im, Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay));
    if (s.st.hum != null) hum(g, +s.st.hum, Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay), s.src);
    if (s.st.blood != null && +s.st.blood > 0) bleed(g, Math.min(1, +s.st.blood), Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay), +s.st.beat || 0);
    if (s.st.wave != null) wave(g, Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay), s.st, s.k);
    if (s.st.shade != null) { g.globalAlpha *= +s.st.shade; g.fillStyle = "#000"; g.fillRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay)); }
    g.restore();
  }
}
const rasters = new Map();   // (a layer's image, made again when its cells change)
// firelight: a strength wavering round 1 - three sines out of step and a quick flutter, its own
// phase for each layer (a torch and the lava do not breathe together)
function flickerAt(f, t, key) {
  let ph = 0;
  for (let i = 0; i < key.length; i++) ph = (ph * 31 + key.charCodeAt(i)) % 997;
  const w = 0.5 * Math.sin(t * 7.3 + ph) + 0.3 * Math.sin(t * 13.1 + ph * 1.7) + 0.2 * Math.sin(t * 23.7 + ph * 2.3);
  return Math.max(0, 1 - f * (0.5 + 0.5 * w));
}
// a curtain of light, as an aurora hangs: thin rays from a base line that sways, bright at the
// foot and fading upward from one colour (tone) into another (tone2), waves of brightness running
// along it, its ends fading out; added as light (its glow blooms). Still if less motion is asked.
function drawCurtains(now) {
  const t = lessMotion.matches ? 0 : now / 1000;
  for (const c of S.curtains || []) {
    const R = S.regions.get(c.r);
    if (!R || !R.box) continue;
    const u = R.box.u, base = rgbOf(vec.color(c.st.tone || "#5dffb0")), top = rgbOf(vec.color(c.st.tone2 || "#a57cff"));
    const a0 = c.st.alpha != null ? +c.st.alpha : 1, sp = c.st.speed != null ? +c.st.speed : 1, tt = t * sp;
    let ph = 0;
    for (let i = 0; i < c.k.length; i++) ph = (ph * 31 + c.k.charCodeAt(i)) % 997;
    const [ax] = toPx(R, [R.sp.x(c.x0), 0]), [bx] = toPx(R, [R.sp.x(c.x1), 0]);
    const n = Math.max(8, Math.round(Math.abs(bx - ax) / Math.max(1.6, u * 0.22)));
    const TAU = 2 * Math.PI, rgba = (col, a) => `rgba(${col[0]},${col[1]},${col[2]},${Math.max(0, Math.min(1, a)).toFixed(3)})`;
    for (const g of [pen.ctx, pen.glowCtx]) {
      g.save(); g.globalCompositeOperation = "lighter"; g.lineCap = "round"; g.lineWidth = Math.max(0.8, u * 0.07);
      for (let i = 0; i <= n; i++) {
        const f = i / n;
        const sway = 0.55 * Math.sin(TAU * (f * 1.3 + tt * 0.06 + ph)) + 0.25 * Math.sin(TAU * (f * 3.4 - tt * 0.1 + ph * 0.7));
        const wave = 0.45 + 0.3 * Math.sin(TAU * (f * 5.3 - tt * 0.22 + ph)) + 0.25 * Math.sin(TAU * (f * 12.1 + tt * 0.41));
        const pulse = Math.pow(Math.max(0, Math.sin(TAU * (f * 0.8 - tt * 0.13 + ph * 0.3))), 6);   // (a bright surge running along)
        const b = Math.max(0, Math.min(1, wave + 0.6 * pulse)) * Math.pow(Math.sin(Math.PI * f), 0.7) * a0;
        if (b < 0.02) continue;
        const hh = c.h * (0.55 + 0.3 * Math.sin(TAU * (f * 2.2 - tt * 0.05 + ph)) + 0.25 * pulse);
        const [X, Y0] = toPx(R, [R.sp.x(c.x0 + (c.x1 - c.x0) * f), R.sp.y(c.y + sway)]), [, Y1] = toPx(R, [0, R.sp.y(c.y + sway - hh)]);
        const gr = g.createLinearGradient(X, Y0, X, Y1);
        gr.addColorStop(0, rgba(base, 0.85 * b)); gr.addColorStop(0.12, rgba(base, 0.55 * b));
        gr.addColorStop(0.55, rgba(top, 0.22 * b)); gr.addColorStop(1, rgba(top, 0));
        g.strokeStyle = gr; g.beginPath(); g.moveTo(X, Y0); g.lineTo(X, Y1); g.stroke();
      }
      g.restore();
    }
  }
}
// soften (a raster of light): sampled four times a cell, bilinear between the cells' middles, then
// blurred (a box blur, twice, each way: near a Gaussian) about R cells - light falls off in smooth
// gradients and its shadows have soft edges, never a cell's square; a margin round it so it fades
// out beyond its last cells. (A renderer of its own would do the same in a shader.)
function softRaster(c, x0, y0, w, h, R) {
  const S = 4, p = Math.ceil(R) + 1, W = w + 2 * p, H = h + 2 * p, gw = W * S, gh = H * S;
  const grid = new Float32Array(W * H * 4);   // (premultiplied: a missing cell is no light)
  for (let i = 0; i < c.xs.length; i++) {
    const col = rampRGBA(c.ramp, c.vs[i]), a = col[3] / 255, o = 4 * ((c.xs[i] - x0 + p) + (c.ys[i] - y0 + p) * W);
    grid[o] = col[0] * a; grid[o + 1] = col[1] * a; grid[o + 2] = col[2] * a; grid[o + 3] = a;
  }
  const buf = new Float32Array(gw * gh * 4), at = (i, j) => 4 * (Math.max(0, Math.min(W - 1, i)) + Math.max(0, Math.min(H - 1, j)) * W);
  for (let gy = 0; gy < gh; gy++) for (let gx = 0; gx < gw; gx++) {
    const u = (gx + 0.5) / S - 0.5, v = (gy + 0.5) / S - 0.5, i = Math.floor(u), j = Math.floor(v), fu = u - i, fv = v - j;
    const a = at(i, j), b = at(i + 1, j), cc = at(i, j + 1), d = at(i + 1, j + 1), o = 4 * (gx + gy * gw);
    for (let k = 0; k < 4; k++) buf[o + k] = (grid[a + k] * (1 - fu) + grid[b + k] * fu) * (1 - fv) + (grid[cc + k] * (1 - fu) + grid[d + k] * fu) * fv;
  }
  const r = Math.max(1, Math.round(R * S * 0.6)), tmp = new Float32Array(buf.length);
  const pass = (src, dst, n, m, step, line) => {   // (a running-sum box blur along one axis)
    for (let l = 0; l < m; l++) for (let k = 0; k < 4; k++) {
      let sum = 0;
      for (let q = -r; q <= r; q++) sum += src[4 * (line(l) + Math.max(0, Math.min(n - 1, q)) * step) + k];
      for (let q = 0; q < n; q++) {
        dst[4 * (line(l) + q * step) + k] = sum / (2 * r + 1);
        sum += src[4 * (line(l) + Math.min(n - 1, q + r + 1) * step) + k] - src[4 * (line(l) + Math.max(0, q - r) * step) + k];
      }
    }
  };
  for (let it = 0; it < 2; it++) {
    pass(buf, tmp, gw, gh, 1, (l) => l * gw);   // (along x)
    pass(tmp, buf, gh, gw, gw, (l) => l);       // (along y)
  }
  const cv = document.createElement("canvas"), id = new ImageData(gw, gh);
  cv.width = gw; cv.height = gh;
  for (let o = 0; o < gw * gh; o++) {
    const a = buf[4 * o + 3];
    if (a <= 0.002) continue;
    for (let k = 0; k < 3; k++) id.data[4 * o + k] = Math.min(255, buf[4 * o + k] / a);
    id.data[4 * o + 3] = Math.min(255, 255 * a);
  }
  cv.getContext("2d").putImageData(id, 0, 0);
  return { cv, x0: x0 - p, y0: y0 - p, w: W, h: H };
}
function drawCells() {
  if (ONEBIT) return drawCellsOneBit();
  for (const [k, c] of S.cells) {
    const R = S.regions.get(c.r);
    if (!R || !R.box || !c.xs.length) continue;
    let img = rasters.get(k);
    if (!img || img.cells !== c) {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (let i = 0; i < c.xs.length; i++) { x0 = Math.min(x0, c.xs[i]); x1 = Math.max(x1, c.xs[i]); y0 = Math.min(y0, c.ys[i]); y1 = Math.max(y1, c.ys[i]); }
      let w = x1 - x0 + 1, h = y1 - y0 + 1, cv;
      if (c.st.soften > 0) ({ cv, x0, y0, w, h } = softRaster(c, x0, y0, w, h, +c.st.soften));
      else {
        cv = document.createElement("canvas");
        cv.width = w; cv.height = h;
        const id = new ImageData(w, h);
        for (let i = 0; i < c.xs.length; i++) {
          const o = 4 * ((c.xs[i] - x0) + (c.ys[i] - y0) * w), col = rampRGBA(c.ramp, c.vs[i]);
          id.data[o] = col[0]; id.data[o + 1] = col[1]; id.data[o + 2] = col[2]; id.data[o + 3] = col[3];
        }
        cv.getContext("2d").putImageData(id, 0, 0);
      }
      const t = performance.now();   // (fade: the last picture eases into this one, over the time between them)
      img = { cells: c, cv, x0, y0, w, h, t, prev: img && c.st.fade ? img : null, gap: img ? Math.min(600, Math.max(30, t - img.t)) : 1 };
      if (img.prev) img.prev.prev = null;
      rasters.set(k, img);
    }
    const g = pen.ctx, add = c.st.blend === "add", k0 = img.prev ? Math.min(1, (performance.now() - img.t) / img.gap) : 1;
    const fl = c.st.flicker && !lessMotion.matches ? flickerAt(+c.st.flicker, performance.now() / 1000, k) : 1;
    for (const [im, a] of img.prev && k0 < 1 ? [[img.prev, 1 - k0], [img, k0]] : [[img, 1]]) {
      const [ax, ay] = toPx(R, [R.sp.x(im.x0), R.sp.y(im.y0)]), [bx, by] = toPx(R, [R.sp.x(im.x0 + im.w), R.sp.y(im.y0 + im.h)]);
      for (const c2 of add ? [g, pen.glowCtx] : [g]) {
        c2.save(); c2.imageSmoothingEnabled = !!c.st.smooth; c2.globalAlpha = a * fl * (c.st.alpha != null ? +c.st.alpha : 1);
        if (add) c2.globalCompositeOperation = "lighter";
        c2.translate(Math.min(ax, bx) + (bx < ax ? Math.abs(bx - ax) : 0), Math.min(ay, by) + (by < ay ? Math.abs(by - ay) : 0));
        c2.scale(bx < ax ? -1 : 1, by < ay ? -1 : 1);   // (a flipped axis: the image flipped along)
        c2.drawImage(im.cv, 0, 0, Math.abs(bx - ax), Math.abs(by - ay));
        c2.restore();
      }
    }
  }
  for (const k of rasters.keys()) if (!S.cells.has(k)) rasters.delete(k);
}
// 3-D: each region's view (turned by a drag), its solids far to near, a turn eased in
const orbits = new Map(), turning = new Map();   // (R -> {yaw, pitch} added by drags; solid -> its turn)
const LIGHT3 = (() => { const l = [-0.35, 0.75, 0.6], n = Math.hypot(...l); return l.map((x) => x / n); })();
function rot3(axis, deg) {   // (Rodrigues: about a unit axis, right-handed)
  const n = Math.hypot(...axis) || 1, [x, y, z] = axis.map((a) => a / n), a = deg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), t = 1 - c;
  return [[t * x * x + c, t * x * y - s * z, t * x * z + s * y], [t * x * y + s * z, t * y * y + c, t * y * z - s * x], [t * x * z - s * y, t * y * z + s * x, t * z * z + c]];
}
const mul3 = (m, v) => [m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2], m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2], m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2]];
function drawSolids(now) {
  for (const t of S.turns || []) if (!played.has(t.key)) { played.add(t.key); turning.set(t.s, Object.assign({ t0: now }, t)); }
  for (const R of S.regions.values()) {
    if (!R.v3 || !R.box) continue;
    const o = orbits.get(R.k) || { yaw: 0, pitch: 0 };
    const yaw = R.v3.yaw + o.yaw, pitch = Math.max(-85, Math.min(85, R.v3.pitch + o.pitch));
    const pr = rot3([1, 0, 0], pitch), yr = rot3([0, 1, 0], yaw);   // (yaw about y, then pitch about x: from above)
    const mx = (R.x0 + R.x1) / 2, my = (R.y0 + R.y1) / 2, D = 2.25 * Math.max(Math.abs(R.x1 - R.x0), Math.abs(R.y1 - R.y0));
    const u = R.box.u, items = [];
    for (const sd of S.solids.values()) {
      if (sd.r !== R.k) continue;
      const tr = turning.get(K(sd.s));
      let M = null;
      if (tr) {
        const k = Math.min(1, (now - tr.t0) / Math.max(1, tr.ms));
        if (k >= 1) turning.delete(K(sd.s)); else M = rot3(tr.axis, (ease(k) - 1) * tr.deg);
      }
      const polys = sd.polys.map((p) => {
        const v = p.pts.map((q) => mul3(pr, mul3(yr, M ? mul3(M, q) : q)));
        return { p, v, z: v.reduce((t, q) => t + q[2], 0) / v.length };
      });
      items.push({ z: polys.reduce((t, q) => t + q.z, 0) / Math.max(1, polys.length), polys: polys.sort((a, b) => a.z - b.z) });
    }
    items.sort((a, b) => a.z - b.z);
    for (const it of items) for (const { p, v } of it.polys) {
      if (v.length < 3) continue;
      const a = v[1].map((x, i) => x - v[0][i]), b = v[2].map((x, i) => x - v[0][i]);
      const n = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
      if (n[0] * -v[0][0] + n[1] * -v[0][1] + n[2] * (D - v[0][2]) <= 0) continue;   // (seen from behind)
      const pts = v.map((q) => { const f = D / (D - q[2]); return toPx(R, [R.sp.x(mx + q[0] * f), R.sp.y(my + q[1] * f)]); });
      const st = style(p.st, { u, tone: "line", width: 1 * u });
      if (p.st.lit === true || p.st.lit === "true") {
        const l = Math.max(0, (n[0] * LIGHT3[0] + n[1] * LIGHT3[1] + n[2] * LIGHT3[2]) / (Math.hypot(...n) || 1));
        st.alpha = (st.alpha != null ? st.alpha : 1) * (0.72 + 0.28 * l);
        if (st.fillAlpha != null) st.fillAlpha *= 0.43 + 0.57 * l;
      }
      pen.poly(pts, Object.assign(st, { close: true }));
    }
  }
}
let lastFrame = performance.now();
const swarms = new Map();   // (each swarm's particles: [x, y, age, life, vx, vy])
function drawSwarms(dt0) {
  for (const [k, w] of S.swarms) {
    const R = S.regions.get(w.r), dt = w.still ? 0 : dt0;   // (still: nothing moves, ages or appears)
    if (!R || !R.box) continue;
    let ps = swarms.get(k) || [];
    const at = (x, y) => w.field.get(Math.floor(x) * 65536 + Math.floor(y));
    const vel = (x, y) => {   // (bilinear between the cells' centres; null: no field here)
      if (!at(x, y)) return null;
      const i = x - 0.5, j = y - 0.5, x0 = Math.floor(i), y0 = Math.floor(j), fx = i - x0, fy = j - y0;
      let vx = 0, vy = 0, ws = 0;
      for (const [a, b, wt] of [[x0, y0, (1 - fx) * (1 - fy)], [x0 + 1, y0, fx * (1 - fy)], [x0, y0 + 1, (1 - fx) * fy], [x0 + 1, y0 + 1, fx * fy]]) {
        const v = w.field.get(a * 65536 + b);
        if (v && wt > 0) { vx += v[0] * wt; vy += v[1] * wt; ws += wt; }
      }
      return ws ? [vx / ws, vy / ws] : at(x, y);
    };
    const total = w.src.reduce((t, s) => t + Math.max(0, s[2]), 0);
    const born = () => {   // (at a source, by its weight)
      let r = Math.random() * total;
      for (const s of w.src) { r -= Math.max(0, s[2]); if (r <= 0) return [s[0] + Math.random(), s[1] + Math.random(), 0, w.life ? w.life * (0.6 + 0.8 * Math.random()) : Infinity, 0, 0]; }
      return null;
    };
    if (w.still) { /* (as they are) */ }
    else if (w.life) {   // (born at the sources, W a second each)
      for (const s of w.src) if (ps.length < w.max && Math.random() < s[2] * dt) ps.push([s[0] + Math.random(), s[1] + Math.random(), 0, w.life * (0.6 + 0.8 * Math.random()), 0, 0]);
    } else if (total > 0) while (ps.length < w.max) { const p = born(); if (!p) break; ps.push(p); }
    const xmin = Math.min(R.x0, R.x1), xmax = Math.max(R.x0, R.x1), keep = [];
    if (!w.still) for (const p of ps) {
      const v = vel(p[0], p[1]);
      if (!v || w.sinks.has(Math.floor(p[0]) * 65536 + Math.floor(p[1])) || (p[2] += dt) > p[3]) {   // (its end: another, unless they age)
        if (!w.life && total > 0) { const q = born(); if (q) keep.push(q); }
        continue;
      }
      p[4] = v[0] + w.drift[0] + (Math.random() - 0.5) * 2 * w.jitter; p[5] = v[1] + w.drift[1] + (Math.random() - 0.5) * 2 * w.jitter;
      p[0] += p[4] * dt; p[1] += p[5] * dt;
      if (w.wrap) { if (p[0] < xmin) p[0] += xmax - xmin; if (p[0] >= xmax) p[0] -= xmax - xmin; }
      keep.push(p);
    }
    if (!w.still) swarms.set(k, ps = keep);
    const N = 5, paths = Array.from({ length: N }, () => new Path2D()), u = R.box.u;
    for (const p of ps) {   // (a short streak along its flight; brighter the younger)
      const [X, Y] = toPx(R, [R.sp.x(p[0]), R.sp.y(p[1])]), [X2, Y2] = toPx(R, [R.sp.x(p[0] - p[4] * 0.08), R.sp.y(p[1] - p[5] * 0.08)]);
      const k2 = w.life ? 1 - p[2] / p[3] : 1, b = paths[Math.min(N - 1, Math.floor(k2 * N))];
      b.moveTo(X, Y); b.lineTo(Math.abs(X2 - X) + Math.abs(Y2 - Y) < 1.5 ? X - 1.5 : X2, Y2);
    }
    for (let i = 0; i < N; i++) pen.path(paths[i], style(w.st, { u, tone: w.st.tone ? undefined : vec.heat(0.5 + 0.5 * (i + 0.5) / N), alpha: (i + 1) / N, width: 1.2 }));
  }
  for (const k of swarms.keys()) if (!S.swarms.has(k)) swarms.delete(k);
}
function draw() {
  const now = performance.now(), dt = Math.min(0.1, (now - lastFrame) / 1000);
  perf.frame(now, now - lastFrame);
  lastFrame = now;
  try { drawFrame(now, dt); } finally { figFlush(); perf.done(now); }
}
function drawFrame(now, dt) {
  pen.clear("bg");
  if (!S) { pen.text(pen.W / 2, pen.H / 2, message, { tone: "line", anchor: "middle", size: 12 }); return; }
  layoutRegions(S, pen.W, pen.H);
  aim(S, dt);
  // (a camera: each region drawn alone, clipped to its own box - what lies past a camera's window
  // must not spill into the region beside it)
  const clip = [...S.regions.values()].some((R) => R.cam);
  const clipped = (f) => {
    if (!clip) return f();
    const rs = [...S.regions.values()].filter((R) => R.box), boxes = rs.map((R) => R.box);
    rs.forEach((R, i) => {
      for (const R2 of rs) R2.box = R2 === R ? boxes[i] : null;
      for (const c of [pen.ctx, pen.glowCtx]) { c.save(); c.beginPath(); c.rect(boxes[i].x, boxes[i].y, boxes[i].w, boxes[i].h); c.clip(); }
      f();
      for (const c of [pen.ctx, pen.glowCtx]) c.restore();
    });
    rs.forEach((R, i) => { R.box = boxes[i]; });
  };
  const over = [...S.regions.values()].filter((R) => R.over && R.box);
  if (!over.length) clipped(() => drawPass(now, dt));
  else {   // (an overlay: the rest drawn first, put out of focus, and the overlay over it)
    const without = (rs, f) => { const kept = rs.map((R) => [R, R.box]); for (const R of rs) R.box = null; f(); for (const [R, b] of kept) R.box = b; };
    without(over, () => clipped(() => drawPass(now, dt)));
    unfocus();
    without([...S.regions.values()].filter((R) => !R.over), () => clipped(() => drawPass(now, 0)));
  }
}
// the scene's things, in the regions that have a place now (an overlay's pass: only it)
function drawPass(now, dt) {
  const shaking = shake > now;
  if (shaking) { const a = (shake - now) / 400 * 5; for (const c of [pen.ctx, pen.glowCtx]) { c.save(); c.translate((Math.random() - 0.5) * a, (Math.random() - 0.5) * a); } }
  let tp = performance.now();
  noting = !!S.placing; noted = 0; segBuf.length = 0; curveBuf.length = 0; edgeMarks.length = 0;
  drawSlides(); tp = perf.add("slides", tp);
  drawCells(); tp = perf.add("cells", tp);
  drawCurtains(now); perf.add("cells", tp);
  let pos = P, fade = 1, grow = 1, along = 1;
  if (anim) {
    const [k, e] = animAt(now);
    along = e;
    pos = new Map();
    for (const [key, [x1, y1]] of P) { const [x0, y0] = anim.from.get(key) || [x1, y1]; pos.set(key, [x0 + (x1 - x0) * e, y0 + (y1 - y0) * e]); }
    fade = Math.max(0, 1 - k * 2); grow = Math.max(0, k * 2 - 1);
    if (k >= 1) { anim = null; for (const n of S.nodes.values()) if (n.flash && P.has(n.k)) flashes.push({ n: n.k, t0: now }); }
  }
  const reveal = Math.min(1.25, (now - T0) / 1600);   // (at first: the edges plotted from the top, then drawn in)
  if (anim) {
    drawEdges(anim.scene, anim.bent, pos, fade, 1.25, (k) => !S.edges.has(k));
    drawEdges(S, B, pos, grow, 1.25, (k) => !anim.scene.edges.has(k));
    drawEdges(S, B, pos, 1, 1.25, (k) => anim.scene.edges.has(k));
  } else drawEdges(S, B, pos, 1, reveal);
  drawShapes(now);
  drawSolids(now);
  drawSwarms(dt);
  // effects: once each - rings, rising words, a shake (taken in before the points: a lunge moves one)
  for (const e of S.effects) if (!played.has(e.key)) {
    played.add(e.key);
    const twin = e.id && flashes.find((f) => f.foreseen && f.n === e.id && f.kind === e.kind && now - f.t0 < effectMs(f.kind));
    if (twin) { twin.foreseen = false; continue; }   // (foreseen: under way already)
    if (e.kind === "shake") shake = now + 400;
    else {
      const delay = e.kind === "zap" ? num(e.args[2] || 0) : e.kind === "slash" ? num(e.args[1] || 0) : 0;
      flashes.push({ n: e.id, at: e.at, t0: now + (delay || 0), kind: e.kind, text: e.text, args: e.args });
    }
  }
  flashes = flashes.filter((f) => now - f.t0 < effectMs(f.kind));
  const tFx = performance.now();
  const blink = Math.floor(now / 380) % 2 === 0, labels = [];
  const L = look();
  const tPts = performance.now();
  for (const n of S.nodeList || S.nodes.values()) {
    const R = S.regions.get(n.r), p = pos.get(n.k);
    if (!R || !R.box || !p || (n.hide && !anim)) continue;
    if (!(n.glyph && S.figs.has(n.glyph))) figFlush();   // (drawn straight away: the figures before it go first)
    if (p[1] / R.sp.H > reveal + 0.06 && !anim) continue;
    const u = pointU(R), s = n.size || 1, halo = n.halo && !anim, near = n.k === hover || n.cursor;
    let [x, y] = toPx(R, p);
    const [lx, ly] = lean(n, R, x, y, now);   // (a lunge: leaning towards its mark and back)
    x += lx; y += ly;
    const m = 22 * s * u;   // (a figure wholly outside its region's box - past a camera's window - is not drawn: a level's remembered walls)
    if (n.glyph && S.figs.has(n.glyph) && (x < R.box.x - m || x > R.box.x + R.box.w + m || y < R.box.y - m || y > R.box.y + R.box.h + m)) continue;
    const from = anim && anim.from.get(n.k), to = P.get(n.k);
    const moving = from && to && Math.hypot(from[0] - to[0], from[1] - to[1]) > 0.5 && along < 1;
    const hopH = (k) => n.st.hop != null ? +n.st.hop * 22 * s * u * Math.sin(Math.PI * k) : 0;
    const shown = n.st.appear != null ? bornAlpha(nodeBorn, n.k, +n.st.appear, now) : 1;
    let rad;
    if (n.glyph) {   // (a glyph or a picture of dots - and, moving, its afterimages behind it)
      rad = 11 * s * u;
      if (moving && n.st.trail) for (let i = Math.round(+n.st.trail); i >= 1; i--) {
        const e = Math.max(0, along - 0.14 * i), q = toPx(R, [from[0] + (to[0] - from[0]) * e, from[1] + (to[1] - from[1]) * e]);
        figure(n, q[0] + lx, q[1] + ly - hopH(e), s, u, shown * 0.32 / i, now);
      }
      figure(n, x, y - (moving ? hopH(along) : 0), s, u, shown, now);
    } else if (n.shape || n.color) {   // (a shape and colour of its own)
      const sh = n.shape || "circle", col = n.color || vec.color("line");
      rad = 4.2 * s * u;
      pen.path(shapeD(sh, x, y, rad), { tone: col, fill: filled(sh) ? col : "bg", fillAlpha: 1, width: 1 * u });
      if (halo) pen.circle(x, y, 7.2 * s * u, { tone: col, alpha: 0.7, width: 1 * u });
    } else {
      rad = (n.mark !== undefined ? Math.max(5, L.r) : halo ? L.halo : L.r) * s * u;
      pen.circle(x, y, rad, style(n.st, { u, tone: n.k === hover ? "hi" : n.dim ? "dim" : "line", width: L.w * u,
        fill: n.fill ? "line" : "bg", fillAlpha: 1, glow: !n.dim }));
      if (halo) pen.circle(x, y, rad + 2.6 * u, { tone: n.dim ? "dim" : "line", width: 0.9 * u });
      if (n.dot) pen.circle(x, y, 1.6 * u, { tone: "line", fill: "line", fillAlpha: 1 });
      if (n.mark !== undefined) pen.text(x, y + 0.5 * u, n.mark, { tone: "hot", anchor: "middle", base: "middle", size: 7 * s * u, weight: 700 });
    }
    pen.placer.block(x - rad, y - rad, 2 * rad, 2 * rad);
    const ext = Math.max(rad, n.frame ? 9 * u : 0, n.cursor ? 7.5 * u : 0);   // (its frame or cursor box, drawn later: its own too)
    if (ext > rad) pen.placer.block(x - ext, y - ext, 2 * ext, 2 * ext);
    if (n.countdown) {   // (an arc running out)
      figFlush();
      const [a, b] = n.countdown, f = Math.max(0, Math.min(0.999, (b - now) / Math.max(1, b - a))), rr = rad + 3 * u;
      if (f > 0) pen.path(`M${x} ${y - rr}A${rr} ${rr} 0 ${f > 0.5 ? 1 : 0} 1 ${x + rr * Math.sin(f * 2 * Math.PI)} ${y - rr * Math.cos(f * 2 * Math.PI)}`, { tone: "mid", width: 1.2 * u });
    }
    const lab = anim && n.hide ? null : n.label;
    if (lab && (s > 0.75 || near)) labels.push([lab, x, y, ext, u, n.cursor ? "hot" : n.dim ? "dim" : "hi", s, n.sub, n.k, R.box]);
  }
  figFlush();
  perf.add("points", tPts);
  noting = false;
  if (labels.length || edgeMarks.length) noteNear(labels.map(([lab, x, y, rad, u, , s, sub]) => {
    const h = L.size * u * Math.max(0.8, Math.min(1.3, s)) * 1.15;   // (the farthest spot: the outer ring, the text's length, a sublabel)
    return [x, y, rad + 4 * u + h * 2.2 + h * 0.6 * Math.max(lab.length, sub ? sub.length : 0) + (sub ? h : 0)];
  }).concat(edgeMarks.map((m) => [m.x, m.y, 3 * m.u + 11.5 * m.u * (2.2 + 0.6 * m.text.length)])));
  // the names - each with its sublabel under it, placed as one block - then the edges' marks: clear of
  // the points, the lines noted above and each other, inside their region; none clear: the least covered
  for (const [lab, x, y, rad, u, tn, s, sub, k, box] of labels) {
    const size = L.size * u * Math.max(0.8, Math.min(1.3, s)), sz = size * 0.82;
    const below = sub ? [vec.measure(sub, { size: sz, font: L.font }).w, sz * 1.15] : null;
    const at = pen.label(lab, x, y, { r: rad + 2 * u, gap: 2 * u, tone: tn, size, weight: L.weight, font: L.font, glow: tn !== "dim",
      key: "n" + k, within: box, below });
    if (sub && at) pen.text(at.x, at.y + size * 1.05, sub, { anchor: at.anchor, base: "middle", size: sz, font: L.font, tone: tn === "dim" ? "dim" : "soft", glow: false });
  }
  for (const m of edgeMarks) {   // (beside its edge: the sides across it first)
    const ax = Math.abs(m.dx), ay = Math.abs(m.dy);
    const at = ax > 2 * ay ? ["n", "s", "ne", "nw", "se", "sw", "e", "w"] : ay > 2 * ax ? ["e", "w", "ne", "se", "nw", "sw", "n", "s"]
      : m.dx * m.dy > 0 ? ["ne", "sw", "n", "e", "s", "w", "nw", "se"] : ["nw", "se", "n", "w", "s", "e", "ne", "sw"];
    pen.label(m.text, m.x, m.y, { tone: "line", size: 10 * m.u, gap: 3 * m.u, at, key: "e" + m.k, within: m.R.box,
      alpha: m.alpha < 1 ? m.alpha : undefined });
  }
  for (const n of S.nodes.values()) {   // (marks on points: a pulsing ring, a dashed box, the blinking cursor)
    const R = S.regions.get(n.r), p = pos.get(n.k);
    if (!R || !R.box || !p || (n.hide && !anim)) continue;
    const u = pointU(R), [x, y] = toPx(R, p);
    if (n.pulse) pen.circle(x, y, (8 + 2 * Math.sin(now / 150)) * u, { tone: "hot", width: 1 * u });
    if (n.frame) pen.box(x - 9 * u, y - 9 * u, 18 * u, 18 * u, { tone: "hot", width: 0.9 * u, dash: [3 * u, 2 * u] });
    if (n.cursor && blink) pen.box(x - 7.5 * u, y - 7.5 * u, 15 * u, 15 * u, { tone: "hot", width: 0.9 * u });
  }
  for (const f of flashes) {
    if (now < f.t0 || f.kind === "lunge") continue;   // (a delay: not yet; a lunge: drawn with its point)
    const n = f.at || f.p ? null : S.nodes.get(f.n), R = f.p ? S.regions.get(f.r) : f.at ? S.regions.get(f.at[0]) : n && S.regions.get(n.r);
    const p = f.p ? f.p : f.at ? (R && R.sp ? [R.sp.x(f.at[1]), R.sp.y(f.at[2])] : null) : P.get(f.n);
    if (!R || !R.box || !p) continue;
    const u = R.box.u * Math.max(1, R.f), [x, y] = toPx(R, p), k = (now - f.t0) / effectMs(f.kind);
    if (f.kind === "float") pen.text(x, y - (10 + 24 * k) * u, f.text, { tone: "hot", anchor: "middle", size: 11 * u, alpha: 1 - k, weight: 700 });
    else if (f.kind === "slash") drawSlash(x, y, u, k, f.args[0] ? txt(f.args[0]) : "hot");
    else if (f.kind === "zap") {
      const q = R.sp ? toPx(R, [R.sp.x(num(f.args[0])), R.sp.y(num(f.args[1]))]) : null;
      if (q) drawZap(x, y, q[0], q[1], u, k);
    } else if (f.kind === "ring") drawRing(x, y, u, k, f.args[0] ? txt(f.args[0]) : "ok");
    else if (f.kind === "block") drawBlock(x, y, u, k);
    else if (f.kind === "guard") drawGuard(x, y, u, k, num(f.args[0]), num(f.args[1]));
    else if (f.kind === "spark") drawSpark(x, y, u, k);
    else if (f.kind === "streak") drawStreak(x, y, u, k, num(f.args[0]), num(f.args[1]));
    else if (f.kind === "whirl") drawWhirl(x, y, u, k);
    else if (f.kind === "missile" || f.kind === "arc") {
      const q = R.sp ? toPx(R, [R.sp.x(num(f.args[0])), R.sp.y(num(f.args[1]))]) : null;
      if (q) (f.kind === "missile" ? drawMissile : drawArc)(x, y, q[0], q[1], u, k);
    }
    else if (f.kind === "dust") drawDust(x, y, u, k);
    else if (f.kind === "rays") drawRays(x, y, u, k, f.args[0] ? txt(f.args[0]) : "hot");
    else pen.circle(x, y, (4 + 18 * k) * u, { tone: "hot", alpha: 1 - k, width: 1 * u });
  }
  perf.add("effects", tFx);
  if (shaking) for (const c of [pen.ctx, pen.glowCtx]) c.restore();
}
// a point's figure - its glyph (turning, with spin) or its picture of dots (a gleam crossing it,
// with shimmer) - at x, y, as much of it as alpha
function figure(n, x, y, s, u, alpha, now) {
  const st = style(n.st, { u, tone: n.dim ? "dim" : n.color || "hi", width: 1.4 * u });
  const a = (st.alpha != null ? st.alpha : 1) * alpha;
  if (S.figs.has(n.glyph)) {   // (a figure: and when its pose changes, the old one's segments fading as the new ones darken - an LCD's slow answer)
    // (a blow played: style fig_play, a fig_seq, once for each new fig_play_at - its poses in turn, then rest)
    // (started once, played to its end: the scene says it only in the step of the blow itself)
    let glyph = n.glyph, quick = false;
    if (n.st.fig_play != null && S.figSeq.has(txt(n.st.fig_play))) {
      const key = txt(n.st.fig_play) + "@" + txt(n.st.fig_play_at), pl = figPlays.get(n.k);
      const total = (q) => q.reduce((t, x) => t + x[1], 0);
      if (pl && pl.foreseen && key === pl.was) {}   // (the scene's move the last one, played: the one foreseen goes on)
      else if (pl && pl.key !== key && pl.foreseen === txt(n.st.fig_play) && now - pl.t0 < total(pl.seq)) { pl.key = key; pl.foreseen = null; }   // (foreseen: under way already)
      else if (!pl || pl.key !== key) figPlays.set(n.k, { key, t0: now, seq: S.figSeq.get(txt(n.st.fig_play)) });
    }
    const pl = figPlays.get(n.k);
    let playing = false;
    if (pl) {
      let t = now - pl.t0;
      for (const [pose, ms] of pl.seq) {
        if (t < ms) { playing = true; if (S.figs.has(n.glyph + "_" + pose)) { glyph = n.glyph + "_" + pose; quick = true; } break; }
        t -= ms;
      }
      if (t >= 0 && t < 140) quick = true;   // (and back to rest as quickly)
    }
    // (a thing that lives - style fig_loop, a fig_seq: its poses round and round while it shows, each node at a
    // phase of its own; the pose "rest" is the figure itself. A move played comes first)
    if (!playing && n.st.fig_loop != null && S.figSeq.has(txt(n.st.fig_loop))) {
      const seq = S.figSeq.get(txt(n.st.fig_loop)), total = seq.reduce((s, x) => s + x[1], 0);
      let ph = 0; for (let i = 0; i < n.k.length; i++) ph = (ph * 31 + n.k.charCodeAt(i)) % 9973;
      let t = (now + ph * 37) % Math.max(1, total);
      for (const [pose, ms] of seq) {
        if (t < ms) { if (pose !== "rest" && S.figs.has(n.glyph + "_" + pose)) glyph = n.glyph + "_" + pose; break; }
        t -= ms;
      }
      quick = true;
    }
    const was = figPoses.get(n.k), fade = quick ? 70 : n.st.fig_fade != null ? num(n.st.fig_fade) : 220;
    if (!was || was.glyph !== glyph) figPoses.set(n.k, { glyph, from: was ? was.glyph : null, t0: now, amb: was && was.amb, heat: was && was.heat, last: was && was.last });
    const p = figPoses.get(n.k), k = p.from && S.figs.has(p.from) && fade > 0 ? Math.min(1, (now - p.t0) / fade) : 1;
    // (the light on it and the ground's heat, as the view gives them a turn at a time: eased, never snapping)
    const tAmb = n.st.fig_amb != null ? rgb01(txt(n.st.fig_amb)) : [0, 0, 0], tHeat = n.st.fig_heat != null ? num(n.st.fig_heat) : 1;
    if (!p.amb) { p.amb = tAmb; p.heat = tHeat; p.last = now; }
    const ek = 1 - Math.exp(-Math.min(0.25, Math.max(0, (now - p.last) / 1000)) / 0.45);
    p.amb = p.amb.map((v, i) => v + (tAmb[i] - v) * ek); p.heat += (tHeat - p.heat) * ek; p.last = now;
    const raw = Object.assign({}, n.st, { _amb: p.amb, _heat: p.heat });
    const ease = k * k * (3 - 2 * k);
    if (k < 1) drawFig(glyph, S.figs.get(glyph), x, y, 22 * s * u, st.tone, a, false, raw, now, "panel");   // (the glass once, under both)
    if (k < 1) drawFig(p.from, S.figs.get(p.from), x, y, 22 * s * u, st.tone, a * (1 - ease), !n.dim && st.glow !== false, raw, now, true);
    drawFig(glyph, S.figs.get(glyph), x, y, 22 * s * u, st.tone, a * (k < 1 ? ease : 1), !n.dim && st.glow !== false, raw, now, k < 1);
  }
  else if (S.dots.has(n.glyph)) {
    drawDots(n.glyph, S.dots.get(n.glyph), x, y, 22 * s * u, st.tone, a, !n.dim && st.glow !== false);
    if (n.st.shimmer && !lessMotion.matches) gleam(n.glyph, S.dots.get(n.glyph), x, y, 22 * s * u, a, now, n.k);
  } else pen.glyph(n.glyph, x, y, 22 * s * u, Object.assign(st, { alpha: a, rotate: n.st.spin && !lessMotion.matches ? (now / 1000 * +n.st.spin) % 360 : 0 }));
}
function lean(n, R, x, y, now) {   // (px: towards a lunge's mark, out quickly and back)
  for (const f of flashes) if (f.kind === "lunge" && f.n === n.k && now >= f.t0 && R.sp) {
    const k = (now - f.t0) / effectMs("lunge"), q = toPx(R, [R.sp.x(num(f.args[0])), R.sp.y(num(f.args[1]))]);
    const g = k < 0.3 ? Math.sin(k / 0.3 * Math.PI / 2) : Math.cos((k - 0.3) / 0.7 * Math.PI / 2);
    return [(q[0] - x) * 0.42 * g, (q[1] - y) * 0.42 * g];
  }
  return [0, 0];
}
function drawDust(x, y, u, k) {   // (a puff of dots at its feet, spreading and fading)
  const a = 1 - k, r = (3 + 9 * Math.sqrt(k)) * u;
  for (let i = 0; i < 7; i++) {
    const t = Math.PI * (0.05 + 0.9 * i / 6);
    pen.circle(x + Math.cos(t) * r * 1.3 * (i % 2 ? 1 : 0.8), y + 9 * u - Math.sin(t) * r * 0.45, 0.8 * u, { tone: "dim", fill: "dim", fillAlpha: 1, alpha: a, glow: false });
  }
}
function drawRays(x, y, u, k, tone) {   // (rays of dots flung out, and a square ring, as PLATO drew them)
  const a = 1 - k * k;
  for (let i = 0; i < 12; i++) {
    const t = i * Math.PI / 6 + 0.2, r0 = (7 + 46 * k) * u;
    for (let j = 0; j < 3; j++) { const r = r0 + j * 5 * u; pen.circle(x + Math.cos(t) * r, y + Math.sin(t) * r, (1.3 - 0.35 * j) * u, { tone, fill: tone, fillAlpha: 1, alpha: a }); }
  }
  const h = (6 + 36 * k) * u;
  pen.box(x - h, y - h, 2 * h, 2 * h, { tone, width: 1.2 * u, alpha: a * 0.8 });
  const h2 = (3 + 24 * k) * u;
  pen.box(x - h2, y - h2, 2 * h2, 2 * h2, { tone, width: 0.8 * u, alpha: a * 0.5 });
}
const blurCanvas = document.createElement("canvas");
function unfocus() {   // (what is drawn so far: out of focus - made small and large again, softened - and darker)
  for (const [c, main] of [[pen.ctx, true], [pen.glowCtx, false]]) {
    const cv = c.canvas, w = Math.max(1, Math.round(cv.width / 6)), h = Math.max(1, Math.round(cv.height / 6));
    blurCanvas.width = w; blurCanvas.height = h;
    const b = blurCanvas.getContext("2d");
    b.imageSmoothingEnabled = true; b.imageSmoothingQuality = "high";
    b.drawImage(cv, 0, 0, w, h);
    c.save(); c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, cv.width, cv.height);
    c.imageSmoothingEnabled = true; c.imageSmoothingQuality = "high";
    if ("filter" in c) c.filter = `blur(${Math.max(1, cv.width / 400)}px)`;
    c.drawImage(blurCanvas, 0, 0, cv.width, cv.height);
    c.filter = "none";
    if (main) { c.globalAlpha = 0.6; c.fillStyle = vec.color("bg"); }
    else { c.globalAlpha = 0.6; c.globalCompositeOperation = "destination-out"; c.fillStyle = "#000"; }
    c.fillRect(0, 0, cv.width, cv.height);
    c.restore();
  }
}

// a picture of dots (dots/3), side px, centred on x, y: each lit dot round, as the panel's
// neon dots are, drawn once into a picture of its own for its size and colour
const dotImages = new Map();
function dotImage(name, rows, px, col) {
  const n = Math.max(1, rows.length, ...rows.map((r) => r.length));
  const key = name + "|" + col + "|" + Math.round(px * 4) + "|" + rows.join("");
  let cv = dotImages.get(key);
  if (!cv) {
    const k = 2, side = Math.max(2, Math.ceil(px * k)), pitch = side / n, g = (cv = document.createElement("canvas")).getContext("2d");
    cv.width = cv.height = side;
    g.fillStyle = col;
    for (let j = 0; j < rows.length; j++) for (let i = 0; i < rows[j].length; i++) if (rows[j][i] === "#") {
      g.beginPath(); g.arc((i + 0.5) * pitch, (j + 0.5) * pitch, pitch * 0.42, 0, 2 * Math.PI); g.fill();
    }
    if (dotImages.size > 400) dotImages.clear();
    dotImages.set(key, cv);
  }
  return cv;
}
function drawDots(name, rows, x, y, px, tone, alpha, glow) {
  const cv = dotImage(name, rows, px, vec.color(tone));
  for (const c of glow ? [pen.ctx, pen.glowCtx] : [pen.ctx]) {
    c.save(); if (alpha != null) c.globalAlpha = alpha; c.imageSmoothingEnabled = true;
    c.drawImage(cv, x - px / 2, y - px / 2, px, px);
    c.restore();
  }
}
// a figure (pdl/views/figure.view): parts laid down in order on its grid - fill (a gap cleared
// round it first), join (no gap), cut (taken out), behind (only where it is empty, a gap from what
// is there) - smooth, as an LCD's segments, or (fig_dots) as a picture of plasma dots
function readFigs(rows) {
  const figs = new Map(), fig = (g) => {
    const k = txt(g);
    if (!figs.has(k)) figs.set(k, { grid: 64, gap: 0.8, dots: 0, parts: new Map() });
    return figs.get(k);
  };
  const part = (g, id) => { const F = fig(g), k = txt(id); if (!F.parts.has(k)) F.parts.set(k, { id: k, pts: [] }); return F.parts.get(k); };
  for (const [g, n] of rows("fig_grid")) fig(g).grid = num(n);
  for (const [g, v] of rows("fig_gap")) fig(g).gap = num(v);
  for (const [g, d] of rows("fig_dots")) fig(g).dots = num(d);
  const ghosts = rows("fig_ghost").map(([g, o]) => [txt(g), txt(o)]);
  for (const [g, id, o, op] of rows("fig_part")) Object.assign(part(g, id), { order: num(o), op: txt(op) });
  for (const [g, id, ...v] of rows("fig_limb")) part(g, id).limb = v.map(num);
  for (const [g, id, ...v] of rows("fig_oval")) part(g, id).oval = v.map(num);
  for (const [g, id, ...v] of rows("fig_bend")) part(g, id).bend = v.map(num);
  for (const [g, id, i, x, y] of rows("fig_pt")) part(g, id).pts.push([num(i), num(x), num(y)]);
  for (const [g, id, k] of rows("fig_round")) part(g, id).round = num(k);
  for (const [g, id, w] of rows("fig_line")) part(g, id).line = num(w);
  for (const [g, id] of rows("fig_fine")) part(g, id).fine = true;
  for (const [k, F] of figs) {
    F.list = [...F.parts.values()].filter((p) => p.op && (p.limb || p.oval || p.bend || p.pts.length)).sort((a, b) => a.order - b.order || (a.id < b.id ? -1 : 1));
    for (const p of F.list) {
      p.pts.sort((a, b) => a[0] - b[0]);
      let q = p.pts.map(([, x, y]) => [x, y]);
      if (!p.line) for (let r = 0; r < (p.round || 0); r++)   // (the corners cut: Chaikin's)
        q = q.flatMap((a, i) => { const b = q[(i + 1) % q.length]; return [[0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]], [0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]]]; });
      p.outline = q;
    }
    const js = JSON.stringify([F.grid, F.gap, F.list.map((p) => [p.op, p.fine, p.limb, p.oval, p.bend, p.outline, p.line])]);
    let h = 5381;
    for (let i = 0; i < js.length; i++) h = (h * 33 + js.charCodeAt(i)) >>> 0;
    F.sig = h.toString(36) + "." + js.length;   // (its drawing, in short: a cached picture's key)
    if (!F.list.length) figs.delete(k);
  }
  for (const [g, o] of ghosts.sort()) if (figs.has(g) && figs.has(o)) (figs.get(g).ghosts = figs.get(g).ghosts || []).push(figs.get(o));   // (fig_ghost: its other poses, unlit)
  return figs;
}
// a part, grown by e px all round, onto g (u px a unit): a solid one filled (and stroked 2e wide),
// a line stroked its width and 2e more - round ends and joints
function figPaint(g, p, u, e) {
  g.lineCap = g.lineJoin = "round";
  const path = new Path2D();
  if (p.limb) {
    const [x1, y1, x2, y2, ra, rb, bu] = p.limb, n = Math.max(24, Math.ceil(Math.hypot(x2 - x1, y2 - y1) / Math.max(0.1, 0.6 * Math.min(ra, rb))));
    for (let i = 0; i <= n; i++) {   // (discs close enough to make one stroke, however long and thin)
      const t = i / n, r = (ra + (rb - ra) * t + bu * Math.sin(Math.PI * t)) * u, X = (x1 + (x2 - x1) * t) * u, Y = (y1 + (y2 - y1) * t) * u;
      path.moveTo(X + r, Y); path.arc(X, Y, r, 0, 2 * Math.PI);
    }
  } else if (p.bend) {   // (a curved limb: discs along a quadratic Bezier, tapering)
    const [x1, y1, cx, cy, x2, y2, ra, rb] = p.bend, n = Math.max(32, Math.ceil((Math.hypot(cx - x1, cy - y1) + Math.hypot(x2 - cx, y2 - cy)) / Math.max(0.1, 0.6 * Math.min(ra, rb))));
    for (let i = 0; i <= n; i++) {
      const t = i / n, X = ((1 - t) * (1 - t) * x1 + 2 * (1 - t) * t * cx + t * t * x2) * u, Y = ((1 - t) * (1 - t) * y1 + 2 * (1 - t) * t * cy + t * t * y2) * u;
      const r = (ra + (rb - ra) * t) * u;
      path.moveTo(X + r, Y); path.arc(X, Y, r, 0, 2 * Math.PI);
    }
  } else if (p.oval) {
    const [x, y, rx, ry] = p.oval;
    path.ellipse(x * u, y * u, rx * u, ry * u, 0, 0, 2 * Math.PI);
  } else {
    p.outline.forEach(([x, y], i) => i ? path.lineTo(x * u, y * u) : path.moveTo(x * u, y * u));
    if (!p.line) path.closePath();
  }
  if (p.line) { g.lineWidth = Math.max(0.5, p.line) * u + 2 * e; g.stroke(path); return; }
  g.fill(path);
  if (e > 0) { g.lineWidth = 2 * e; g.stroke(path); }
}
// the figure on a canvas side px a side, in col; dpu: the screen's dots a unit (its gap at least one
// dot; its fine parts from 1.4 dots a unit)
function figCanvas(F, side, col, dpu) {
  const cv = document.createElement("canvas"), g = cv.getContext("2d"), u = side / F.grid;
  cv.width = cv.height = side;
  const gap = Math.max(1, Math.round(F.gap * dpu)) * u / dpu;
  g.fillStyle = g.strokeStyle = col;
  let tmp = null;
  for (const p of F.list) {
    if (p.fine && dpu < 1.4) continue;
    if (p.op === "fill") {
      g.globalCompositeOperation = "destination-out"; figPaint(g, p, u, gap);
      g.globalCompositeOperation = "source-over"; figPaint(g, p, u, 0);
    } else if (p.op === "join") figPaint(g, p, u, 0);
    else if (p.op === "cut") { g.globalCompositeOperation = "destination-out"; figPaint(g, p, u, 0); g.globalCompositeOperation = "source-over"; }
    else if (p.op === "behind") {   // (on a canvas of its own, what is there grown by the gap taken out of it)
      if (!tmp) { tmp = document.createElement("canvas"); tmp.width = tmp.height = side; }
      const h = tmp.getContext("2d");
      h.globalCompositeOperation = "source-over"; h.clearRect(0, 0, side, side);
      h.fillStyle = h.strokeStyle = col; figPaint(h, p, u, 0);
      h.globalCompositeOperation = "destination-out";
      const r = Math.max(1, Math.round(gap));
      for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) if (dx * dx + dy * dy <= r * r + r) h.drawImage(cv, dx, dy);
      g.drawImage(tmp, 0, 0);
    }
  }
  return cv;
}
// a figure as rows of dots, D a side - as pdl/figure.py makes them: each part drawn K x K times as
// large, a dot of it lit where LIT of it is covered, then the parts laid down dot by dot
function figRows(F, D) {
  const K = 4, S = D * K, dpu = D / F.grid, cv = document.createElement("canvas"), g = cv.getContext("2d", { willReadFrequently: true });
  cv.width = cv.height = S;
  g.fillStyle = g.strokeStyle = "#fff";
  const r = Math.max(1, Math.round(F.gap * dpu)), N = D * D;
  const mask = (p) => {
    g.clearRect(0, 0, S, S); figPaint(g, p, S / F.grid, 0);
    const px = g.getImageData(0, 0, S, S).data, m = new Uint8Array(N);
    for (let j = 0; j < D; j++) for (let i = 0; i < D; i++) {
      let a = 0;
      for (let y = 0; y < K; y++) for (let x = 0; x < K; x++) a += px[((j * K + y) * S + i * K + x) * 4 + 3];
      m[j * D + i] = a / (K * K) >= 110 ? 1 : 0;
    }
    return m;
  };
  const grow = (m) => {   // (by the gap all round: a round brush, a little full, as figure.py's)
    const o = new Uint8Array(N);
    for (let j = 0; j < D; j++) for (let i = 0; i < D; i++) if (m[j * D + i])
      for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) {
        const y = j + dy, x = i + dx;
        if (dx * dx + dy * dy <= r * r + r && y >= 0 && y < D && x >= 0 && x < D) o[y * D + x] = 1;
      }
    return o;
  };
  let img = new Uint8Array(N);
  for (const p of F.list) {
    if (p.fine && dpu < 1.4) continue;
    const m = mask(p);
    if (p.op === "fill") { const ring = grow(m); for (let k = 0; k < N; k++) img[k] = (img[k] && !ring[k]) || m[k] ? 1 : 0; }
    else if (p.op === "join") for (let k = 0; k < N; k++) img[k] |= m[k];
    else if (p.op === "cut") for (let k = 0; k < N; k++) img[k] = img[k] && !m[k] ? 1 : 0;
    else if (p.op === "behind") { const ring = grow(img); for (let k = 0; k < N; k++) img[k] = img[k] || (m[k] && !ring[k]) ? 1 : 0; }
  }
  const out = [];
  for (let j = 0; j < D; j++) { let row = ""; for (let i = 0; i < D; i++) row += img[j * D + i] ? "#" : "."; out.push(row); }
  return out;
}
const figImages = new Map(), figPoses = new Map(), figPlays = new Map();
// The figures' looks are rendered, not pictures pasted: once per figure and size, a field - its lit
// segments (anti-aliased), the figure whole (no cut, no gap), its ghost (fig_ghost: another pose's
// segments) and each pixel's distance to the nearest lit segment - and every frame a shader on the
// GPU makes the look from it: the segments sharp; the light they give off, falling with the distance
// and flickering a little; the shadow they cast on the glass behind them; the ghost of the segments
// not lit; the panel behind. A look (style(Id, fig_look, L)) is a set of these; style(Id, P, V) sets
// one of them: fig_glow, fig_glow_r (units), fig_flicker, fig_shadow, fig_ghost, fig_ink, fig_back.
const FIG_LOOKS = {
  glow:  { glow: 0.8, glow_r: 1.4, flicker: 0.05, shadow: 0, ghost: 0.05, back: null },           // (PLATO: lit segments, their light round them)
  night: { glow: 0.35, glow_r: 1.2, flicker: 0.03, shadow: 0.55, ghost: 0.09, back: null },   // (PLATO's colours, Game & Watch's glass: each segment's shadow on what is behind)
  lcd:   { glow: 0, glow_r: 1, flicker: 0, shadow: 0.38, ghost: 0.08, ink: "#1d211e", back: "#b4bca2", ink_a: 0.9, grain: 0.06 },   // (the classic: dark segments on grey-green)
  amber: { glow: 0, glow_r: 1, flicker: 0, shadow: 0.42, ghost: 0.1, ink: "#2a1204", back: "#ff9a1f", back_r: 2.4, ink_a: 0.9, grain: 0.06 },    // (dark segments, an amber backlight round them only)
  molten: { glow: 0.95, glow_r: 1.6, flicker: 0, shadow: 0.45, ghost: 0.04, back: null, molten: 1, ink: "#ff7a14" },   // (each segment molten metal: white-hot in its core, a crust drifting, pulsing)
};
const FG = { gl: null };
function figGL() {
  if (FG.gl !== null) return FG.gl;
  try {
    const cv = document.createElement("canvas"), gl = cv.getContext("webgl", { premultipliedAlpha: true, preserveDrawingBuffer: true, alpha: true });
    if (!gl) throw new Error("no webgl");
    const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
    const prog = gl.createProgram();
    gl.attachShader(prog, sh(gl.VERTEX_SHADER, "attribute vec2 p; varying vec2 uv; void main() { uv = vec2(p.x + 1.0, 1.0 - p.y) / 2.0; gl_Position = vec4(p, 0.0, 1.0); }"));
    gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, `precision highp float;
      varying vec2 uv; uniform sampler2D tex; uniform vec3 ink, back; uniform float backA, glow, glowR, flicker, t, pad, shadow, ghost;
      uniform vec2 off, texel; uniform float soft, inkA, grain, backR, molten, unit, heatK, beatT, foe, tintK, pulseK; uniform vec3 amb, tint;
      float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float vnoise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
        return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y); }
      vec3 heatRamp(float h) {   // (cooling metal: dark red at the rim, orange, amber, white-hot in the core)
        vec3 c = mix(vec3(0.32, 0.03, 0.0), vec3(0.92, 0.24, 0.02), smoothstep(0.0, 0.35, h));
        c = mix(c, vec3(1.0, 0.6, 0.1), smoothstep(0.3, 0.68, h));
        return mix(c, vec3(1.0, 0.95, 0.78), smoothstep(0.66, 1.0, h)); }
      vec3 foeRamp(float h) {    // (a foe's: crimson cooling to near black, its core orange - never the hero's white heat)
        vec3 c = mix(vec3(0.22, 0.0, 0.03), vec3(0.78, 0.05, 0.08), smoothstep(0.0, 0.4, h));
        c = mix(c, vec3(1.0, 0.24, 0.1), smoothstep(0.35, 0.75, h));
        return mix(c, vec3(1.0, 0.62, 0.32), smoothstep(0.72, 1.0, h)); }
      vec3 tintRamp(float h) {   // (fig_tint: metal of that colour - dark at the rim, the colour, near white in the core)
        vec3 c = mix(tint * 0.2, tint, smoothstep(0.0, 0.5, h));
        return mix(c, mix(tint, vec3(1.0), 0.6), smoothstep(0.72, 1.0, h)); }
      void main() {
        vec4 s = texture2D(tex, uv);
        float sdf = (s.b * 2.0 - 1.0) * pad;                               // (signed: outside the segments +, inside -)
        float lit = s.r, whole = s.g, d = max(0.0, sdf), gh = s.a;
        float sd = max(0.0, (texture2D(tex, uv - off * texel).b * 2.0 - 1.0) * pad);   // (the segments, shifted: their shadow on the glass)
        float sh = shadow * (1.0 - smoothstep(0.0, soft, sd));
        float f = 1.0 + flicker * (0.6 * sin(t * 9.1) + 0.4 * sin(t * 23.7 + 1.3));
        float g = glow * f * 0.6 * max(0.0, exp(-d / glowR) - exp(-pad / glowR)) * (1.0 - whole) * (1.0 - lit);   // (their light: never in a cut or a gap; none at the field's edge)
        vec2 q = uv - 0.5;
        float n = fract(sin(dot(floor(uv / texel), vec2(12.9898, 78.233))) * 43758.5453);
        float ba = backA * (backR > 0.0 ? max(whole, max(0.0, exp(-d / backR) - exp(-pad / backR)) / (1.0 - exp(-pad / backR))) : 1.0);   // (the panel: a square, or only round the figure - its backlight)
        vec4 c = vec4(back * ba * (1.0 - 0.35 * dot(q, q)) * (1.0 + grain * (n - 0.5)), ba);   // (the glass: a little grain, darker to its edges)
        c = c * (1.0 - sh) + vec4(0.0, 0.0, 0.0, sh) * (1.0 - ba);   // (the shadow: on the panel, or darkening what lies behind)
        c = c * (1.0 - ghost * gh) + vec4(ink, 1.0) * ghost * gh;
        vec3 segc = ink;
        if (molten > 0.0) {   // (molten: the depth inside a segment its heat; slow noise drifting up, the heat pulsing through it, a crust)
          float small = 1.0 - smoothstep(1.2, 3.5, unit);                  // (1 on a map tile: no speckle, no crust - it must read at a glance)
          vec2 w = uv / texel / max(3.2 * unit, 9.0) * vec2(1.0, 0.5);     // (stretched: veins that run down the figure; never finer than a few pixels)
          float n1 = 0.65 * vnoise(w + vec2(0.0, t * 0.3)) + 0.35 * vnoise(w * 2.7 + vec2(3.1, t * 0.55));
          float n2 = 0.6 * vnoise(w * 1.7 - vec2(t * 0.12, t * 0.4)) + 0.4 * vnoise(w * 4.1 + vec2(7.3, -t * 0.7));
          float ph = fract(beatT - n1 * 0.22);                              // (the heartbeat's phase, a little later where the noise says: the beat travels through the metal)
          float pulse = pulseK * min(1.0, exp(-ph * 7.0) + (ph >= 0.25 ? 0.6 * exp(-(ph - 0.25) * 7.0) : 0.0));   // (lub - dub; pulse_k: how strongly it swells)
          float depth = clamp(max(0.0, -sdf) / max(0.95 * unit, 1.6), 0.0, 1.0);
          float crust = smoothstep(0.6, 0.72, n2) * (1.0 - 0.7 * depth) * 0.6 * (1.0 - small) * (2.0 - heatK);   // (a cooler skin, drifting: thicker on ice)
          float h = clamp(depth * (0.68 + 0.32 * pulse) + 0.16 * pulse + 0.14 * n1 - crust, 0.0, 1.0);
          h = clamp(h * heatK + (heatK - 1.0) * 0.25, 0.0, 1.0);          // (the ground: ice and snow cool it, lava heats it)
          h = max(h, mix(0.3, 0.5, small) * (0.8 + 0.4 * pulse));          // (never colder than orange - amber on a tile, beating: it reads on a lit floor)
          segc = mix(mix(heatRamp(h), foeRamp(h), foe), tintRamp(h), tintK);
          segc = min(vec3(1.0), mix(segc, segc * 0.7 + amb * 1.3, (1.0 - h) * 0.6));   // (its cooler metal mirrors the light round it: a torch's warmth, ice's blue - dull in the dark)
          g *= 0.72 + 0.4 * pulse;                                          // (the light it gives off, beating too)
        }
        vec3 gc = molten > 0.0 ? mix(mix(vec3(1.0, 0.42, 0.06), vec3(0.95, 0.12, 0.08), foe), tint, tintK) : ink;   // (the light given off: molten metal's red-amber, a foe's red, a tint's own)
        c = vec4(c.rgb + gc * g, min(1.0, c.a + g));
        c = c * (1.0 - lit * inkA) + vec4(segc, 1.0) * lit * inkA;   // (the segments: an LCD's let a little of the glass through)
        gl_FragColor = c;
      }`));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
    gl.useProgram(prog);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const lp = gl.getAttribLocation(prog, "p");
    gl.enableVertexAttribArray(lp); gl.vertexAttribPointer(lp, 2, gl.FLOAT, false, 0, 0);
    const loc = {};
    for (const u of ["tex", "ink", "back", "backA", "glow", "glowR", "flicker", "t", "pad", "shadow", "ghost", "off", "texel", "soft", "inkA", "grain", "backR", "molten", "unit", "heatK", "beatT", "amb", "foe", "tint", "tintK", "pulseK"]) loc[u] = gl.getUniformLocation(prog, u);
    FG.gl = { gl, cv, loc, fields: new Map() };
  } catch (e) { console.warn("figures: no WebGL, drawn plain", e); FG.gl = false; }
  return FG.gl;
}
// the squared distance transform (Felzenszwalb & Huttenlocher), in place, of rows of n
function edt1(f, n, d, v, z) {
  let k = 0; v[0] = 0; z[0] = -Infinity; z[1] = Infinity;
  for (let q = 1; q < n; q++) {
    let s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k]);
    while (s <= z[k]) { k--; s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k]); }
    k++; v[k] = q; z[k] = s; z[k + 1] = Infinity;
  }
  k = 0;
  for (let q = 0; q < n; q++) { while (z[k + 1] < q) k++; d[q] = (q - v[k]) * (q - v[k]) + f[v[k]]; }
}
function edt(a, w, h) {
  const n = Math.max(w, h), f = new Float64Array(n), d = new Float64Array(n), v = new Int32Array(n), z = new Float64Array(n + 1);
  for (let x = 0; x < w; x++) { for (let y = 0; y < h; y++) f[y] = a[y * w + x]; edt1(f, h, d, v, z); for (let y = 0; y < h; y++) a[y * w + x] = d[y]; }
  for (let y = 0; y < h; y++) { for (let x = 0; x < w; x++) f[x] = a[y * w + x]; edt1(f, w, d, v, z); for (let x = 0; x < w; x++) a[y * w + x] = d[x]; }
}
// a figure's field at side px (and pad px round it): its texture, made once
function figField(G, F, side, dpu, key) {
  let fd = G.fields.get(key);
  if (fd) { G.fields.delete(key); G.fields.set(key, fd); return fd; }   // (the most recent last: the oldest goes first)
  perf.n.fields++;
  while (G.fields.size > 400) { const [k0, o] = G.fields.entries().next().value; G.gl.deleteTexture(o.tex); G.fields.delete(k0); }
  const pad = Math.ceil(4 * side / F.grid), S = side + 2 * pad, gl = G.gl;
  const alphaOf = (fig) => {
    const c = document.createElement("canvas"); c.width = c.height = S;
    const x = c.getContext("2d", { willReadFrequently: true });
    if (fig) x.drawImage(figCanvas(fig, side, "#fff", dpu), pad, pad);
    return x.getImageData(0, 0, S, S).data;
  };
  const lit = alphaOf(F), whole = alphaOf(Object.assign({}, F, { list: F.list.filter((q) => q.op !== "cut").map((q) => Object.assign({}, q, { op: "join" })) }));
  const gs = (F.ghosts || []).map(alphaOf), N = S * S, dist = new Float64Array(N), px = new Uint8Array(N * 4);
  const ghost = gs.length ? new Uint8Array(N * 4) : null;   // (every other pose's segments together)
  if (ghost) for (const a of gs) for (let i = 3; i < N * 4; i += 4) ghost[i] = Math.max(ghost[i], a[i]);
  const inside = new Float64Array(N);   // (and, inside the segments, the distance to their edge)
  for (let i = 0; i < N; i++) { const on = lit[i * 4 + 3] >= 128; dist[i] = on ? 0 : 1e12; inside[i] = on ? 1e12 : 0; }
  edt(dist, S, S); edt(inside, S, S);
  for (let i = 0; i < N; i++) {
    px[i * 4] = lit[i * 4 + 3]; px[i * 4 + 1] = whole[i * 4 + 3];
    const sdf = Math.max(-1, Math.min(1, (Math.sqrt(dist[i]) - Math.sqrt(inside[i])) / pad));   // (signed: outside +, inside -)
    px[i * 4 + 2] = Math.round(255 * (0.5 + 0.5 * sdf)); px[i * 4 + 3] = ghost ? ghost[i * 4 + 3] : 0;
  }
  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, S, S, 0, gl.RGBA, gl.UNSIGNED_BYTE, px);
  for (const [p, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, p, v);
  fd = { tex, pad, S };
  G.fields.set(key, fd);
  return fd;
}
const rgb01 = (c) => { const m = /#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})/i.exec(c) || /(\d+)\D+(\d+)\D+(\d+)/.exec(c);
  if (!m) return [1, 0.6, 0.12]; return m[0][0] === "#" ? [1, 2, 3].map((i) => parseInt(m[i], 16) / 255) : [1, 2, 3].map((i) => +m[i] / 255); };
// (copying a WebGL canvas into a 2D one reads it back; where the 2D canvas lives on the CPU - Safari,
// often - each copy stalls till the GPU is done. So the figures go out in batches: each rendered
// into a place of its own on one atlas, their copies queued, then all done at once - one readback
// - before anything else is drawn over them (figFlush). And a figure whose look holds still in
// time - no flicker, not molten: a wall, the floor, the ground - is rendered once into a picture
// of its own and drawn from that)
const FQ = { q: [], x: 0, y: 0, rowH: 0 }, stillFigs = new Map();
function figSlot(G, S) {   // (a place S x S on the atlas: its x, y from the top left; flushing what waits if full)
  const cv = G.cv, W = Math.max(1024, S);
  if (FQ.x + S > W) { FQ.x = 0; FQ.y += FQ.rowH; FQ.rowH = 0; }
  if (FQ.y + S > cv.height || W > cv.width) {   // (full: what waits goes out, and the atlas grows - a frame's figures, next time, in one batch)
    figFlush();
    cv.width = Math.max(cv.width, W); cv.height = Math.max(S, Math.min(2048, Math.max(cv.height * 2, 256)));
  }
  const at = [FQ.x, FQ.y];
  FQ.x += S; FQ.rowH = Math.max(FQ.rowH, S);
  return at;
}
function figFlush() {
  if (!FQ.q.length) return;
  const t0 = performance.now(), G = FG.gl;
  for (const e of FQ.q) {
    let src = e.src, sx = e.sx, sy = e.sy;
    if (e.store) { e.store.getContext("2d").drawImage(G.cv, sx, sy, e.sw, e.sh, 0, 0, e.sw, e.sh); src = e.store; sx = sy = 0; }
    for (const [c, X, Y, w, h] of e.to) {
      c.save(); c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = e.alpha; c.imageSmoothingEnabled = true;
      c.drawImage(src, sx, sy, e.sw, e.sh, X, Y, w, h);
      c.restore();
    }
  }
  FQ.q.length = 0; FQ.x = FQ.y = FQ.rowH = 0;
  perf.n.copy += performance.now() - t0; perf.n.flushes++;
}
const devRect = (c, x, y, w, h) => {   // (x, y, w, h in c's own units: where they land on its pixels)
  const T = c.getTransform();
  return [c, Math.round(T.a * x + T.c * y + T.e), Math.round(T.b * x + T.d * y + T.f), w * Math.hypot(T.a, T.b), h * Math.hypot(T.c, T.d)];
};
function drawFig(name, F, x, y, px, tone, alpha, glow, raw, now, fading) {
  const a = alpha != null ? alpha : 1;
  perf.n.figs++;
  if (F.dots) {
    const key = "rows|" + F.dots + "|" + F.sig;
    if (!figImages.has(key)) figImages.set(key, figRows(F, F.dots));
    figFlush();
    return drawDots(name, figImages.get(key), x, y, px, tone, alpha, glow);
  }
  const lookName = raw && raw.fig_look != null ? txt(raw.fig_look) : "glow", col = vec.color(tone);
  const c0 = pen.ctx, T = c0.getTransform(), k = Math.hypot(T.a, T.b) || 1;
  const look = FIG_LOOKS[lookName], side = Math.max(8, Math.ceil(px * (look ? k : 2))), key = col + "|" + side + "|" + F.sig;
  const G = look ? figGL() : null;
  if (!G) {   // (bloom, or no WebGL: the figure as a picture, the page's bloom over it)
    let cv = figImages.get(key);
    if (!cv) { if (figImages.size > 600) figImages.delete(figImages.keys().next().value); figImages.set(key, cv = figCanvas(F, side, col, px / F.grid)); }
    FQ.q.push({ src: cv, sx: 0, sy: 0, sw: cv.width, sh: cv.height, alpha: a,
      to: (glow && !NOBLOOM ? [pen.ctx, pen.glowCtx] : [pen.ctx]).map((c) => devRect(c, x - px / 2, y - px / 2, px, px)) });
    return;
  }
  const P = (k2, dflt) => raw && raw["fig_" + k2] != null ? raw["fig_" + k2] : dflt;
  const fkey = side + "|" + F.sig + "|" + (F.ghosts || []).map((o) => o.sig).join(",");
  const fd = figField(G, F, side, side / F.grid, fkey), gl = G.gl, L = G.loc, u = side / F.grid;
  const ink = P("ink", look.ink ? look.ink : col), back = fading === true ? null : P("back", look.back), bare = fading === "panel";   // (two poses fading: the panel once, drawn apart)
  const U = {
    ink: rgb01(vec.color(txt(ink))), back: back ? rgb01(vec.color(txt(back))) : [0, 0, 0], backA: back ? 1 : 0,
    glow: glow && !bare ? num(P("glow", look.glow)) : 0, glowR: Math.min(fd.pad / 2.5, num(P("glow_r", look.glow_r)) * u),
    flicker: num(P("flicker", look.flicker)), shadow: bare ? 0 : num(P("shadow", look.shadow)), ghost: bare ? 0 : num(P("ghost", look.ghost)),
    inkA: bare ? 0 : num(P("ink_a", look.ink_a != null ? look.ink_a : 1)), grain: num(P("grain", look.grain || 0)),
    backR: num(P("back_r", look.back_r || 0)) * u, molten: num(P("molten", look.molten || 0)), foe: num(P("foe", 0)),
    tint: P("tint", null) != null ? rgb01(vec.color(txt(P("tint", null)))) : [0, 0, 0], tintK: P("tint", null) != null ? 1 : 0,   // (fig_tint: a colour's metal, molten)
    pace: num(P("pace", 1)), pulseK: num(P("pulse_k", 1)),   // (molten: pace slows its drift and its heartbeat; pulse_k softens the beat - things lying still)
  };
  // (laid 1:1 on the device's pixels, its corner on a whole pixel)
  const X = Math.round(T.a * (x - px / 2) + T.c * (y - px / 2) + T.e), Y = Math.round(T.b * (x - px / 2) + T.d * (y - px / 2) + T.f);
  const to = [[c0, X - fd.pad, Y - fd.pad, fd.S, fd.S]];
  const still = !(U.flicker > 0) && !(U.molten > 0);
  let skey = null;
  if (still) {   // (a look that holds still: once, then its picture)
    skey = fkey + "|" + JSON.stringify(U);
    const cv = stillFigs.get(skey);
    if (cv) { perf.n.still++; FQ.q.push({ src: cv, sx: 0, sy: 0, sw: fd.S, sh: fd.S, alpha: a, to }); return; }
  }
  const [ax, ay] = figSlot(G, fd.S);
  gl.viewport(ax, G.cv.height - ay - fd.S, fd.S, fd.S);
  gl.bindTexture(gl.TEXTURE_2D, fd.tex); gl.uniform1i(L.tex, 0);
  gl.uniform3fv(L.ink, U.ink); gl.uniform3fv(L.back, U.back); gl.uniform1f(L.backA, U.backA);
  gl.uniform1f(L.glow, U.glow); gl.uniform1f(L.glowR, U.glowR);
  gl.uniform1f(L.flicker, U.flicker); gl.uniform1f(L.t, (now || 0) / 1000 * U.pace); gl.uniform1f(L.pulseK, U.pulseK);
  gl.uniform1f(L.pad, fd.pad); gl.uniform1f(L.shadow, U.shadow); gl.uniform1f(L.ghost, U.ghost);
  gl.uniform1f(L.inkA, U.inkA); gl.uniform1f(L.grain, U.grain);
  gl.uniform1f(L.backR, U.backR);
  gl.uniform1f(L.molten, U.molten); gl.uniform1f(L.unit, u); gl.uniform1f(L.foe, U.foe);
  gl.uniform3fv(L.tint, U.tint); gl.uniform1f(L.tintK, U.tintK);
  gl.uniform3fv(L.amb, raw && raw._amb ? raw._amb : [0, 0, 0]); gl.uniform1f(L.heatK, raw && raw._heat != null ? raw._heat : 1);
  {   // (the beat: the music's heartbeat, else the view's own - style beat, ms a beat)
    const pp = window.pdlSound && window.pdlSound.pulse ? window.pdlSound.pulse() : null, pn = performance.now();
    const per = pp && pp.period > 0 ? pp.period : raw && raw.beat != null ? num(raw.beat) : 1000;
    gl.uniform1f(L.beatT, ((pn - (pp ? pp.at : 0)) / per * U.pace) % 4096);
  }
  gl.uniform2f(L.off, 0.55 * u, 0.75 * u); gl.uniform2f(L.texel, 1 / fd.S, 1 / fd.S); gl.uniform1f(L.soft, 0.9 * u);
  gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  perf.n.gl++;
  let store = null;
  if (still) {
    store = document.createElement("canvas"); store.width = store.height = fd.S;
    if (stillFigs.size > 500) stillFigs.delete(stillFigs.keys().next().value);
    stillFigs.set(skey, store);
  }
  FQ.q.push({ src: G.cv, sx: ax, sy: ay, sw: fd.S, sh: fd.S, alpha: a, to, store });
}
// a gleam crossing a picture of dots: a band of white-hot dots sweeping it corner to corner, once
// in a while (each picture at its own time)
function gleam(name, rows, x, y, px, alpha, now, seedKey) {
  let seed = 0;
  for (let i = 0; i < seedKey.length; i++) seed = (seed * 31 + seedKey.charCodeAt(i)) % 997;
  const c = ((now / 1000 + seed * 0.37) % 2.6) / 1.1 - 0.3;   // (the band's middle, 0..1 across; then a rest)
  if (c < -0.3 || c > 1.3) return;
  const cv = dotImage(name, rows, px, vec.color("hi")), x0 = x - px / 2, y0 = y - px / 2, w = px * 0.22;
  for (const g of [pen.ctx, pen.glowCtx]) {
    g.save();
    g.beginPath();   // (a diagonal band, at c of the way along the diagonal)
    const d = c * 2 * px;
    g.moveTo(x0 + d - w, y0); g.lineTo(x0 + d + w, y0); g.lineTo(x0 + d + w - px, y0 + px); g.lineTo(x0 + d - w - px, y0 + px);
    g.closePath(); g.clip();
    g.globalCompositeOperation = "lighter"; g.globalAlpha = 0.85 * alpha;
    g.drawImage(cv, x0, y0, px, px);
    g.restore();
  }
}
// the effects that move (effect/3, effect/5): how long each lasts, and how it is drawn at
// k (0..1 of that time) - a blow's arc, a spell's bolt, healing's rings, a shield's flash
function effectMs(kind) {
  return kind === "float" ? 1100 : kind === "zap" ? 450 : kind === "slash" ? 420 : kind === "ring" ? 900 : kind === "block" ? 600
    : kind === "lunge" ? 260 : kind === "dust" ? 380 : kind === "rays" ? 1200 : kind === "guard" ? 1100 : kind === "spark" ? 420
    : kind === "streak" ? 380 : kind === "missile" ? 520 : kind === "arc" ? 700 : kind === "whirl" ? 760 : 700;
}
function drawSlash(x, y, u, k, tone) {   // (three arcs swept from upper left to lower right, fading)
  const sweep = Math.min(1, k * 2.4), a0 = -2.4, a1 = a0 + 2.8 * sweep, alpha = 1 - k * k;
  for (const [rf, w] of [[1, 1.8], [0.8, 1], [1.2, 0.7]]) {
    const r = 11 * rf * u, X0 = x + r * Math.cos(a0), Y0 = y + r * Math.sin(a0), X1 = x + r * Math.cos(a1), Y1 = y + r * Math.sin(a1);
    pen.path(`M${X0} ${Y0}A${r} ${r} 0 0 1 ${X1} ${Y1}`, { tone, width: w * u, alpha });
  }
}
function drawZap(x0, y0, x1, y1, u, k) {   // (a jagged bolt, new each frame, and a flash where it strikes)
  const dx = x1 - x0, dy = y1 - y0, L = Math.hypot(dx, dy) || 1, nx = -dy / L, ny = dx / L, pts = [[x0, y0]];
  for (let i = 1; i < 9; i++) { const t = i / 9, j = (Math.random() - 0.5) * 9 * u; pts.push([x0 + dx * t + nx * j, y0 + dy * t + ny * j]); }
  pts.push([x1, y1]);
  const alpha = 1 - k * k;
  pen.poly(pts, { tone: "mid", width: 2.6 * u, alpha: 0.5 * alpha });
  pen.poly(pts, { tone: "hot", width: 1 * u, alpha });
  pen.circle(x1, y1, (3 + 9 * k) * u, { tone: "hot", width: 1 * u, alpha });
}
function drawRing(x, y, u, k, tone) {   // (two rings outward, sparks rising)
  const alpha = 1 - k;
  pen.circle(x, y, (5 + 16 * k) * u, { tone, width: 1 * u, alpha });
  pen.circle(x, y, (2 + 9 * k) * u, { tone, width: 0.7 * u, alpha });
  for (let i = 0; i < 6; i++) {
    const a = i * Math.PI / 3, sx = x + Math.cos(a) * 9 * u * (0.6 + 0.6 * k), sy = y + Math.sin(a) * 5 * u - 20 * u * k, r = 1.6 * u;
    pen.line(sx - r, sy, sx + r, sy, { tone: "hot", width: 0.7 * u, alpha });
    pen.line(sx, sy - r, sx, sy + r, { tone: "hot", width: 0.7 * u, alpha });
  }
}
const arcD = (x, y, r, a0, a1) => `M${x + r * Math.cos(a0)} ${y + r * Math.sin(a0)}A${r} ${r} 0 ${a1 - a0 > Math.PI ? 1 : 0} 1 ${x + r * Math.cos(a1)} ${y + r * Math.sin(a1)}`;
function drawGuard(x, y, u, k, dx, dy) {   // (a shield's curve raised on one side - up at once, rays humming on it - fading)
  const a = Math.atan2(dy, dx), up = Math.min(1, k * 6), alpha = (1 - k * k) * up, r = 12 * u, half = 0.8 * up;
  pen.path(arcD(x, y, r, a - half, a + half), { tone: "hi", width: 2.4 * u, alpha });
  pen.path(arcD(x, y, r * 1.2, a - half * 0.9, a + half * 0.9), { tone: "hot", width: 0.8 * u, alpha: alpha * 0.8 });
  for (let i = -2; i <= 2; i++) {
    const b = a + i * 0.33 * up, r0 = r * 1.28, r1 = r * (1.45 + 0.12 * Math.sin(k * 24 + i * 1.7));
    pen.line(x + r0 * Math.cos(b), y + r0 * Math.sin(b), x + r1 * Math.cos(b), y + r1 * Math.sin(b), { tone: "hot", width: 0.6 * u, alpha: alpha * 0.6 });
  }
}
function drawSpark(x, y, u, k) {   // (a blow turned: a star of sparks flung out, a bright core)
  const alpha = 1 - k;
  for (let i = 0; i < 10; i++) {
    const b = i * Math.PI / 5 + 0.3, r0 = (2 + 11 * k) * u, r1 = r0 + (6 * (1 - k) + 1) * u;
    pen.line(x + r0 * Math.cos(b), y + r0 * Math.sin(b), x + r1 * Math.cos(b), y + r1 * Math.sin(b), { tone: i % 2 ? "hot" : "hi", width: 0.9 * u, alpha });
  }
  pen.circle(x, y, (2 + 3 * k) * u, { tone: "hi", fill: "hi", fillAlpha: alpha, alpha });
}
function drawStreak(x, y, u, k, dx, dy) {   // (speed lines trailing a thing flung that way)
  const n = Math.hypot(dx, dy) || 1, ux = dx / n, uy = dy / n, px = -uy, py = ux, alpha = 1 - k;
  for (let i = -2; i <= 2; i++) {
    const o = i * 3.2 * u, len = (12 + 5 * ((i + 5) % 3)) * u * (1 - 0.5 * k), back = (7 + 16 * k) * u;
    const sx = x - ux * back + px * o, sy = y - uy * back + py * o;
    pen.line(sx, sy, sx - ux * len, sy - uy * len, { tone: "hi", width: 0.8 * u, alpha: alpha * (1 - Math.abs(i) * 0.22) });
  }
}
function drawMissile(x0, y0, x1, y1, u, k) {   // (an orb off the staff: a comet's tail, then a starburst where it strikes)
  const fly = 0.5;
  if (k < fly) {
    const e = 1 - (1 - k / fly) ** 2;
    for (let i = 6; i >= 0; i--) {
      const t = Math.max(0, e - i * 0.05), tx = x0 + (x1 - x0) * t, ty = y0 + (y1 - y0) * t - Math.sin(Math.PI * t) * 3 * u, f = 1 - i / 7;
      pen.circle(tx, ty, (1 + 2.6 * f) * u, { tone: i ? "mid" : "hi", fill: i ? "hot" : "hi", fillAlpha: 0.7 * f, alpha: f, width: 0.6 * u });
    }
  } else {
    const q = (k - fly) / (1 - fly), alpha = 1 - q;
    for (let i = 0; i < 8; i++) {
      const b = i * Math.PI / 4 + 0.4, r0 = (2 + 9 * q) * u, r1 = (5 + 15 * q) * u;
      pen.line(x1 + r0 * Math.cos(b), y1 + r0 * Math.sin(b), x1 + r1 * Math.cos(b), y1 + r1 * Math.sin(b), { tone: "hot", width: 1 * u, alpha });
    }
    pen.circle(x1, y1, (3 + 9 * q) * u, { tone: "hi", width: 1.2 * u, alpha });
  }
}
function drawArc(x0, y0, x1, y1, u, k) {   // (a leap: a high arc of embers drawn out behind it, dust where it left and landed)
  const n = 16, h = Math.hypot(x1 - x0, y1 - y0) * 0.6, upto = Math.min(1, k * 2.4), alpha = k < 0.5 ? 1 : 2 * (1 - k);
  for (let i = 0; i <= n * upto; i++) {
    const t = i / n, x = x0 + (x1 - x0) * t, y = y0 + (y1 - y0) * t - 4 * h * t * (1 - t);
    pen.circle(x, y, (0.5 + 1 * Math.sin(Math.PI * t)) * u, { tone: "hot", fill: "hot", fillAlpha: alpha, alpha, width: 0.5 * u });
  }
  pen.circle(x0, y0, (3 + 12 * k) * u, { tone: "dim", width: 0.8 * u, alpha: 1 - k, glow: false });
  if (k > 0.35) {
    const q = (k - 0.35) / 0.65;
    pen.circle(x1, y1, (3 + 16 * q) * u, { tone: "hot", width: 1.1 * u, alpha: 1 - q });
    drawDust(x1, y1 - 6 * u, u, q);
  }
}
function drawWhirl(x, y, u, k) {   // (the axe all round: three blades of light spinning out twice, a ring flung wide)
  const spin = k * Math.PI * 4.5, alpha = 1 - k * k;
  for (let j = 0; j < 3; j++) {
    const r = (9 + 10 * k + j * 3) * u;
    for (const off of [0, Math.PI]) { const a0 = spin + off + j * 0.7; pen.path(arcD(x, y, r, a0, a0 + 1.9 - j * 0.4), { tone: j ? "hot" : "hi", width: (2.4 - j * 0.6) * u, alpha: alpha * (1 - j * 0.25) }); }
  }
  pen.circle(x, y, (10 + 30 * k) * u, { tone: "hot", width: 1 * u, alpha: (1 - k) * 0.7 });
}
function drawBlock(x, y, u, k) {   // (a kite shield's outline over it, swelling and fading)
  const s = (1 + 0.35 * k) * u, pts = [[-6, -7], [6, -7], [7, -2], [0, 9], [-7, -2]].map(([a, b]) => [x + a * s, y + b * s]);
  pen.poly(pts, { tone: "hi", width: 1.2 * u, alpha: 1 - k, close: true });
}
// the pointer: the nearest point (12 units), or a place in a region
function regionAt(x, y) {   // (an overlay's first: it is over the others)
  for (const R of S ? [...S.regions.values()].sort((a, b) => !!b.over - !!a.over) : []) if (R.box && x >= R.box.x && x <= R.box.x + R.box.w && y >= R.box.y && y <= R.box.y + R.box.h) return R;
  return null;
}
function nearest(x, y) {
  if (!S) return null;
  let best = null, bd = Infinity;
  for (const n of S.nodes.values()) {
    const R = S.regions.get(n.r), p = P.get(n.k);
    if (n.hide || !R || !R.box || !p) continue;
    const [px, py] = toPx(R, p), d = Math.hypot(px - x, py - y);
    if (d < Math.max(12 * R.box.u, (n.glyph ? 11 : 4) * (n.size || 1) * R.box.u * R.f) && d < bd) { bd = d; best = n; }
  }
  return best;
}
const dataAt = (R, x, y) => [R.sp.ix((x - R.box.x) / R.box.u + R.view.ox), R.sp.iy((y - R.box.y) / R.box.u + R.view.oy)];
let pressed = null;   // (a press in a pointer region)
let orbiting = null;  // (a drag turning a 3-D region)
function onMove(ev) {
  const [x, y] = pen.at(ev), n = nearest(x, y), R = regionAt(x, y);
  if (orbiting) {
    const dx = x - orbiting.x, dy = y - orbiting.y;
    if (Math.hypot(dx, dy) > 3) orbiting.moved = true;
    orbits.set(orbiting.k, { yaw: orbiting.yaw + dx * 0.7, pitch: orbiting.pitch + dy * 0.7 });
    return;
  }
  hover = n ? n.k : null;
  pen.canvas.style.cursor = n ? "pointer" : R && S.pointer.has(R.k) ? "crosshair" : "default";
  if (pressed && R && R.k === pressed.k) {   // (a drag: its points every 2 px, the stroke whole however fast it went)
    const [lx, ly] = pressed.at || [x, y], n = Math.max(1, Math.ceil(Math.hypot(x - lx, y - ly) / 2)), pts = [];
    for (let i = pressed.at ? 1 : n; i <= n; i++) { const [dx, dy] = dataAt(R, lx + (x - lx) * i / n, ly + (y - ly) * i / n); pts.push([R.r, dx, dy]); }
    pressed.moved = true; pressed.at = [x, y];
    step({ drag: pts });
  }
  else if (R && S.hover.has(R.k)) { const [dx, dy] = dataAt(R, x, y); step({ point: [[R.r, dx, dy]] }); }
}
function onDown(ev) {
  const [x, y] = pen.at(ev), R = regionAt(x, y);
  if (R && R.v3 && !S.pointer.has(R.k)) {
    const o = orbits.get(R.k) || { yaw: 0, pitch: 0 };
    orbiting = { k: R.k, x, y, yaw: o.yaw, pitch: o.pitch, moved: false };
    pen.canvas.setPointerCapture(ev.pointerId);
    return;
  }
  if (R && S.pointer.has(R.k)) { pressed = { k: R.k, moved: false, at: [x, y] }; pen.canvas.setPointerCapture(ev.pointerId); const [dx, dy] = dataAt(R, x, y); step({ down: [[R.r, dx, dy]] }); }
}
function onUp(ev) {
  if (orbiting) { const o = orbiting; orbiting = null; if (o.moved) return; }
  const [x, y] = pen.at(ev), R = regionAt(x, y), was = pressed;
  pressed = null;
  if (was && R) { const [dx, dy] = dataAt(R, x, y); step({ up: [[R.r, dx, dy]] }); }
  if (was && was.moved) return;
  const n = nearest(x, y);
  step({ clicked: [["node", n ? n.id : "none"]] });
}
window.addEventListener("keydown", (ev) => {
  if (!S || /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName)) return;
  let k = ev.key === " " ? "space" : ev.key.length === 1 ? ev.key : ev.key.toLowerCase();
  if (ev.key.length > 1 && ev.shiftKey) k = "shift+" + k;
  for (const m of ["meta", "ctrl", "alt"]) if (ev[m + "Key"]) k = m + "+" + k;
  // (a keypad digit: kp1 ... kp9, if the view tells it from the row's; else the digit itself)
  if (/^Numpad[0-9]$/.test(ev.code) && /^[0-9]$/.test(k) && S.keys.has("kp" + k)) k = "kp" + k;
  if (!S.keys.has(k)) return;
  ev.preventDefault();
  // (a key held: one step waiting at most, none piling up, and none sooner than a move's time
  // after the last - a held key walks at the pace of the tween)
  if (ev.repeat && (queue.some((q) => q.pressed) || performance.now() - lastPress < S.tween * 0.95)) return;
  // (a key tapped again while its last press still waits: dropped - on a slow machine taps would
  // pile up and the moves land seconds late; one waits at most, other keys each still count)
  if (queue.some((q) => q.pressed && q.pressed[0][0] === k)) return;
  lastPress = performance.now();
  foresee(k);
  step({ pressed: [[k]] });
});
// a step foreseen (foresee/4): its points set off at once - the server's answer, a tenth of a second
// later, carries them on from where they have got to. Only from a scene that is current: nothing
// asked and not yet answered, nothing waiting to be asked
function foresee(k) {
  if (!S || busy || queue.length) return;
  const now = performance.now();
  for (const g of (S.foreseePlay && S.foreseePlay.get(k)) || [])   // (a move: its poses from now; the answer's is this one)
    if (S.figSeq.has(g.seq)) { const was = figPlays.get(g.k); figPlays.set(g.k, { key: "foreseen", t0: now, seq: S.figSeq.get(g.seq), foreseen: g.seq, was: was && was.key }); }
  for (const g of (S.foreseeFx && S.foreseeFx.get(k)) || [])       // (an effect: from now, the answer's of its kind on it this one)
    flashes.push({ n: g.k, t0: now, kind: g.kind, text: g.text, args: g.args, foreseen: true });
  const f = S.foresee && S.foresee.get(k);
  if (!f || !(S.tween > 0)) return;
  const pos = drawnPlaces(now), P1 = new Map(P), went = new Set();
  for (const g of f) {
    const n = S.nodes.get(g.k), R = n && S.regions.get(n.r);
    if (!R || !R.sp || !P.has(g.k)) continue;
    P1.set(g.k, [R.sp.x(g.x), R.sp.y(g.y)]); went.add(g.k);
    if (n.st.dust) flashes.push({ kind: "dust", r: n.r, p: pos.get(g.k), t0: now, args: [] });
  }
  if (!went.size) return;
  anim = { from: pos, t0: now, scene: S, bent: B, linear: false, out: S.easeOut, dur: S.tween, foreseen: went };
  lastMove = now; P = P1;
}

// ------------------------------------------------------------------ the panels
const fields = new Map();   // (a text field's words, kept as the panels are made again)
function piece(x) {
  const click = () => step({ clicked: [[x.p, x.id]] });
  let el;
  switch (x.kind) {
    case "span":
      el = document.createElement(x.style === "strong" ? "strong" : "span");
      if (["key", "big", "note", "hot", "cursor", "mark", "mark_told", "mark_locked", "ask"].includes(x.style)) el.className = x.style;
      else if (x.style !== "plain" && x.style !== "strong") el.style.color = colour(x.style);   // (a tone: bad, ok, s1, "#..")
      el.textContent = x.text; break;
    case "tag": el = document.createElement("span"); el.className = "tag" + (x.dim ? " off" : ""); el.textContent = x.text; break;
    case "icon": el = document.createElement("span"); el.innerHTML = icon(x.shape, x.color); el = el.firstChild; break;
    case "link": el = document.createElement("span"); el.className = "link"; el.textContent = x.text; el.onclick = click; break;
    case "button": case "cell":
      el = document.createElement("button");
      if (x.kind === "cell") { el.className = "cell"; el.innerHTML = `${esc(x.top)}<b>${esc(x.text)}</b>`; }
      else el.innerHTML = esc(x.text) + (x.note ? `<small>${esc(x.note)}</small>` : "");
      if (x.on) el.classList.add("on");
      el.disabled = x.off; el.onclick = click; break;
    case "field": {
      const key = K([x.p, x.id]);
      el = document.createElement("input"); el.type = "text"; el.placeholder = x.text; el.dataset.key = key;
      el.value = fields.get(key) || "";
      el.oninput = () => fields.set(key, el.value);
      el.onkeydown = (ev) => {
        if (ev.key !== "Enter") return;
        step({ typed: [[x.p, x.id, { s: el.value }]] });   // (a string)
        if (S.clears && S.clears.has(key)) { el.value = ""; fields.set(key, ""); }
      };
      break;
    }
    case "meter": {
      el = document.createElement("span"); el.className = "meter";
      const fill = document.createElement("span");
      fill.style.width = Math.round(100 * Math.max(0, Math.min(1, x.value))) + "%"; fill.style.background = colour(x.tone || "line");
      el.appendChild(fill); break;
    }
    case "range":
      el = document.createElement("input"); el.type = "range"; el.min = x.lo; el.max = x.hi; el.value = x.value;
      el.step = Number.isInteger(x.lo) && Number.isInteger(x.hi) ? 1 : (x.hi - x.lo) / 100;
      el.dataset.key = K([x.p, x.id]);
      el.oninput = () => step({ slid: [[x.p, x.id, +el.value]] }); break;
    default: return null;
  }
  if (x.tip) el.title = x.tip;
  return el;
}
function line(L) {
  const d = document.createElement("div");
  d.className = "line";
  const ps = L.pieces.slice().sort((a, b) => cmp(a.i, b.i));
  if (ps.some((x) => x.kind === "button" || x.kind === "cell")) d.classList.add("wide");
  if (ps.some((x) => x.style === "mark" || x.style === "mark_told" || x.style === "mark_locked" || x.style === "ask")) d.classList.add("flow");   // (words marked in a sentence)
  const opts = ps.filter((x) => x.kind === "option");
  if (opts.length) {   // (the options of a line: one choice)
    const s = document.createElement("select");
    for (const x of opts.sort((a, b) => a.text < b.text ? -1 : 1)) {
      const o = document.createElement("option"); o.value = K(x.id); o.textContent = x.text; o.selected = x.on; s.appendChild(o);
    }
    s.onchange = () => step({ chose: [[opts[0].p, JSON.parse(s.value)]] });
    d.appendChild(s);
  }
  for (const x of ps) { const el = piece(x); if (el) d.appendChild(el); }
  return d;
}
let panelsSig = null, holding = false, panelsLate = false;
document.addEventListener("pointerdown", (e) => { if (e.target.closest && e.target.closest("#bar, #panels, #cards")) holding = true; }, true);
const release = () => { if (!holding) return; holding = false; if (panelsLate) { panelsLate = false; setTimeout(() => { if (S) panels(); }, 0); } };
document.addEventListener("pointerup", release, true);
document.addEventListener("pointercancel", release, true);
function panels() {
  $("title").textContent = S.title != null ? S.title : NAME; document.title = S.title || NAME;
  $("subtitle").textContent = S.subtitle || "";
  $("status").textContent = S.status || "";
  const act = document.activeElement, focus = act && act.dataset ? act.dataset.key : null;
  if (focus && act.type === "range") return;   // (a range being dragged: the panels wait)
  const all = [...S.panels.values()].sort((a, b) => cmp(a.o, b.o));
  // (made again only when they changed - a page that ticks would otherwise replace its buttons
  // every frame - and not while a button is held: a click is a press and a release on one element)
  const sig = JSON.stringify(all.map((Pn) => [Pn.p, Pn.title, Pn.o, Pn.place, [...Pn.lines.values()]]));
  if (sig === panelsSig) return;
  if (holding) { panelsLate = true; return; }
  panelsSig = sig;
  const bar = $("bar"), side = $("panels"), cards = $("cards");
  const keep = side.scrollTop;
  bar.innerHTML = ""; side.innerHTML = ""; cards.innerHTML = "";
  for (const Pn of all) {
    const lines = [...Pn.lines.values()].sort((a, b) => cmp(a.o, b.o));
    if (Pn.place === "bar") {
      const grp = document.createElement("span"); grp.className = "bar";
      if (Pn.title) { const t = document.createElement("span"); t.className = "ttl"; t.textContent = Pn.title; grp.appendChild(t); }
      for (const L of lines) for (const ch of [...line(L).childNodes]) grp.appendChild(ch);
      bar.appendChild(grp);
    } else {
      const d = document.createElement("div"); d.className = "panel";
      if (Pn.title) { const h = document.createElement("h2"); h.textContent = Pn.title; d.appendChild(h); }
      for (const L of lines) d.appendChild(line(L));
      (Pn.place === "card" ? cards : side).appendChild(d);
    }
  }
  $("main").classList.toggle("wide", !side.children.length);
  side.scrollTop = keep;
  if (focus) { const el = document.querySelector(`[data-key='${CSS.escape(focus)}']`); if (el) { el.focus(); if (el.type === "text") el.setSelectionRange(el.value.length, el.value.length); } }
}

// ------------------------------------------------------------------ steps
let V = null, busy = false, A = {}, lastTick = 0;   // (A: the answers so far - a step sends those that changed)
const queue = [];   // (events waiting, in order)
// an answer's rows changed in part (few of many): {diff, add, del} - those gone out, the new in
const keys = new Map();   // (each patched answer's rows, with a key a row)
// A row's key, the same however its numbers came: a float in a column of floats arrives as a
// (float32) number, in a column that also holds names as {f: x} - so a fraction is keyed as its
// float32 (else a row sent one way is never deleted when it goes the other, and stays drawn)
const canonNum = (v) => { const x = typeof v === "number" ? v : v && typeof v === "object" && "f" in v ? v.f : null;
  return x === null ? v : Number.isInteger(x) ? x : Math.fround(x); };
const rowKey = (r) => JSON.stringify(Array.isArray(r) ? r.map(canonNum) : r);
function patch(k, d) {
  const was = keys.get(k), rows = was && was.rows === A[k] ? was.rows : rowsOf(A[k]);
  const ks = was && was.rows === A[k] ? was.keys : rows.map(rowKey);
  const gone = new Map();
  for (const r of rowsOf(d.del)) { const s = rowKey(r); gone.set(s, (gone.get(s) || 0) + 1); }
  const out = [], outKeys = [];
  for (let i = 0; i < rows.length; i++) {
    const c = gone.get(ks[i]);
    if (c) { gone.set(ks[i], c - 1); continue; }
    out.push(rows[i]); outKeys.push(ks[i]);
  }
  for (const r of rowsOf(d.add)) { out.push(r); outKeys.push(rowKey(r)); }
  keys.set(k, { rows: out, keys: outKeys });
  return out;
}
function drawnPlaces(now) {   // (every point where it is drawn now: on its way, if moving)
  if (!anim) return P;
  const t = animAt(now)[1];
  return new Map([...P].map(([k, [x1, y1]]) => { const [x0, y0] = anim.from.get(k) || [x1, y1]; return [k, [x0 + (x1 - x0) * t, y0 + (y1 - y0) * t]]; }));
}
function show(next) {
  if (applyTheme(next) || !pen) makePen();
  const P1 = places(next), B1 = bends(next, P1);
  if (S) {
    const now = performance.now();
    const pos = drawnPlaces(now), foreseen = anim && anim.foreseen;
    const moved = [...P1].some(([k, [x, y]]) => pos.has(k) && Math.hypot(pos.get(k)[0] - x, pos.get(k)[1] - y) > 0.5);
    if (moved && next.tween > 0) {
      // (one move: eased in and out; moves in a row - units walking a cell a tick - glide on at an
      // even speed, each over the time since the last, so a unit arrives as its next step comes
      // and never stops between cells)
      const gap = now - lastMove, onward = gap < next.tween * 1.6;
      anim = { from: pos, t0: now, scene: S, bent: B, linear: onward, out: next.easeOut,
               dur: onward ? Math.min(next.tween * 1.5, Math.max(next.tween * 0.5, gap)) : next.tween };
      lastMove = now;
      for (const [k, n] of next.nodes) {   // (dust: a puff where a point set off from - a step foreseen had its own)
        if (foreseen && foreseen.has(k)) continue;
        const a = pos.get(k), b = P1.get(k);
        if (n.st.dust && a && b && Math.hypot(a[0] - b[0], a[1] - b[1]) > 0.5) flashes.push({ kind: "dust", r: n.r, p: a, t0: now, args: [] });
      }
    } else if (moved) anim = null;
  } else T0 = performance.now();
  appearing(next, performance.now());
  S = next; P = P1; B = B1;
  if (pen) { layoutRegions(S, pen.W, pen.H); aim(S, 0); }   // (its regions' places and windows at once: a press before the next frame finds them)
  panels();
}
function step(events = {}) {
  if (!V) return;
  if (perf.on && !perf.queued.has(events)) perf.queued.set(events, performance.now());   // (?perf=1: its wait in the queue)
  const last = queue[queue.length - 1], kind = Object.keys(events)[0];
  if (last && Object.keys(last).length === 1 && Object.keys(last)[0] === kind) {   // (merged with the one waiting)
    if (kind === "drag") { last.drag.push(...events.drag); return; }
    if (kind === "point" || kind === "slid") { queue[queue.length - 1] = events; return; }
  }
  if (kind === "ticked" && queue.some((q) => K(q) === K(events))) return;   // (a tick already waiting)
  if (kind !== "ticked" && kind !== "rang") {   // (what the user does goes before the clock's waiting ticks)
    let i = queue.length;
    while (i > 0 && Object.keys(queue[i - 1])[0] === "ticked") i--;
    if (i < queue.length) {
      const prev = queue[i - 1], pk = prev && Object.keys(prev).length === 1 && Object.keys(prev)[0];
      if (pk === "drag" && kind === "drag") { prev.drag.push(...events.drag); return; }
      queue.splice(i, 0, events);
      pump();
      return;
    }
  }
  queue.push(events);
  pump();
}
async function pump() {
  if (busy || !queue.length) return;
  if (pressed) {   // (a stroke being drawn: its points first, the clock's ticks at most every 250 ms - it keeps up)
    const i = queue.findIndex((q) => Object.keys(q)[0] !== "ticked");
    if (i > 0) queue.unshift(queue.splice(i, 1)[0]);
    else if (i < 0 && performance.now() - lastTick < 250) { setTimeout(pump, 250 - (performance.now() - lastTick)); return; }
  }
  busy = true;
  const events = queue.shift();
  if (Object.keys(events)[0] === "ticked") lastTick = performance.now();
  const tStart = performance.now(), waited = perf.queued.get(events);
  try {
    const facts = Object.assign({ now: [[Math.round(performance.now())]], seed: [[Math.floor(Math.random() * 2147483647)]] }, events);
    delete facts.__rest;
    // (later: a program beside may leave a long run for the next request - this answer comes at
    // once, and that request follows it straight away, the page showing it is working meanwhile)
    const a = await V.run(facts, SCENE, { settle: V.info.state, once: V.info.events, delta: true, columns: COLUMNS,
                                          later: !events.__rest });
    for (const k of Object.keys(a)) if (k !== "ms" && k !== "later") A[k] = a[k] && a[k].diff ? patch(k, a[k]) : a[k];
    document.body.classList.toggle("working", !!a.later);
    if (a.later && !queue.some((q) => q.__rest)) {   // (the rest at once - after what the user has done meanwhile:
      const mine = queue.findIndex((q) => Object.keys(q)[0] === "ticked");   // a program beside being built
      queue.splice(mine < 0 ? queue.length : mine, 0, { __rest: true });     // must not hold a key up)
    }
    const tGot = performance.now();
    const scene = build(A);
    show(scene);
    if (window.pdlSound) pdlSound.scene(scene.sounds, scene.music, scene.levels);   // (static/sound.js)
    clocks();
    if (perf.on) {   // (?perf=1: this step's times - see perf.stepText)
      const k = Object.keys(events)[0], ms = a.ms || {};
      perf.step({ at: tStart, kind: events.__rest ? "rest" : k === "pressed" || k === "ticked" ? k : "other",
                  key: k === "pressed" ? events.pressed[0][0] : undefined, wait: waited === undefined ? 0 : tStart - waited,
                  total: tGot - tStart, python: ms.worker ? ms.worker.api : (ms.set || 0) + (ms.run || 0) + (ms.read || 0),
                  set: ms.set, run: ms.run, read: ms.read, steps: ms.steps, worker: ms.worker, later: !!a.later,
                  page: performance.now() - tGot, queue: queue.length });
    }
  } catch (e) { $("status").textContent = "error: " + e.message; console.error(e); }
  busy = false;
  pump();
}
// the scene's timers and alarms: ticked(Id) every Ms ms while timer(Id, Ms) holds, rang(Id) at T
const timers = new Map(), alarms = new Map();
function clocks() {
  const want = new Map(rowsOf(A.timer).map(([id, ms]) => [K(id), [id, num(ms)]]));
  for (const [k, t] of timers) if (!want.has(k) || want.get(k)[1] !== t.ms) { clearInterval(t.h); timers.delete(k); }
  for (const [k, [id, ms]] of want) if (!timers.has(k) && ms > 0)
    timers.set(k, { ms, h: setInterval(() => step({ ticked: [[id]] }), Math.max(4, ms)) });   // (4: the browser's own floor; a tick that finds one waiting is dropped)
  const now = performance.now(), due = new Map(rowsOf(A.alarm).map(([id, at]) => [K(id) + "@" + K(at), [id, num(at)]]));
  for (const [k, h] of alarms) if (!due.has(k)) { clearTimeout(h); alarms.delete(k); }
  for (const [k, [id, at]] of due) if (!alarms.has(k))
    alarms.set(k, setTimeout(() => step({ rang: [[id]] }), Math.max(0, at - now)));
}
pdl.onstatus = (msg) => { if (msg) { message = msg; $("status").textContent = msg; } };
(async () => {
  makePen();
  try {
    V = await pdl.view(NAME, Q.get("device") ? { device: Q.get("device") } : {});   // (else the program's %! device)
    message = "computing";
    step({});
  } catch (e) {
    message = "error"; $("status").textContent = "error: " + e.message;
    $("panels").innerHTML = `<div class="panel"><h2>error</h2><div class="err">${esc(e.message)}</div></div>`;
  }
})();
const edits = {};   // (files as edited in pdl web: the program, the view itself)
window.addEventListener("message", (ev) => {   // (pdl web sends the program or this view as edited)
  if (!ev.data || !V) return;
  if (ev.data.type === "pdl-source" && PROGRAM) edits[PROGRAM.split("/").pop()] = ev.data.source;
  else if (ev.data.type === "pdl-view") edits[NAME.split("/").pop()] = ev.data.source;
  else if (ev.data.type !== "pdl-reload") return;   // (a file beside saved: its programs read again)
  V.reload(Object.assign({}, edits)).then(() => { A = {}; step({}); })   // (the state goes on: keep)
    .catch((e) => { $("status").textContent = "error: " + e.message; });
});
