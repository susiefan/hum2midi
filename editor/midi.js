// Minimal Standard MIDI File (type 1) writer. Track 0: conductor (name, tempo, time signature, key, sentence
// markers); then one track per instrument.
export const PPQ = 480;

function vlq(n) {
  const bytes = [n & 0x7f];
  let v = n >> 7;
  while (v > 0) {
    bytes.unshift((v & 0x7f) | 0x80);
    v >>= 7;
  }
  return bytes;
}

function textBytes(str) {
  return Array.from(new TextEncoder().encode(str));
}

function metaEvent(type, data) {
  return [0xff, type, ...vlq(data.length), ...data];
}

function encodeTrack(events, endTick = 0) {
  // events: { tick, order, bytes }
  const sorted = [...events].sort((a, b) => a.tick - b.tick || a.order - b.order);
  const out = [];
  let last = 0;
  for (const e of sorted) {
    out.push(...vlq(e.tick - last), ...e.bytes);
    last = e.tick;
  }
  out.push(...vlq(Math.max(0, endTick - last)), 0xff, 0x2f, 0x00);
  const len = out.length;
  return [0x4d, 0x54, 0x72, 0x6b, (len >>> 24) & 0xff, (len >>> 16) & 0xff, (len >>> 8) & 0xff, len & 0xff, ...out];
}

function noteTrack(name, notes, channel, program) {
  const events = [
    { tick: 0, order: 0, bytes: metaEvent(0x03, textBytes(name)) },
    { tick: 0, order: 1, bytes: [0xc0 | channel, program] },
  ];
  for (const n of notes) {
    // note-offs sort before note-ons at the same tick
    events.push({ tick: n.tick, order: 3, bytes: [0x90 | channel, n.pitch, Math.max(1, Math.min(127, n.vel || 96))] });
    events.push({ tick: n.tick + n.dur, order: 2, bytes: [0x80 | channel, n.pitch, 0] });
  }
  return encodeTrack(events);
}

export function writeMidiTracks({ title, bpm, meter, keySignature, pickupTicks = 0, endTick = 0, markers = [], tempoChanges = [], tracks }) {
  const usPerQuarter = Math.round(60000000 / bpm);
  const tempoEvent = (tick, us) => ({ tick, order: 1, bytes: metaEvent(0x51, [(us >> 16) & 0xff, (us >> 8) & 0xff, us & 0xff]) });
  const conductor = [
    { tick: 0, order: 0, bytes: metaEvent(0x03, textBytes(title || 'hum2midi')) },
    tempoEvent(0, usPerQuarter),
    { tick: 0, order: 2, bytes: metaEvent(0x58, [meter[0], Math.round(Math.log2(meter[1])), 24, 8]) },
    ...markers.map((m) => ({ tick: m.tick, order: 3, bytes: metaEvent(0x06, textBytes(m.text)) })),
  ];
  conductor.push(...tempoChanges.map(({ tick, microseconds }) => tempoEvent(tick, microseconds)));
  const pickupDenominator = [4, 8, 16, 32, 64].find((d) => Number.isInteger(pickupTicks * d / (4 * PPQ)));
  if (pickupTicks > 0 && pickupDenominator && pickupTicks < meter[0] * 4 * PPQ / meter[1]) {
    conductor[2].tick = pickupTicks;
    conductor.push({ tick: 0, order: 2, bytes: metaEvent(0x58, [
      pickupTicks * pickupDenominator / (4 * PPQ), Math.log2(pickupDenominator), 24, 8,
    ]) });
  }
  if (keySignature) conductor.push({
    tick: 0, order: 2, bytes: metaEvent(0x59, [keySignature.sf & 0xff, keySignature.minor ? 1 : 0]),
  });
  const encoded = [encodeTrack(conductor, endTick), ...tracks.map((t) => noteTrack(t.name, t.notes, t.channel, t.program))];
  const header = [0x4d, 0x54, 0x68, 0x64, 0, 0, 0, 6, 0, 1, 0, encoded.length, (PPQ >> 8) & 0xff, PPQ & 0xff];
  return new Uint8Array([...header, ...encoded.flat()]);
}
