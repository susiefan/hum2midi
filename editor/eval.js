// hum2midi editor: the recording's waveform on top, an editable piano roll under it (Logic-style editing), and an
// engraved score (VexFlow) below. Every edit autosaves as the songwriter's corrected melody for that sentence
// (POST /api/eval), and "Save MIDI" writes the melody to the song's midi/ folder.
import { writeMidiTracks } from './midi.js';
import { createTempoGrid } from './tempo_grid.js';
import { renderScore } from './notation.js';

const $ = (id) => document.getElementById(id);
const query = new URLSearchParams(location.search);
const project = query.get('project');
if (!project) location.href = '/';
const PQ = 'project=' + encodeURIComponent(project);
const NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const BLACK = new Set([1, 3, 6, 8, 10]);
const pname = (p) => NAMES[p % 12] + (Math.floor(p / 12) - 1);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const r5 = (v) => Math.round(v * 1e5) / 1e5;
const KW = 64;            // keyboard / lane-label column
const ROW = 15;           // piano-roll row height
const ROWS = 26;          // visible rows
const LEAD = 0.6;         // seconds shown before the first sentence

const S = {
  data: null, timing: null, buffer: null, peaks: null, peakRate: 200,
  notes: [], sel: new Set(), nextId: 1, undo: [], redo: [], clip: null,
  pps: 110, top: 76, tool: 'pointer', playhead: 0, cycle: { on: false, a: 0, b: 0 },
  metro: true, countIn: false, play: null, focus: 0, feedback: {}, savedSig: {}, revision: {},
  saveTimer: 0, saving: false, drag: null, hover: null, lastLen: 120,
};

// ------------------------------------------------------------------ time mapping
const t0 = () => S.data.start - LEAD;
const t1 = () => S.data.end + 0.8;
const view = () => ({ w: $('tl').clientWidth, left: $('tl').scrollLeft });
const xOf = (t) => KW + (t - t0()) * S.pps - $('tl').scrollLeft;
const tOf = (x) => t0() + (x - KW + $('tl').scrollLeft) / S.pps;
const tick = (t) => S.timing.tickAt(t);
const time = (k) => S.timing.timeAt(k);
const BAR = () => S.timing.beatTicks * S.data.meter[0];
const snapStep = () => Number($('snap').value);
function snapTick(k, mode = 'round') {
  const g = snapStep();
  if (!g) return k;
  return Math[mode](k / g) * g;
}
const snapT = (t, mode) => time(snapTick(tick(t), mode));
const firstBar = () => S.data.firstBar ?? 1;
function posText(t) {
  const k = Math.round(tick(t));
  const bar = Math.floor(k / BAR());
  const w = k - bar * BAR();
  const beat = Math.floor(w / S.timing.beatTicks);
  const six = Math.floor((w % S.timing.beatTicks) / 120);
  const rest = w % 120;
  return (bar + firstBar()) + ' ' + (beat + 1) + ' ' + (six + 1) + (rest ? ' ' + rest : '');
}
function parsePos(text) {
  const m = text.trim().split(/[\s.:]+/).map(Number);
  if (m.length < 1 || m.some((v) => !Number.isFinite(v))) return null;
  const [bar, beat = 1, six = 1] = m;
  return time((bar - firstBar()) * BAR() + (beat - 1) * S.timing.beatTicks + (six - 1) * 120);
}

// ------------------------------------------------------------------ sentences and voice spans
const sentenceAt = (t) => S.data.sentences.findIndex((s) => t >= s.start - 1e-6 && t < s.end - 1e-6);
function spans(line) {          // score time -> recording time (a sentence may be cut from elsewhere in the memo)
  const anchors = [{ start: line.start, sourceStart: line.sourceStart ?? line.start }, ...(line.sourceCuts ?? [])];
  const srcEnd = line.sourceEnd ?? Infinity;
  return anchors.map((a, i) => {
    const offset = a.sourceStart - a.start;
    return { start: a.start, end: Math.min(anchors[i + 1]?.start ?? line.end, srcEnd - offset), offset };
  });
}
function sourceOf(t) {
  for (const line of S.data.sentences) for (const sp of spans(line)) if (t >= sp.start && t < sp.end) return t + sp.offset;
  return null;
}

// ------------------------------------------------------------------ notes, undo, monophony
const byStart = (a, b) => a.start - b.start || a.end - b.end;
const snapshot = () => JSON.stringify(S.notes);
function pushUndo() { S.undo.push(snapshot()); if (S.undo.length > 200) S.undo.shift(); S.redo = []; }
function restore(json) { S.notes = JSON.parse(json); S.sel = new Set([...S.sel].filter((id) => S.notes.some((n) => n.id === id))); commit(false); }
function mk(start, end, pitch) { return { id: S.nextId++, start: r5(start), end: r5(end), pitch }; }
function monophonic(prefer = S.sel) {
  // A melody has one note at a time: an overlapped note is shortened to the next attack; a note covered from its start
  // by a moved/new note is replaced (the edited note wins).
  S.notes.sort(byStart);
  const out = [];
  for (const n of S.notes) {
    const prev = out[out.length - 1];
    if (prev && prev.end > n.start + 1e-6) {
      if (n.start - prev.start < 0.012) {
        if (prefer.has(n.id) || !prefer.has(prev.id)) out.pop(); else continue;
      } else prev.end = n.start;
    }
    out.push(n);
  }
  S.notes = out;
}
function sig(i) {
  const s = S.data.sentences[i];
  return JSON.stringify(S.notes.filter((n) => n.start >= s.start - 1e-6 && n.start < s.end - 1e-6)
    .map((n) => [r5(n.start), r5(Math.min(n.end, s.end)), n.pitch]));
}
function commit(undoable = true, { replay = true } = {}) {
  monophonic();
  draw();
  scheduleScore();
  updateEvent();
  renderSentences();
  if (S.data.sentences.some((s, i) => sig(i) !== S.savedSig[s.id])) scheduleSave();
  if (replay && S.play) startPlay(currentTime());
}

// ------------------------------------------------------------------ drawing
const C = { grid: '#e6e9ee', beat: '#d3d8e0', bar: '#8f99a8', black: '#f0f2f5', white: '#ffffff', note: '#2f6fd1', noteEdge: '#1d4f9e',
  sel: '#f0941f', selEdge: '#b86608', ghost: '#7d8794', gap: 'rgba(120,130,145,.10)', focus: 'rgba(47,111,209,.05)', play: '#e0362c', cycle: 'rgba(240,180,41,.35)' };
function fit(canvas, h) {
  const w = $('tl').clientWidth;
  const dpr = Math.min(2, devicePixelRatio || 1);
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    canvas.style.width = w + 'px'; canvas.style.height = h + 'px';
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  return { ctx, w, h };
}
function beatLines(w, cb) {
  const bt = S.timing.beatTicks;
  let k = Math.floor(tick(tOf(KW)) / bt) - 1;
  for (let guard = 0; guard < 4000; guard++, k++) {
    const t = time(k * bt);
    const x = xOf(t);
    if (x > w + 2) break;
    if (x >= KW - 1) cb(x, k, t);
  }
}
function subLines(w, cb) {
  const g = snapStep();
  if (!g || g * S.pps * 60 / S.data.bpm / 480 < 5) return;
  let k = Math.floor(tick(tOf(KW)) / g);
  for (let guard = 0; guard < 8000; guard++, k++) {
    const x = xOf(time(k * g));
    if (x > w) break;
    if (x >= KW) cb(x);
  }
}
function drawRuler() {
  const { ctx, w, h } = fit($('ruler'), 44);
  ctx.fillStyle = '#f7f8fa'; ctx.fillRect(0, 0, w, h);
  // sentence band
  S.data.sentences.forEach((s, i) => {
    const a = Math.max(KW, xOf(s.start)), b = Math.min(w, xOf(s.end));
    if (b <= a) return;
    ctx.fillStyle = i === S.focus ? '#dbe7fb' : '#e9edf3';
    ctx.fillRect(a, 24, b - a - 1, 19);
    ctx.fillStyle = i === S.focus ? '#1d4f9e' : '#566070';
    ctx.font = '600 11px -apple-system, sans-serif';
    ctx.fillText('Sentence ' + (i + 1) + (S.revision[s.id] ? ' ✓' : ''), a + 6, 37);
  });
  if (S.cycle.b > S.cycle.a) {
    const a = xOf(S.cycle.a), b = xOf(S.cycle.b);
    ctx.fillStyle = S.cycle.on ? C.cycle : 'rgba(150,150,150,.18)';
    ctx.fillRect(Math.max(KW, a), 0, b - Math.max(KW, a), 22);
  }
  ctx.font = '11px -apple-system, sans-serif';
  beatLines(w, (x, k) => {
    const bar = k % S.data.meter[0] === 0;
    ctx.strokeStyle = bar ? '#6b7482' : '#b9c0cb';
    ctx.beginPath(); ctx.moveTo(x + .5, bar ? 2 : 14); ctx.lineTo(x + .5, 22); ctx.stroke();
    if (bar) { ctx.fillStyle = '#2b3240'; ctx.fillText(String(k / S.data.meter[0] + firstBar()), x + 4, 12); }
  });
  ctx.fillStyle = '#f7f8fa'; ctx.fillRect(0, 0, KW, h);
  ctx.fillStyle = '#6b7482'; ctx.font = '600 10px -apple-system, sans-serif';
  ctx.fillText('BAR', 8, 14); ctx.fillText('SENTENCE', 8, 37);
  ctx.strokeStyle = C.beat; ctx.beginPath(); ctx.moveTo(0, h - .5); ctx.lineTo(w, h - .5); ctx.stroke();
  playLine(ctx, h);
}
function drawWave() {
  const { ctx, w, h } = fit($('wave'), 84);
  ctx.fillStyle = '#fbfcfd'; ctx.fillRect(0, 0, w, h);
  beatLines(w, (x, k) => {
    ctx.strokeStyle = k % S.data.meter[0] === 0 ? '#c4cad3' : '#eceff3';
    ctx.beginPath(); ctx.moveTo(x + .5, 0); ctx.lineTo(x + .5, h); ctx.stroke();
  });
  if (S.peaks) {
    const mid = h / 2;
    ctx.fillStyle = '#5b8fd9';
    for (let x = KW; x < w; x++) {
      const ta = tOf(x), tb = tOf(x + 1);
      const sa = sourceOf(ta);
      if (sa == null) continue;
      const i0 = Math.floor(sa * S.peakRate), i1 = Math.max(i0 + 1, Math.floor((sa + tb - ta) * S.peakRate));
      let m = 0;
      for (let i = i0; i < i1 && i < S.peaks.length; i++) m = Math.max(m, S.peaks[i]);
      const y = m * (mid - 4);
      ctx.fillRect(x, mid - y, 1, Math.max(1, 2 * y));
    }
  } else {
    ctx.fillStyle = '#8a94a3'; ctx.font = '12px -apple-system, sans-serif'; ctx.fillText('Loading the recording…', KW + 10, h / 2);
  }
  ctx.fillStyle = '#f7f8fa'; ctx.fillRect(0, 0, KW, h);
  ctx.fillStyle = '#6b7482'; ctx.font = '600 10px -apple-system, sans-serif'; ctx.fillText('VOICE', 8, h / 2 + 3);
  ctx.strokeStyle = C.beat; ctx.beginPath(); ctx.moveTo(0, h - .5); ctx.lineTo(w, h - .5); ctx.stroke();
  playLine(ctx, h);
}
const yOf = (p) => (S.top - p) * ROW;
const pOf = (y) => S.top - Math.floor(y / ROW);
function drawRoll() {
  const { ctx, w, h } = fit($('roll'), ROWS * ROW);
  for (let p = S.top; p > S.top - ROWS; p--) {
    ctx.fillStyle = BLACK.has(p % 12) ? C.black : C.white;
    ctx.fillRect(KW, yOf(p), w - KW, ROW);
    ctx.strokeStyle = p % 12 === 0 ? '#d4d9e1' : '#eef0f3';
    ctx.beginPath(); ctx.moveTo(KW, yOf(p) + ROW - .5); ctx.lineTo(w, yOf(p) + ROW - .5); ctx.stroke();
  }
  // outside the sentences / focused sentence
  const xa = xOf(S.data.sentences[0].start), xb = xOf(S.data.sentences.at(-1).end);
  ctx.fillStyle = C.gap; ctx.fillRect(KW, 0, Math.max(0, xa - KW), h); ctx.fillRect(Math.max(KW, xb), 0, w, h);
  const f = S.data.sentences[S.focus];
  ctx.fillStyle = C.focus; ctx.fillRect(Math.max(KW, xOf(f.start)), 0, xOf(f.end) - Math.max(KW, xOf(f.start)), h);
  ctx.strokeStyle = C.grid; subLines(w, (x) => { ctx.beginPath(); ctx.moveTo(x + .5, 0); ctx.lineTo(x + .5, h); ctx.stroke(); });
  beatLines(w, (x, k) => {
    const bar = k % S.data.meter[0] === 0;
    ctx.strokeStyle = bar ? C.bar : C.beat; ctx.lineWidth = bar ? 1 : 1;
    ctx.beginPath(); ctx.moveTo(x + .5, 0); ctx.lineTo(x + .5, h); ctx.stroke();
  });
  // sentence boundaries
  ctx.strokeStyle = '#2f6fd1'; ctx.setLineDash([4, 3]);
  for (const s of S.data.sentences) for (const t of [s.start]) { const x = xOf(t); if (x > KW) { ctx.beginPath(); ctx.moveTo(x + .5, 0); ctx.lineTo(x + .5, h); ctx.stroke(); } }
  ctx.setLineDash([]);
  if ($('ghost').checked) {
    ctx.strokeStyle = C.ghost; ctx.setLineDash([3, 2]);
    for (const s of S.data.sentences) for (const n of s.prediction) {
      const x = xOf(n.start), x2 = xOf(n.end), y = yOf(n.pitch);
      if (x2 < KW || x > w) continue;
      ctx.strokeRect(x + .5, y + 1.5, Math.max(2, x2 - x - 1), ROW - 3);
    }
    ctx.setLineDash([]);
  }
  ctx.font = '600 10px -apple-system, sans-serif';
  for (const n of S.notes) {
    const x = xOf(n.start), x2 = xOf(n.end), y = yOf(n.pitch);
    if (x2 < KW || x > w || y < -ROW || y > h) continue;
    const on = S.sel.has(n.id);
    ctx.fillStyle = on ? C.sel : C.note; ctx.strokeStyle = on ? C.selEdge : C.noteEdge;
    roundRect(ctx, x + .5, y + 1.5, Math.max(3, x2 - x - 1), ROW - 3, 3);
    ctx.fill(); ctx.stroke();
    if (x2 - x > 26) { ctx.fillStyle = '#fff'; ctx.fillText(pname(n.pitch), x + 4, y + ROW - 4); }
  }
  if (S.drag?.kind === 'marquee') {
    const d = S.drag;
    ctx.fillStyle = 'rgba(47,111,209,.12)'; ctx.strokeStyle = '#2f6fd1';
    ctx.fillRect(d.x0, d.y0, d.x - d.x0, d.y - d.y0); ctx.strokeRect(d.x0 + .5, d.y0 + .5, d.x - d.x0, d.y - d.y0);
  }
  drawKeys(ctx, h);
  playLine(ctx, h);
}
function drawKeys(ctx, h) {
  ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, KW, h);
  for (let p = S.top; p > S.top - ROWS; p--) {
    const y = yOf(p);
    if (BLACK.has(p % 12)) {
      ctx.fillStyle = '#1f2329'; ctx.fillRect(0, y + 1, KW * .6, ROW - 2);
    } else {
      ctx.strokeStyle = '#d0d5dc'; ctx.beginPath(); ctx.moveTo(0, y + ROW - .5); ctx.lineTo(KW, y + ROW - .5); ctx.stroke();
      if (p % 12 === 0 || S.hover === p) { ctx.fillStyle = '#4a5260'; ctx.font = '10px -apple-system, sans-serif'; ctx.fillText(pname(p), KW - 26, y + ROW - 4); }
    }
    if (S.hover === p) { ctx.fillStyle = 'rgba(47,111,209,.25)'; ctx.fillRect(0, y, KW, ROW); }
  }
  ctx.strokeStyle = '#aab2bf'; ctx.beginPath(); ctx.moveTo(KW - .5, 0); ctx.lineTo(KW - .5, h); ctx.stroke();
}
function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
}
function playLine(ctx, h) {
  const x = xOf(S.playhead);
  if (x < KW || x > $('tl').clientWidth) return;
  ctx.strokeStyle = C.play; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); ctx.lineWidth = 1;
}
let raf = 0;
function draw() {
  if (raf) return;
  raf = requestAnimationFrame(() => {
    raf = 0;
    $('tlInner').style.width = Math.ceil(KW + (t1() - t0()) * S.pps) + 'px';
    $('tlView').style.width = $('tl').clientWidth + 'px';
    drawRuler();
    if (!S.data.separateSource) drawWave();
    drawRoll(); lcd();
  });
}
function lcd() {
  const t = S.playhead;
  $('posBars').textContent = posText(t);
  const s = Math.max(0, t);
  $('posTime').textContent = Math.floor(s / 60) + ':' + (s % 60).toFixed(2).padStart(5, '0');
}

// ------------------------------------------------------------------ score
let scoreQueued = 0;
let scoreApi = null;
function scheduleScore() {
  clearTimeout(scoreQueued);
  scoreQueued = setTimeout(() => {
    try {
      scoreApi = renderScore($('score'), { data: S.data, timing: S.timing, notes: S.notes, selected: S.sel,
        onSelect: (id, add) => { selectIds([id], add); const n = S.notes.find((q) => q.id === id); if (n) { audition(n.pitch); reveal(n.start); } } });
    } catch (err) {
      console.error(err);
      $('score').textContent = 'The score could not be drawn: ' + err.message;
    }
  }, 40);
}

// ------------------------------------------------------------------ selection and event display
function selectIds(ids, add = false) {
  if (!add) S.sel = new Set();
  for (const id of ids) { if (add && S.sel.has(id) && ids.length === 1) S.sel.delete(id); else S.sel.add(id); }
  const first = S.notes.find((n) => S.sel.has(n.id));
  if (first) setFocus(sentenceAt(first.start));
  draw(); scheduleScore(); updateEvent();
}
const selected = () => S.notes.filter((n) => S.sel.has(n.id)).sort(byStart);
function updateEvent() {
  const sel = selected();
  $('eventHint').hidden = sel.length > 0;
  $('eventFields').hidden = sel.length === 0;
  if (!sel.length) return;
  const n = sel[0];
  const active = document.activeElement;
  if (active !== $('evPitch')) $('evPitch').value = pname(n.pitch);
  if (active !== $('evPos')) $('evPos').value = posText(n.start);
  if (active !== $('evLen')) $('evLen').value = ((tick(n.end) - tick(n.start)) / 120).toFixed(2).replace(/\.?0+$/, '');
  $('evCount').textContent = sel.length > 1 ? sel.length + ' notes selected (fields edit the first)' : '';
}
function parsePitch(text) {
  const m = /^([A-Ga-g])([#♯b♭]?)(-?\d)$/.exec(text.trim());
  if (/^\d{1,3}$/.test(text.trim())) return Number(text);
  if (!m) return null;
  return (Number(m[3]) + 1) * 12 + NAMES.indexOf(m[1].toUpperCase()) + ({ '#': 1, '♯': 1, b: -1, '♭': -1 }[m[2]] ?? 0);
}
for (const [id, apply] of [
  ['evPitch', (n, v) => { const p = parsePitch(v); if (p == null) return false; n.pitch = clamp(p, 21, 108); return true; }],
  ['evPos', (n, v) => { const t = parsePos(v); if (t == null) return false; const len = tick(n.end) - tick(n.start); n.start = r5(t); n.end = r5(time(tick(t) + len)); return true; }],
  ['evLen', (n, v) => { const six = Number(v); if (!(six > 0)) return false; n.end = r5(time(tick(n.start) + six * 120)); return true; }],
]) {
  $(id).addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); e.target.blur(); }
    if (e.key === 'Escape') { e.stopPropagation(); e.target.blur(); }
  });
  $(id).addEventListener('change', (e) => {
    const n = selected()[0];
    if (!n) return;
    pushUndo();
    if (!apply(n, e.target.value)) { S.undo.pop(); msg('Use a pitch like E4, a position like "2 1 3" (bar beat sixteenth) or a length in sixteenths.', true); updateEvent(); return; }
    audition(n.pitch); commit();
  });
}

// ------------------------------------------------------------------ pointer editing on the roll
function hit(x, y) {
  const p = pOf(y);
  let best = null;
  for (const n of S.notes) {
    if (n.pitch !== p) continue;
    const a = xOf(n.start), b = xOf(n.end);
    if (x >= a - 1 && x <= b + 1) {
      const edge = Math.min(7, (b - a) / 3);
      best = { n, zone: x >= b - edge ? 'end' : x <= a + edge ? 'start' : 'body' };
    }
  }
  return best;
}
function local(e, canvas) { const r = canvas.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; }
const roll = $('roll');
roll.addEventListener('mousedown', (e) => {
  roll.focus();
  const { x, y } = local(e, roll);
  if (x < KW) { audition(pOf(y)); return; }
  const h = hit(x, y);
  const t = tOf(x);
  if (S.tool === 'eraser') { if (h) { pushUndo(); S.notes = S.notes.filter((n) => n.id !== h.n.id); S.sel.delete(h.n.id); commit(); } return; }
  if (e.detail === 2 && S.tool === 'pointer') {
    if (h) { pushUndo(); S.notes = S.notes.filter((n) => n.id !== h.n.id); S.sel.delete(h.n.id); commit(); return; }
    addNoteAt(t, pOf(y), 120, false);
    return;
  }
  if (!h && S.tool === 'pencil') { addNoteAt(t, pOf(y), S.lastLen, true, e); return; }
  if (!h) {
    if (!e.shiftKey) S.sel = new Set();
    S.drag = { kind: 'marquee', x0: x, y0: y, x, y, base: new Set(S.sel) };
    setFocus(Math.max(0, sentenceAt(t)));
    draw(); scheduleScore(); updateEvent();
    return;
  }
  if (e.shiftKey) { selectIds([h.n.id], true); return; }
  if (!S.sel.has(h.n.id)) selectIds([h.n.id]);
  audition(h.n.pitch);
  const before = snapshot();
  if (e.altKey && h.zone === 'body') {              // option-drag copies
    const copies = selected().map((n) => mk(n.start, n.end, n.pitch));
    S.notes.push(...copies);
    S.sel = new Set(copies.map((c) => c.id));
    h.n = copies.find((c) => c.pitch === h.n.pitch && Math.abs(c.start - h.n.start) < 1e-6) ?? copies[0];
  }
  S.drag = { kind: h.zone === 'body' ? 'move' : h.zone, grab: h.n, k0: tick(t), p0: pOf(y), before,
    orig: selected().map((n) => ({ n, a: tick(n.start), b: tick(n.end), p: n.pitch })), lastP: h.n.pitch };
});
function addNoteAt(t, p, len, dragResize, e) {
  const a = snapTick(tick(t), 'floor');
  pushUndo();
  const n = mk(time(a), time(a + len), clamp(p, 21, 108));
  S.notes.push(n);
  S.sel = new Set([n.id]);
  setFocus(Math.max(0, sentenceAt(n.start)));
  audition(n.pitch);
  if (dragResize) S.drag = { kind: 'end', grab: n, k0: tick(t), p0: p, before: S.undo[S.undo.length - 1], orig: [{ n, a, b: a + len, p }], created: true };
  commit();
}
window.addEventListener('mousemove', (e) => {
  const { x, y } = local(e, roll);
  const d = S.drag;
  if (!d) {
    if (e.target === roll) {
      const h = x >= KW ? hit(x, y) : null;
      roll.style.cursor = S.tool === 'pencil' ? 'crosshair' : S.tool === 'eraser' ? 'not-allowed' : h ? (h.zone === 'body' ? 'grab' : 'ew-resize') : 'default';
      const hp = pOf(y);
      if (hp !== S.hover) { S.hover = hp; draw(); }
    }
    return;
  }
  if (d.kind === 'marquee') {
    d.x = clamp(x, KW, roll.clientWidth); d.y = clamp(y, 0, roll.clientHeight);
    const [xa, xb] = [Math.min(d.x0, d.x), Math.max(d.x0, d.x)], [ya, yb] = [Math.min(d.y0, d.y), Math.max(d.y0, d.y)];
    S.sel = new Set(d.base);
    for (const n of S.notes) {
      if (xOf(n.end) >= xa && xOf(n.start) <= xb && yOf(n.pitch) + ROW >= ya && yOf(n.pitch) <= yb) S.sel.add(n.id);
    }
    draw();
    return;
  }
  if (d.kind === 'ruler') { rulerMove(e); return; }
  const free = e.metaKey || e.ctrlKey;
  const dk = tick(tOf(x)) - d.k0;
  const g = snapStep() || 1;
  if (d.kind === 'move') {
    const grab = d.orig.find((o) => o.n === d.grab) ?? d.orig[0];
    const target = free ? grab.a + dk : snapTick(grab.a + dk);
    const shift = target - grab.a;
    const dp = pOf(y) - d.p0;
    for (const o of d.orig) { o.n.start = r5(time(o.a + shift)); o.n.end = r5(time(o.b + shift)); o.n.pitch = clamp(o.p + dp, 21, 108); }
    if (d.grab.pitch !== d.lastP) { d.lastP = d.grab.pitch; audition(d.grab.pitch); }
  } else if (d.kind === 'end') {
    for (const o of d.orig) {
      const b = free ? o.b + dk : snapTick(o.b + dk);
      o.n.end = r5(time(Math.max(o.a + (free ? 15 : g), b)));
    }
  } else if (d.kind === 'start') {
    for (const o of d.orig) {
      const a = free ? o.a + dk : snapTick(o.a + dk);
      o.n.start = r5(time(Math.min(o.b - (free ? 15 : g), a)));
    }
  }
  d.moved = true;
  draw(); updateEvent();
});
window.addEventListener('mouseup', (e) => {
  const d = S.drag;
  if (!d) return;
  S.drag = null;
  if (d.kind === 'ruler') { rulerUp(e); return; }
  if (d.kind === 'marquee') {
    if (Math.abs(d.x - d.x0) < 3 && Math.abs(d.y - d.y0) < 3) { setPlayhead(tOf(d.x0)); }
    draw(); scheduleScore(); updateEvent();
    return;
  }
  if (d.kind === 'end' && d.created) S.lastLen = Math.max(30, Math.round(tick(d.grab.end) - tick(d.grab.start)));
  if (d.moved && d.before !== snapshot()) {
    if (!d.created) { S.undo.push(d.before); S.redo = []; }
    commit();
  } else draw();
});
roll.addEventListener('wheel', (e) => {
  if (e.metaKey || e.ctrlKey) { e.preventDefault(); zoomBy(e.deltaY < 0 ? 1.15 : 1 / 1.15, local(e, roll).x); return; }
  if (Math.abs(e.deltaY) > Math.abs(e.deltaX) && !e.shiftKey) {
    e.preventDefault();
    S.top = clamp(S.top + (e.deltaY < 0 ? 1 : -1) * Math.max(1, Math.round(Math.abs(e.deltaY) / 30)), 21 + ROWS, 108);
    draw();
  }
}, { passive: false });
$('tl').addEventListener('scroll', () => draw());
new ResizeObserver(() => { if (S.data) { draw(); scheduleScore(); } }).observe($('tl'));

// ruler: click = move the playhead, drag = set the cycle region
const ruler = $('ruler');
ruler.addEventListener('mousedown', (e) => {
  const { x, y } = local(e, ruler);
  if (x < KW) return;
  const t = tOf(x);
  if (y > 23) { const i = sentenceAt(t); if (i >= 0) { setFocus(i); } }
  S.drag = { kind: 'ruler', x0: x, t0: t, moved: false };
});
function rulerMove(e) {
  const d = S.drag;
  const { x } = local(e, ruler);
  if (Math.abs(x - d.x0) < 4 && !d.moved) return;
  d.moved = true;
  const bt = S.timing.beatTicks;
  const a = Math.round(tick(Math.min(d.t0, tOf(x))) / bt) * bt, b = Math.round(tick(Math.max(d.t0, tOf(x))) / bt) * bt;
  S.cycle = { on: true, a: time(a), b: time(Math.max(b, a + bt)) };
  $('cycleBtn').setAttribute('aria-pressed', 'true');
  draw();
}
function rulerUp() { /* click without drag */ }
ruler.addEventListener('click', (e) => { if (!S.dragJustCycled) { const { x } = local(e, ruler); if (x >= KW) setPlayhead(tOf(x)); } });
ruler.addEventListener('mouseup', (e) => { /* the window handler clears the drag */ });

function setPlayhead(t) {
  S.playhead = clamp(t, t0(), t1());
  if (S.play) startPlay(S.playhead);
  draw();
}
function setFocus(i) {
  if (i < 0 || i === S.focus) return;
  S.focus = i;
  renderSentences();
  const s = S.data.sentences[i];
  $('sentenceTitle').textContent = 'Sentence ' + (i + 1) + ' · ' + barsOf(s);
  $('sentenceEvidence').textContent = s.evidence ?? '';
  $('feedback').value = S.feedback[s.id] ?? '';
  draw();
}
function barsOf(s) {
  const a = Math.floor(tick(s.barStart ?? s.start) / BAR() + 1e-6) + firstBar();
  const b = Math.ceil(tick(s.end) / BAR() - 1e-6) + firstBar() - 1;
  return 'bars ' + a + '–' + Math.max(a, b);
}
function reveal(t) {
  const x = xOf(t), w = $('tl').clientWidth;
  if (x < KW + 20 || x > w - 40) $('tl').scrollLeft = Math.max(0, (t - t0()) * S.pps - (w - KW) * 0.3);
}
function zoomBy(f, anchorX = KW + ($('tl').clientWidth - KW) / 2) {
  const t = tOf(anchorX);
  S.pps = clamp(S.pps * f, 20, 900);
  $('tlInner').style.width = Math.ceil(KW + (t1() - t0()) * S.pps) + 'px';
  $('tl').scrollLeft = Math.max(0, (t - t0()) * S.pps - (anchorX - KW));
  draw();
}
function zoomFit(a = t0(), b = t1()) {
  S.pps = clamp(($('tl').clientWidth - KW - 10) / (b - a), 20, 900);
  $('tlInner').style.width = Math.ceil(KW + (t1() - t0()) * S.pps) + 'px';
  $('tl').scrollLeft = Math.max(0, (a - t0()) * S.pps);
  draw();
}
function centerPitches() {
  const ps = [...S.notes, ...S.data.sentences.flatMap((s) => s.prediction)].map((n) => n.pitch);
  if (!ps.length) return;
  const mid = Math.round((Math.min(...ps) + Math.max(...ps)) / 2);
  S.top = clamp(mid + Math.floor(ROWS / 2), 21 + ROWS, 108);
}

// ------------------------------------------------------------------ keyboard
function editKeys(e) {
  const mod = e.metaKey || e.ctrlKey;
  const k = e.key;
  const sel = selected();
  const step = snapStep() || 120;
  if (mod && k.toLowerCase() === 'z') { e.preventDefault(); const stack = e.shiftKey ? S.redo : S.undo; const other = e.shiftKey ? S.undo : S.redo; if (stack.length) { other.push(snapshot()); restore(stack.pop()); } return true; }
  if (mod && k.toLowerCase() === 'y') { e.preventDefault(); if (S.redo.length) { S.undo.push(snapshot()); restore(S.redo.pop()); } return true; }
  if (mod && k.toLowerCase() === 'a') { e.preventDefault(); selectIds(S.notes.map((n) => n.id)); return true; }
  if (mod && (k.toLowerCase() === 'c' || k.toLowerCase() === 'x')) {
    if (!sel.length) return true;
    e.preventDefault();
    const base = tick(sel[0].start);
    S.clip = sel.map((n) => ({ a: tick(n.start) - base, b: tick(n.end) - base, p: n.pitch }));
    if (k.toLowerCase() === 'x') { pushUndo(); S.notes = S.notes.filter((n) => !S.sel.has(n.id)); S.sel = new Set(); commit(); }
    msg((k.toLowerCase() === 'x' ? 'Cut ' : 'Copied ') + sel.length + ' note' + (sel.length > 1 ? 's' : '') + '. ⌘V pastes at the playhead.');
    return true;
  }
  if (mod && k.toLowerCase() === 'v') {
    if (!S.clip) return true;
    e.preventDefault(); pushUndo();
    const at = snapTick(tick(S.playhead));
    const made = S.clip.map((c) => mk(time(at + c.a), time(at + c.b), c.p));
    S.notes.push(...made); S.sel = new Set(made.map((n) => n.id)); commit(); return true;
  }
  if (mod && k.toLowerCase() === 'd') {
    if (!sel.length) return true;
    e.preventDefault(); pushUndo();
    const span = snapTick(tick(sel.at(-1).end) - tick(sel[0].start), 'ceil') || step;
    const made = sel.map((n) => mk(time(tick(n.start) + span), time(tick(n.end) + span), n.pitch));
    S.notes.push(...made); S.sel = new Set(made.map((n) => n.id)); commit(); return true;
  }
  if ((k === 'Delete' || k === 'Backspace') && sel.length) {
    e.preventDefault(); pushUndo(); S.notes = S.notes.filter((n) => !S.sel.has(n.id)); S.sel = new Set(); commit(); return true;
  }
  if ((k === 'ArrowUp' || k === 'ArrowDown') && sel.length) {
    e.preventDefault(); pushUndo();
    const dp = (k === 'ArrowUp' ? 1 : -1) * (e.shiftKey ? 12 : 1);
    for (const n of sel) n.pitch = clamp(n.pitch + dp, 21, 108);
    audition(sel[0].pitch); commit(); return true;
  }
  if ((k === 'ArrowLeft' || k === 'ArrowRight') && sel.length) {
    e.preventDefault(); pushUndo();
    const dir = k === 'ArrowRight' ? 1 : -1;
    for (const n of sel) {
      const a = tick(n.start), b = tick(n.end);
      if (e.shiftKey) n.end = r5(time(Math.max(a + step, b + dir * step)));
      else { n.start = r5(time(a + dir * step)); n.end = r5(time(b + dir * step)); }
    }
    commit(); reveal(sel[0].start); return true;
  }
  if (k === 'Tab') {
    e.preventDefault();
    const sorted = S.notes.slice().sort(byStart);
    if (!sorted.length) return true;
    const cur = sel[0] ? sorted.indexOf(sel[0]) : -1;
    const n = sorted[clamp(cur + (e.shiftKey ? -1 : 1), 0, sorted.length - 1)];
    selectIds([n.id]); audition(n.pitch); reveal(n.start); return true;
  }
  if (k === 'q' || k === 'Q') { quantize(); return true; }
  return false;
}
document.addEventListener('keydown', (e) => {
  if (!S.data || !$('setup').hidden) return;
  const tag = e.target.tagName;
  const typing = tag === 'TEXTAREA' || (tag === 'INPUT' && e.target.type !== 'checkbox' && e.target.type !== 'range') || tag === 'SELECT';
  if (typing) return;
  if (e.key === ' ') { e.preventDefault(); S.play ? stopPlay() : startPlay(S.playhead); return; }
  if (e.key === 'Enter') { e.preventDefault(); stopPlay(); startPlay(S.cycle.on ? S.cycle.a : S.data.start, true); return; }
  if (e.key === 'Home') { e.preventDefault(); setPlayhead(S.data.start); reveal(S.data.start); return; }
  if (editKeys(e)) return;
  const mod = e.metaKey || e.ctrlKey;
  if (mod && (e.key === '=' || e.key === '+')) { e.preventDefault(); zoomBy(1.3); return; }
  if (mod && e.key === '-') { e.preventDefault(); zoomBy(1 / 1.3); return; }
  if (mod) return;
  const k = e.key.toLowerCase();
  if (k === 'k') toggleMetro();
  else if (k === 'c') toggleCycle();
  else if (k === 'z') { const sel = selected(); sel.length ? zoomFit(sel[0].start - 0.5, sel.at(-1).end + 0.5) : zoomFit(); }
  else if (k === 'p') setTool('pencil');
  else if (k === 'e') setTool('eraser');
  else if (k === 'escape') { setTool('pointer'); selectIds([]); }
});

function quantize() {
  const g = snapStep();
  if (!g) { msg('Pick a snap value first.', true); return; }
  const target = selected().length ? selected() : S.notes;
  pushUndo();
  for (const n of target) {
    const a = snapTick(tick(n.start)); let b = snapTick(tick(n.end));
    if (b <= a) b = a + g;
    n.start = r5(time(a)); n.end = r5(time(b));
  }
  commit();
  msg('Quantized ' + target.length + ' note' + (target.length === 1 ? '' : 's') + ' to ' + $('snap').selectedOptions[0].text + '.');
}
function setTool(t) {
  S.tool = t;
  for (const b of document.querySelectorAll('[data-tool]')) b.setAttribute('aria-pressed', String(b.dataset.tool === t));
}
function toggleMetro() { S.metro = !S.metro; $('metroBtn').setAttribute('aria-pressed', String(S.metro)); if (S.play) startPlay(currentTime()); }
function toggleCycle() {
  if (!(S.cycle.b > S.cycle.a)) { const s = S.data.sentences[S.focus]; S.cycle = { on: false, a: s.start, b: s.end }; }
  S.cycle.on = !S.cycle.on;
  $('cycleBtn').setAttribute('aria-pressed', String(S.cycle.on));
  draw();
}

// ------------------------------------------------------------------ audio
const A = { ctx: null, master: null, voiceBus: null, midiBus: null, clickBus: null, samples: null, loading: null };
const SAMPLE_NOTES = [36, 39, 42, 45, 48, 51, 54, 57, 60, 63, 66, 69, 72, 75, 78, 81, 84, 87, 90, 93, 96];
function audio() {
  if (!A.ctx) {
    A.ctx = new AudioContext();
    A.master = A.ctx.createGain(); A.master.connect(A.ctx.destination);
    for (const [bus, id] of [['voiceBus', 'voiceVol'], ['midiBus', 'midiVol'], ['clickBus', 'clickVol']]) {
      A[bus] = A.ctx.createGain(); A[bus].gain.value = Number($(id).value); A[bus].connect(A.master);
      $(id).oninput = () => { A[bus].gain.value = Number($(id).value); };
    }
  }
  if (A.ctx.state === 'suspended') A.ctx.resume();
  return A.ctx;
}
function loadPiano() {
  if (A.loading) return A.loading;
  const ctx = audio(); const out = {};
  A.loading = Promise.all(SAMPLE_NOTES.map(async (n) => {
    const buf = await fetch('../samples/piano/' + n + '_p.wav').then((r) => r.arrayBuffer());
    out[n] = await ctx.decodeAudioData(buf);
  })).then(() => { A.samples = out; }).catch(() => { A.samples = null; });
  return A.loading;
}
function pianoNote(pitch, when, dur, bus = A.midiBus, sources, cents = 0) {
  const ctx = audio();
  const env = ctx.createGain(); env.connect(bus);
  pitch += cents / 100;                 // follow the singer's tuning in this sentence (they drift; the notes don't)
  if (A.samples) {
    const base = SAMPLE_NOTES.reduce((a, b) => (Math.abs(b - pitch) < Math.abs(a - pitch) ? b : a));
    const src = ctx.createBufferSource(); src.buffer = A.samples[base];
    src.playbackRate.value = 2 ** ((pitch - base) / 12);
    env.gain.setValueAtTime(0.85, when); env.gain.setTargetAtTime(0, when + dur, 0.08);
    src.connect(env); src.start(when); src.stop(when + dur + 0.6); sources?.push(src);
  } else {
    const osc = ctx.createOscillator(); osc.type = 'triangle'; osc.frequency.value = 440 * 2 ** ((pitch - 69) / 12);
    env.gain.setValueAtTime(0, when); env.gain.linearRampToValueAtTime(0.3, when + 0.01); env.gain.setTargetAtTime(0, when + dur, 0.05);
    osc.connect(env); osc.start(when); osc.stop(when + dur + 0.3); sources?.push(osc);
  }
}
function audition(pitch) { loadPiano(); pianoNote(pitch, audio().currentTime + 0.01, 0.28); }
function click(when, accent, sources) {
  const ctx = audio();
  const o = ctx.createOscillator(), g = ctx.createGain();
  o.frequency.value = accent ? 1760 : 1180;
  g.gain.setValueAtTime(accent ? 0.5 : 0.28, when); g.gain.exponentialRampToValueAtTime(0.0004, when + 0.05);
  o.connect(g).connect(A.clickBus); o.start(when); o.stop(when + 0.06); sources.push(o);
}
function currentTime() { return S.play ? S.play.from + (audio().currentTime - S.play.at) : S.playhead; }
async function startPlay(from, fromEnter = false) {
  stopPlay(false);
  const ctx = audio();
  await loadPiano();
  const end = S.cycle.on ? S.cycle.b : S.data.end;
  if (S.cycle.on && (from < S.cycle.a - 1e-3 || from >= S.cycle.b)) from = S.cycle.a;
  if (from >= end - 0.05) from = S.data.start;
  const sources = [];
  const bt = S.timing.beatTicks;
  let lead = 0.08;
  if (S.countIn && (fromEnter || from <= S.data.start + 0.01)) {
    const beat = 60 / S.data.bpm;
    const n = S.data.meter[0];
    for (let i = 0; i < n; i++) click(ctx.currentTime + lead + i * beat, i === 0, sources);
    lead += n * beat;
  }
  const at = ctx.currentTime + lead;
  // voice
  if (S.buffer) for (const line of S.data.sentences) for (const sp of spans(line)) {
    const a = Math.max(from, sp.start), b = Math.min(end, sp.end);
    if (b <= a) continue;
    const src = ctx.createBufferSource(); src.buffer = S.buffer;
    src.connect(A.voiceBus); src.start(at + a - from, a + sp.offset, b - a); sources.push(src);
  }
  if (S.buffer && from < S.data.sentences[0].start) {       // lead-in audio before the first sentence
    const b = Math.min(end, S.data.sentences[0].start);
    const src = ctx.createBufferSource(); src.buffer = S.buffer;
    src.connect(A.voiceBus); src.start(at, Math.max(0, from), b - from); sources.push(src);
  }
  for (const n of S.notes) {
    if (n.end <= from || n.start >= end) continue;
    const a = Math.max(from, n.start);
    const line = S.data.sentences[sentenceAt(n.start)];
    pianoNote(n.pitch, at + a - from, Math.min(end, n.end) - a, A.midiBus, sources, $('followTuning').checked ? (line?.tuningCents ?? 0) : 0);
  }
  if (S.metro) {
    let k = Math.ceil(tick(from) / bt - 1e-6);
    for (let g = 0; g < 4000; g++, k++) {
      const t = time(k * bt);
      if (t >= end - 1e-3) break;
      click(at + t - from, ((k % S.data.meter[0]) + S.data.meter[0]) % S.data.meter[0] === 0, sources);
    }
  }
  S.play = { from, at, end, sources };
  $('playBtn').classList.add('on'); $('playBtn').textContent = '■';
  const tickFn = () => {
    if (!S.play) return;
    const t = currentTime();
    if (t >= S.play.end) {
      if (S.cycle.on) { startPlay(S.cycle.a); return; }
      stopPlay(); S.playhead = S.play?.from ?? S.playhead; return;
    }
    S.playhead = Math.max(t, S.play.from);
    const x = xOf(S.playhead);
    if (x > $('tl').clientWidth - 30 || x < KW) $('tl').scrollLeft += x - KW - 40;
    scoreApi?.cursor(tick(S.playhead));
    draw();
    requestAnimationFrame(tickFn);
  };
  requestAnimationFrame(tickFn);
}
function stopPlay(redraw = true) {
  if (!S.play) return;
  for (const s of S.play.sources) { try { s.stop(); } catch { /* already stopped */ } }
  S.play = null;
  $('playBtn').classList.remove('on'); $('playBtn').textContent = '▶';
  scoreApi?.cursor(null);
  if (redraw) draw();
}
async function loadAudio() {
  const res = await fetch('/api/eval-audio?' + PQ + '&case=' + encodeURIComponent(S.data.id));
  if (!res.ok) throw new Error('Could not load the original recording.');
  const ctx = new OfflineAudioContext(1, 1, 44100);
  S.buffer = await ctx.decodeAudioData(await res.arrayBuffer());
  const x = S.buffer.getChannelData(0);
  const step = S.buffer.sampleRate / S.peakRate;
  const peaks = new Float32Array(Math.ceil(x.length / step));
  let max = 0;
  for (let i = 0; i < peaks.length; i++) {
    let m = 0;
    for (let j = Math.floor(i * step), e = Math.min(x.length, Math.floor((i + 1) * step)); j < e; j++) { const v = Math.abs(x[j]); if (v > m) m = v; }
    peaks[i] = m; if (m > max) max = m;
  }
  S.peaks = peaks.map((v) => Math.min(1, v / Math.max(0.02, max * 0.9)));
  draw();
}

// ------------------------------------------------------------------ saving (each edited sentence is the songwriter's answer)
function msg(text, error = false) { const m = $('msg'); m.textContent = text; m.className = 'msg' + (error ? ' error' : text ? ' ok' : ''); }
function scheduleSave(delay = 1200) {
  clearTimeout(S.saveTimer);
  $('saveState').textContent = 'Unsaved changes…';
  S.saveTimer = setTimeout(saveDirty, delay);
}
function notesFor(i) {
  const s = S.data.sentences[i];
  return S.notes.filter((n) => n.start >= s.start - 1e-6 && n.start < s.end - 1e-6)
    .map((n) => ({ start: r5(Math.max(s.start, n.start)), end: r5(Math.min(s.end, n.end)), pitch: n.pitch }))
    .filter((n) => n.end - n.start >= 0.01);
}
async function saveSentence(i, force = false) {
  const s = S.data.sentences[i];
  if (!force && sig(i) === S.savedSig[s.id]) return;
  const body = { project, caseId: S.data.id, sentenceId: s.id, notes: notesFor(i), feedback: S.feedback[s.id] ?? '', revision: S.revision[s.id] ?? 0 };
  const res = await fetch('/api/eval', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const out = await res.json();
  if (!res.ok) throw new Error(out.error || 'Saving failed.');
  S.savedSig[s.id] = sig(i);
  S.revision[s.id] = out.references[s.id].revision;
  S.data.references = out.references; S.data.metrics = out.metrics; S.data.prompt = out.prompt;
}
async function saveDirty() {
  if (S.saving) { scheduleSave(400); return; }
  S.saving = true;
  try {
    const outside = S.notes.filter((n) => sentenceAt(n.start) < 0);
    for (let i = 0; i < S.data.sentences.length; i++) await saveSentence(i);
    $('saveState').textContent = 'Saved as your answer · ' + new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    if (outside.length) msg(outside.length + ' note' + (outside.length > 1 ? 's sit' : ' sits') + ' outside every sentence and is not saved (' + outside.map((n) => n.start.toFixed(2) + ' s').join(', ') + ').', true);
    renderSentences(); renderResults();
  } catch (err) {
    $('saveState').textContent = 'Not saved';
    msg(err.message, true);
  } finally { S.saving = false; }
}

// ------------------------------------------------------------------ sentence strip, results
function renderSentences() {
  $('sentences').replaceChildren(...S.data.sentences.map((s, i) => {
    const b = document.createElement('button');
    b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(i === S.focus));
    const dirty = sig(i) !== S.savedSig[s.id];
    const st = dirty ? ['edited', 'Edited · saving'] : S.revision[s.id] ? ['reviewed', '✓ Checked'] : ['', 'Not checked yet'];
    b.innerHTML = '<strong>Sentence ' + (i + 1) + '</strong><small>' + barsOf(s) + ' · ' + s.start.toFixed(2) + '–' + s.end.toFixed(2) + ' s</small><span class="st ' + st[0] + '">' + st[1] + '</span>';
    b.onclick = () => { setFocus(i); zoomFit(s.start - 0.3, s.end + 0.3); };
    return b;
  }));
}
function renderResults() {
  const d = S.data;
  const done = d.sentences.filter((s) => S.revision[s.id]).length;
  $('progress').textContent = done + ' of ' + d.sentences.length + ' sentences have your answer. Scores compare the prediction (dashed outline) with your notes.';
  $('metrics').replaceChildren(...d.sentences.map((s, i) => {
    const m = d.metrics?.[s.id];
    const tr = document.createElement('tr');
    const cells = m ? [m.matched, m.pitch + m.octave, m.timing, m.missed, m.extra] : ['–', '–', '–', '–', '–'];
    tr.innerHTML = '<td>' + (i + 1) + '</td>' + cells.map((c) => '<td>' + c + '</td>').join('');
    return tr;
  }));
  $('prompt').value = d.prompt ?? '';
}

// ------------------------------------------------------------------ export
$('exportMidi').onclick = () => {
  const base = Math.min(0, Math.floor(tick(S.data.start) / BAR()) * BAR());
  const notes = S.notes.slice().sort(byStart).map((n) => ({ tick: Math.round(tick(n.start) - base), dur: Math.max(1, Math.round(tick(n.end) - tick(n.start))), pitch: n.pitch, vel: 90 }));
  const markers = S.data.sentences.map((s, i) => ({ tick: Math.max(0, Math.round(tick(s.barStart ?? s.start) - base)), text: 'Sentence ' + (i + 1) }));
  const midi = writeMidiTracks({ title: S.data.title + ' · eval answer', bpm: S.data.bpm, meter: S.data.meter,
    keySignature: { sf: S.data.key.sf, minor: S.data.key.mode === 'minor' }, pickupTicks: -base, endTick: Math.round(tick(S.data.end) - base),
    markers, tempoChanges: S.timing.tempoChanges, tracks: [{ name: 'Melody', channel: 0, program: 0, notes }] });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([midi], { type: 'audio/midi' })); a.download = S.data.id + '.mid'; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  let bin = ''; for (const b of midi) bin += String.fromCharCode(b);
  fetch('/api/save-midi', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ project, caseId: S.data.id, data: btoa(bin) }) })
    .then((r) => r.json().then((out) => { if (!r.ok) throw new Error(out.error); msg('Saved ' + out.saved + ' (a copy is in your downloads).'); }))
    .catch((e) => msg('Downloaded, but not saved in the song folder: ' + e.message, true));
};

// ------------------------------------------------------------------ buttons
$('playBtn').onclick = () => (S.play ? stopPlay() : startPlay(S.playhead));
$('toStart').onclick = () => { stopPlay(); setPlayhead(S.data.start); reveal(S.data.start); };
$('metroBtn').onclick = toggleMetro;
$('cycleBtn').onclick = toggleCycle;
$('countBtn').onclick = () => { S.countIn = !S.countIn; $('countBtn').setAttribute('aria-pressed', String(S.countIn)); };
for (const b of document.querySelectorAll('[data-tool]')) b.onclick = () => setTool(b.dataset.tool);
$('quantizeBtn').onclick = quantize;
$('undoBtn').onclick = () => { if (S.undo.length) { S.redo.push(snapshot()); restore(S.undo.pop()); } };
$('redoBtn').onclick = () => { if (S.redo.length) { S.undo.push(snapshot()); restore(S.redo.pop()); } };
$('zoomIn').onclick = () => zoomBy(1.3);
$('zoomOut').onclick = () => zoomBy(1 / 1.3);
$('zoomFit').onclick = () => zoomFit();
$('snap').onchange = () => { draw(); roll.focus(); };
$('ghost').onchange = () => draw();
$('feedback').oninput = () => { S.feedback[S.data.sentences[S.focus].id] = $('feedback').value; clearTimeout(S.fbTimer); S.fbTimer = setTimeout(() => saveSentence(S.focus, true).then(() => { $('saveState').textContent = 'Feedback saved'; renderSentences(); renderResults(); }).catch((e) => msg(e.message, true)), 900); };
$('approveBtn').onclick = async () => {
  try { await saveSentence(S.focus, true); renderSentences(); renderResults(); msg('Sentence ' + (S.focus + 1) + ' saved as correct.'); } catch (e) { msg(e.message, true); }
};
$('resetBtn').onclick = () => {
  const s = S.data.sentences[S.focus];
  pushUndo();
  S.notes = S.notes.filter((n) => !(n.start >= s.start - 1e-6 && n.start < s.end - 1e-6));
  S.notes.push(...s.prediction.map((n) => mk(n.start, n.end, n.pitch)));
  commit();
  msg('Sentence ' + (S.focus + 1) + ' reset to the prediction (⌘Z undoes this).');
};
$('copyPrompt').onclick = () => navigator.clipboard.writeText($('prompt').value).then(() => msg('Prompt copied.'));

// ------------------------------------------------------------------ version picker
async function loadCatalog(currentId) {
  const res = await fetch('/api/eval-catalog?' + PQ);
  if (!res.ok) return;
  const cat = await res.json();
  const picker = $('casePicker');
  picker.replaceChildren(...cat.cases.map((c) => { const o = document.createElement('option'); o.value = c.id; o.textContent = c.title + ' · bars ' + c.firstBar + '–' + c.lastBar; return o; }));
  if (currentId) picker.value = currentId;
}
$('casePicker').onchange = (e) => { location.href = '?' + PQ + '&case=' + encodeURIComponent(e.target.value); };
window.addEventListener('beforeunload', (e) => {
  if (S.data && S.data.sentences.some((s, i) => sig(i) !== S.savedSig[s.id])) { saveDirty(); e.preventDefault(); e.returnValue = ''; }
});

// ------------------------------------------------------------------ boot
async function boot() {
  const res = await fetch('/api/eval?' + PQ + (query.get('case') ? '&case=' + encodeURIComponent(query.get('case')) : ''));
  if (res.status === 404) { await loadCatalog(); $('load').hidden = true; $('setup').hidden = false; return; }
  const d = await res.json();
  if (!res.ok) throw new Error(d.error);
  S.data = d;
  S.timing = createTempoGrid(d);
  if (d.separateSource) {
    $('wave').hidden = true;
    $('voiceMix').hidden = true;
    const original = $('originalRecording');
    original.href = '?' + PQ + '&case=' + encodeURIComponent(d.sourceCaseId) + '&listen=source';
    original.hidden = false;
  } else if (query.get('listen') === 'source') {
    $('midiVol').value = '0';
    S.metro = false;
    $('metroBtn').setAttribute('aria-pressed', 'false');
  }
  for (const s of d.sentences) {
    const ref = d.references?.[s.id];
    const src = ref?.notes ?? s.prediction;
    S.notes.push(...src.map((n) => mk(n.start, n.end, n.pitch)));
    S.feedback[s.id] = ref?.feedback ?? '';
    S.revision[s.id] = ref?.revision ?? 0;
  }
  monophonic(new Set());
  d.sentences.forEach((s, i) => { S.savedSig[s.id] = d.references?.[s.id] ? sig(i) : sig(i); });
  // Sentences without an answer yet start "clean": nothing is saved until you edit or approve them.
  $('title').textContent = d.title;
  const bars = (d.firstBar ?? 1) + '–' + ((d.firstBar ?? 1) + d.barCount - 1);
  $('scope').textContent = 'Bars ' + bars + ' · beat 1 at ' + (d.downbeat ?? d.start).toFixed(2) + ' s · ' + (d.beatTimes ? 'local tempo from the recording' : d.bpm + ' BPM');
  $('keyBadge').hidden = false;
  $('keyBadge').textContent = d.key.tonic + ' ' + d.key.mode + (d.keyConfirmed ? ' · confirmed' : ' · from relative pitch');
  $('lcdTempo').textContent = Math.round(d.bpm) + ' bpm';
  $('lcdKey').textContent = d.key.tonic + ' ' + d.key.mode;
  $('keyEvidence').textContent = d.keyEvidence ?? '';
  $('method').textContent = d.predictionMethod ?? '';
  $('snap').value = { eighth: '240', triplet: '160', sixteenth: '120' }[d.grid] ?? '120';
  $('load').hidden = true; $('workspace').hidden = false;
  S.playhead = d.start;
  centerPitches();
  S.focus = -1; setFocus(0);
  renderSentences(); renderResults();
  // open on the first 8 bars (notes are easy to grab); Fit or Z shows everything
  zoomFit(d.start - 0.3, Math.min(d.end, time(8 * BAR() + Math.floor(tick(d.start) / BAR()) * BAR())) + 0.3);
  scheduleScore();
  if (!d.separateSource) loadAudio().catch((err) => msg(err.message, true));
  loadCatalog(d.id);
  roll.focus();
}
boot().catch((err) => { $('load').textContent = err.message; $('load').classList.add('error'); });
window.__evalState = S;
