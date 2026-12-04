"""Transcribe a sung or hummed recording into a lead-sheet melody on an eighth-note grid, using general rules only.

Inputs are the audio and the requested form (meter, bars per sentence, number of sentences). No saved answers,
calibration files or song memory are read here; score a frozen output with hum2midi.score. Rules and their theory
basis: docs/TRANSCRIPTION_RULES.md and docs/knowledge/MUSIC_THEORY_CORE.md (T6, T7) and
HARMONY_VOICE_LEADING_AND_SONG_FORM.md (F, G).

Stages
1. Notes: pitch segments from the contour; same-pitch re-attacks from loudness (a climb out of a dip back to the
   earlier level), with loudness thresholds scaled to the recording's own loudness range; a breathy start grows out
   of silence; a split part's pitch is read on its steady frames; a scoop or glide (a part at least a third of the way
   to the next pitch, or visibly moving toward it) belongs to the note it reaches, and slides may chain.
2. Pitch: each note against a slowly drifting tuning (audio.relative_key), rounded in key; lead-sheet ornament rules
   (chromatic neighbours and approaches, syllables rising into their note, leap-in leap-out notes as chord tones).
3. Bar 1 and tempo together: the opening's metrical evidence, and every phrase ending landing on a downbeat (MPR7,
   T7.3), allowing a pop anticipation an eighth early. The bar count only limits the search.
4. Sections after long breaths re-sync at a phrase boundary: the eighth a section re-enters on is chosen at the song's
   tempo allowing a steady drift through it, and the margin and runner-up are reported (T6.12). A section keeps the
   song's tempo unless its notes clearly show a steady drift (a singer slowing further into a song; T6.1): the drift
   must fit clearly better and add up to at least an eighth and a half by the section's end; a drifting section may
   start a little off the tempo the previous one ended at. Then slow drift is followed.
5. An eighth-note Viterbi places every attack (timing first, metre breaks ties, parallel phrases at the same bar
   position, MPR1/T6.9). Relative pitch across repeats: a note sung three or more times in the same place of a repeated
   line takes the pitch most instances agree on. Inside one section a repeated line keeps its rhythm (a same-pitch
   re-attack where the earlier statement holds one note joins it). Sentences are musical lines: each lands on its
   requested bar line, or a bar later when the line comes in late after a breath, and its pickup always belongs to it.
   Lengths: legato inside a sentence; a rest from half a bar of silence (G3); a cadence on a downbeat holds to the bar
   line, other notes before a rest keep their sung length; the previous sentence ends an eighth before the next
   sentence's pickup, found after a breath or, without one, by the opening's pickup length recurring (T6.7); the
   verse's final note stops a beat early (songwriter's preference).
"""
import os

import numpy as np

from . import audio as H
from . import songform

# loudness thresholds are fractions of the voice's loudness range (90th - 10th percentile of voiced frames, in dB)
R = {
    'rise': 0.32,           # a re-attack: loudness climbs this much out of a local minimum ...
    'recover': 0.064,       # ... and comes back to within this much of the level just before the minimum
    'dip_real': 0.19,       # a shallower dip before a re-attack is a swell, not a gap
    'quieter': 0.25,        # a same-pitch dropout bridged as one note when the voice comes back this much quieter
    'floor': 0.9,           # breathy onset frames must be within this much of the note's loudness
    'pre_win': 0.15,        # seconds
    'post_win': 0.30,
    'min_part': 0.10,       # each side of a re-attack split lasts at least this long (seconds) ...
    'part_eighths': 0.6,    # ... and at least this fraction of the memo's eighth note
    # timing limits in seconds (how voices start notes; not yet checked against singing research)
    'scoop': 0.12,          # a segment shorter than this running straight into a longer next note is part of it
    'glide': 0.20,          # a step into the next note right after a breath, or on the way from the previous note
    'bridge': 0.20,         # longest same-pitch dropout that can be one note
    'breathy': 0.45,        # longest stretch of loud, unpitched sound that still counts as the start of a note
    'slide_attack': 0.5,    # longest new syllable sung on a pitch already sliding to the next note
    'on_way': 1 / 3,        # fraction of the interval to the next note that a part must have moved to belong to it
    'slide_move': 1.0,      # semitones: a part whose pitch moves this far toward the next note is sliding
    'steady_slope': 10.0,   # semitones/s: faster pitch movement is a slide or transition, not the note's pitch
    'ornament': 0.3,       # seconds: a chromatic note shorter than this next to a semitone neighbour is an ornament
    'touch': 0.08,         # seconds: a shorter gap counts as touching (a slide into the next note)
    'rise_into': 1,
    'leap_chord': 0.15,    # semitones from the midpoint within which a leap-in, leap-out note takes the triad tone
    'pass_move': 0.5,      # semitones a passing pitch must still move toward the next note to be the slide into it
    'merge_gap': 0.06,     # seconds: the longest dropout between same-pitch parts without an attack that is one note
    'scoop_span': 3.0,      # semitones: the largest step a scoop or glide covers
}


# ------------------------------------------------------------------------------------------------ 1-2. notes
def attack_cuts(a, b, r, dt, span, min_part=None):
    """Frames inside [a, b) where a new syllable starts on the same pitch.

    A new attack re-energises the voice: the loudness climbs out of a local minimum and gets back to the level just
    before it. A held note that wobbles or fades dips and recovers only part of the way."""
    part, pre, post = int((min_part or R['min_part']) / dt), int(R['pre_win'] / dt), int(R['post_win'] / dt)
    found = []
    for k in range(a + part, b - part):
        if r[k] != r[max(a, k - 12):min(b, k + 13)].min():
            continue
        before = r[max(a, k - pre):k].max()
        win = r[k:min(b, k + post)]
        lower = np.where(win[1:] < r[k])[0]          # the climb must come straight out of this dip: stop where the
        after = win[:lower[0] + 1].max() if len(lower) else win.max()   # loudness falls below it again
        if after - r[k] >= R['rise'] * span and after >= before - R['recover'] * span:
            found.append((after - r[k], k))
    cuts = []
    for _, k in sorted(found, reverse=True):
        if all(abs(k - c) >= part for c in cuts):
            cuts.append(k)
    # after a real dip the new syllable starts at the bottom of the dip; with no dip (the voice swells into a new
    # syllable) it starts where the loudness climbs fastest
    out = []
    for k in sorted(cuts):
        depth = r[max(a, k - pre):k].max() - r[k]
        hi = min(b - part, k + int(0.2 / dt))
        if depth < R['dip_real'] * span and hi > k + 2:
            slope = r[k + 2:hi + 1] - r[k:hi - 1]
            k = k + 1 + int(np.argmax(slope))
        out.append(k)
    return out


def repaired_contour(m, v):
    """The segmenter's frame repair (audio.segment): octave and twelfth jumps against the local median are folded
    back, other jumps of more than 2.5 semitones are dropped as glitches."""
    n = len(m)
    fixed, v = m.copy(), v.copy()
    for i in np.where(v)[0]:
        nb = m[max(0, i - 12):min(n, i + 13)][v[max(0, i - 12):min(n, i + 13)]]
        if len(nb) < 5:
            continue
        dd = m[i] - np.median(nb)
        if abs(abs(dd) - 12) < 1.0:
            fixed[i] = m[i] - 12 * np.sign(dd)
        elif abs(abs(dd) - 19) < 1.0:
            fixed[i] = m[i] - 19 * np.sign(dd)
        elif abs(dd) > 2.5:
            v[i] = False
    return fixed, v


def spectral_pitch(x, sr, tc, near):
    """Pitch (MIDI) at time tc from a harmonic sum over an 80 ms window, searched within 1.5 semitones of near."""
    w = int(0.08 * sr)
    a = int(tc * sr) - w // 2
    if a < 0 or a + w > len(x):
        return near
    seg = x[a:a + w] * np.hanning(w)
    n = 1 << 15
    S = np.abs(np.fft.rfft(seg, n))
    f = np.fft.rfftfreq(n, 1 / sr)
    cands = np.arange(near - 1.5, near + 1.5001, 0.05)
    hz = 440.0 * 2 ** ((cands - 69) / 12)
    score = [np.interp(h * np.arange(1, 6), f, S).sum() for h in hz]
    return float(cands[int(np.argmax(score))])


def notes_from_audio(x, sr):
    t, m, v, r = H.contour(x, sr)
    dt = t[1] - t[0]
    fr = lambda s: int(round((s - t[0]) / dt))  # noqa: E731
    span = float(np.subtract(*np.percentile(r[v], [90, 10]))) if v.sum() > 50 else 15.0
    raw = H.segment(t, m, v, r)
    # the shortest written note is an eighth: a re-attack leaving a part shorter than part_eighths of one is
    # articulation (a consonant), not a new note
    eighth = songform.pulse_of(raw)
    min_part = max(R['min_part'], R['part_eighths'] * eighth)
    mr, vr = repaired_contour(m, v)
    # frames the tracker got an octave (or twelfth) wrong were folded back to the neighbours' pitch; measure them
    # again from the spectrum (harmonic sum within 1.5 semitones of the folded value), since the true pitch may differ
    for k in np.where(vr & (np.abs(m - mr) > 6))[0]:
        mr[k] = spectral_pitch(x, sr, t[k], mr[k])
    vi = np.where(vr)[0]
    mi = np.interp(np.arange(len(mr)), vi, mr[vi]) if len(vi) else mr      # across unvoiced frames
    slope = np.gradient(np.convolve(mi, np.ones(5) / 5, mode='same'), dt)   # semitones per second
    # pitch-tracker spikes: a short fragment far from both neighbours
    raw = [n for k, n in enumerate(raw) if not (n['end'] - n['start'] < 0.16 and
           all(abs(o['pitch'] - n['pitch']) > 9 for o in raw[max(0, k - 1):k] + raw[k + 1:k + 2]))]
    # 1. one sung pitch = one segment: join same-pitch neighbours (the attack test below re-splits real
    #    re-attacks); across a short dropout only when the voice comes back quieter (no new attack)
    joined = []
    for n in raw:
        p = joined[-1] if joined else None
        if p and abs(n['pitch'] - p['pitch']) < 0.6:
            gap = n['start'] - p['end']
            if gap < 0.03 or (gap < R['bridge'] and n['loud'] <= p['loud'] - R['quieter'] * span):
                w1, w2 = p['end'] - p['start'], n['end'] - n['start']
                p['pitch'] = (p['pitch'] * w1 + n['pitch'] * w2) / (w1 + w2)
                p['end'] = n['end']
                p['loud'] = max(p['loud'], n['loud'])
                continue
        joined.append(dict(n))
    # 1b. a note starts where its sound starts: carry the onset back over frames that are clearly sung (loud) but
    #     where the pitch tracker dropped out (breathy or creaky voice). A breathy start grows out of silence: when
    #     the sound runs on unbroken from the previous note, those frames are a transition, not this note's start
    prev_end = -1.0
    for n in joined:
        a = fr(n['start'])
        k = a
        floor = max(-22.0, n['loud'] - R['floor'] * span)
        while k - 1 >= 0 and t[k - 1] > prev_end and (a - k) * dt < R['breathy'] and r[k - 1] >= floor \
                and (not v[k - 1] or abs(m[k - 1] - n['pitch']) > 3):
            k -= 1
        from_silence = k == 0 or r[k - 1] < floor or t[k - 1] > prev_end
        if k < a and (a - k) * dt >= 0.05 and from_silence:
            n['start'] = float(t[k])
            n['extended'] = True
        prev_end = n['end']
    # 2. re-attacks on the same pitch
    split = []
    for n in joined:
        a, b = fr(n['start']), fr(n['end'])
        edges = [a] + attack_cuts(a, b, r, dt, span, min_part) + [b]
        split += [dict(n, start=float(t[0] + p * dt), end=float(t[0] + q * dt), remeasure=len(edges) > 2,
                       attack=p != a) for p, q in zip(edges, edges[1:])]
    # pitch of every note (and each part of a split note) from its own steady frames, after the segmenter's frame
    # repair: frames within its glitch tolerance (2.5 semitones) of the note whose pitch is not moving into or out of
    # it, median of the middle 60%. A breathy start adds only unpitched frames, so it does not change the pitch.
    for n in split:
        n['sung'] = n['steady'] = n['end'] - n['start']
        sel_ = np.where((t >= n['start']) & (t < n['end']) & vr & (np.abs(mr - n['pitch']) <= 2.5))[0]
        if len(sel_) >= 4:
            # the steady part: frames where the pitch is not moving into or out of the note
            steady = sel_[np.abs(slope[sel_]) < R['steady_slope']]
            use_ = steady if len(steady) >= 4 else sel_
            core = use_[len(use_) // 5: len(use_) - len(use_) // 5]
            n['pitch'] = float(np.median(mr[core if len(core) >= 2 else use_]))
            # how far the pitch moves through the part itself (its steady frames, or all of it when it never holds
            # still); the transition into the next note at its very end does not count
            third = max(1, len(use_) * 3 // 10)
            n['glide'] = float(np.median(mr[use_[-third:]]) - np.median(mr[use_[:third]]))
    # 3. scoops and glides belong to the note they land on
    out, i = [], 0
    while i < len(split):
        n = split[i]
        nxt = split[i + 1] if i + 1 < len(split) else None
        prev = out[-1] if out else None
        d = n['steady']                   # its own steady length: a lead-in gathered from a slide does not count
        if nxt is None or nxt['start'] - n['end'] >= R['touch']:
            out.append(n)
            i += 1
            continue
        step = nxt['pitch'] - n['pitch']
        begin = n.get('lead_in', n['start'])
        touch_prev = prev is not None and begin - prev['end'] < 0.06
        after_breath = prev is None or begin - prev['end'] >= 0.15
        # on the way: the pitch sits between the previous note and the next one, moving toward the next
        # (at least a third of the interval, or the pitch itself moving that way by a semitone or more; smaller
        # offsets are ordinary intonation drift on a repeated pitch)
        on_way = False
        if prev is not None and abs(nxt['pitch'] - prev['pitch']) >= 0.6:
            sgn = np.sign(nxt['pitch'] - prev['pitch'])
            frac = (n['pitch'] - prev['pitch']) / (nxt['pitch'] - prev['pitch'])
            on_way = (R['on_way'] <= frac < 1.0) or (0.0 < frac < 1.0 and n.get('glide', 0.0) * sgn >= R['slide_move'])
        # a passing pitch with no attack of its own that keeps moving toward the next note is the voice sliding
        # into that note (written at the slide's start, where the syllable's pitch leaves the previous note)
        passing = not n.get('attack') and touch_prev and on_way and d < R['slide_attack'] and R['pass_move'] \
            and n.get('glide', 0.0) * np.sign(step) >= R['pass_move']
        if (n.get('attack') and on_way and d < R['slide_attack']) or passing:
            # a new syllable sung on a pitch already sliding to the next note starts that note, at the syllable;
            # a slide may pass through several short steps, each tested again on the way (chained glides)
            split[i + 1] = dict(nxt, start=n['start'], lead_in=n['start'], sung=nxt['sung'] + d)
            i += 1
            continue
        # a neighbour note (step away and back between two equal pitches, T3.6) is a real note
        neighbour = touch_prev and abs(prev['pitch'] - nxt['pitch']) < 0.6 and 0.6 <= abs(step) < 2.6 and d >= 0.08
        real_step = 0.6 <= abs(step) < R['scoop_span']
        scoop = nxt['sung'] > d and abs(step) < R['scoop_span'] and not neighbour and (
            d < R['scoop'] or (d < R['glide'] and real_step and (after_breath or n.get('attack') or (touch_prev and on_way))))
        if scoop:
            # heard as one note that starts midway between the scoop and the pitch arrival (its perceptual
            # centre); the scoop's sound is kept as the note's lead-in
            lead = n.get('lead_in', n['start'])
            split[i + 1] = dict(nxt, lead_in=lead, start=lead + 0.5 * (nxt['start'] - lead))
            i += 1
            continue
        out.append(n)
        i += 1
    root, mode, offs, nkeys, drift, regions = H.relative_key(out)
    for n, off, (kr, km) in zip(out, offs, nkeys):
        sc = H.scale_of(kr, km) | ({(kr + 11) % 12} if km == 'minor' else {(kr + 10) % 12})
        target = n['pitch'] - off
        a = int(np.floor(target))
        n['midi'] = int(min(((abs(target - c) + (0.0 if c % 12 in sc else 0.15), c) for c in (a, a + 1)))[1])
        n['tuning_cents'] = int(round(off * 100))
    # a note approached and left by leap is a chord tone (non-chord tones move by step, T3): sung near the midpoint
    # between two scale notes, it takes the one in the key's tonic triad (the default harmony)
    if R['leap_chord']:
        for q in range(1, len(out) - 1):
            n, pv, nx = out[q], out[q - 1], out[q + 1]
            kr, km = nkeys[q]
            triad = {kr % 12, (kr + (4 if km == 'major' else 3)) % 12, (kr + 7) % 12}
            rel = n['pitch'] - n['tuning_cents'] / 100.0
            alt = n['midi'] + (1 if rel > n['midi'] else -1)
            if abs(rel - n['midi']) < 0.5 - R['leap_chord'] or n['midi'] % 12 in triad or alt % 12 not in triad:
                continue
            if alt % 12 not in H.scale_of(kr, km):
                continue
            if min(abs(n['midi'] - pv['midi']), abs(nx['midi'] - n['midi'])) >= 3 \
                    and n['start'] - pv['end'] < 0.15 and nx['start'] - n['end'] < 0.15:
                n['midi'] = alt
    # a lead sheet, not a performance: a short chromatic note (outside the key's scale) that dips a semitone between
    # two equal notes (a neighbour) or leads a semitone up into the next note (an approach) is a vocal ornament. It
    # takes the pitch of the note it decorates (a syllable it starts keeps its own onset, as a repeated note)
    for q, n in enumerate(out):
        kr, km = nkeys[q]
        sc = H.scale_of(kr, km)
        if n['midi'] % 12 in sc:
            continue
        nx = out[q + 1] if q + 1 < len(out) else None
        pv = out[q - 1] if q else None
        touch_next = nx is not None and nx['start'] - n['end'] < 0.15
        touch_prev = pv is not None and n['start'] - pv['end'] < 0.15
        neighbour = touch_next and touch_prev and pv['midi'] == nx['midi'] and abs(nx['midi'] - n['midi']) == 1
        # a chromatic lower approach into the next note (not a step in a chromatic run from the previous note)
        approach = touch_next and nx['midi'] == n['midi'] + 1 and not (pv is not None and pv['midi'] == n['midi'] - 1)
        # a new syllable that starts a semitone low and rises into its pitch without another attack is that pitch
        # (the rise is how the voice reached it), up to the longest slide a syllable can start with
        rises_into = nx is not None and nx['start'] - n['end'] < 0.06 and nx['midi'] == n['midi'] + 1 \
            and not nx.get('attack') and n['sung'] < R['slide_attack'] and R['rise_into'] \
            and (n.get('attack') or not touch_prev)
        if (n['sung'] < R['ornament'] and (neighbour or approach)) or rises_into:
            n['midi'] = nx['midi']
    # touching parts that round to the same written pitch with no new attack between them are one note (a pitch
    # wobble or a slide that settled split it, not a new syllable)
    merged = []
    for n in out:
        p = merged[-1] if merged else None
        if p and n['midi'] == p['midi'] and not n.get('attack') and n.get('lead_in') is None \
                and n['start'] - p['end'] < R['merge_gap']:
            p['end'] = n['end']
            p['sung'] = p['end'] - p['start']
            continue
        merged.append(n)
    out = merged
    # deep loudness dips that only partly recover: too weak alone to count as a new syllable (a held note can fade and
    # swell), recorded so a repeated passage can confirm them (transcriber.verse)
    part = int(R['min_part'] / dt)
    for n in out:
        a, b = fr(n['start']), fr(n['end'])
        strong = set(attack_cuts(a, b, r, dt, span, min_part))
        weak = []
        for k in range(a + part, b - part):
            if k in strong or r[k] != r[max(a, k - 12):min(b, k + 13)].min():
                continue
            before = r[max(a, k - int(R['pre_win'] / dt)):k].max()
            win = r[k:min(b, k + int(R['post_win'] / dt))]
            lower = np.where(win[1:] < r[k])[0]
            after = win[:lower[0] + 1].max() if len(lower) else win.max()
            if after - r[k] >= R['rise'] * span and before - r[k] >= R['dip_real'] * span:
                left = mr[a:k][vr[a:k]]
                right = mr[k:b][vr[k:b]]
                if len(left) >= 6 and len(right) >= 6:
                    off = n['tuning_cents'] / 100.0
                    weak.append({'t': float(t[k]), 'left': float(np.median(left[len(left) // 4:])) - off,
                                 'right': float(np.median(right[:max(6, len(right) * 3 // 4)])) - off})
        if weak:
            n['weak'] = weak
    return out, {'key': '%s:%s' % (H.NAMES[root], mode), 'root': root, 'mode': mode, 'drift': drift,
                 'loudness_range_db': round(span, 1)}


# ------------------------------------------------------------------------------------------------ 3-5. score
Q = {
    'breath': 0.45,        # seconds: a silence longer than this separates breath groups
    'verse_gap': 1.5,      # bars of silence that end the verse (a section seam is 1-2 bars, G3)
    'dev': 0.45,           # eighths: how far an attack may sit from its section's grid before it costs 1
    'ratio': 1.0,          # cost of a written inter-onset ratio that differs from the sung one: ratio * log2(w/s)^2
    'metric': 0.4,         # reward for long notes on strong beats (MPR5; a tie-breaker inside a placed section)
    'cadence': 1.5,        # phrase endings land on a downbeat (MPR7, T7.3): weight in tempo and section placement
    'cadence_slot': 0.6,   # the same rule when choosing slots inside a placed section
    'anticipation': 0.4,   # a phrase ending pushed an eighth before the downbeat (pop syncopation): partial credit
    'tempo_dev': 1.0,      # eighths: rubato tolerance for phrase endings while the tempo is still unknown
    'tempo_range': (0.8, 1.25),   # beat length searched, relative to the memo's pulse estimate
    'final_dev': 3.0,      # the verse's last note may arrive late (final ritardando): its timing counts this much less
    'section_gap': 3.0,    # beats of silence after which the singer may re-sync (only at a phrase boundary)
    'section_metric': 0.5,
    'fit_sd': 0.05,        # seconds: timing tolerance of the grid fit when placing bar 1 and sections
    'reentry_bars': 0,     # bars after a re-entry whose notes decide where it lands (0 = the whole section)
    'reentry_similar': 0.65,  # a repeat this clear may decide where a section re-enters
    'section_move': 0.3,   # cost x (shift in beats)^2 of a re-sync
    'beat_prior': 0.06,    # with --beat, the beat may differ from the earlier passage's by up to this fraction
    'section_ramp': 0.08,  # a section's tempo may change steadily by up to this fraction from its start to its end
    'phase_sd': 0.05,      # seconds: timing tolerance when placing a section within its eighth
    'drift_rate': 0.0015,  # largest steady tempo change per second of section (about 9% a minute)
    'start_tempo': 0.03,   # a drifting section may start this much (fraction) off the tempo the previous one ended at
    'tempo_sd': 0.08,      # seconds: timing tolerance when judging a section's tempo drift
    'drift_evidence': 3.0,
    'drift_lag': 1.5,      # eighths: the smallest accumulated drift worth modelling
    'consensus_min': 3,    # instances needed
    'repeat_merge': 1,     # a re-attack inside a repeated line of one section joins the note before it
    'consensus': 1,        # relative pitch across three or more instances of a repeated note
    'tempo_change': 400.0,  # cost x log2(tempo ratio)^2 of a section's own tempo (a 2% change costs 0.33)
    'pickup': 0.3,         # each pickup note before bar 1 costs this (prefer the shortest anacrusis that fits)
    'max_pickup': 4,       # a pickup is at most one bar and at most this many notes
    'similar': 0.5,        # phrases this similar (intervals 80%, rhythm 20%; F5) are parallel
    'motif': 4,            # notes: the shortest phrase that can count as a repeat (the hook length, songform.hook_of)
    'repeat_pitch': 1.0,   # semitones: in an exactly repeated line, a note sung within this of the earlier pitch takes it
    'parallel': 3.0,       # reward x similarity for a parallel phrase starting at the same bar position (MPR1, T6.9)
    'rest_bars': 0.5,      # a silence of half a bar or more is a written rest (G3); shorter breaths are legato
    'final_rest_beats': 1,  # songwriter's preference: the verse's last note leaves this many beats of its bar free
    'drift_passes': 2,
    'drift_bars': 1.25,    # width of the slow-drift window, in bars
}


def align_repeat(target, model):
    """Align a phrase note by note onto an earlier stretch of melody (semi-global edit distance over the intervals and
    duration ratios between consecutive notes, the same costs as songform.similarity: intervals 80%, rhythm 20%).
    The whole target is aligned; where it starts and ends in the model is free.
    Returns (similarity 0..1, [(target note index, model note index), ...])."""
    def seq(p):
        out = []
        for x, y in zip(p, p[1:]):
            dx = (x['end'] - x['start']) or 0.05
            dy = (y['end'] - y['start']) or 0.05
            out.append((max(-7, min(7, y['midi'] - x['midi'])), np.log2(dy / dx)))
        return out
    s, t = seq(target), seq(model)
    if not s or not t:
        return 0.0, []
    n, m = len(s), len(t)
    D = np.zeros((n + 1, m + 1))
    D[1:, 0] = np.arange(1, n + 1)
    B = np.zeros((n + 1, m + 1), int)          # 0 diagonal, 1 target gap, 2 model gap
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            sub = min(1.0, abs(s[i - 1][0] - t[j - 1][0]) / 3.0) * 0.8 + min(1.0, abs(s[i - 1][1] - t[j - 1][1]) / 1.5) * 0.2
            opts = (D[i - 1, j - 1] + sub, D[i - 1, j] + 1, D[i, j - 1] + 1)
            B[i, j] = int(np.argmin(opts))
            D[i, j] = opts[B[i, j]]
    j = int(np.argmin(D[n, 1:])) + 1
    sim = float(1 - D[n, j] / n)
    pairs, i = [], n
    while i > 0 and j > 0:
        if B[i, j] == 0:
            pairs.append((i, j))              # interval i-1 <-> interval j-1: their end notes correspond
            if i == 1:
                pairs.append((0, j - 1))      # and the first notes
            i, j = i - 1, j - 1
        elif B[i, j] == 1:
            i -= 1
        else:
            j -= 1
    return sim, sorted(pairs)


def strength(slot, beats_per_bar):
    """Metrical strength of an eighth-note slot (slot 0 = bar 1 beat 1)."""
    per_bar = 2 * beats_per_bar
    k = slot % per_bar
    if k == 0:
        return 1.0
    if beats_per_bar == 4 and k == 4:
        return 0.6
    return 0.3 if k % 2 == 0 else 0.0


def landing(slot, bpb):
    """How well a phrase ending sits at this eighth slot: downbeat best, beat 3 of 4/4 or an anticipation an eighth
    before the downbeat partly, anywhere else slightly against."""
    k = slot % (2 * bpb)
    if k == 0:
        return 1.0
    if k == 2 * bpb - 1:
        return Q['anticipation']
    if bpb == 4 and k == 4:
        return 0.4
    return -0.3


def _tables(bpb):
    per = 2 * bpb
    return (np.array([strength(k, bpb) for k in range(per)]), np.array([landing(k, bpb) for k in range(per)]))


def placement_score(ts, ioi, final, P, origin, bpb, c=None):
    """How well attacks at times ts sit on an eighth grid with beat 1 of bar 1 at origin: grid fit, long notes
    on strong beats (GTTM MPR5), and the long last note before each breath on a downbeat (cadence, MPR7). c gives
    the grid positions directly (a grid whose tempo changes)."""
    e = P / 2
    if c is None:
        c = (ts - origin) / e
    sl = np.round(c).astype(int)
    fit = np.exp(-0.5 * ((c - sl) * e / Q['fit_sd']) ** 2)
    ln = np.minimum(ioi / P, 2.0)
    st, la = _tables(bpb)
    k = sl % (2 * bpb)
    met = float(np.sum(st[k] * ln * fit))
    cad = float(np.sum((fit * la[k])[np.asarray(final, bool) & (ioi / P >= 0.9)]))
    return fit.sum() + Q['section_metric'] * met + Q['cadence'] * cad


def ending_fit(t_end, origin, P, bpb):
    """Phrase endings near a downbeat (or an anticipation) on a grid whose tempo is not yet known: a wide rubato
    tolerance, best slot near each ending."""
    e = P / 2
    total = 0.0
    for t in t_end:
        c = (t - origin) / e
        total += max(np.exp(-0.5 * ((c - s) / Q['tempo_dev']) ** 2) * landing(s, bpb)
                     for s in range(int(np.floor(c)) - 2, int(np.ceil(c)) + 3))
    return total


def verse_end(notes, start, guess, bars, bpb):
    """Index of the passage's last note: the first silence of verse_gap bars after most of it is sung, else the
    longest breath where the requested bars run out."""
    for i in range(len(notes) - 1):
        if notes[i + 1]['start'] - notes[i]['end'] >= Q['verse_gap'] * bpb * guess and \
                notes[i]['start'] - start >= 0.6 * bars * bpb * guess:
            return i
    # no long silence closes it: end at the longest breath where the requested bars run out (from 60% of them up to
    # all of them at the memo's pulse); a passage of the requested length ends at a phrase boundary
    span = bars * bpb * guess
    if notes[-1]['end'] - start <= 1.1 * span:
        return len(notes) - 1                  # the memo ends about where the requested bars do: keep all of it
    cand = [(notes[i + 1]['start'] - notes[i]['end'], i) for i in range(len(notes) - 1)
            if 0.6 * span <= notes[i]['end'] - start <= span]
    return max(cand)[1] if cand else len(notes) - 1


def verse(notes, key_root, meter_sig=(4, 4), bars_per_phrase=4, phrases=4, bpm=120.0, first_bar=1, beat=None):
    """Place the passage; then, where a repeated phrase's earlier melody starts a note at a weak dip inside a held
    note, split it there and place again (the earlier verse is the cue for the later one's rhythm)."""
    case = _verse(notes, key_root, meter_sig, bars_per_phrase, phrases, bpm, first_bar, beat)
    splits = case.pop('_splits')
    out = []
    sc = H.scale_of(key_root % 12, 'major')
    # a dip between a chromatic pitch and its semitone neighbour is a slide inside one note (an ornament), not a new
    # syllable
    splits = [c for c in splits if not (abs(round(c['left']) - round(c['right'])) == 1 and
                                        (round(c['left']) % 12 not in sc or round(c['right']) % 12 not in sc))]
    # each part of a split lasts at least as long as a re-attack's part (a shorter piece is a consonant)
    min_part = max(R['min_part'], R['part_eighths'] * songform.pulse_of(notes))
    splits = [c for c in splits if all(c['t'] - n['start'] >= min_part and n['end'] - c['t'] >= min_part
                                       for n in notes if abs(c['note_start'] - n['start']) < 1e-6)]
    for n in notes:
        cuts = sorted(c for c in splits if n['start'] < c['t'] < n['end'] and abs(c['note_start'] - n['start']) < 1e-6)
        if not cuts:
            out.append(n)
            continue
        edges = [n['start']] + [c['t'] for c in cuts] + [n['end']]
        pitches = [cuts[0]['left']] + [c['right'] for c in cuts]
        for q, (a, b) in enumerate(zip(edges, edges[1:])):
            midi = int(round(pitches[q])) if q else n['midi']
            out.append(dict(n, start=a, end=b, sung=b - a, steady=b - a, midi=midi, attack=bool(q) or n.get('attack'),
                            pitch=pitches[q] + n.get('tuning_cents', 0) / 100.0, weak=[]))
    case = _verse(out, key_root, meter_sig, bars_per_phrase, phrases, bpm, first_bar, beat)
    case.pop('_splits')
    case['templateSplits'] = [round(c['t'], 3) for c in splits]
    return case


def _verse(notes, key_root, meter_sig=(4, 4), bars_per_phrase=4, phrases=4, bpm=120.0, first_bar=1, beat=None):
    bpb = meter_sig[0]
    per = 2 * bpb
    bars = bars_per_phrase * phrases
    pulse = songform.pulse_of(notes)
    guess = 2 * pulse
    last = verse_end(notes, notes[0]['start'], guess, bars, bpb)
    on = np.array([n['start'] for n in notes[:last + 1]])
    ioi = np.append(on[1:], notes[last]['end']) - on
    first_gap = next((i for i in range(len(on) - 1) if on[i + 1] - notes[i]['end'] >= Q['section_gap'] * guess), len(on) - 1)
    opening = np.arange(first_gap + 1)
    final = np.append(on[1:] - np.array([n['end'] for n in notes[:last]]) > Q['breath'], True)
    # phrase endings: the long last note before each breath, and the verse's last note
    ends = [on[i] for i in range(len(on)) if final[i] and (ioi[i] >= 0.9 * guess or i == len(on) - 1)]
    # 3. bar 1 and tempo together: the opening's metre and every phrase ending on a downbeat
    best = None
    lo, hi = Q['tempo_range']
    if beat:            # a song keeps its tempo: search near the beat found for an earlier passage of the same memo
        guess, lo, hi = beat, 1 - Q['beat_prior'], 1 + Q['beat_prior']
    for k in range(min(Q['max_pickup'] + 1, len(on))):
        if on[k] - on[0] > bpb * guess:              # a pickup is at most one bar
            break
        for P in np.arange(lo * guess, hi * guess, 0.002):
            if (on[-1] - on[k]) / (bpb * P) >= bars:   # the verse must fit the requested bars
                continue
            sc = placement_score(on[opening], ioi[opening], final[opening], P, on[k], bpb) \
                + Q['cadence'] * ending_fit(ends, on[k], P, bpb) - Q['pickup'] * k
            if best is None or sc > best[0]:
                best = (sc, on[k], P)
    if best is None:
        raise ValueError('the verse does not fit the requested bars at any tempo in range')
    _, d0, P = best
    e = P / 2
    sel = [n for n in notes[:last + 1] if n['start'] >= d0 - bpb * P - 0.1]
    if not sel:
        raise ValueError('no notes in the verse')
    ts = np.array([n['start'] for n in sel])
    ioi_all = np.append(ts[1:], sel[-1]['end']) - ts
    # a verse or section ends at the passage's last note or before a silence of verse_gap bars: that note may arrive
    # late (final ritardando) and takes the songwriter's ending
    brk = np.array([i == len(sel) - 1 or ts[i + 1] - sel[i]['end'] >= Q['verse_gap'] * bpb * P for i in range(len(sel))])
    # phrases (G1: a rest, or a long note followed by a rest) and parallel pairs (F5 similarity)
    groups = songform.split_phrases(sel, e)
    pid, first_of = np.zeros(len(sel), int), []
    pos = 0
    for g_i, g in enumerate(groups):
        first_of.append(pos)
        pid[pos:pos + len(g)] = g_i
        pos += len(g)
    sims = {(i, j): songform.similarity(groups[i], groups[j]) for j in range(len(groups)) for i in range(j)}
    # repetition (strophic form, F4-F5, MPR1): a phrase that repeats earlier melody is aligned to it note by note; each
    # aligned note gets the earlier note's bar position, and its pitch when sung within repeat_pitch of it (a hum
    # repeats a line loosely; the songwriter repeats it exactly)
    rep = {}
    for g in range(1, len(groups)):
        if len(groups[g]) < Q['motif']:
            continue                              # too short to tell a repeat from chance
        sim, prs = align_repeat(groups[g], sel[:first_of[g]])
        if sim >= Q['similar']:
            for a, b in prs:
                rep[first_of[g] + a] = (b, sim)
    sung_of = lambda q: q['pitch'] - q.get('tuning_cents', 0) / 100.0  # noqa: E731
    for j, (i0, sim) in rep.items():
        # relative pitch: compare with how the singer sang the same note before (a hummer narrows or widens the same
        # intervals each time), as well as with its written pitch
        near = min(abs(sung_of(sel[j]) - sel[i0]['midi']), abs(sung_of(sel[j]) - sung_of(sel[i0])))
        # only where the line around it repeats exactly (its aligned neighbours have the earlier pitches); a phrase
        # that repeats the rhythm on other notes (a sequence) keeps its own pitches
        nb = [(q, rep[q][0]) for q in (j - 1, j + 1) if q in rep]
        exact = bool(nb) and all(sel[q]['midi'] == sel[m_]['midi'] for q, m_ in nb)
        if sel[j]['midi'] != sel[i0]['midi'] and near <= Q['repeat_pitch'] and exact:
            sel[j] = dict(sel[j], midi=sel[i0]['midi'], repeated_from=i0)

    def pairs(grid):
        """Parallel phrases (MPR1, T6.9): a phrase similar to an earlier one, as a whole or in its opening gesture
        (the pickup plus the note it leads into, T6.7), starts at the same bar position. Returns
        {note index in the later phrase: (matching note index in the earlier phrase, similarity)}."""
        out = {}
        for j in range(1, len(groups)):
            best = None
            for i in range(j):
                cand = [(sims[(i, j)], first_of[j], first_of[i])]
                gi = grid[first_of[i]:first_of[i] + len(groups[i])]
                L = next((q for q, g in enumerate(gi) if g % per == 0), None)   # pickup notes before its downbeat
                if L and L <= Q['max_pickup'] and gi[L] - gi[0] <= per and len(groups[j]) > L:
                    so = songform.similarity(groups[i][:L + 1], groups[j][:L + 1])
                    cand.append((so, first_of[j] + L, first_of[i] + L))
                for c in cand:
                    if c[0] >= Q['similar'] and (best is None or c[0] > best[0]):
                        best = c
            if best:
                out[best[1]] = (best[2], best[0])
        for j, v_ in rep.items():                 # every note of a repeated phrase, not only its first
            out.setdefault(j, v_)
        return out

    def warp(u, es, g, S):
        """Eighths elapsed u seconds into a section whose eighth starts at es and changes steadily by the fraction g
        by its end (S seconds): a gradual ritardando or accelerando (T6.1)."""
        if abs(g) < 1e-9:
            return u / es
        return S / (es * g) * np.log1p(g * u / S)

    # sections: a long silence lets the singer re-sync, at a phrase boundary only; one placement per section, from
    # all its notes (grid fit, long notes and phrase endings on strong beats); the bigger the shift the higher the
    # cost. A section keeps one tempo that may drift steadily through it (a singer slows or speeds up over a long
    # section; T6.1); a breath does not reset it. Parallelism then decides where single notes are written.
    sec_id = np.zeros(len(sel), int)
    for i in range(1, len(sel)):
        sec_id[i] = sec_id[i - 1] + (ts[i] - sel[i - 1]['end'] >= Q['section_gap'] * P and pid[i] != pid[i - 1])
    c = (ts - d0) / e                    # grid position of every attack, in eighths from bar 1's downbeat
    e_loc = np.full(len(sel), e)         # the eighth's length where each attack is sung
    choices = []
    end_r = 1.0                          # the tempo the previous section ended at (relative to the song's)
    for k in range(1, sec_id.max() + 1):
        idx = np.where(sec_id == k)[0]
        fin = np.append(ts[idx][1:] - np.array([sel[j]['end'] for j in idx[:-1]]) > Q['breath'], True)
        keep = ~brk[idx]                                   # a section's last note arrives late (final ritardando)
        use, fin = (idx[keep], fin[keep]) if keep.any() else (idx, fin)
        t0 = ts[idx[0]]
        S = max(ts[idx[-1]] - t0, 1.0)
        # a drift builds up gradually: the longer the section, the more its tempo may have changed by its end
        ramp = min(Q['section_ramp'], Q['drift_rate'] * S) if Q['drift_rate'] else Q['section_ramp']
        gs = 0.01 * np.arange(-int(ramp / 0.01 + 1e-9), int(ramp / 0.01 + 1e-9) + 1)
        cg = (t0 - d0) / e                       # where counting through at the song's tempo puts the first note
        grid = [int(round(x)) for x in c]
        # only a clear repeat of earlier material may decide a re-entry (a shared motif may not)
        models = [(j, grid[i0] % per, sim) for j, (i0, sim) in pairs(grid).items()
                  if sec_id[j] == k and sec_id[i0] < k and sim >= Q['reentry_similar']]
        mj = np.array([j for j, _, _ in models], int)
        mpos = np.array([p_ for _, p_, _ in models], float)
        msim = np.array([s_ for _, _, s_ in models], float)
        # the eighth the section re-enters on: at the song's tempo, allowing a steady drift through the section
        best, by_class = None, {}
        for g in gs:
            tcost = Q['tempo_change'] * np.log2(1 + g) ** 2 / 2    # mean (log tempo ratio)^2 of its start and end
            wu = warp(ts[use] - t0, e, g, S)
            wm = warp(ts[mj] - t0, e, g, S) if len(mj) else None
            for c0 in np.arange(np.floor(cg) - 2, np.ceil(cg) + 2, 0.04):
                sc = placement_score(None, ioi_all[use], fin, P, None, bpb, c=c0 + wu) \
                    - Q['section_move'] * ((c0 - cg) / 2) ** 2 - tcost
                if len(mj):
                    dist = np.abs(((c0 + wm - mpos + per / 2) % per) - per / 2)
                    sc += Q['parallel'] * float(np.sum(msim * np.exp(-0.5 * dist ** 2)))
                if best is None or sc > best[0]:
                    best = (sc, c0)
                kc = int(np.round(c0))
                by_class[kc] = max(by_class.get(kc, -np.inf), sc)
        c0 = best[1]
        k0 = int(np.round(c0))
        runner = max(((v_, k_) for k_, v_ in by_class.items() if k_ != k0), default=(best[0], k0))
        # melody-only bar placement is uncertain (T6.12): report the runner-up and the margin for the songwriter
        choices.append({'sourceStart': round(float(t0), 3), 'eighth': k0, 'runnerUp': runner[1],
                        'margin': round(float(by_class[k0] - runner[0]), 2)})
        # the section keeps the song's tempo unless its notes clearly show a steady drift (a singer slowing or
        # speeding up through a long section): the drift must beat the steady tempo by drift_evidence, judged with a
        # looser timing tolerance (tempo is a property of the overall timing, not of single onsets)
        def in_class(g, sd, ratio):
            es_ = e * ratio
            wu = warp(ts[use] - t0, es_, g, S)
            keep_sd, Q['fit_sd'] = Q['fit_sd'], sd
            try:
                return max((placement_score(None, ioi_all[use], fin, 2 * es_, None, bpb, c=x + wu)
                            - Q['section_move'] * ((x - cg) / 2) ** 2, x) for x in np.arange(k0 - 0.5, k0 + 0.5, 0.02))
            finally:
                Q['fit_sd'] = keep_sd
        steady = in_class(0.0, Q['tempo_sd'], 1.0)[0]
        # only a tempo change that moves the grid by at least drift_lag eighths by the section's end needs a tempo
        # model (a smaller one is followed by the slow-drift passes below)
        cands = [(g_, r_) for g_ in gs for r_ in np.arange(1 - Q['start_tempo'], 1 + Q['start_tempo'] + 1e-9, 0.01)
                 if abs(warp(S, e * end_r * r_, g_, S) - S / e) >= Q['drift_lag']]
        drift = max(((in_class(g_, Q['tempo_sd'], end_r * r_)[0], g_, end_r * r_) for g_, r_ in cands),
                    default=(-np.inf, 0.0, 1.0))
        # with no clear drift the section is placed at the song's tempo
        g, ratio = drift[1:] if drift[0] - steady >= Q['drift_evidence'] else (0.0, 1.0)
        es = e * ratio
        c0 = in_class(g, Q['phase_sd'], ratio)[1]
        choices[-1].update(beat=round(float(2 * es), 4), tempoDrift=round(float(g), 3),
                           driftEvidence=round(float(drift[0] - steady), 2))
        end_r = ratio * (1 + g)
        c[idx] = c0 + warp(ts[idx] - t0, es, g, S)
        u_ = ts[idx] - t0
        e_loc[idx] = es * (1 + g * u_ / S)
    par = pairs([int(round(x)) for x in c])

    def viterbi(c, par_pos):
        # Viterbi over eighth slots for every attack
        nxt_on = np.append(ts[1:], sel[-1]['end'])
        ioi = nxt_on - ts
        breath_after = np.append(ts[1:] - np.array([n['end'] for n in sel[:-1]]) > Q['breath'], True)
        lo, hi = -per, per * bars - 1
        C = list(range(-4, 5))
        cand, cost, back = [], [], []
        for i, t in enumerate(ts):
            c0 = c[i]
            sl = [s for s in (int(round(c0)) + k for k in C) if lo <= s <= hi]
            held = min(ioi[i], 5 * e_loc[i]) / (2 * e_loc[i])
            ln = min(held, 2.0)
            local = []
            for s in sl:
                cc = ((s - c0) / (Q['dev'] * (Q['final_dev'] if brk[i] else 1.0))) ** 2
                cc -= Q['metric'] * strength(s, bpb) * ln
                if i in par_pos and s % per == par_pos[i][0]:
                    cc -= Q['parallel'] * par_pos[i][1]
                if breath_after[i] and held >= 0.9:
                    cc -= Q['cadence_slot'] * landing(s, bpb)
                local.append(cc)
            cand.append(sl)
            if i == 0:
                cost.append(np.array(local))
                back.append(np.zeros(len(sl), int))
                continue
            prev = cand[i - 1]
            pc = cost[-1]
            sung = ioi[i - 1] / e_loc[i - 1]
            across = breath_after[i - 1]
            row, bk = [], []
            for s, lc in zip(sl, local):
                best, arg = np.inf, -1
                for j, (ps, cv) in enumerate(zip(prev, pc)):
                    if s <= ps:
                        continue
                    w = s - ps
                    tc = 0.0 if across else Q['ratio'] * np.log2(w / max(sung, 0.3)) ** 2
                    if cv + tc < best:
                        best, arg = cv + tc, j
                row.append(best + lc)
                bk.append(arg)
            cost.append(np.array(row))
            back.append(np.array(bk))
        j = int(np.argmin(cost[-1]))
        slots = []
        for i in range(len(sel) - 1, -1, -1):
            slots.append(cand[i][j])
            j = back[i][j]
        return slots[::-1]

    def parallel_positions(slots):
        return {j: (slots[i0] % per, sim) for j, (i0, sim) in par.items()}

    slots = viterbi(c, parallel_positions([int(round(x)) for x in c]))
    # the singer drifts slowly inside a long section: follow the smoothed timing residual and place the slots again
    width = Q['drift_bars'] * bpb * P
    for _ in range(Q['drift_passes']):
        res = c - np.array(slots)
        new = c.copy()
        for i in range(len(ts)):
            w = np.exp(-0.5 * ((ts - ts[i]) / width) ** 2) * (sec_id == sec_id[i])
            new[i] = c[i] - float(np.sum(w * res) / np.sum(w))
        c = new
        slots = viterbi(c, parallel_positions(slots))
    # relative pitch across repeats: a note sung three or more times in the same place of a repeated line (same bar
    # position, same section, the same next note at the same distance, and the same previous note unless a breath
    # comes before it) is one written note. A hum narrows or widens an interval differently each time; the
    # songwriter writes the pitch most instances agree on (the median of the sung pitches, rounded in key)
    if Q['consensus']:
        sc_key = H.scale_of(key_root % 12, 'major')
        breath_before = [True] + [ts[i] - sel[i - 1]['end'] > Q['breath'] for i in range(1, len(sel))]
        groups_ctx = {}
        for i in range(len(sel) - 1):
            if ts[i + 1] - sel[i]['end'] > Q['breath']:
                continue
            prev_ctx = None if breath_before[i] else (slots[i] - slots[i - 1], sel[i - 1]['midi'])
            ctx = (sec_id[i], slots[i] % per, slots[i + 1] - slots[i], sel[i + 1]['midi'], prev_ctx)
            groups_ctx.setdefault(ctx, []).append(i)
        for members in groups_ctx.values():
            # instances of the same written note only (a parallel line may put another pitch there)
            mid_ = float(np.median([sel[i]['midi'] for i in members]))
            members = [i for i in members if abs(sel[i]['midi'] - mid_) <= Q['repeat_pitch']]
            if len(members) < Q['consensus_min']:
                continue
            rel = np.array([sung_of(sel[i]) for i in members])
            med = float(np.median(rel))
            a_ = int(np.floor(med))
            target = min(((abs(med - c_) + (0.0 if c_ % 12 in sc_key else 0.15), c_) for c_ in (a_, a_ + 1)))[1]
            for i in members:
                if sel[i]['midi'] != target and abs(sung_of(sel[i]) - target) <= Q['repeat_pitch']:
                    sel[i] = dict(sel[i], midi=target, consensus=True)
    # inside one section a repeated line keeps its rhythm (a chorus restates its words' rhythm; a new verse may add
    # syllables): a same-pitch re-attack in a later statement, where the earlier statement holds one note through that
    # point (same bar position, same note before it), is a re-articulation and joins the note before it
    if Q['repeat_merge']:
        drop = set()
        for j in range(1, len(sel) - 1):
            a_, b_ = sel[j], sel[j + 1]
            if b_['midi'] != a_['midi'] or not b_.get('attack') or ts[j + 1] - a_['end'] > 0.06:
                continue
            w = slots[j + 1] - slots[j]
            for i in range(1, j):
                if sec_id[i] != sec_id[j] or slots[i] % per != slots[j] % per or sel[i]['midi'] != a_['midi'] \
                        or sel[i - 1]['midi'] != sel[j - 1]['midi'] or slots[i] - slots[i - 1] != slots[j] - slots[j - 1]:
                    continue
                if i + 1 < len(sel) and slots[i + 1] > slots[i] + w and ts[i + 1] - sel[i]['end'] <= Q['breath']:
                    drop.add(j + 1)
                    break
        if drop:
            keep_i = [i for i in range(len(sel)) if i not in drop]
            for j in sorted(drop):
                p_ = max(i for i in keep_i if i < j)
                sel[p_] = dict(sel[p_], end=sel[j]['end'])
            remap = {o: k_ for k_, o in enumerate(keep_i)}
            rep = {remap[j]: (remap[i0], s_) for j, (i0, s_) in rep.items() if j in remap and i0 in remap}
            sel = [sel[i] for i in keep_i]
            slots = [slots[i] for i in keep_i]
            ts, brk, sec_id, pid = ts[keep_i], brk[keep_i], sec_id[keep_i], pid[keep_i]
    span = per * bars_per_phrase               # eighths per sentence
    # each sentence starts with its pickup: the notes after the last breath before its first downbeat, at most a bar
    # (a pickup belongs to the sentence it leads into)
    # sentences are musical lines, not fixed windows: sentence k lands on its requested bar line, or, when no note
    # starts there and the notes after it (at most max_pickup) lead into the next bar line, one bar later (a line that
    # comes in a bar late after a breath). Its pickup always belongs to it: the notes before its downbeat after the last
    # breath, at most a bar
    onset = set(slots)

    def pickup_into(D):
        # a pickup group (1 to max_pickup notes after a breath, within the bar before D) leads into D
        before = [q for q in range(len(slots)) if D - per <= slots[q] < D]
        if not before or len(before) > Q['max_pickup']:
            return False
        q = before[0]
        return q == 0 or ts[q] - sel[q - 1]['end'] > Q['breath']
    downs = [0]
    for k in range(1, phrases):
        D = k * span
        inside = [s_ for s_ in slots if D < s_ < D + per]
        if D not in onset and not pickup_into(D) and D + per in onset and len(inside) <= Q['max_pickup']:
            D += per
        downs.append(max(D, downs[-1] + per))
    opens = {0: -per}
    k_pick = sum(1 for q in slots if q < 0)       # pickup notes before bar 1
    for k in range(1, phrases):
        D = downs[k]
        j = next((q for q in range(len(slots)) if slots[q] >= D), None)
        if j is None:
            continue
        f = j
        while f > 0 and slots[f - 1] >= D - per and ts[f] - sel[f - 1]['end'] <= Q['breath']:
            f -= 1
        if f < j and slots[f] >= D - per and (f == 0 or ts[f] - sel[f - 1]['end'] > Q['breath']):
            opens[k] = slots[f]
        elif k_pick and slots[j] == D and j - k_pick >= 1 and slots[j - k_pick] >= D - per and \
                all(slots[q + 1] - slots[q] <= 2 for q in range(j - k_pick, j)):
            # no breath marks it: the opening's pickup length recurs at later phrase starts (T6.7), when those
            # notes are short (an eighth or a quarter each) and lead straight into the downbeat
            opens[k] = slots[j - k_pick]
        else:
            opens[k] = D
    bounds = [opens.get(k, downs[k]) for k in range(phrases)] + [per * bars]
    sent = [max(k for k in range(phrases) if bounds[k] <= s_) if s_ >= bounds[0] else 0 for s_ in slots]
    out = []
    for i, (n, s) in enumerate(zip(sel, slots)):
        nxt = slots[i + 1] if i + 1 < len(slots) else None
        bar_line = ((s + 1) // per + 1) * per   # the bar line after the note (an anticipation carries into the next bar)
        sung_end = s + max(1, int(round((n['end'] - n['start']) / e)))
        if nxt is None or brk[i]:
            # songwriter's preference: a verse's final note stops one beat before the bar line
            end = bar_line - 2 * Q['final_rest_beats'] if bar_line - 2 * Q['final_rest_beats'] > s else bar_line
            end = end if nxt is None else max(s + 1, min(end, nxt - 1))
            out.append({'start': s / 2, 'end': end / 2, 'pitch': n['midi'], 'source': [round(n['start'], 3), round(n['end'], 3)]})
            continue
        rest = (sel[i + 1]['start'] - n['end']) / P >= Q['rest_bars'] * bpb
        held = max(sung_end, bar_line) if s % per == 0 else sung_end   # cadences land on downbeats (T6.4, T7.3)
        if sent[i + 1] != sent[i]:
            # the next note opens the next sentence: end by that sentence's first downbeat, and an eighth before
            # its pickup (a breath between sentences)
            D = downs[sent[i + 1]]
            end = min(nxt - 1 if nxt < D else nxt, D)
            if rest:
                end = min(end, held)
        elif not rest:
            end = nxt                                 # legato inside a sentence (breaths are not written)
        else:
            # a written rest: a cadence note on a downbeat holds to its bar line, any other note keeps its sung
            # length; an eighth before the next note at the latest
            end = min(nxt - 1, held)
        end = max(s + 1, end)
        out.append({'start': s / 2, 'end': end / 2, 'pitch': n['midi'], 'source': [round(n['start'], 3), round(n['end'], 3)]})
    spb = 60.0 / bpm
    sec = lambda b: round((b + bpb) * spb, 5)  # noqa: E731
    sentences = []
    for k in range(phrases):
        a = opens.get(k, downs[k]) / 2
        b = opens.get(k + 1, downs[k + 1]) / 2 if k + 1 < phrases else bpb * bars
        nb = ((downs[k + 1] if k + 1 < phrases else per * bars) - downs[k]) // per
        sentences.append({'id': 'sentence-%d' % (k + 1), 'firstBar': first_bar + downs[k] // per, 'barCount': int(nb),
                          'start': sec(a), 'end': sec(b), 'barStart': sec(downs[k] / 2),
                          'prediction': [dict(start=sec(o['start']), end=sec(o['end']), pitch=o['pitch']) for o in out
                                         if a <= o['start'] < b]})
    # a held note inside a repeated phrase (not its last note) whose earlier counterpart is shorter: if a weak dip sits where the earlier
    # melody starts its next note (within an eighth), that dip is a new syllable
    splits = []
    for j, (i0, sim) in rep.items():
        n = sel[j]
        if not n.get('weak') or j + 1 >= len(sel) or i0 + 1 >= len(slots) or pid[j + 1] != pid[j]:
            continue
        model_len = slots[i0 + 1] - slots[i0]
        if slots[j + 1] - slots[j] < model_len + 1:
            continue
        for c in n['weak']:
            pos = (c['t'] - n['start']) / e
            if abs(pos - model_len) <= 1.0:
                splits.append(dict(c, note_start=n['start']))
                break
    return {'_splits': splits, 'bpm': bpm, 'meter': list(meter_sig), 'downbeat': sec(0), 'start': 0, 'end': sec(bpb * bars), 'pickupBars': 1,
            'firstBar': first_bar, 'phraseBars': bars_per_phrase, 'barCount': bars, 'grid': 'eighth',
            'originalDownbeat': round(float(d0), 3), 'sourcePeriod': round(float(P), 4),
            'cadenceBar': int(slots[-1] // per) + 1, 'phrases': [[float(g[0]['start']), float(g[-1]['end'])] for g in groups],
            'parallel': {str(j): [int(i0), round(float(sim), 2)] for j, (i0, sim) in par.items()},
            'sectionChoices': choices,
            'sentences': sentences, 'events': out}


# ------------------------------------------------------------------------------------------------ whole recording
def sentences_needed(notes, meter_sig=(4, 4), bars_per_phrase=4):
    """How many sentences of bars_per_phrase bars cover the sung passage at the memo's own pulse."""
    beat = 2 * songform.pulse_of(notes)
    span = notes[-1]['end'] - notes[0]['start']
    return max(1, int(np.ceil(span / (meter_sig[0] * beat * bars_per_phrase) - 1e-9)))


def analyse(audio, ffmpeg=None):
    """Sung notes and key information from a recording (the slow step; reuse it across attempts)."""
    x, sr = H.load_audio(audio, ffmpeg)
    notes, info = notes_from_audio(x, sr)
    info['duration'] = len(x) / sr
    return notes, info


def predict_case(audio, ffmpeg=None, meter_sig=(4, 4), bars_per_phrase=4, phrases=None, project_audio=None, start=0.0,
                 first_bar=1, beat=None, analysis=None):
    """The full transcription (an editor case) from the recording and the requested form only. With phrases=None
    the number of sentences is estimated from the length of the singing. Pass analysis=analyse(audio) to reuse the
    note analysis across attempts."""
    import copy
    import hashlib
    notes, info = copy.deepcopy(analysis) if analysis else analyse(audio, ffmpeg)
    root = info['root'] if info['mode'] == 'major' else (info['root'] + 3) % 12
    notes = [n for n in notes if n['start'] >= start]      # the passage begins with the first note after start
    if not notes:
        raise ValueError('no sung notes found' + (' after %.2f s' % start if start else ''))
    estimated = phrases is None
    if estimated:
        phrases = sentences_needed(notes, meter_sig, bars_per_phrase)
    sung = {'notes': len(notes), 'start': round(notes[0]['start'], 3), 'end': round(notes[-1]['end'], 3),
            'pulse': round(songform.pulse_of(notes), 4)}
    case = verse(notes, root, meter_sig, bars_per_phrase, phrases, first_bar=first_bar, beat=beat)
    case['sentenceCount'] = {'count': phrases, 'estimated': estimated}
    case['sung'] = sung
    spb = 60.0 / case['bpm']
    bpb = meter_sig[0]
    # voice playback: score time -> recording time, re-anchored at the first note after each breath
    events = case['events']
    for line in case['sentences']:
        mine = [e for e in events if line['start'] - 1e-6 <= (e['start'] + bpb) * spb < line['end'] - 1e-6]
        anchors = []
        for j, e in enumerate(mine):
            prev = events[events.index(e) - 1] if events.index(e) > 0 else None
            if j == 0 or (prev and e['source'][0] - prev['source'][1] > Q['breath']):
                anchors.append({'start': round((e['start'] + bpb) * spb, 5), 'sourceStart': e['source'][0]})
        if anchors:
            first = anchors[0]
            line['sourceStart'] = round(first['sourceStart'] - (first['start'] - line['start']), 3)
            line['sourceCuts'] = anchors[1:]
    tonic, mode = info['root'], info['mode']
    name = os.path.splitext(os.path.basename(audio))[0]
    case.update(
        id=H.slug_of(name) + '-verse-general', title=name,
        label=name + ' · transcribed' + (' · from %.1f s' % start if start else ''),
        passageStart=start,
        audio=project_audio or ('audio/' + os.path.basename(audio)), separateSource=True,
        recording_sha256=hashlib.sha256(open(audio, 'rb').read()).hexdigest(), sourceDuration=info['duration'],
        key={'tonic': H.NAMES[tonic].replace('#', '♯'), 'mode': mode, 'sf': H.key_sf(tonic, mode)},
        keyEvidence='Estimated from the recording: tuning-drift-aware key fit (relative_key).',
        loudnessRangeDb=info['loudness_range_db'],
        predictionMethod='hum2midi: attacks, slides and re-attacks from the audio (loudness thresholds scaled to the '
                         'recording); bar 1 and tempo from the opening and every phrase ending; each section placed at '
                         "the song's tempo unless it clearly drifts; eighth-note Viterbi with parallel phrases; "
                         'sentences as musical lines with their pickups; lead-sheet ornament rules.',
        rules={'R': R, 'Q': {k: list(v) if isinstance(v, tuple) else v for k, v in Q.items()}})
    return case
