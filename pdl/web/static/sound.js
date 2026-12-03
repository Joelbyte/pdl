// sound.js - a view's sounds and music, made in the browser (the Web Audio API): nothing is
// downloaded. Every sound is played on a small imitation of a 1970s analog synthesizer - sawtooth
// and square oscillators, detuned, through a resonant low-pass filter with its own envelope, ring
// modulation, sample-and-hold, electronic drums of filtered noise - and the music is written as it
// plays, a sixteenth at a time, from a mood's scale, chords and layers (all of it this file's own).
//
// The view's rules say what is so; this file only makes the sound of it. view.js hands it, each
// step, what the view derives:
//   sound(Key, Name) / sound(Key, Name, Delay)   played when Key appears (in this scene, not in
//          the one before), Delay ms later. Names: the keys of SOUNDS below (unknown: a tick)
//   music(Mood)        the music while it holds (none: silence): title, shop, vaults, frost (the
//                      Frost Caves), forest (the Root Forest),
//                      drowned (the Drowned Halls), ember (the Ember Hall), rest, won
//   music_level(Name, Value)   how things stand, 0..1, as the music listens (absent: 0; health: 1):
//          danger (the music's pulse: a heartbeat at rest, faster and fuller as it rises - layer on
//          layer, from a sequenced bass to drums, an arpeggio and stabs), threat,
//          health (low: the heartbeat stronger and faster, growing smoothly), depth (lower and darker),
//          lydia (Lydia beside the hero: the vaults' music bends to her theme - a plucked motif, a
//          drum, her five-note scale - followed in and out over a few seconds), talk (1 while a
//          conversation is open: the busy layers drawn back, a heartbeat under it in any mood),
//          harmony (while talking, 1..0: how the talk goes - at 1 the heartbeat clear and warm, a
//          sine; falling, the music garbled: ring-modulated, crushed to a few levels, its pitch
//          warping, the heartbeat a detuned, wavering saw - alien; absent: 1), torch (1 while a
//          torch is held: its flame's faint crackle on the effects)
// pdlSound.pulse(): the music's beat, for a page to pulse in time - { at: performance.now() ms of
//   the most recent "lub" (else the next one), period: ms per beat, heart: its strength, 0..1 },
//   or null when no music plays (none wanted, muted, the page hidden, or not yet armed)
//   The levels are followed smoothly: up within a second, down slowly (danger over some ten
//   seconds) - when the danger is past, the music calms gradually, layer by layer.
// Nothing sounds until the player first presses a key or the pointer (the browser's rule), and the
// header's ♪ button (mute) and slider (volume) are remembered between visits (localStorage).
"use strict";
window.pdlSound = (() => {
  const STORE = "pdl-sound";
  const prefs = { vol: 0.6, muted: false };
  try { Object.assign(prefs, JSON.parse(localStorage.getItem(STORE) || "{}")); } catch (e) { /* (private window) */ }
  const save = () => { try { localStorage.setItem(STORE, JSON.stringify(prefs)); } catch (e) { /* (not kept) */ } };
  const AC = window.AudioContext || window.webkitAudioContext;
  let talkfx = null, torchG = null;   // (torchG: the held torch's flame, its gain)   // (the music's garble: its dry and wet gains, its pitch warp, its ring tone)
  let ears = [], earBuf = new Float32Array(512), rebuilt = 0, lastError = null;
  let ctx = null, master = null, sfx = null, mus = null, noiseBuf = null, crackleBuf = null, armed = false, used = false, ui = null;

  // ---------------------------------------------------------------- the graph
  // voices -> sfx | a mood's bus -> mus -> each its own dirt (driven into a saturating shaper,
  // asymmetric as tape and valves are, with a little bit-depth grain) -> master (volume) -> a
  // worn top end (no crisp highs) -> a compressor pumping a little -> out; both send to a tape
  // echo (a delay fed back through a low-pass and a saturator: each repeat darker and dirtier)
  // and a small stone room (a convolver)
  const GRIT = 1;   // (how dirty: 0 clean, 1 the usual, 2 filthy)
  function start() {
    if (ctx || !AC) return;
    ctx = new AC();
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -20; comp.ratio.value = 6; comp.attack.value = 0.006; comp.release.value = 0.14;
    comp.connect(ctx.destination);
    const worn = ctx.createBiquadFilter(), low = ctx.createBiquadFilter();
    worn.type = "lowpass"; worn.frequency.value = 9000 - 2500 * GRIT; worn.Q.value = 0.9;
    low.type = "highpass"; low.frequency.value = 35;
    // (a clamp at twice full scale before the compressor: nothing wild - a filter run away -
    // reaches it; and the watchdog's ears, before it and after)
    const cin = ctx.createGain(), clamp = ctx.createWaveShaper(), cout = ctx.createGain();
    cin.gain.value = 0.5; clamp.curve = new Float32Array([-1, 1]); cout.gain.value = 2;
    worn.connect(low); low.connect(cin); cin.connect(clamp); clamp.connect(cout); cout.connect(comp);
    ears = [low, comp].map((n) => { const a = ctx.createAnalyser(); a.fftSize = 512; n.connect(a); return a; });
    master = ctx.createGain(); master.gain.value = level(); master.connect(worn);
    const room = ctx.createConvolver(), wet = ctx.createGain();
    room.buffer = impulse(2.2); wet.gain.value = 0.45; room.connect(wet); wet.connect(master);
    // (the echo's loop: its saturator scaled back to unity for quiet signals - it only rounds the
    // loud ones - and thinned below 180 Hz, so every repeat is quieter than the last: it dies out)
    const echo = ctx.createDelay(1), fb = ctx.createGain(), dark = ctx.createBiquadFilter(), thin = ctx.createBiquadFilter(), ewet = ctx.createGain();
    const tape = shaper(1.8, 0), unity = ctx.createGain();
    unity.gain.value = Math.tanh(1.8) / 1.8;
    echo.delayTime.value = 0.33; fb.gain.value = 0.26; dark.type = "lowpass"; dark.frequency.value = 1800; thin.type = "highpass"; thin.frequency.value = 180;
    ewet.gain.value = 0.3;
    echo.connect(dark); dark.connect(thin); thin.connect(tape); tape.connect(unity); unity.connect(fb); fb.connect(echo); unity.connect(ewet); ewet.connect(master);
    sfx = ctx.createGain(); sfx.gain.value = 0.85; dirt(sfx, 1 + 2.2 * GRIT);
    // (the music as off a worn tape machine: its pitch swaying slowly (wow) and trembling (flutter),
    // a short delay's time swung by two slow waves - every note a little sour, a little seasick)
    mus = ctx.createGain(); mus.gain.value = 0.5;
    const wow = ctx.createDelay(0.05); wow.delayTime.value = 0.015;
    // (and, as a talk goes badly, garbled: beside the dry music a wet one, ring-modulated by a
    // low wavering tone and crushed to seven levels; and its pitch warped further - the amounts
    // set from the harmony in each tick of the music, garble())
    const dryG = ctx.createGain(), rm = ctx.createGain(), ringOsc = ctx.createOscillator(), crush = ctx.createWaveShaper(), wetG = ctx.createGain();
    const q = new Float32Array(1024);
    for (let i = 0; i < q.length; i++) { const x = (i / (q.length - 1)) * 2 - 1; q[i] = Math.round(x * 7) / 7; }
    crush.curve = q; rm.gain.value = 0; ringOsc.type = "triangle"; ringOsc.frequency.value = 83; ringOsc.connect(rm.gain); ringOsc.start();
    wetG.gain.value = 0; mus.connect(dryG); dryG.connect(wow); mus.connect(rm); rm.connect(crush); crush.connect(wetG); wetG.connect(wow);
    const wl = ctx.createOscillator(), warp = ctx.createGain(); wl.frequency.value = 2.3; warp.gain.value = 0; wl.connect(warp); warp.connect(wow.delayTime); wl.start();
    talkfx = { dryG, wetG, warp, ringOsc };
    for (const [rate, depth] of [[0.31, 0.0019], [5.3, 0.00009]]) {
      const l = ctx.createOscillator(), lg = ctx.createGain(); l.frequency.value = rate; lg.gain.value = depth * GRIT; l.connect(lg); lg.connect(wow.delayTime); l.start();
    }
    dirt(wow, 1 + 2.4 * GRIT);
    const send = (from, to, g) => { const s = ctx.createGain(); s.gain.value = g; from.connect(s); s.connect(to); };
    send(sfx, room, 0.2); send(sfx, echo, 0.18); send(wow, room, 0.3); send(wow, echo, 0.14);
    noiseBuf = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
    const d = noiseBuf.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    crackleBuf = ctx.createBuffer(1, ctx.sampleRate * 3, ctx.sampleRate);   // (dust on an old tape: sparse ticks)
    const c = crackleBuf.getChannelData(0);
    for (let i = 0; i < c.length; i++) if (Math.random() < 0.00035) { const a = (Math.random() * 2 - 1) * (0.3 + Math.random() * 0.7); for (let j = 0; j < 40 && i + j < c.length; j++) c[i + j] += a * Math.exp(-j / 6); }
    // (a torch in hand: its flame - sparse crackling and the faintest soft roar - on the effects,
    // its loudness following the torch level, 0 while none is held)
    torchG = ctx.createGain(); torchG.gain.value = 0; torchG.connect(sfx);
    for (const [buf, ft, f, v] of [[crackleBuf, "bandpass", 2400, 0.5], [noiseBuf, "lowpass", 380, 0.03]]) {
      const ts = ctx.createBufferSource(), fl = ctx.createBiquadFilter(), g = ctx.createGain();
      ts.buffer = buf; ts.loop = true; fl.type = ft; fl.frequency.value = f; fl.Q.value = 0.8; g.gain.value = v;
      ts.connect(fl); fl.connect(g); g.connect(torchG); ts.start(ctx.currentTime, Math.random());
    }
  }
  // a saturator: drive into tanh, bent (bias) so it adds even harmonics, a valve's warmth
  const curves = new Map();
  function shaper(drive, bias, os = "2x") {
    const ws = ctx.createWaveShaper(), key = drive + "/" + bias;
    let curve = curves.get(key);
    if (!curve) {
      const n = 2048, norm = Math.tanh(drive + bias) - Math.tanh(bias);
      curve = new Float32Array(n);
      for (let i = 0; i < n; i++) { const x = (i / (n - 1)) * 2 - 1; curve[i] = (Math.tanh(drive * x + bias) - Math.tanh(bias)) / norm; }
      curves.set(key, curve);
    }
    ws.curve = curve; ws.oversample = os;
    return ws;
  }
  // a bus's dirt: driven into the saturator, and beside it, quietly, the same coarsened to a few
  // levels (an old converter's grain), then back down to its loudness
  function dirt(bus, drive) {
    const pre = ctx.createGain(), sat = shaper(drive, 0.35), post = ctx.createGain(), crush = ctx.createWaveShaper(), cg = ctx.createGain();
    const n = 4096, steps = 24, q = new Float32Array(n);
    for (let i = 0; i < n; i++) { const x = (i / (n - 1)) * 2 - 1; q[i] = Math.round(x * steps) / steps; }
    crush.curve = q; cg.gain.value = 0.18 * GRIT;
    pre.gain.value = 1; post.gain.value = 0.9 / Math.sqrt(drive);
    bus.connect(pre); pre.connect(sat); sat.connect(post); post.connect(master);
    sat.connect(crush); crush.connect(cg); cg.connect(post);
  }
  function impulse(sec) {
    const n = Math.floor(ctx.sampleRate * sec), b = ctx.createBuffer(2, n, ctx.sampleRate);
    for (let c = 0; c < 2; c++) { const d = b.getChannelData(c); for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 3.4); }
    return b;
  }
  const level = () => prefs.muted ? 0 : prefs.vol * prefs.vol;   // (the slider's half: a quarter of the power)
  function setLevel() {
    if (master) { master.gain.cancelScheduledValues(ctx.currentTime); master.gain.setTargetAtTime(level(), ctx.currentTime, 0.05); }
    if (ui) {
      ui.btn.textContent = prefs.muted ? "♪ off" : "♪";
      ui.btn.classList.toggle("on", !prefs.muted);
      ui.btn.title = prefs.muted ? "sound and music are off (click: on)" : "sound and music (click: off)";
      ui.range.value = Math.round(prefs.vol * 100);
      ui.range.disabled = prefs.muted;
    }
  }
  function arm() {   // (the first key or press: the sound may begin, and the music the view asks for)
    if (armed) return wake();
    armed = true;
    start();
    wake();
  }
  // (sounding again, if the browser stilled it - a window long in the background, the machine
  // asleep, Safari's "interrupted": tried on every key and press, on focus and on coming back -
  // the browser lets a key or a press resume it, if nothing else may)
  // (the whole sound made anew - a fresh context, a fresh graph - if it has gone wrong: its output
  // not a number, or wild; or after a long while away, when a browser may have left it stuck)
  function rebuild(why) {
    if (!ctx) return;
    rebuilt++; lastError = why;
    console.warn("sound: made anew -", why);
    music.stop();
    const old = ctx;
    ctx = null; voices = 0;
    try { old.close(); } catch (e) { /* (closed already) */ }
    start();
    if (ctx && ctx.state !== "running") ctx.resume().catch(() => {});
    music.retune();
  }
  function healthy() {
    for (const a of ears) {
      a.getFloatTimeDomainData(earBuf);
      for (let i = 0; i < earBuf.length; i++) { const x = earBuf[i]; if (!(Math.abs(x) < 8)) return false; }   // (NaN fails too)
    }
    return true;
  }
  let checked = 0;
  function watch() {   // (from the music's clock and from each sound: at most once a second)
    const now = performance.now();
    if (!ctx || ctx.state !== "running" || now - checked < 1000) return;
    checked = now;
    if (!healthy()) rebuild("its output went wrong");
  }
  let awayAt = null;
  const away = () => { if (awayAt == null) awayAt = performance.now(); };
  const back = () => { const t = awayAt == null ? 0 : performance.now() - awayAt; awayAt = null; return t; };
  window.addEventListener("blur", away);
  function wake() {
    if (!ctx || document.hidden) return;
    if (back() > 45000) return rebuild("back after a long while away");
    if (ctx.state !== "running") ctx.resume().then(() => music.retune(), () => {});
    else music.retune();
  }
  for (const ev of ["pointerdown", "keydown", "touchstart"]) window.addEventListener(ev, arm, { capture: true, passive: true });
  window.addEventListener("focus", () => { if (armed) wake(); });
  document.addEventListener("visibilitychange", () => {   // (a hidden tab: still - its timers would stutter the music)
    if (!ctx) return;
    if (document.hidden) { away(); ctx.suspend(); } else wake();
  });
  // (the page left - closed, or another page in its place: still at once, even if the browser
  // keeps it a while to come back to; back again: sounding again)
  window.addEventListener("pagehide", () => { if (ctx) ctx.suspend(); });
  window.addEventListener("pageshow", (e) => { if (ctx && e.persisted && !document.hidden) { ctx.resume(); music.retune(); } });

  // ---------------------------------------------------------------- the synthesizer
  const out = (o) => o.dest || sfx;
  // a voice: oscillators (waves, each detuned by det cents; sub: a square an octave down) at f Hz
  // (to: a glide to Hz over glide s) -> a resonant two-pole low-pass (c0 Hz at the attack's top,
  // closing to c1 over cd s; res: its resonance) -> an amplifier (a: attack, then down over dur);
  // vib [rate, Hz]; fm [rate, Hz cutoff wobble]; drive: the filter overdriven (a growl)
  // (a note's nodes let go when it ends: its oscillators stop of themselves, but the filters, gains
  // and shapers after them would stay wired to the bus - and some browsers (Safari) go on computing
  // every one of them, silent, for good: the work growing with every note, until the sound
  // stutters and stops. So each note, ended, disconnects all it made)
  let freed = 0;
  function free(src, nodes) {
    src.onended = () => { for (const n of nodes) { try { n.disconnect(); } catch (e) { /* (gone) */ } } freed++; if (nodes.counted) voices = Math.max(0, voices - 1); };
  }
  let voices = 0;   // (voices sounding or waiting: the music thins itself out past VOICES, never the effects)
  const VOICES = 90;
  function syn(f, t, dur, o = {}) {
    if (o.dest && o.dest !== sfx && voices > VOICES) return;
    const waves = o.waves || ["sawtooth"], det = o.det || [0], v = o.vol == null ? 0.15 : o.vol, a = o.a || 0.004;
    const f1 = ctx.createBiquadFilter(), f2 = ctx.createBiquadFilter(), g = ctx.createGain();
    f1.type = f2.type = "lowpass"; f1.Q.value = o.res == null ? 1 : o.res; f2.Q.value = 0.5;
    const c0 = o.c0 || 4000, c1 = o.c1 || c0;
    for (const fl of [f1, f2]) {
      fl.frequency.setValueAtTime(o.cs || c0, t);
      if (o.cs) fl.frequency.exponentialRampToValueAtTime(c0, t + a);
      fl.frequency.exponentialRampToValueAtTime(Math.max(30, c1), t + a + (o.cd || dur));
    }
    const made = [f1, f2, g];
    if (o.fm) {   // (the filter swept by a slow wave - never so deep it would sweep below 40 Hz:
      // a filter driven to a frequency below zero can blow up, and jam the whole sound)
      const lfo = ctx.createOscillator(), lg = ctx.createGain();
      lfo.frequency.value = o.fm[0]; lg.gain.value = Math.max(0, Math.min(o.fm[1], Math.min(c0, c1, o.cs || c0) - 40)); lfo.connect(lg); lg.connect(f1.frequency); lg.connect(f2.frequency);
      lfo.start(t); lfo.stop(t + dur + 0.1); made.push(lfo, lg);
    }
    const oscs = [];
    let ender = null;
    waves.forEach((w, i) => det.forEach((d) => oscs.push([w, f, d, 1 / (waves.length * det.length)])));
    if (o.sub) oscs.push(["square", f / 2, 0, o.sub]);
    for (const [w, fr, d, k] of oscs) {
      const osc = ctx.createOscillator(), og = ctx.createGain();
      osc.type = w; osc.frequency.setValueAtTime(fr, t); osc.detune.value = d + (Math.random() - 0.5) * 14 * GRIT;   // (no two oscillators quite in tune: analog drift)
      if (o.to) osc.frequency.exponentialRampToValueAtTime(o.to * fr / f, t + (o.glide || dur));
      if (o.vib) { const lfo = ctx.createOscillator(), lg = ctx.createGain(); lfo.frequency.value = o.vib[0]; lg.gain.value = o.vib[1]; lfo.connect(lg); lg.connect(osc.frequency); lfo.start(t); lfo.stop(t + dur + 0.1); made.push(lfo, lg); }
      og.gain.value = k; osc.connect(og); og.connect(f1);
      osc.start(t); osc.stop(t + dur + 0.1);   // (the last to stop: with the LFOs - then all let go)
      ender = osc; made.push(osc, og);
    }
    voices++; made.counted = true;
    free(ender, made);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(v, t + a);
    if (o.hold) g.gain.setValueAtTime(v, t + a + o.hold);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    f1.connect(f2);
    if (o.drive) { const d = shaper(o.drive * GRIT || 1, 0.25, "none"); f2.connect(d); d.connect(g); made.push(d); } else f2.connect(g);
    g.connect(out(o));
  }
  // a ring modulator: two sines multiplied - metal, glass, a struck plate
  function ring(f1, f2, t, dur, o = {}) {
    const a = ctx.createOscillator(), b = ctx.createOscillator(), m = ctx.createGain(), g = ctx.createGain(), v = o.vol == null ? 0.12 : o.vol;
    a.frequency.value = f1; b.frequency.value = f2; m.gain.value = 0;
    if (o.to) { a.frequency.exponentialRampToValueAtTime(o.to, t + dur); }
    b.connect(m.gain); a.connect(m); m.connect(g);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(v, t + 0.003); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    g.connect(out(o));
    a.start(t); b.start(t); a.stop(t + dur + 0.05); b.stop(t + dur + 0.05);
    free(a, [a, b, m, g]);
  }
  // noise through a filter (ft: lowpass, bandpass, highpass; f Hz, to: swept to Hz; q)
  function noise(t, dur, o = {}) {
    const s = ctx.createBufferSource(), fl = ctx.createBiquadFilter(), g = ctx.createGain(), v = o.vol == null ? 0.12 : o.vol;
    s.buffer = noiseBuf; s.loop = true;
    fl.type = o.ft || "lowpass"; fl.frequency.setValueAtTime(o.f || 1000, t); fl.Q.value = o.q || 0.8;
    if (o.to) fl.frequency.exponentialRampToValueAtTime(o.to, t + dur);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(v, t + (o.a || 0.002)); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    s.connect(fl); fl.connect(g); g.connect(out(o));
    s.start(t, Math.random() * 1.5); s.stop(t + dur + 0.05);
    free(s, [s, fl, g]);
  }
  // a blip: a square through a ringing filter - the sequencer's note, the machine's bleep
  // a plucked string (Lydia's): a bright saw snapped shut by its filter, the pitch bent in from above
  const koto = (f, t, o = {}) => syn(f * 1.025, t, o.len || 0.9, Object.assign({ to: f, glide: 0.05, waves: ["sawtooth", "square"], det: [-4, 4], c0: Math.min(9000, f * 9), c1: f * 1.3, cd: 0.14, a: 0.002, res: 7, drive: 1.5, vol: 0.06 }, o));
  const taiko = (t, v, o = {}) => { syn(72, t, 0.45, Object.assign({ waves: ["sine"], to: 42, glide: 0.25, c0: 900, vol: v }, o)); noise(t, 0.08, Object.assign({ ft: "lowpass", f: 700, vol: v * 0.35 }, o)); };
  const blip = (f, t, dur, o = {}) => syn(f, t, dur, Object.assign({ waves: ["square"], c0: f * 4, c1: f * 1.1, res: 9, cd: dur * 0.7, drive: 1.4, vol: 0.06 }, o));   // (a bleep, dulled and a little growling: no chirp)
  // drums, as the electronic ones were: a kick (a sine falling), a snare and hats (filtered noise)
  const kick = (t, v, o = {}) => { syn(150, t, 0.3, Object.assign({ waves: ["sine"], to: 42, glide: 0.12, c0: 900, vol: v }, o)); noise(t, 0.012, Object.assign({ ft: "highpass", f: 3000, vol: v * 0.25 }, o)); };
  const snare = (t, v, o = {}) => { noise(t, 0.16, Object.assign({ ft: "bandpass", f: 1900, q: 0.9, vol: v }, o)); syn(190, t, 0.1, Object.assign({ waves: ["triangle"], to: 150, vol: v * 0.6 }, o)); };
  const hat = (t, v, len, o = {}) => noise(t, len || 0.035, Object.assign({ ft: "highpass", f: 7500, q: 1.2, vol: v }, o));
  const hz = (midi) => 440 * Math.pow(2, (midi - 69) / 12);
  const wob = (k = 0.04) => 1 + (Math.random() - 0.5) * k;
  const pick = (xs) => xs[Math.floor(Math.random() * xs.length)];

  // ---------------------------------------------------------------- the sounds
  let foot = 0;
  const SOUNDS = {
    // moving: a step a resonant tick, a wall a dull bonk
    step(t) { foot ^= 1; noise(t, 0.05, { ft: "bandpass", f: (foot ? 900 : 760) * wob(0.08), q: 6, vol: 0.09 }); syn(foot ? 70 : 64, t, 0.06, { waves: ["sine"], to: 45, vol: 0.06 }); },
    bump(t) { syn(95, t, 0.16, { waves: ["square"], to: 60, c0: 900, c1: 120, res: 6, vol: 0.14 }); },
    // blows: a filter's snap and a falling saw; the shield's throw and slam heavier
    hit(t) { noise(t, 0.12, { ft: "bandpass", f: 3200, to: 600, q: 1.5, vol: 0.14, a: 0.02 }); syn(230 * wob(), t + 0.05, 0.2, { to: 55, glide: 0.15, c0: 3500, c1: 90, res: 8, sub: 0.6, vol: 0.26 }); },
    thump(t) { kick(t, 0.4); syn(110, t, 0.25, { to: 50, c0: 1200, c1: 80, res: 5, vol: 0.18 }); },
    slam(t) { SOUNDS.thump(t); ring(180, 527, t + 0.03, 0.35, { to: 90, vol: 0.09 }); noise(t + 0.03, 0.2, { ft: "bandpass", f: 900, q: 2, vol: 0.12 }); },
    hurt(t) { syn(420, t, 0.25, { waves: ["square", "sawtooth"], det: [-12, 12], to: 110, c0: 2500, c1: 200, res: 7, vol: 0.14 }); ring(140, 212, t, 0.18, { vol: 0.05 }); },
    block(t) { ring(587, 1531, t, 0.5, { vol: 0.12 }); ring(880, 2210, t + 0.008, 0.3, { vol: 0.05 }); },
    shot(t) { syn(2600, t, 0.18, { waves: ["square"], to: 300, glide: 0.16, c0: 6000, res: 3, vol: 0.06 }); },
    // magic: the laser's fall, fire's roar, frost's ringing filters, a bleeping ladder
    zap(t) {
      syn(3000, t, 0.32, { waves: ["sawtooth", "square"], det: [0, 25], to: 120, glide: 0.28, c0: 7000, c1: 400, res: 10, vol: 0.12 });
      for (let i = 0; i < 6; i++) noise(t + i * 0.03, 0.03, { ft: "bandpass", f: 2000 + Math.random() * 5000, q: 12, vol: 0.12 });
      kick(t + 0.04, 0.2);
    },
    fire(t) { noise(t, 0.7, { f: 200, to: 3000, q: 6, vol: 0.2, a: 0.06 }); noise(t + 0.3, 0.6, { f: 2500, to: 150, q: 4, vol: 0.12 }); syn(55, t, 0.8, { det: [-15, 15], c0: 500, c1: 80, res: 4, vol: 0.18, a: 0.05 }); },
    frost(t) { for (let i = 0; i < 7; i++) noise(t + i * 0.045, 0.5, { ft: "bandpass", f: 2500 + Math.random() * 4500, q: 40, vol: 0.18 }); noise(t, 0.5, { ft: "highpass", f: 6000, vol: 0.04, a: 0.1 }); },
    spell(t) { [0, 1, 7, 6, 12].forEach((n, i) => blip(hz(55 + n), t + i * 0.05, 0.16, { vol: 0.05, res: 12 })); noise(t, 0.4, { ft: "bandpass", f: 1200, to: 5000, q: 6, vol: 0.05, a: 0.1 }); },
    fizzle(t) { syn(900, t, 0.35, { waves: ["square"], to: 120, c0: 3000, c1: 200, res: 12, vol: 0.06 }); noise(t, 0.3, { ft: "bandpass", f: 3000, to: 500, q: 3, vol: 0.05 }); },
    heal(t) { [0, 3, 7, 10, 15].forEach((n, i) => blip(hz(64 + n), t + i * 0.08, 0.34, { waves: ["triangle", "square"], vol: 0.045, res: 6 })); syn(hz(52), t, 1.2, { det: [-10, 10], c0: 900, cs: 150, a: 0.45, c1: 400, res: 4, vol: 0.05 }); },
    quaff(t) { for (let i = 0; i < 7; i++) { const at = t + i * 0.055 + Math.random() * 0.02, f = 180 + Math.random() * 200; syn(f, at, 0.08, { c0: 300 + Math.random() * 2400, c1: 200, res: 18, cd: 0.06, vol: 0.09 }); } },
    rest(t) { [45, 52, 57, 60].forEach((m) => syn(hz(m), t, 1.9, { det: [-12, 0, 12], c0: 750, cs: 120, c1: 250, a: 0.6, res: 3, vol: 0.04 })); },
    recall(t) { syn(160, t, 0.8, { waves: ["square", "sawtooth"], det: [-10, 10], to: 1100, c0: 2200, res: 10, vol: 0.05 }); [74, 75, 80].forEach((m, i) => blip(hz(m), t + 0.4 + i * 0.09, 0.32, { vol: 0.045 })); },
    // treasure: gold a clink of metal; things found a minor figure; a blade a ring-modulated shing
    coin(t) { ring(1190, 1190 * 2.41, t, 0.16, { vol: 0.07 }); ring(1120, 1120 * 2.41, t + 0.07, 0.3, { vol: 0.06 }); },   // (metal clinking, no tune)
    buy(t) { SOUNDS.coin(t); ring(330, 330 * Math.SQRT2, t + 0.15, 0.7, { vol: 0.06 }); },
    pickup(t) { [0, 7, 3].forEach((n, i) => blip(hz(69 + n), t + i * 0.06, 0.16, { vol: 0.055 })); },
    blade(t) { ring(1200, 3170, t, 0.8, { to: 1500, vol: 0.08 }); noise(t, 0.3, { ft: "highpass", f: 6000, vol: 0.06, a: 0.02 }); },
    ember(t) { for (let i = 0; i < 12; i++) blip(hz(57 + [0, 7, 12, 13, 19, 18][i % 6] + (i >= 6 ? 12 : 0)), t + i * 0.08, 0.28, { vol: 0.045 }); syn(hz(33), t, 3, { det: [-14, 0, 14], c0: 1300, cs: 70, a: 1.2, c1: 250, res: 7, sub: 0.5, drive: 2, vol: 0.12 }); },
    // the slain: the air let out of a saw; cinders gathered: sample-and-hold sparks rising
    slain(t) { syn(420, t, 0.45, { det: [-20, 20], to: 38, c0: 3000, c1: 60, res: 6, vol: 0.13 }); noise(t, 0.3, { f: 2000, to: 150, vol: 0.08 }); },
    gather(t) { for (let i = 0; i < 6; i++) blip(hz(72 + [0, 3, 6, 7, 10, 13][i]) * wob(0.03), t + i * 0.035, 0.08, { vol: 0.04 }); },
    level(t) {
      [[57, 0], [60, 0.12], [64, 0.24]].forEach(([m, d]) => syn(hz(m), t + d, 0.25, { det: [-10, 10], c0: 2200, cs: 300, c1: 500, res: 5, drive: 1.6, vol: 0.09 }));
      [45, 52, 57, 60, 64].forEach((m) => syn(hz(m), t + 0.38, 1.4, { det: [-10, 10], c0: 2400, cs: 200, c1: 400, a: 0.05, res: 4, drive: 1.6, vol: 0.055 }));   // (a minor chord, swelling)
    },
    gift(t) { ring(hz(72), hz(73) * 1.5, t, 0.9, { vol: 0.05 }); blip(hz(75), t + 0.05, 0.4, { vol: 0.05 }); },
    notice(t) { blip(hz(70), t, 0.07, { vol: 0.055, res: 14 }); blip(hz(76), t + 0.11, 0.09, { vol: 0.045, res: 14 }); },   // (a tritone: something wakes)
    // portals: a sample-and-hold warble; sealed, a sweep down into a chord
    portal(t) { for (let i = 0; i < 10; i++) blip(300 + Math.random() * 900, t + i * 0.05, 0.06, { vol: 0.04 }); noise(t, 0.6, { ft: "bandpass", f: 400, to: 3000, q: 8, vol: 0.06, a: 0.2 }); },
    seal(t) { syn(2000, t, 0.6, { det: [-15, 15], to: 100, c0: 5000, c1: 200, res: 8, vol: 0.08 }); [62, 69, 74].forEach((m) => syn(hz(m), t + 0.4, 1.2, { det: [-8, 8], c0: 2000, cs: 300, c1: 500, a: 0.1, vol: 0.04 })); },
    // the heroes' feats: the shield raised (a plate's ring, a scrape up), swung through air (a
    // whoosh), the staff's bolt (an arc: a buzzing saw shaken fast, crackle), the leap (up, and a
    // heavy landing), the whirlwind (noise swept round and round over a growl)
    guard(t) { noise(t, 0.18, { ft: "bandpass", f: 500, to: 2400, q: 4, vol: 0.08, a: 0.04 }); ring(196, 196 * 2.76, t + 0.12, 0.45, { vol: 0.07 }); },
    whoosh(t) { noise(t, 0.28, { ft: "bandpass", f: 300, to: 1600, q: 3, vol: 0.12, a: 0.1 }); },
    arc(t) {
      syn(hz(45), t, 0.42, { waves: ["sawtooth", "square"], det: [-20, 20], c0: 3200, c1: 500, res: 9, fm: [31, 1400], vib: [47, 18], drive: 2.4, vol: 0.12 });
      for (let i = 0; i < 8; i++) noise(t + i * 0.04 + Math.random() * 0.02, 0.025, { ft: "highpass", f: 3000 + Math.random() * 4000, vol: 0.1 });
    },
    leap(t) { syn(90, t, 0.3, { waves: ["square", "sawtooth"], det: [-10, 10], to: 420, glide: 0.25, c0: 1800, res: 8, vol: 0.08 }); noise(t, 0.28, { ft: "bandpass", f: 400, to: 2000, q: 3, vol: 0.07, a: 0.1 }); SOUNDS.thump(t + 0.32); },
    whirl(t) {
      for (let i = 0; i < 4; i++) noise(t + i * 0.11, 0.16, { ft: "bandpass", f: i % 2 ? 2200 : 450, to: i % 2 ? 450 : 2200, q: 5, vol: 0.11, a: 0.05 });
      syn(hz(33), t, 0.55, { det: [-25, 0, 25], c0: 900, c1: 150, res: 9, fm: [9, 500], drive: 2.6, vol: 0.13 });
    },
    // Lydia an ally: her motif's head, quick, over a drum and a low gong
    vow(t) { [[0, 7], [0.09, 8], [0.18, 7], [0.3, 12]].forEach(([d, n]) => koto(hz(64 + n), t + d, { len: d === 0.3 ? 1.6 : 0.6, vol: 0.07 })); taiko(t, 0.22); ring(hz(40), hz(40) * 2.76, t + 0.3, 2.2, { vol: 0.05 }); },
    // Lydia's moves: the sword (a hiss of steel, a thin ring), the shuriken (a spinning whistle),
    // fetched (a small tick of metal), Still Water (a breath and a low pluck; a blow turned: a
    // light clang), struck (her string bent flat), fallen (a string snapping, a gong dying away),
    // the goodbye (her motif, slow and falling)
    cut(t) { noise(t, 0.09, { ft: "highpass", f: 2500, to: 7000, vol: 0.12, a: 0.01 }); ring(1480, 1480 * 3.1, t + 0.04, 0.3, { vol: 0.05 }); syn(hz(52), t + 0.04, 0.15, { c0: 1800, c1: 120, res: 6, vol: 0.1 }); },
    star(t) { syn(1500, t, 0.32, { waves: ["square"], vib: [38, 220], to: 900, c0: 4000, c1: 1500, res: 4, vol: 0.035 }); noise(t, 0.3, { ft: "bandpass", f: 3500, q: 6, vol: 0.04 }); },
    fetch(t) { ring(2100, 2100 * 1.83, t, 0.12, { vol: 0.04 }); },
    stance(t) { noise(t, 0.5, { ft: "bandpass", f: 900, to: 400, q: 2, vol: 0.05, a: 0.2 }); koto(hz(52), t + 0.1, { len: 1.4, vol: 0.06, c0: 1200 }); },
    parry(t) { ring(880, 880 * 2.41, t, 0.3, { vol: 0.08 }); noise(t, 0.05, { ft: "highpass", f: 4000, vol: 0.06 }); },
    counter(t) { SOUNDS.parry(t); SOUNDS.cut(t + 0.09); },
    lhurt(t) { koto(hz(69), t, { to: hz(63), glide: 0.25, len: 0.4, vol: 0.06 }); noise(t, 0.1, { ft: "bandpass", f: 1200, q: 2, vol: 0.06 }); },
    fallen(t) {
      koto(hz(76), t, { to: hz(40), glide: 0.12, len: 0.3, res: 12, vol: 0.08 });
      ring(hz(40), hz(40) * 2.76, t + 0.1, 3.2, { vol: 0.06 }); syn(hz(28), t + 0.1, 3, { det: [-12, 12], c0: 400, c1: 60, a: 0.3, res: 5, vol: 0.1 });
    },
    farewell(t) { [[0, 12], [0.35, 8], [0.7, 7], [1.15, 5], [1.6, 1], [2.1, 0]].forEach(([d, n]) => koto(hz(64 + n), t + d, { len: d > 2 ? 2.4 : 1.1, vol: 0.055 })); },
    // a talk's turn: the other warmer to you (a soft fourth resolving up into a major chord, sine and
    // triangle), or colder (a tritone ground against a semitone, a saw sagging flat)
    attitude_up(t) {
      [[57, 0, 0.5], [62, 0.09, 0.5], [61, 0.2, 1.1], [64, 0.2, 1.1], [69, 0.2, 1.1]].forEach(([m, d, l]) => syn(hz(m), t + d, l, { waves: ["sine", "triangle"], c0: 2400, c1: 900, a: 0.02, vol: 0.06 }));
    },
    attitude_down(t) {
      ring(hz(58), hz(58) * Math.SQRT2, t, 0.6, { vol: 0.06 });
      syn(hz(64), t, 0.55, { waves: ["sawtooth", "square"], det: [-30, 30], to: hz(63) * 0.97, glide: 0.5, c0: 2600, c1: 300, res: 9, drive: 2, vol: 0.07 });
      syn(hz(65), t + 0.05, 0.45, { det: [-20, 20], c0: 1800, c1: 300, res: 6, vol: 0.04 });
    },
    // the Frost Caves: a step lost in deep snow (a soft crunch, a muffled thud), and the ice (a
    // glassy glide, falling, over a hiss)
    wade(t) {
      for (let i = 0; i < 5; i++) noise(t + i * 0.035 + Math.random() * 0.02, 0.05, { ft: "bandpass", f: 700 + Math.random() * 900, q: 3, vol: 0.07 });
      syn(70, t + 0.05, 0.25, { waves: ["sine"], to: 45, c0: 400, vol: 0.09 });
    },
    slide(t) {
      noise(t, 0.6, { ft: "highpass", f: 4000, to: 2200, vol: 0.06, a: 0.05 });
      syn(hz(88), t, 0.6, { waves: ["sine", "triangle"], to: hz(76), glide: 0.55, c0: 6000, a: 0.02, vol: 0.035 });
      ring(hz(83), hz(83) * 2.41, t + 0.1, 0.5, { vol: 0.02 });
    },
    // the lava's heat on the hero: a sizzle (noise hissing up and fading), a low groan of heat
    sear(t) {
      noise(t, 0.45, { ft: "highpass", f: 2500, to: 6000, vol: 0.12, a: 0.02 });
      for (let i = 0; i < 6; i++) noise(t + 0.05 + i * 0.045 + Math.random() * 0.02, 0.012, { ft: "highpass", f: 4000, vol: 0.06 });
      syn(hz(40), t, 0.55, { det: [-15, 15], c0: 700, c1: 150, res: 6, drive: 2, vol: 0.09 });
    },
    // light: a torch caught (a whoosh of air into flame, crackles), put out (a short hiss, snuffed);
    // the wizard's Light (cold and white: a high sine cluster swelling, glassy shimmer), and its
    // fading (the cluster falling away)
    torch_up(t) {
      noise(t, 0.4, { ft: "bandpass", f: 300, to: 1800, q: 1.5, vol: 0.12, a: 0.12 });
      for (let i = 0; i < 5; i++) noise(t + 0.15 + i * 0.05 + Math.random() * 0.03, 0.012, { ft: "highpass", f: 2500 + Math.random() * 3000, vol: 0.06 });
      syn(hz(45), t + 0.05, 0.4, { det: [-12, 12], c0: 600, cs: 150, a: 0.1, c1: 200, res: 3, vol: 0.06 });
    },
    torch_down(t) { noise(t, 0.3, { ft: "highpass", f: 3000, to: 1200, vol: 0.08, a: 0.01 }); syn(90, t, 0.15, { waves: ["sine"], to: 60, c0: 400, vol: 0.05 }); },
    light_cast(t) {
      [0, 7, 12, 14, 19].forEach((n, i) => syn(hz(76 + n), t + i * 0.05, 1.6, { waves: ["sine", "triangle"], det: [-4, 4], c0: 7000, a: 0.25, vol: 0.03 }));
      ring(hz(88), hz(88) * 1.5, t + 0.3, 1.2, { vol: 0.02 }); noise(t, 0.8, { ft: "highpass", f: 6000, vol: 0.02, a: 0.3 });
    },
    light_out(t) { [19, 12, 7, 0].forEach((n, i) => syn(hz(76 + n), t + i * 0.12, 0.6, { waves: ["sine"], to: hz(75 + n), glide: 0.5, c0: 5000, a: 0.05, vol: 0.025 })); },
    rage(t) { syn(55, t, 0.7, { det: [-25, 0, 25], c0: 1400, c1: 200, res: 10, fm: [18, 400], sub: 0.7, vol: 0.18 }); },
    // the stairs: falling steps of a sequence; a level reached: a deep chord swelling open
    descend(t) { for (let i = 0; i < 6; i++) blip(hz(79 - i * 3), t + i * 0.08, 0.12, { vol: 0.05 }); syn(hz(31), t + 0.3, 1.2, { c0: 900, cs: 100, a: 0.5, c1: 80, res: 5, sub: 0.5, vol: 0.12 }); },
    arrive(t) { syn(hz(33), t, 3.2, { det: [-14, 0, 14], c0: 1400, cs: 60, a: 1.4, c1: 90, res: 7, sub: 0.6, vol: 0.18 }); ring(hz(57), hz(57) * 2.76, t + 0.2, 2.4, { vol: 0.03 }); },
    // Brannoc: an electronic door chime; his words a murmur of formants (a machine's voice)
    shopbell(t) { ring(1318, 2637 * 1.002, t, 1.2, { vol: 0.07 }); ring(932, 1865 * 1.002, t + 0.24, 1.5, { vol: 0.06 }); },   // (the chime a tritone down)
    voice(t) {
      const vowels = [[700, 1200], [400, 2000], [300, 900], [600, 1700], [500, 1000]];
      for (let i = 0, at = t; i < 4 + Math.floor(Math.random() * 3); i++) {
        const [a, b] = pick(vowels), len = 0.07 + Math.random() * 0.06, f = 110 * wob(0.2);
        for (const fr of [a, b]) {
          const o = ctx.createOscillator(), bp = ctx.createBiquadFilter(), g = ctx.createGain();
          o.type = "sawtooth"; o.frequency.setValueAtTime(f, at); o.frequency.linearRampToValueAtTime(f * 0.93, at + len);
          bp.type = "bandpass"; bp.frequency.value = fr; bp.Q.value = 9;
          g.gain.setValueAtTime(0.0001, at); g.gain.exponentialRampToValueAtTime(fr === a ? 0.22 : 0.12, at + 0.015); g.gain.exponentialRampToValueAtTime(0.0001, at + len);
          o.connect(bp); bp.connect(g); g.connect(sfx); o.start(at); o.stop(at + len + 0.02); free(o, [o, bp, g]);
        }
        at += len + 0.025;
      }
    },
    // the end: a lead falling as its filter closes; the ember won: a fanfare of saws
    died(t) { [69, 67, 64, 62].forEach((m, i) => syn(hz(m), t + i * 0.4, i === 3 ? 2 : 0.45, { det: [-8, 8], c0: 2400 - i * 500, c1: 200, res: 6, vib: [5, 3], vol: 0.08 })); },
    won(t) {
      [[57, 0, 0.18], [60, 0.15, 0.18], [64, 0.3, 0.18], [69, 0.45, 0.4], [67, 0.85, 0.15], [69, 1.0, 1.5]].forEach(([m, d, l]) =>
        syn(hz(m), t + d, l, { det: [-10, 10], c0: 3000, cs: 400, c1: 700, res: 5, drive: 1.6, vol: 0.09 }));
      [45, 52, 57, 60, 64].forEach((m) => syn(hz(m), t + 1.0, 2.6, { det: [-12, 12], c0: 2000, cs: 250, a: 0.3, c1: 500, res: 3, vol: 0.04 }));   // (won, but in a minor key)
    },
    // the page: a choice, a beginning, a refusal
    select(t) { blip(hz(67), t, 0.1, { vol: 0.05, res: 12 }); },
    begin(t) { syn(hz(36), t, 1.4, { det: [-15, 15], c0: 3000, cs: 80, a: 0.7, c1: 200, res: 9, sub: 0.6, vol: 0.12 }); [62, 63, 69].forEach((m, i) => blip(hz(m), t + 0.6 + i * 0.08, 0.22, { vol: 0.05 })); },
    click(t) { blip(1400, t, 0.03, { vol: 0.03 }); },
    nope(t) { blip(hz(57), t, 0.08, { vol: 0.06 }); blip(hz(52), t + 0.1, 0.12, { vol: 0.06 }); },
  };
  const heard = [];   // (the last sounds played: for a look from the console, pdlSound.state())
  function play(name, delay) {
    const f = SOUNDS[name] || SOUNDS.click;
    heard.push(name); if (heard.length > 24) heard.shift();
    watch();
    try { f(ctx.currentTime + 0.01 + Math.max(0, +delay || 0) / 1000); } catch (e) { console.warn("sound", name, e); }
  }

  // ---------------------------------------------------------------- the music
  // A conductor: a mood's scale, chords and layers, played a sixteenth at a time a quarter second
  // ahead. Its intensity I (0..1) - fixed for a mood, or, in the vaults, the danger (and a little
  // the depth) as the rules report it, followed smoothly - sets the tempo and opens the layers,
  // each from its own threshold, fading in over a tenth of I: so the vaults begin as a heartbeat
  // on a big, low, filtered synthesizer; as foes come on, a sequenced bass, hats, a kick, an
  // arpeggio, a snare and stabs join, the tempo climbing; as they fall it all calms again.
  const SCALES = { ionian: [0, 2, 4, 5, 7, 9, 11], lydian: [0, 2, 4, 6, 7, 9, 11], dorian: [0, 2, 3, 5, 7, 9, 10],
                   aeolian: [0, 2, 3, 5, 7, 8, 10], phrygian: [0, 1, 3, 5, 7, 8, 10], locrian: [0, 1, 3, 5, 6, 8, 10],
                   insen: [0, 1, 5, 7, 8], harmonic: [0, 2, 3, 5, 7, 8, 11],
                   fire: [0, 1, 4, 5, 7, 8, 10] };   // (phrygian dominant: the flat second over a major root - the Ember Hall's)   // (in: five notes, all of them the phrygian's own - Lydia's)
  // (the vaults' harmony leans on the flat second - the chord a half step above the root, sliding
  // back down - and, in real danger, on the tritone: locrian, its root chord diminished)
  // (a mood's own settings beside its scale and chords, all optional: voicing - the pad's chord
  // degrees ([0, 2, 4]); padWaves; bassEvery - the bass every so many sixteenths (2); arp - { waves,
  // every, oct, res }; bed - "wind" under the tape's dust; the glass layer - icicles, now and then)
  const MOODS = {
    // the Frost Caves: colder and sparser - a slower pulse, open fourths and fifths for chords, the
    // bass on the beat only, the arpeggio in eighths an octave up on triangle and sine, wind under
    // it all, and now and then an icicle's chime ringing on in the echo
    frost:  { root: 38, bpm: [46, 128], layers: { heart: 0, creep: 0, omen: 0, glass: 0, pad: 0.3, bass: 0.28, hats: 0.4, kick: 0.55, arp: 0.6, snare: 0.72, stab: 0.88 },
              scale: (I, L, lyd) => lyd ? "insen" : I > 0.75 ? "locrian" : "aeolian",
              chords: (I) => I > 0.62 ? [[0, 1, 0, 4], [0, 4, 1, 0]] : [[0, 3, 0, 5], [0, 5, 3, 0], [0, 0, 3, 3]],
              voicing: [0, 3, 4], padWaves: ["triangle", "sawtooth"], bassEvery: 4, arp: { waves: ["triangle", "sine"], every: 2, oct: 1, res: 4 }, bed: "wind" },
    // the Root Forest ("roots through the rock, and fungus glowing: the ember's first warmth"):
    // warmer - dorian, its major fourth chord, sevenths in the pad; a hollow wooden pulse knocking
    // off the beat, as roots creak; now and then a soft glow swelling up high, wavering
    forest: { root: 43, bpm: [50, 136], layers: { heart: 0, creep: 0, omen: 0, wood: 0, glow: 0, pad: 0.2, bass: 0.25, hats: 0.35, kick: 0.5, arp: 0.62, snare: 0.7, stab: 0.86 },
              scale: (I, L, lyd) => lyd ? "insen" : I > 0.75 ? "phrygian" : "dorian",
              chords: (I) => I > 0.62 ? [[0, 1, 0, 4], [0, 4, 1, 0]] : [[0, 3, 0, 4], [0, 3, 6, 0], [0, 5, 3, 4]],
              voicing: [0, 2, 4, 6], padWaves: ["sawtooth", "triangle"], arp: { waves: ["triangle", "square"], every: 1, oct: 0, res: 7 } },
    // the Drowned Halls ("a black lake, warm as a bath, and halls drowned in it"): as if under
    // water - the whole music muffled, its muffle swaying; slow and swaying, harmonic minor (dark,
    // warm, strange); a liquid arpeggio; drops falling into the lake (bubbles rising in pitch);
    // steam hissing up now and then
    drowned: { root: 41, bpm: [44, 124], layers: { heart: 0, creep: 0, omen: 0, drip: 0, pad: 0.22, bass: 0.22, hats: 0.38, kick: 0.5, arp: 0.5, snare: 0.7, stab: 0.86 },
               scale: (I, L, lyd) => lyd ? "insen" : I > 0.75 ? "phrygian" : "harmonic",
               chords: (I) => I > 0.62 ? [[0, 1, 0, 4], [0, 4, 1, 0]] : [[0, 5, 0, 4], [0, 3, 5, 4], [0, 5, 6, 4]],
               voicing: [0, 2, 4, 7], padWaves: ["triangle", "sawtooth"], arp: { waves: ["sine", "triangle"], every: 2, oct: 0, res: 3 },
               murk: [1500, 600], bed: "steam" },
    // the Ember Hall ("heat, and a glow ahead; the ember is near, and so is its warden"): the last
    // level - never quite at rest (a floor under the intensity: the pad and bass always there),
    // faster, phrygian dominant; under it the lava's rumble and hiss, now and then a bubble of
    // it bursting low and embers crackling
    ember:  { root: 40, bpm: [60, 150], floor: 0.2, layers: { heart: 0, creep: 0, omen: 0, lava: 0, pad: 0.15, bass: 0.15, hats: 0.32, kick: 0.42, arp: 0.52, snare: 0.6, stab: 0.78 },
              scale: (I, L, lyd) => lyd ? "insen" : I > 0.8 ? "locrian" : "fire",
              chords: (I) => I > 0.62 ? [[0, 1, 0, 4], [0, 4, 1, 0], [0, 1, 4, 1]] : [[0, 1, 0, 0], [0, 6, 1, 0], [0, 5, 1, 0]],
              voicing: [0, 2, 4], bed: "lava" },
    vaults: { root: 40, bpm: [54, 142], layers: { heart: 0, creep: 0, omen: 0, pad: 0.22, bass: 0.18, hats: 0.3, kick: 0.45, arp: 0.55, snare: 0.62, stab: 0.82 },
              scale: (I, L, lyd) => lyd ? "insen" : I > 0.75 || L.depth > 0.75 ? "locrian" : "phrygian",
              chords: (I) => I > 0.62 ? [[0, 1, 0, 4], [0, 0, 1, 4], [0, 4, 1, 0]] : [[0, 1, 0, 0], [0, 5, 1, 0], [0, 0, 5, 1]] },
    title:  { root: 45, I: 0.42, bpm: [100, 100], layers: { pad: 0, bass: 0, hats: 0, kick: 0, seq: 0 }, scale: () => "phrygian",
              chords: () => [[0, 1, 6, 0], [0, 5, 1, 0]] },
    shop:   { root: 48, I: 0.22, bpm: [92, 92], layers: { pad: 0, bass: 0, seq: 0, tick: 0 }, scale: () => "dorian",
              chords: () => [[0, 3, 6, 0], [0, 6, 3, 4], [0, 4, 3, 0]] },
    rest:   { root: 45, I: 0, bpm: [56, 56], layers: { pad: 0 }, scale: () => "phrygian", chords: () => [[0, 1, 0, 0]] },
    won:    { root: 48, I: 0.35, bpm: [110, 110], layers: { pad: 0, bass: 0, hats: 0, seq: 0 }, scale: () => "lydian",
              chords: () => [[0, 4, 3, 0], [0, 5, 3, 4]] },
  };
  const target = { danger: 0, threat: 0, health: 1, depth: 0, lydia: 0, talk: 0, harmony: 1, torch: 0 };
  const FULL = { health: 1, harmony: 1 };   // (the levels whose absence means 1, not 0)
  const L = Object.assign({}, target);   // (the levels as followed: up quickly, down slowly)
  const DOWN = { danger: 10, threat: 1.5, health: 2, depth: 4, lydia: 7, talk: 2.5, harmony: 1.2 }, UP = { lydia: 2.5, talk: 0.6, harmony: 1.2 };
  const LYD_A = [[0, 7], [3, 8], [4, 7], [6, 5], [8, 1], [12, 0]], LYD_B = [[0, 12], [2, 8], [4, 7], [6, 8], [10, 5]];   // (her motif: [sixteenth, semitones])
  // the music's clock: a tick every 50 ms from a worker - a page's own timers are slowed to once a
  // second (or a minute) in a window left in the background, a worker's much less (else, if no
  // worker may be made, the page's own)
  const ticker = (() => {
    let w, fn = null, h = null;
    return {
      start(f) {
        fn = f;
        if (w === undefined) {
          try {
            w = new Worker(URL.createObjectURL(new Blob(["let h=null;onmessage=e=>{clearInterval(h);h=e.data?setInterval(()=>postMessage(0),e.data):null}"], { type: "text/javascript" })));
            w.onmessage = () => { if (fn) fn(); };
          } catch (e) { w = null; }
        }
        if (w) w.postMessage(50); else h = setInterval(() => fn && fn(), 50);
        return true;
      },
      stop() { fn = null; if (w) w.postMessage(0); if (h) clearInterval(h); h = null; },
    };
  })();
  const WOOD = [0, 0, 0, 1, 0, 0, 5, 0, 0, 0, 3, 0, 0, 5, 0, 0];   // (the wood's knocks: scale degree + 1 at a sixteenth, 0 none)
  const BUSY = new Set(["hats", "kick", "snare", "arp", "stab", "seq", "tick"]);
  const music = (() => {
    let want = null, mood = null, bus = null, timer = null, next = 0, s = 0, prog = null, chord = 0, seq = null, last = 0;
    let beats = [], lyd = false;   // (lyd: this bar in Lydia's scale - decided a bar at a time)   // (the beats scheduled lately, [AudioContext time, seconds per beat, heart]: for pulse())
    function set(m) {
      const name = m && MOODS[m] ? m : null;
      if (name === want) return;
      want = name;
      retune();
    }
    function retune() {   // (begin, end or change the music as wanted, if it may sound)
      if (!ctx || !armed) return;
      if (!want || prefs.muted || document.hidden) { if (mood) fade(); return; }
      if (mood === want && timer) return;
      fade();
      mood = want; s = 0; prog = null; seq = null;
      bus = ctx.createGain();
      const M0 = MOODS[want], at0 = ctx.currentTime;
      if (M0.murk) {   // (a mood under water: the bus through a low-pass swaying slowly - [Hz, sway Hz])
        const mk = ctx.createBiquadFilter(), l = ctx.createOscillator(), lg = ctx.createGain();
        mk.type = "lowpass"; mk.frequency.value = M0.murk[0]; mk.Q.value = 2.5; l.frequency.value = 0.05; lg.gain.value = Math.min(M0.murk[1], M0.murk[0] - 200);
        l.connect(lg); lg.connect(mk.frequency); bus.connect(mk); mk.connect(mus); l.start(at0); free(l, [l, lg, mk]); bus.murkLfo = l;
      } else bus.connect(mus);
      if (GRIT) {   // (under the music, as on a worn tape: dust ticking, the faintest hiss - no hum, no tone held)
        const at = ctx.currentTime, srcs = [];
        const loop = (buf, ft, f, q, v) => {
          const s = ctx.createBufferSource(), fl = ctx.createBiquadFilter(), g = ctx.createGain();
          s.buffer = buf; s.loop = true; fl.type = ft; fl.frequency.value = f; fl.Q.value = q; g.gain.value = v * GRIT;
          s.connect(fl); fl.connect(g); g.connect(bus); s.start(at, Math.random()); srcs.push(s); free(s, [s, fl, g]);
        };
        loop(noiseBuf, "bandpass", 5200, 0.6, 0.004);
        loop(crackleBuf, "highpass", 900, 0.7, 0.07);
        if (MOODS[want].bed === "wind") for (const [f, q, rate, depth, v] of [[600, 4, 0.06, 350, 0.035], [1400, 6, 0.09, 500, 0.018]]) {
          const ws = ctx.createBufferSource(), fl = ctx.createBiquadFilter(), g = ctx.createGain(), l = ctx.createOscillator(), lg = ctx.createGain();
          ws.buffer = noiseBuf; ws.loop = true; fl.type = "bandpass"; fl.frequency.value = f; fl.Q.value = q; g.gain.value = v;
          l.frequency.value = rate; lg.gain.value = depth; l.connect(lg); lg.connect(fl.frequency);   // (the wind's pitch swaying, never below 250 Hz)
          ws.connect(fl); fl.connect(g); g.connect(bus); ws.start(at, Math.random()); l.start(at); srcs.push(ws, l); free(ws, [ws, fl, g, l, lg]);
        }
        if (MOODS[want].bed === "lava") for (const [ft, f, sway, rate, v] of [["lowpass", 150, 60, 0.08, 0.06], ["highpass", 5200, 1500, 0.13, 0.005]]) {   // (lava: a rumble, a hiss)
          const ls = ctx.createBufferSource(), fl = ctx.createBiquadFilter(), g = ctx.createGain(), l = ctx.createOscillator(), lg = ctx.createGain();
          ls.buffer = noiseBuf; ls.loop = true; fl.type = ft; fl.frequency.value = f; fl.Q.value = ft === "lowpass" ? 3 : 0.7; g.gain.value = v; l.frequency.value = rate; lg.gain.value = sway;
          l.connect(lg); lg.connect(fl.frequency); ls.connect(fl); fl.connect(g); g.connect(bus); ls.start(at, Math.random()); l.start(at); srcs.push(ls, l); free(ls, [ls, fl, g, l, lg]);
        }
        if (MOODS[want].bed === "steam") for (const [f, rate, v] of [[3800, 0.11, 0.012], [6500, 0.07, 0.008]]) {   // (steam: a hiss swelling and falling away)
          const ss = ctx.createBufferSource(), fl = ctx.createBiquadFilter(), g = ctx.createGain(), l = ctx.createOscillator(), lg = ctx.createGain();
          ss.buffer = noiseBuf; ss.loop = true; fl.type = "highpass"; fl.frequency.value = f; g.gain.value = v; l.frequency.value = rate; lg.gain.value = v * 0.9;
          l.connect(lg); lg.connect(g.gain); ss.connect(fl); fl.connect(g); g.connect(bus); ss.start(at, Math.random()); l.start(at); srcs.push(ss, l); free(ss, [ss, fl, g, l, lg]);
        }
        bus.bed = srcs;
      }
      bus.gain.setValueAtTime(0.0001, ctx.currentTime); bus.gain.exponentialRampToValueAtTime(1, ctx.currentTime + 2);
      next = ctx.currentTime + 0.12; last = ctx.currentTime; beats = [];
      timer = ticker.start(tick);
      tick();
    }
    function fade() {
      if (timer) ticker.stop();
      timer = null;
      if (bus) { const b = bus, t = ctx.currentTime; b.gain.cancelScheduledValues(t); b.gain.setTargetAtTime(0.0001, t, 0.5); setTimeout(() => { try { for (const s of b.bed || []) s.stop(); if (b.murkLfo) b.murkLfo.stop(); b.disconnect(); } catch (e) { /* (its context closed) */ } }, 4000); }
      bus = null; mood = null; beats = [];
    }
    function stop() { if (timer) ticker.stop(); timer = null; bus = null; mood = null; beats = []; }
    function follow(dt) {
      for (const k of Object.keys(L)) {
        const up = target[k] > L[k] !== (k === "health"), tau = up ? UP[k] || 0.8 : DOWN[k];   // (health: its fall is the alarm)
        L[k] += (target[k] - L[k]) * (1 - Math.exp(-dt / tau));
      }
    }
    // (with Lydia, never quite at rest: the pad and a little bass stay under her motif)
    const intensity = (M) => M.I != null ? M.I : (1 - 0.55 * L.talk) * Math.min(1, Math.max(0.27 * L.lydia, M.floor || 0, L.danger + 0.12 * L.depth + 0.15 * L.threat));
    // (the garble: how far the talk has gone wrong, 0..1 - and the music's wet path, warp and ring
    // set to it, smoothly)
    const garbleOf = () => L.talk * (1 - L.harmony);
    function garble(now) {
      if (!talkfx) return;
      const g = garbleOf(), T = 0.12;
      talkfx.wetG.gain.setTargetAtTime(0.9 * g, now, T);
      talkfx.dryG.gain.setTargetAtTime(1 - 0.5 * g, now, T);
      talkfx.warp.gain.setTargetAtTime(0.0045 * g * GRIT, now, T);
      talkfx.ringOsc.frequency.setTargetAtTime(70 + 160 * g + 30 * Math.sin(now * 0.7), now, 0.3);
    }
    // the hero's wound, 0 (whole) .. 1 (near death), eased: it barely tells at first, more as it deepens
    const wound = (M) => M.I != null ? 0 : Math.pow(1 - Math.max(0, Math.min(1, L.health)), 1.5);
    let failed = false;
    function tick() {
      watch();
      if (!bus || !ctx || ctx.state !== "running") return;
      const now = ctx.currentTime;
      follow(Math.min(0.5, now - last)); last = now;
      const M = MOODS[mood];
      const step = (I) => 15 / (M.bpm[0] + (M.bpm[1] - M.bpm[0]) * I + 14 * wound(M));
      // (a tick come late - the page busy, or slowed in the background: the steps it missed are
      // let go, silent, the count kept - not played all at once, a pile of notes)
      if (next < now - 0.03) { const I = intensity(M); let n = 0; while (next < now && n++ < 4096) { s++; next += step(I); } }
      // (a quarter second ahead while the window is in front - the music answers the game at once;
      // further when it isn't, so a slowed clock doesn't leave gaps)
      garble(now);
      const ahead = document.hasFocus() ? 0.25 : 1.5;
      for (let n = 0; next < now + ahead && n < 96; n++) {
        const I = intensity(M), dt = step(I);
        try { sixteenth(M, next, s, I, dt); } catch (e) { lastError = String(e); if (!failed) { failed = true; console.warn("music", e); } }
        s++; next += dt;
      }
    }
    function sixteenth(M, t, s, I, dt) {
      if (s % 16 === 0) lyd = M.I == null && L.lydia > 0.5;
      const o = { dest: bus }, i16 = s % 16, bar = Math.floor(s / 16), sc = SCALES[M.scale(I, L, lyd)];
      const root = M.root - (M.I == null ? Math.round(L.depth * 3) : 0);
      const note = (deg, oct = 0) => { const n = sc.length, q = Math.floor(deg / n); return root + 12 * (q + oct) + sc[((deg % n) + n) % n]; };
      const gate = (name) => {
        const from = M.layers[name], g = from == null ? 0 : M.I != null ? 1 : Math.max(0, Math.min(1, (I - from) / 0.1));
        return BUSY.has(name) ? g * (1 - 0.7 * L.talk) : g;   // (talking: the drums, arpeggios and stabs drawn back)
      };
      const O = (x) => Object.assign(x, o);
      if (i16 === 0) {   // (a new bar: its chord; every four bars, a progression again)
        if (bar % 4 === 0 || !prog) { prog = pick(M.chords(I)); seq = null; }
        chord = prog[bar % 4];
        if (gate("pad")) {   // (a string machine: three detuned saws a note, slow in, a dark filter breathing)
          const len = dt * 16 + 0.6, c = (M.I == null ? 700 - 300 * L.depth + 900 * I : 1300);
          for (const k of M.voicing || [0, 2, 4]) syn(hz(note(chord + k)), t, len, O({ waves: M.padWaves, det: [-14, 0, 14], c0: c, cs: c * 0.4, a: dt * 6, hold: dt * 8, c1: c * 0.6, fm: [0.2, c * 0.2], res: 3, drive: 1.6, vol: 0.03 * gate("pad") }));
          if (M.I == null) syn(hz(note(0, -1)), t, len, O({ det: [-6, 6], c0: 160 + 200 * I, a: dt * 4, hold: dt * 10, drive: 2, vol: 0.05 }));
        }
        // the creep (the vaults, even at rest): every fourth bar, from far below, a growl that swells
        // on the flat second and sags down onto the root - then nothing again
        if (M.I == null && bar % 4 === 0) {
          const v = 0.075 * (1 - 0.5 * I), f0 = hz(root - 11), f1 = hz(root - 12);
          syn(f0, t + dt * 2, dt * 14, O({ det: [-10, 10], waves: ["sawtooth", "square"], to: f1, glide: dt * 11, c0: 260 + 300 * I, cs: 90, c1: 110, a: dt * 5, res: 9, drive: 3, vol: v }));
        }
        // the omen: now and then, far off, a ring-modulated chime a tritone sour, ringing on in the echo
        if (M.I == null && bar % 8 === 6) ring(hz(note(1, 2)), hz(note(1, 2)) * Math.SQRT2, t + dt * 8, 2.4, O({ vol: 0.028 }));
      }
      // Lydia's theme, as much as she is there (lam, 0..1): over the vaults' own music a plucked
      // motif - a phrase, then its answer, two bars apart, on her five notes - and a drum on the
      // bar and off the beat
      const lam = M.I == null ? L.lydia : 0;
      if (lam > 0.04) {
        const ph = bar % 4 === 1 ? LYD_A : bar % 4 === 3 ? LYD_B : null;
        for (const [at, n] of ph || []) if (at === i16) koto(hz(root + 24 + n), t, O({ vol: 0.055 * lam, len: at >= 10 ? 1.5 : 0.8 }));
        if (i16 === 0 || i16 === 11) taiko(t, (i16 === 0 ? 0.2 : 0.12) * lam, o);
      }
      // the heartbeat: lub-dub on every beat, a deep saw and its sub through a resonant filter
      // that opens as I rises. In the vaults it is there faintly even alone, and as the hero is
      // wounded it beats a little stronger (and, in tick(), a little faster) - smoothly, subtly
      // While talking it beats in any mood, and its sound is the talk's: going well, a clear, warm
      // sine (as the projector's wave); going badly, a detuned saw, wavering, its filter open and
      // ringing - garbled
      const w = wound(M), tk = L.talk, smooth = tk * L.harmony, gar = garbleOf();
      const h = Math.max(gate("heart"), M.I == null ? 0.3 + 0.35 * w : 0, tk * (0.4 + 0.25 * L.harmony));
      if (i16 % 4 === 0) { beats.push([t, dt * 4, h]); if (beats.length > 4) beats.shift(); }
      if (h && i16 % 4 < 2) {
        const lub = i16 % 4 === 0, v = (lub ? 0.24 : 0.15) * (1 + 0.6 * w) * h;
        const c0 = (160 + 1100 * I + (lub ? 120 : 0)) * (1 - 0.4 * smooth) + 2600 * gar, sp = 12 + 45 * gar;
        if (lub || I < 0.85) syn(hz(note(0, -1)) * (gar > 0.15 ? 1 + (Math.random() - 0.5) * 0.06 * gar : 1), t, lub ? 0.38 : 0.28,
          O({ waves: smooth > 0.5 ? ["sine", "triangle"] : ["sawtooth"], det: [-sp, sp], sub: 0.8, c0, c1: 60, cd: 0.2, res: 8 + 10 * gar, drive: 2.4,
              vib: gar > 0.2 ? [4 + 9 * Math.random(), 30 * gar] : undefined, vol: v * (smooth > 0.5 ? 1.3 : 1) }));
      }
      // the sequenced bass: eighths, sixteenths once hectic; its filter opening, resonance rising
      const b = gate("bass");
      if (b && (i16 % (M.bassEvery || 2) === 0 || I > 0.7 || (M.I != null && M.I > 0.4))) {
        const pat = [0, 0, 7, 0, 4, 0, 7, 3, 0, 0, 7, 0, 4, 0, 9, 7][i16];
        syn(hz(note(chord + pat, -1)), t, dt * 1.7, O({ waves: ["sawtooth", "square"], det: [-8, 8], c0: 240 + 2400 * I, c1: 120, cd: dt * 1.2, res: 4 + 10 * I, drive: 2.2, vol: 0.085 * b }));
      }
      const hh = gate("hats");
      if (hh && (i16 % 4 === 2 || (I > 0.7 && i16 % 2 === 1 && Math.random() < I))) hat(t, (i16 % 4 === 2 ? 0.05 : 0.025) * hh, i16 % 8 === 6 && I > 0.6 ? 0.09 : 0.035, o);
      if (gate("tick") && i16 % 4 === 2) hat(t, 0.015, 0.02, o);
      const k = gate("kick");
      if (k && (i16 % 8 === 0 || (I > 0.78 && i16 === 10) || (M.I != null && i16 % 4 === 0))) kick(t, 0.3 * k, o);
      const sn = gate("snare");
      if (sn && (i16 === 4 || i16 === 12 || (I > 0.88 && i16 === 15))) snare(t, (i16 === 15 ? 0.05 : 0.11) * sn, o);
      // the arpeggio: sixteenths up and down the chord, a square through a ringing filter swept
      // slowly; very tense, now and then a note doubled (a ratchet)
      const ar = gate("arp"), A = M.arp || {}, every = A.every || 1;
      if (ar && i16 % every === 0) {
        const up = [0, 2, 4, 7, 9, 11, 14, 11, 9, 7, 4, 2, 0, 2, 4, 7][i16], c = 900 + 3200 * I * (0.6 + 0.4 * Math.sin(s / 11));
        const f = hz(note(chord + up, (A.oct || 0) + (I > 0.85 ? 1 : 0))), aw = A.waves || ["square", "sawtooth"], ares = A.res || 11;
        syn(f, t, dt * 0.9 * every, O({ waves: aw, det: [-7, 7], c0: c, c1: c * 0.4, cd: dt * 0.7, res: ares, drive: 1.8, vol: 0.04 * ar }));
        if (I > 0.86 && Math.random() < 0.25) syn(f, t + dt / 2, dt * 0.45, O({ waves: aw, det: [-7, 7], c0: c, c1: c * 0.4, res: ares, drive: 1.8, vol: 0.03 * ar }));
      }
      // the wood (the Root Forest): a hollow knock - sine and triangle, struck and gone - on a
      // pattern of its own, off the beat; quieter as the danger rises (the drums take over)
      if (M.layers.wood != null && M.I == null && WOOD[i16]) {
        const n = hz(note(chord + WOOD[i16] - 1, 0));
        syn(n, t, 0.22, O({ waves: ["sine", "triangle"], c0: n * 3, c1: n * 1.2, cd: 0.12, a: 0.002, res: 3, vol: 0.045 * (1 - 0.5 * I) }));
      }
      // the glow (the Root Forest): now and then, high up, a soft swell wavering - fungus glowing
      if (M.layers.glow != null && M.I == null && i16 % 4 === 0 && Math.random() < 0.07) {
        syn(hz(note(chord + pick([0, 2, 4, 6]), 1)), t, dt * 12, O({ waves: ["sine", "triangle"], det: [-6, 6], c0: 2200, a: dt * 5, vib: [4.5, 2.5], vol: 0.022 * (1 - 0.5 * I) }));
      }
      // the lava (the Ember Hall): now and then a bubble bursting low (a sine swelling up, then
      // gone), and embers crackling (a few sharp ticks of noise)
      if (M.layers.lava != null && M.I == null) {
        if (Math.random() < 0.025) { const f0 = 55 + Math.random() * 30; syn(f0, t, 0.35, O({ waves: ["sine", "triangle"], to: f0 * 1.7, glide: 0.2, c0: 500, a: 0.08, res: 4, vol: 0.07 })); }
        if (Math.random() < 0.04) for (let i = 0; i < 3; i++) noise(t + i * 0.03 + Math.random() * 0.03, 0.01, O({ ft: "highpass", f: 3000 + Math.random() * 3000, vol: 0.04 }));
      }
      // the drip (the Drowned Halls): drops falling into the lake - a sine bubbling up in pitch
      if (M.layers.drip != null && M.I == null && Math.random() < 0.045) {
        const f0 = 500 + Math.random() * 700;
        syn(f0, t, 0.12, O({ waves: ["sine"], to: f0 * 1.9, glide: 0.06, c0: 6000, a: 0.002, vol: 0.035 * (1 - 0.5 * I) }));
      }
      // the glass (the Frost Caves): now and then, high up, an icicle's chime - a sine and its
      // ring-modulated shimmer, ringing on in the echo; fewer as the danger rises
      if (M.layers.glass != null && M.I == null && Math.random() < 0.05 + 0.04 * I) {
        const n = hz(note(chord + pick([0, 2, 4, 7, 9]), 2)), gv = 0.03 * (1 - 0.5 * I);
        syn(n, t, 1.1, O({ waves: ["sine"], c0: 9000, a: 0.002, vol: gv }));
        ring(n, n * 2.76, t, 0.7, O({ vol: gv * 0.4 }));
      }
      const st = gate("stab");
      if (st && i16 === 14 && bar % 2 === 1) for (const d of [0, 1, 4]) syn(hz(note(chord + d, 1)), t, dt * 2.5, O({ det: [-15, 15], c0: 4500, c1: 300, cd: dt * 2, res: 6, vol: 0.035 * st }));
      // a sequence (title, shop, won): a figure of sixteen steps made up for each four bars and
      // repeated, a blip on the scale near the chord, rests between
      if (gate("seq")) {
        if (!seq) seq = Array.from({ length: 16 }, (_, i) => (i % 4 === 0 || Math.random() < 0.45) ? pick([0, 2, 4, 7, 9, 4, 2]) : null);
        const d = seq[i16];
        if (d != null) blip(hz(note(chord + d, 1)), t, dt * 2.2, O({ waves: mood === "shop" ? ["triangle", "square"] : ["square"], res: mood === "shop" ? 5 : 9, vol: mood === "shop" ? 0.04 : 0.045 }));
      }
    }
    // the beat as the page's clock: the most recent beat begun (else the next), in performance.now() ms
    function pulse() {
      if (!bus || !beats.length || ctx.state !== "running") return null;
      const now = ctx.currentTime;
      let b = beats[0];
      for (const x of beats) if (x[0] <= now) b = x;
      return { at: performance.now() + (b[0] - now) * 1000, period: b[1] * 1000, heart: b[2] };
    }
    return { set, retune, pulse, stop, now: () => ({ mood, want, I: mood ? intensity(MOODS[mood]) : 0 }) };
  })();

  // ---------------------------------------------------------------- the controls (in the header)
  function controls() {
    if (ui) return;
    const head = document.querySelector("header");
    if (!head) return;
    const wrap = document.createElement("span"), btn = document.createElement("button"), range = document.createElement("input");
    wrap.className = "sound"; wrap.style.cssText = "display:flex;align-items:center;gap:4px;margin-left:auto";
    btn.setAttribute("aria-label", "sound on or off"); btn.style.minWidth = "34px";
    // (turned on again: the sound made anew as well - a sure way back, should it ever be stuck)
    btn.onclick = () => { prefs.muted = !prefs.muted; save(); arm(); setLevel(); if (!prefs.muted && ctx) rebuild("turned on again"); else music.retune(); btn.blur(); };
    range.type = "range"; range.min = 0; range.max = 100; range.title = "volume"; range.setAttribute("aria-label", "volume");
    range.style.cssText = "width:70px;min-width:0;flex:none";
    range.oninput = () => { prefs.vol = range.value / 100; save(); setLevel(); };
    range.onchange = () => { range.blur(); if (!prefs.muted && ctx) play("click"); };
    wrap.append(btn, range); head.appendChild(wrap);
    ui = { btn, range };
    setLevel();
  }

  // ---------------------------------------------------------------- each step's scene
  let before = new Set();
  // sounds: [[Key, Name, Delay?]]; moods: [[Mood]]; levels: [[Name, Value]] - what the view derives now
  function scene(sounds, moods, levels) {
    if (sounds.length || moods.length) used = true;
    if (!used) return;
    controls();
    const now = new Set();
    for (const [k, name, delay] of sounds) {
      const id = JSON.stringify(k);
      now.add(id);
      if (!before.has(id) && armed && ctx && !prefs.muted && !document.hidden) play(String(name), delay);
    }
    before = now;
    for (const n of Object.keys(target)) target[n] = FULL[n] || 0;
    for (const [n, v] of levels) if (String(n) in target && Number.isFinite(+v)) target[String(n)] = Math.max(0, Math.min(1, +v));
    if (torchG && ctx) torchG.gain.setTargetAtTime(target.torch, ctx.currentTime, 0.25);
    music.set(moods.length ? String(moods[0][0]) : null);
  }
  return { scene, pulse: music.pulse, reset: () => rebuild("asked"), play: (name, delay) => { if (armed && ctx && !prefs.muted) play(name, delay); }, names: () => Object.keys(SOUNDS),
           state: () => Object.assign({ armed, audio: ctx ? ctx.state : "none", muted: prefs.muted, vol: prefs.vol, heard: heard.slice(), voices, freed, rebuilt, lastError, healthy: ctx ? healthy() : null,
                                        levels: Object.assign({}, L) }, music.now()) };
})();
