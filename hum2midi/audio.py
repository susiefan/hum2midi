"""Audio front end: load a recording, track its pitch, cut it into notes and read the key against a drifting tuning.

Everything runs locally. These functions are shared by the transcriber (transcriber.py).
"""
import os
import sys

import numpy as np

NAMES = 'C C# D D# E F F# G G# A A# B'.split()
MAJOR = (0, 2, 4, 5, 7, 9, 11)
MINOR = (0, 2, 3, 5, 7, 8, 10)
# Krumhansl-Kessler key profiles
PROF_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
PROF_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

def scale_of(root, mode):
    return {(root + s) % 12 for s in (MAJOR if mode == 'major' else MINOR)}


def load_audio(path, ffmpeg=None):
    """Mono samples and sample rate. Reads most formats with pedalboard; with ffmpeg if given; else macOS afconvert."""
    path = os.path.expanduser(path)
    if ffmpeg:
        import subprocess
        sr = 24000
        pcm = subprocess.run([ffmpeg, '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr), '-f', 's16le', 'pipe:1'],
                             check=True, capture_output=True).stdout
        return np.frombuffer(pcm, dtype='<i2').astype(np.float64) / 32768, sr
    from pedalboard.io import AudioFile
    try:
        with AudioFile(path) as f:
            x = f.read(f.frames).mean(0).astype(np.float64)
            sr = f.samplerate
        return x, sr
    except Exception:
        # formats pedalboard can't open (e.g. some .caf/.aac/.opus): convert with macOS afconvert, then read
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            wav = os.path.join(tmp, 'in.wav')
            subprocess.run(['afconvert', '-f', 'WAVE', '-d', 'LEI16', path, wav], check=True, capture_output=True)
            with AudioFile(wav) as f:
                x = f.read(f.frames).mean(0).astype(np.float64)
                sr = f.samplerate
        return x, sr

# ================================================================================================ 1. pitch contour
def contour(x, sr):
    """YIN pitch every 5 ms (40 ms window, 65-1000 Hz). Returns t, midi (float), voiced mask, loudness (dB re 95th pct)."""
    x = x - np.convolve(x, np.ones(64) / 64, 'same')
    hop, W = int(0.005 * sr), int(0.040 * sr)
    tmax, tmin = int(sr / 65), int(sr / 1000)
    n = (len(x) - W) // hop
    fr = x[np.arange(W)[None, :] + hop * np.arange(n)[:, None]]
    N = 1 << int(np.ceil(np.log2(2 * W)))
    F = np.fft.rfft(fr, N)
    ac = np.fft.irfft(F * np.conj(F), N)[:, :tmax + 1]
    cs = np.cumsum(np.hstack([np.zeros((n, 1)), fr ** 2]), axis=1)
    tau = np.arange(tmax + 1)
    d = (cs[:, W - tau] - cs[:, 0][:, None]) + (cs[:, W][:, None] - cs[:, tau]) - 2 * ac
    cm = np.ones_like(d)
    cm[:, 1:] = d[:, 1:] * np.arange(1, tmax + 1) / np.maximum(np.cumsum(d[:, 1:], axis=1), 1e-12)
    cm[:, :tmin] = 1
    f0 = np.zeros(n)
    conf = np.ones(n)
    for i in range(n):
        c = cm[i]
        below = np.where(c[tmin:] < 0.15)[0]
        if len(below):
            t = tmin + below[0]
            while t + 1 <= tmax and c[t + 1] < c[t]:
                t += 1
        else:
            t = tmin + np.argmin(c[tmin:])
        # sub-harmonic errors: a hummed (near-sine) voice often misses the 0.15 threshold at its true period and locks
        # onto 2x or 3x the period (an octave or a 12th too low). Prefer t/2 or t/3 when it has a clear dip of its own.
        for k in (3, 2):
            lo_, hi_ = max(tmin, int(t / k) - 3), min(tmax, int(t / k) + 4)
            if hi_ - lo_ >= 3:
                j = lo_ + int(np.argmin(c[lo_:hi_]))
                if lo_ < j < hi_ - 1 and c[j] < max(0.3, 1.5 * c[t] + 0.1):
                    t = j
                    break
        tt = t
        if 1 <= t < tmax:
            a, b, cc = c[t - 1], c[t], c[t + 1]
            den = a - 2 * b + cc
            tt = t + (0.5 * (a - cc) / den if abs(den) > 1e-12 else 0)
        f0[i] = sr / tt
        conf[i] = c[t]
    rdb = 20 * np.log10(np.sqrt((fr ** 2).mean(1)) + 1e-9)
    rdb -= np.percentile(rdb, 95)
    # loud frames keep a looser confidence: a soft-consonant or breathy hum is still sung pitch
    voiced = ((conf < 0.25) | ((conf < 0.4) & (rdb > -22))) & (rdb > -35) & (f0 > 70) & (f0 < 1000)
    return np.arange(n) * hop / sr + W / 2 / sr, 69 + 12 * np.log2(np.maximum(f0, 1) / 440), voiced, rdb


# ================================================================================================ 2. note segmentation
def segment(t, m, v, r):
    """Notes from the contour: octave/glitch repair, syllable splits (silence and loudness dips), pitch-change splits."""
    n, dt = len(t), t[1] - t[0]
    m, v = m.copy(), v.copy()
    fixed = m.copy()
    for i in np.where(v)[0]:
        lo, hi = max(0, i - 12), min(n, i + 13)
        nb = m[lo:hi][v[lo:hi]]
        if len(nb) < 5:
            continue
        dd = m[i] - np.median(nb)
        if abs(abs(dd) - 12) < 1.0:
            fixed[i] = m[i] - 12 * np.sign(dd)
        elif abs(abs(dd) - 19) < 1.0:
            fixed[i] = m[i] - 19 * np.sign(dd)
        elif abs(dd) > 2.5:
            v[i] = False
    m = fixed
    sm = m.copy()
    for i in np.where(v)[0]:
        sm[i] = np.median(m[max(0, i - 2):i + 3][v[max(0, i - 2):i + 3]])
    runs, i = [], 0
    while i < n:
        if not v[i]:
            i += 1
            continue
        j = i
        while True:
            k = j + 1
            while k < n and not v[k] and (k - j) * dt <= 0.03:
                k += 1
            if k < n and v[k] and (k - j) * dt <= 0.03 + 1e-9:
                j = k
            else:
                break
            while j + 1 < n and v[j + 1]:
                j += 1
        while j + 1 < n and v[j + 1]:
            j += 1
        runs.append((i, j))
        i = j + 1
    notes = []
    for a, b in runs:
        idx = [k for k in range(a, b + 1) if v[k]]
        if not idx:
            continue
        cuts = [a]
        ref = np.median(sm[idx[:min(len(idx), 10)]])
        k = a
        while k <= b:
            if v[k] and abs(sm[k] - ref) > 0.7:
                win = [q for q in range(k, min(b + 1, k + 10)) if v[q]]
                if len(win) >= 8 and np.all(np.abs(sm[win] - sm[k]) < 0.5):
                    cuts.append(k)
                    ref = np.median(sm[win])
                    k += 10
                    continue
            k += 1
        for k in range(a + 8, b - 8):
            if r[k] < min(r[k - 8:k].max(), r[k + 1:k + 9].max()) - 7 and r[k] == r[k - 3:k + 4].min():
                if all(abs(k - q) > 10 for q in cuts):
                    cuts.append(k)
        cuts = sorted(cuts) + [b + 1]
        for s, e in zip(cuts[:-1], cuts[1:]):
            sel = [q for q in range(s, e) if v[q]]
            if len(sel) < 4:
                continue
            core = sel[len(sel) // 5: len(sel) - len(sel) // 5] or sel
            notes.append({'start': float(t[s]), 'end': float(t[e - 1] + dt), 'pitch': float(np.median(m[core])),
                          'spread': float(np.percentile(m[core], 90) - np.percentile(m[core], 10)), 'loud': float(np.max(r[s:e]))})
    return [x for x in notes if x['end'] - x['start'] >= 0.08 or (x['spread'] < 0.3 and x['loud'] > -6)]

def relative_key(notes, fixed=None, step=0.05, lam=3.0, gap=0.6, change=3.0):
    """Keys from relative pitch, robust to a drifting voice and to key changes.

    Within a sentence a singer keeps the intervals, but across a memo the tuning drifts (often by +-50 cents) and the
    key can move (a later line may lean on borrowed notes). Each sentence gets a (key, tuning
    offset) state; a joint Viterbi lets the offset glide (cost lam per semitone, circular) and the key change only
    when the evidence pays for it (cost `change`, about 3 s of well-fitting singing).
    Emission per note (weighted by duration): closeness to the semitone grid (x4: the voice decides the tuning), in or
    out of the scale (x0.5: breaks ties such as which side of a 50-cent drift), and tonal centre (key profile, plus a
    bonus when a sentence ends on the tonic or fifth), which separates relative major/minor.
    Returns (home root, home mode, per-note offsets, per-note (root, mode), drift [(start, cents)], keys [(start, key)])."""
    ph, idx = [[notes[0]]], [[0]]
    for i, (a, b) in enumerate(zip(notes, notes[1:]), start=1):
        if b['start'] - a['end'] > gap:
            ph.append([b]); idx.append([i])
        else:
            ph[-1].append(b); idx[-1].append(i)
    O = np.arange(-0.5, 0.5, step)
    D = np.abs(O[:, None] - O[None, :])
    D = np.minimum(D, 1 - D)
    keys = [fixed] if fixed else [(r, m) for r in range(12) for m in ('major', 'minor')]
    pn = {m: (p - p.min()) / (p.max() - p.min()) for m, p in (('major', PROF_MAJ), ('minor', PROF_MIN))}
    E = np.zeros((len(ph), len(keys), len(O)))
    for j, p in enumerate(ph):
        P = np.array([n['pitch'] for n in p])[:, None] - O[None, :]          # notes x offsets
        R = np.round(P)
        dev = np.abs(P - R)
        w = np.array([n['end'] - n['start'] for n in p])[:, None]
        pc = R.astype(int) % 12
        for ki, (r, m) in enumerate(keys):
            sc = np.zeros(12, bool)
            sc[list(scale_of(r, m))] = True
            rel = (pc - r) % 12
            cen = 0.15 * pn[m][rel]
            last = rel[-1]
            end_bonus = np.where(last == 0, 0.6, np.where(last == 7, 0.25, 0.0)) * min(1.5, 0.5 + float(w[-1, 0]))
            if j == len(ph) - 1:
                end_bonus = end_bonus * 3       # the memo's final note is the strongest tonic evidence (KB T1.3)
            E[j, ki] = (w * (0.5 * np.where(sc[pc], 1.0, -1.0) - 4.0 * dev + cen)).sum(0) + end_bonus
    # key-change costs: any change costs `change`; a change by a semitone in the same mode costs much more, because
    # with a drifting voice it is nearly always the +-50 c tuning ambiguity, not a modulation
    K = len(keys)
    C = np.zeros((K, K))
    for a, (ra, ma) in enumerate(keys):
        for b, (rb, mb) in enumerate(keys):
            if a != b:
                C[a, b] = change + (6.0 if ma == mb and (ra - rb) % 12 in (1, 11) else 0.0)
    # Between sentences the tuning can move straight (step dO) or across the +-50 c line (step dO -+ 1), which renames
    # every note by a semitone. Both routes are allowed (an up-55 c sag-recovery is as real as a down-45 c sag); the
    # route that crosses the line maps the raw key to the *same* musical key shifted by one (w = +1: labels go up).
    dO = O[None, :] - O[:, None]                                       # from-offset x to-offset
    rot = {w: np.array([keys.index(((r + w) % 12, m)) if ((r + w) % 12, m) in keys else ki
                        for ki, (r, m) in enumerate(keys)]) for w in (-1, 0, 1)}
    V = E[0].copy()
    BK, BO, BW = [], [], []
    for j in range(1, len(ph)):
        best = None
        for w in (-1, 0, 1):
            step = np.abs(dO - w)
            M = V[:, :, None] - lam * step[None, :, :] - np.where(step <= 0.9, 0.0, 1e9)[None, :, :]
            bo = M.argmax(1)                                   # from-key x to-offset
            A = M.max(1)
            T = A[:, None, :] - C[:, rot[w]][:, :, None]       # from-key x to-key(raw) x to-offset
            val, arg = T.max(0), T.argmax(0)
            cand = [val, arg, np.take_along_axis(bo, arg, 0), np.full(val.shape, w)]
            if best is None:
                best = cand
            else:
                better = val > best[0]
                best = [np.where(better, c, b) for c, b in zip(cand, best)]
        V = best[0] + E[j]
        BK.append(best[1]); BO.append(best[2]); BW.append(best[3])
    k, o = np.unravel_index(int(np.argmax(V)), V.shape)
    path = [(int(k), int(o))]
    ws = []
    for bk, bo, bw in zip(reversed(BK), reversed(BO), reversed(BW)):
        ws.append(int(bw[k, o]))
        k2 = int(bk[k, o])
        o2 = int(bo[k, o])
        k, o = k2, o2
        path.append((k, o))
    path = path[::-1]
    # unwrap: the offset grid is circular, so a voice drifting past -50 c reappears at +45 c and every label jumps a
    # semitone. Keep the tuning path continuous instead, so all notes stay relative to
    # how the memo started, and move that sentence's key with it.
    ws = ws[::-1]                                       # route taken into sentence j (j >= 1)
    us = [float(O[path[0][1]])]
    for j in range(1, len(path)):
        us.append(us[-1] + float(O[path[j][1]] - O[path[j - 1][1]]) - ws[j - 1])
    # anchor the continuous path where most of the singing is (duration-weighted median), not on the first sentence:
    # a take that opens right on the +-50 c boundary would otherwise move the whole memo by a semitone
    wts = np.array([sum(n['end'] - n['start'] for n in p) for p in ph])
    order = np.argsort(us)
    med = us[order[np.searchsorted(np.cumsum(wts[order]), wts.sum() / 2)]]
    us = [x - round(med) for x in us]
    unwrapped = []
    for (k, o), u in zip(path, us):
        n_up = int(round(float(O[o]) - u))             # labels move up by this many semitones
        r, m = keys[k]
        unwrapped.append((u, ((r + n_up) % 12, m)))
    per_off, per_key = [0.0] * len(notes), [None] * len(notes)
    for ids, (u, km) in zip(idx, unwrapped):
        for i in ids:
            per_off[i] = u
            per_key[i] = km
    dur = {}
    for p, (u, km) in zip(ph, unwrapped):
        dur[km] = dur.get(km, 0) + sum(n['end'] - n['start'] for n in p)
    home = max(dur, key=dur.get)
    regions = []
    for p, (u, km) in zip(ph, unwrapped):
        name = '%s:%s' % (NAMES[km[0]], km[1])
        if not regions or regions[-1][1] != name:
            regions.append((round(p[0]['start'], 2), name))
    if os.environ.get('HUM2MIDI_DEBUG'):
        print('keys', regions, 'home', home, 'score %.1f' % float(V.max()), file=sys.stderr)
    return home[0], home[1], per_off, per_key, [(round(p[0]['start'], 2), int(round(u * 100))) for p, (u, km) in zip(ph, unwrapped)], regions

def key_sf(root, mode):
    """Key signature as sharps (+) / flats (-), for MIDI and the eval page."""
    r = root if mode == 'major' else (root + 3) % 12
    sf = (7 * r) % 12
    return sf - 12 if sf > 6 else sf


def slug_of(name):
    """A short lowercase id made of letters, digits and dashes."""
    return ''.join(c if c.isalnum() else '-' for c in name.lower()).strip('-')[:40] or 'song'
