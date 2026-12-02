const PPQ = 480;

export function createTempoGrid({ bpm, downbeat, start, meter, beatTimes = [] }) {
  const firstBeat = downbeat ?? start;
  const beatTicks = PPQ * 4 / meter[1];
  const baseSeconds = 60 / bpm * 4 / meter[1];
  const lastIndex = beatTimes.length - 1;
  const tailSeconds = lastIndex > 0 ? beatTimes[lastIndex] - beatTimes[lastIndex - 1] : baseSeconds;

  function timeAt(tick) {
    const beat = tick / beatTicks;
    if (lastIndex < 1 || beat < 0) return firstBeat + beat * baseSeconds;
    if (beat >= lastIndex) return beatTimes[lastIndex] + (beat - lastIndex) * tailSeconds;
    const i = Math.floor(beat);
    return beatTimes[i] + (beat - i) * (beatTimes[i + 1] - beatTimes[i]);
  }

  function tickAt(time) {
    if (lastIndex < 1 || time < firstBeat) return (time - firstBeat) / baseSeconds * beatTicks;
    const next = beatTimes.findIndex((value) => value > time);
    if (next < 0) return (lastIndex + (time - beatTimes[lastIndex]) / tailSeconds) * beatTicks;
    const previous = next - 1;
    return (previous + (time - beatTimes[previous]) / (beatTimes[next] - beatTimes[previous])) * beatTicks;
  }

  const tempoChanges = [];
  const pickupTicks = Math.round(-tickAt(start));
  let microseconds = Math.round(60000000 / bpm);
  for (let i = 0; i < lastIndex; i++) {
    const next = Math.round((beatTimes[i + 1] - beatTimes[i]) * 1e6 * PPQ / beatTicks);
    if (next !== microseconds) tempoChanges.push({ tick: pickupTicks + i * beatTicks, microseconds: next });
    microseconds = next;
  }
  return { timeAt, tickAt, beatTicks, tempoChanges };
}
