// Engraved score for the eval editor, drawn with VexFlow (MIT) and the Bravura font (SIL OFL), the same family of
// SMuFL fonts MuseScore uses. The melody (seconds) is mapped to ticks on the case's tempo grid, snapped per beat to
// sixteenths or, where the timing is clearly triplet, to eighth-note triplets, then spelled bar by bar.
const PPQ = 480;
const BAR = 4 * PPQ;
const SEL = '#e8860c';
const SHARP = ['c', 'c#', 'd', 'd#', 'e', 'f', 'f#', 'g', 'g#', 'a', 'a#', 'b'];
const FLAT = ['c', 'db', 'd', 'eb', 'e', 'f', 'gb', 'g', 'ab', 'a', 'bb', 'b'];
const SHARP_ORDER = ['f', 'c', 'g', 'd', 'a', 'e', 'b'];
const FLAT_ORDER = ['b', 'e', 'a', 'd', 'g', 'c', 'f'];
const VALUES = [ // ticks, VexFlow duration, dots
  [1920, 'w', 0], [1440, 'h', 1], [960, 'h', 0], [720, 'q', 1], [480, 'q', 0], [360, '8', 1], [240, '8', 0], [180, '16', 1], [120, '16', 0], [60, '32', 0],
];

let fontsReady = null;
function fonts() {
  const VF = window.VexFlow;
  if (!fontsReady) fontsReady = (VF.loadFonts ? VF.loadFonts('Bravura', 'Academico') : Promise.resolve()).then(() => VF.setFonts?.('Bravura', 'Academico'));
  return fontsReady;
}

const sameHalf = (p, d) => Math.floor(p / 960) === Math.floor((p + d - 1) / 960);
const sameBeat = (p, d) => Math.floor(p / 480) === Math.floor((p + d - 1) / 480);
function fits(t, p, rest) {
  switch (t) {
    case 1920: return p === 0;
    case 1440: return !rest && p === 0;
    case 960: return p % 960 === 0;
    case 720: return !rest && p % 480 === 0 && sameHalf(p, 720);
    case 480: return p % 480 === 0 || (!rest && p % 240 === 0 && sameHalf(p, 480));
    case 360: return !rest && p % 240 === 0 && sameBeat(p, 360);
    case 240: return p % 120 === 0 && sameBeat(p, 240);
    case 180: return !rest && p % 60 === 0 && sameBeat(p, 180);
    default: return true;
  }
}

/** Notes in seconds -> [{on, off, pitch, id}] in ticks (0 = beat 1 of the first bar), plus the set of triplet beats. */
function toTicks(notes, timing, data) {
  const raw = notes.map((n) => ({ on: timing.tickAt(n.start), off: timing.tickAt(n.end), pitch: n.pitch, id: n.id })).sort((a, b) => a.on - b.on);
  const forced = new Set();
  for (const r of data.tripletRanges ?? data.sentences.flatMap((s) => s.tripletRanges ?? [])) {
    for (let b = Math.floor(timing.tickAt(r.start) / PPQ); b < Math.ceil(timing.tickAt(r.end) / PPQ); b++) forced.add(b);
  }
  const byBeat = new Map();
  for (const n of raw) for (const x of [n.on, n.off]) {
    const b = Math.floor(x / PPQ + 1e-6);
    if (!byBeat.has(b)) byBeat.set(b, []);
    byBeat.get(b).push(x - b * PPQ);
  }
  const triplet = new Set(forced);
  for (const [b, xs] of byBeat) {
    const err = (g) => xs.reduce((s, x) => s + Math.abs(x - Math.round(x / g) * g), 0);
    const off16 = xs.some((x) => Math.abs(x - Math.round(x / 120) * 120) > 35);
    if (data.grid === 'triplet' || (off16 && err(160) + 20 < err(120))) triplet.add(b);
  }
  const snap = (x) => {
    const b = Math.floor(x / PPQ + 1e-6);
    const g = triplet.has(b) ? 160 : 120;
    return b * PPQ + Math.round((x - b * PPQ) / g) * g;
  };
  const out = [];
  for (const n of raw) {
    const on = snap(n.on);
    let off = snap(n.off);
    if (off <= on) off = on + (triplet.has(Math.floor(on / PPQ)) ? 160 : 120);
    const prev = out[out.length - 1];
    if (prev && prev.off > on) { if (prev.on >= on) out.pop(); else prev.off = on; }
    out.push({ on, off, pitch: n.pitch, id: n.id });
  }
  return { events: out, triplet };
}

/** One bar's notes and rests as notated pieces (with tie and tuplet bookkeeping). */
function spellBar(events, b0, b1, triplet, virtualStart) {
  const pieces = [];
  let cur = b0;
  const emit = (s, e, ev) => {
    let p = s;
    while (p < e - 1e-6) {
      const pos = p - virtualStart;               // position inside a full 4/4 bar (a pickup sits at its end)
      const beat = Math.floor(p / PPQ + 1e-6);
      let take = null;
      if (triplet.has(beat)) {
        const q = p - beat * PPQ;
        const beatEnd = (beat + 1) * PPQ;
        if (q === 0 && e >= beatEnd) take = [480, 'q', 0, false];
        else if ((q === 0 || q === 160) && e - p >= 320 && q + 320 <= 480) take = [320, 'q', 0, true];
        else take = [Math.min(160, e - p), '8', 0, true];
      } else {
        for (const [t, d, dots] of VALUES) {
          if (t > e - p + 1e-6 || !fits(t, pos, !ev)) continue;
          let crossesTriplet = false;
          for (let b = beat + 1; b * PPQ < p + t; b++) if (triplet.has(b)) crossesTriplet = true;
          if (crossesTriplet) continue;
          take = [t, d, dots, false];
          break;
        }
        if (!take) take = [e - p, '32', 0, false];
      }
      pieces.push({ start: p, ticks: take[0], dur: take[1], dots: take[2], tuplet: take[3] ? beat : null, ev });
      p += take[0];
    }
  };
  for (const ev of events) {
    if (ev.off <= b0 || ev.on >= b1) continue;
    const s = Math.max(ev.on, b0), e = Math.min(ev.off, b1);
    if (s > cur) emit(cur, s, null);
    emit(s, e, ev);
    cur = e;
  }
  if (cur < b1) emit(cur, b1, null);
  return pieces;
}

function keyInfo(key) {
  const tonic = key.tonic.replace('♯', '#').replace('♭', 'b');
  const sf = key.sf ?? 0;
  const acc = {};
  (sf >= 0 ? SHARP_ORDER.slice(0, sf) : FLAT_ORDER.slice(0, -sf)).forEach((l) => { acc[l] = sf >= 0 ? '#' : 'b'; });
  return { name: tonic + (key.mode === 'minor' ? 'm' : ''), flats: sf < 0, acc, sf };
}

export function renderScore(el, opts) {
  const VF = window.VexFlow;
  if (!VF) { el.textContent = 'The score engraver (VexFlow) did not load.'; return null; }
  let api = { cursor() {} };
  fonts().then(() => { Object.assign(api, draw(el, opts, VF)); });
  return api;
}

function draw(el, { data, timing, notes, selected, onSelect }, VF) {
  const { events, triplet } = toTicks(notes, timing, data);
  const key = keyInfo(data.key);
  const firstBar = data.firstBar ?? 1;
  const startTick = Math.min(timing.tickAt(data.start), events[0]?.on ?? 0);
  const endTick = Math.max(timing.tickAt(data.end), events.at(-1)?.off ?? 0);
  const bars = [];
  const firstIdx = Math.floor(startTick / BAR + 1e-6);
  const lastIdx = Math.ceil(endTick / BAR - 1e-6) - 1;
  for (let b = firstIdx; b <= lastIdx; b++) {
    let b0 = b * BAR;
    const pickup = b < 0 && b === firstIdx;
    if (pickup) b0 = Math.max(b0, Math.floor(startTick / 120) * 120);
    if (pickup && b0 >= 0) continue;
    const pieces = spellBar(events, b0, (b + 1) * BAR, triplet, b * BAR);
    if (pickup && pieces.every((p) => !p.ev)) continue;       // an empty pickup bar is not shown
    bars.push({ index: b, b0, b1: (b + 1) * BAR, pieces, pickup, number: b >= 0 ? b + firstBar : null });
  }
  // layout: natural widths, packed into systems, then stretched to the page width
  const W = Math.max(480, el.clientWidth - 8);
  const head = 62 + 11 * Math.abs(key.sf);
  const natural = (bar) => 36 + bar.pieces.reduce((s, p) => s + ({ w: 44, h: 38, q: 30, 8: 25, 16: 22, 32: 20 }[p.dur] ?? 24) + (p.dots ? 6 : 0), 0);
  const systems = [];
  let line = [], used = 0;
  for (const bar of bars) {
    const extra = (line.length ? 0 : head) + (!systems.length && !line.length ? 28 : 0);
    const w = natural(bar) + extra;
    if (line.length && (used + w > W || line.length >= 4)) { systems.push(line); line = []; used = 0; }
    line.push({ bar, w: natural(bar) + (line.length ? 0 : head) + (!systems.length && !line.length ? 28 : 0) });
    used += line.at(-1).w;
  }
  if (line.length) systems.push(line);
  const SYS_H = 118, TOP = 34;
  el.replaceChildren();
  el.style.position = 'relative';
  const host = document.createElement('div');
  el.append(host);
  const renderer = new VF.Renderer(host, VF.Renderer.Backends.SVG);
  renderer.resize(W, TOP + systems.length * SYS_H + 10);
  const ctx = renderer.getContext();
  const tieList = [];
  const marks = [];         // {tick, x, sys} for the play cursor
  const sentenceBars = new Map(data.sentences.map((s, i) => [Math.floor(timing.tickAt(s.barStart ?? s.start) / BAR + 1e-6), i]));
  systems.forEach((sys, si) => {
    const total = sys.reduce((s, m) => s + m.w, 0);
    const scale = si === systems.length - 1 && total < W * 0.6 ? 1 : (W - 16) / total;
    let x = 12;
    const y = TOP + si * SYS_H;
    sys.forEach((m, mi) => {
      const { bar } = m;
      const width = m.w * scale;
      const stave = new VF.Stave(x, y, width);
      if (mi === 0) { stave.addClef('treble'); stave.addKeySignature(key.name); }
      if (si === 0 && mi === 0) stave.addTimeSignature(data.meter.join('/'));
      if (bar.number && (mi === 0 || sentenceBars.has(bar.index))) stave.setMeasure(bar.number);
      stave.setContext(ctx).draw();
      if (sentenceBars.has(bar.index)) {
        ctx.save(); ctx.setFont('Arial', 11, 'bold'); ctx.setFillStyle('#2f6fd1');
        ctx.fillText('Sentence ' + (sentenceBars.get(bar.index) + 1), x + (mi === 0 ? head - 20 : 18), y + 2); ctx.restore();
      }
      // notes
      const state = { ...key.acc };
      const staveNotes = bar.pieces.map((p) => {
        let sn;
        if (p.ev) {
          const pc = p.ev.pitch % 12;
          const name = (key.flats ? FLAT : SHARP)[pc];
          const letter = name[0], acc = name.slice(1) || 'n';
          const oct = Math.floor(p.ev.pitch / 12) - 1;
          sn = new VF.StaveNote({ keys: [name + '/' + oct], duration: p.dur, dots: p.dots, autoStem: true });
          const slot = letter + oct;
          const current = state[slot] ?? state[letter] ?? 'n';
          if (current !== acc) { sn.addModifier(new VF.Accidental(acc), 0); state[slot] = acc; }
          if (selected.has(p.ev.id)) sn.setStyle({ fillStyle: SEL, strokeStyle: SEL });
        } else {
          sn = new VF.StaveNote({ keys: ['b/4'], duration: p.dur + 'r', dots: p.dots });
          sn.setStyle({ fillStyle: '#3a404a', strokeStyle: '#3a404a' });
        }
        if (p.dots) VF.Dot.buildAndAttach([sn], { all: true });
        p.sn = sn;
        return sn;
      });
      // tuplets (per triplet beat, before formatting: they change the notes' ticks)
      const tuplets = [];
      const byBeat = new Map();
      bar.pieces.forEach((p) => { if (p.tuplet != null) { if (!byBeat.has(p.tuplet)) byBeat.set(p.tuplet, []); byBeat.get(p.tuplet).push(p.sn); } });
      for (const group of byBeat.values()) tuplets.push(new VF.Tuplet(group, { numNotes: 3, notesOccupied: 2, num_notes: 3, notes_occupied: 2, ratioed: false }));
      // beams: consecutive eighths and shorter inside one beat
      const beams = [];
      let group = [], groupBeat = null;
      const flush = () => { if (group.length > 1) beams.push(new VF.Beam(group, true)); group = []; };
      for (const p of bar.pieces) {
        const beat = Math.floor(p.start / PPQ + 1e-6);
        const beamable = p.ev && p.ticks <= 360 && p.dur !== 'q';
        if (!beamable || beat !== groupBeat) flush();
        if (beamable) { group.push(p.sn); groupBeat = beat; } else groupBeat = null;
      }
      flush();
      const voice = new VF.Voice({ numBeats: Math.max(1, Math.round((bar.b1 - bar.b0) / 120)), beatValue: 16 }).setMode(VF.Voice.Mode.SOFT);
      voice.addTickables(staveNotes);
      new VF.Formatter().joinVoices([voice]).format([voice], Math.max(20, width - (stave.getNoteStartX() - x) - 14));
      voice.draw(ctx, stave);
      beams.forEach((b) => b.setContext(ctx).draw());
      tuplets.forEach((t) => t.setContext(ctx).draw());
      for (const p of bar.pieces) {
        marks.push({ tick: p.start, x: p.sn.getAbsoluteX() + 6, sys: si });
        if (p.ev) tieList.push({ p, sys: si });
        if (p.ev && onSelect) {
          const node = p.sn.getSVGElement?.();
          if (node) { node.style.cursor = 'pointer'; node.addEventListener('mousedown', (e) => { e.preventDefault(); onSelect(p.ev.id, e.shiftKey); }); }
        }
      }
      marks.push({ tick: bar.b1, x: x + width - 4, sys: si });
      x += width;
    });
  });
  // ties between consecutive pieces of the same note
  for (let i = 1; i < tieList.length; i++) {
    const a = tieList[i - 1], b = tieList[i];
    if (a.p.ev !== b.p.ev) continue;
    if (a.sys === b.sys) new VF.StaveTie({ firstNote: a.p.sn, lastNote: b.p.sn, firstIndexes: [0], lastIndexes: [0] }).setContext(ctx).draw();
    else {
      new VF.StaveTie({ firstNote: a.p.sn, lastNote: null, firstIndexes: [0], lastIndexes: [0] }).setContext(ctx).draw();
      new VF.StaveTie({ firstNote: null, lastNote: b.p.sn, firstIndexes: [0], lastIndexes: [0] }).setContext(ctx).draw();
    }
  }
  const cursorEl = document.createElement('div');
  cursorEl.style.cssText = 'position:absolute;width:2px;background:#e0362c;opacity:.75;pointer-events:none;display:none';
  el.append(cursorEl);
  marks.sort((a, b) => a.tick - b.tick || a.sys - b.sys);
  return {
    cursor(t) {
      if (t == null || !marks.length) { cursorEl.style.display = 'none'; return; }
      let i = marks.findIndex((m) => m.tick > t);
      if (i <= 0) { cursorEl.style.display = 'none'; return; }
      const a = marks[i - 1], b = marks[i];
      const x = a.sys === b.sys ? a.x + (b.x - a.x) * (t - a.tick) / Math.max(1, b.tick - a.tick) : a.x;
      cursorEl.style.display = 'block';
      cursorEl.style.left = x + 'px';
      cursorEl.style.top = (TOP + a.sys * SYS_H - 8) + 'px';
      cursorEl.style.height = '70px';
    },
  };
}
