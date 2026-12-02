"""Find the song inside a rough voice memo: phrase features, melodic repetition, hook, verse/chorus roles and which
silences/fragments to drop. Thresholds and their sources: docs/knowledge/HARMONY_VOICE_LEADING_AND_SONG_FORM.md (Part B).
"""
import numpy as np

NAMES = 'C C# D D# E F F# G G# A A# B'.split()


def nm(p):
    return '%s%d' % (NAMES[p % 12], p // 12 - 1)


def pulse_of(notes):
    """8th-note pulse (s) from inter-onset intervals inside phrases (median of the short IOIs, folded to 0.18-0.36 s)."""
    on = np.array([n['start'] for n in notes])
    ioi = np.diff(on)
    ioi = ioi[(ioi > 0.12) & (ioi < 0.9)]
    if not len(ioi):
        return 0.25
    gs = np.arange(0.18, 0.36, 0.002)
    dev = [np.mean(np.abs(ioi / g - np.round(ioi / g))) for g in gs]
    return float(gs[int(np.argmin(dev))])


def split_phrases(notes, pulse):
    """A new phrase starts after a silence longer than ~3 eighth-notes (or 0.75 s), or after a long note followed by a
    rest of a beat or more (GTTM/LBDM-style boundary cues: rest > long note > leap)."""
    gap_s = max(0.75, 3 * pulse)
    ph = [[notes[0]]]
    for a, b in zip(notes, notes[1:]):
        rest = b['start'] - a['end']
        long_end = (a['end'] - a['start']) >= 3 * pulse and rest >= 2 * pulse
        (ph.append([b]) if rest > gap_s or long_end else ph[-1].append(b))
    # very long phrases (> 16 notes) split at their largest internal gap: phrases centre on ~8 notes (Grouper)
    out = []
    for p in ph:
        while len(p) > 16:
            gaps = [(p[i + 1]['start'] - p[i]['end'] + 0.5 * (p[i]['end'] - p[i]['start']), i) for i in range(5, len(p) - 5)]
            _, i = max(gaps)
            out.append(p[:i + 1])
            p = p[i + 1:]
        out.append(p)
    return out


def features(p):
    mids = np.array([n['midi'] for n in p])
    durs = np.array([n['end'] - n['start'] for n in p])
    span = p[-1]['end'] - p[0]['start']
    reps = np.mean(np.diff(mids) == 0) if len(mids) > 1 else 0.0
    return {'start': p[0]['start'], 'end': p[-1]['end'], 'notes': len(p), 'seconds': span, 'mean': float(mids.mean()),
            'max': int(mids.max()), 'min': int(mids.min()), 'range': int(mids.max() - mids.min()),
            'density': len(p) / max(span, 0.1), 'mean_dur': float(durs.mean()), 'long_notes': int((durs >= 0.45).sum()),
            'repeated_notes': float(reps), 'text': ' '.join(nm(n['midi']) for n in p)}


def similarity(a, b):
    """Transposition-invariant melodic similarity (0..1): edit distance over (interval, duration-ratio) pairs."""
    def seq(p):
        out = []
        for x, y in zip(p, p[1:]):
            dx = (x['end'] - x['start']) or 0.05
            dy = (y['end'] - y['start']) or 0.05
            out.append((max(-7, min(7, y['midi'] - x['midi'])), np.log2(dy / dx)))
        return out
    s, t = seq(a), seq(b)
    if not s or not t:
        return 0.0
    D = np.zeros((len(s) + 1, len(t) + 1))
    D[:, 0] = np.arange(len(s) + 1)
    D[0, :] = np.arange(len(t) + 1)
    for i in range(1, len(s) + 1):
        for j in range(1, len(t) + 1):
            sub = min(1.0, abs(s[i - 1][0] - t[j - 1][0]) / 3.0) * 0.8 + min(1.0, abs(s[i - 1][1] - t[j - 1][1]) / 1.5) * 0.2
            D[i, j] = min(D[i - 1, j] + 1, D[i, j - 1] + 1, D[i - 1, j - 1] + sub)
    return float(1 - D[-1, -1] / max(len(s), len(t)))


def hook_of(phrases, n=4):
    """Most repeated interval n-gram across phrases (the motif that keeps coming back)."""
    counts = {}
    for k, p in enumerate(phrases):
        mids = [x['midi'] for x in p]
        seen = set()
        for i in range(len(mids) - n + 1):
            g = tuple(mids[i + j + 1] - mids[i + j] for j in range(n - 1))
            if all(v == 0 for v in g) or g in seen:
                continue
            seen.add(g)
            counts.setdefault(g, []).append((k, i))
    if not counts:
        return None
    g, occ = max(counts.items(), key=lambda kv: (len({k for k, _ in kv[1]}), sum(abs(v) for v in kv[0])))
    if len({k for k, _ in occ}) < 2:
        return None
    k, i = occ[0]
    return {'intervals': list(g), 'phrases': sorted({k for k, _ in occ}), 'example': ' '.join(nm(x['midi']) for x in phrases[k][i:i + n])}


def analyze(notes, pulse=None, key_root=None):
    """Phrases with features, repetition groups, hook, roles (verse / chorus / fragment) and a proposed form."""
    pulse = pulse or pulse_of(notes)
    ph = split_phrases(notes, pulse)
    F = [features(p) for p in ph]
    n = len(ph)
    # fragments: false starts and noodles (fewer than 3 notes or under a second)
    for f in F:
        # false starts, noodles, and short scraps whose span is mostly pitch-tracking glitches (> 14 semitones in < 2.5 s)
        f['fragment'] = f['notes'] < 3 or f['seconds'] < 1.0 or (f['range'] > 14 and f['seconds'] < 2.5)
    sim = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            sim[i, j] = sim[j, i] = similarity(ph[i], ph[j])
    group = list(range(n))
    for i in range(n):
        for j in range(i + 1, n):
            # 0.5: loosely hummed repeats of the same line score ~0.5-0.55; unrelated lines ~0.3-0.45
            if sim[i, j] >= 0.5 and not F[i]['fragment'] and not F[j]['fragment']:
                gi, gj = group[i], group[j]
                group = [gi if g == gj else g for g in group]
    for i, f in enumerate(F):
        f['group'] = group[i]
        f['repeats'] = sum(1 for g in group if g == group[i]) - 1
    hook = hook_of([p for p, f in zip(ph, F) if not f['fragment']])
    real = [i for i in range(n) if not F[i]['fragment']]
    if not real:
        return {'pulse': pulse, 'phrases': F, 'hook': hook, 'form': None}
    z = lambda k: (np.array([F[i][k] for i in real]) - np.mean([F[i][k] for i in real])) / (np.std([F[i][k] for i in real]) + 1e-6)  # noqa: E731
    # chorus evidence (structure research): repetition first; register, sustained notes and a long ending on the tonic
    # are weaker tie-breakers; later in the memo is slightly more likely
    tonic_end = np.array([1.0 if key_root is not None and ph[i][-1]['midi'] % 12 == key_root and
                          ph[i][-1]['end'] - ph[i][-1]['start'] >= 0.45 else 0.0 for i in real])
    score = 1.0 * np.array([min(F[i]['repeats'], 3) for i in real]) + 0.5 * z('mean') + 0.4 * z('max') + 0.4 * z('mean_dur') \
        - 0.3 * z('density') - 0.3 * z('repeated_notes') + 0.5 * tonic_end + 0.3 * np.linspace(0, 1, len(real))
    for i, s in zip(real, score):
        F[i]['chorus_score'] = round(float(s), 2)
    # chorus: the best-scoring phrase and its neighbours that stay in the same high register (2-4 phrases, <= ~16 bars)
    c0 = real[int(np.argmax(score))]
    # sections are usually 8 (or 16) bars (song-form research): grow the chorus from its strongest phrase, then the
    # verse from the phrases before it, until each covers ~8 bars, at most 4 phrases
    bar_s = 8 * pulse
    def bars(idx):
        return sum(max(2, round(F[i]['seconds'] / bar_s + 0.49)) for i in idx)   # each phrase sits in >= 2 bars
    chorus = [c0]
    k = real.index(c0)
    while bars(chorus) < 8 and len(chorus) < 4:
        after = [i for i in real[k + 1:] if i not in chorus]
        before = [i for i in real[:k] if i not in chorus]
        nxt = after[0] if after and (not before or F[after[0]]['mean'] >= F[before[-1]]['mean'] - 2) else (before[-1] if before else None)
        if nxt is None:
            break
        chorus = sorted(chorus + [nxt])
    # verse: phrases before the chorus (lower, denser, more repeated notes), nearest first, up to ~8 bars; else after it
    # verse lines sit below the chorus: only phrases at least ~2 semitones lower on average qualify (soft cue, but
    # it keeps the verse out of the chorus section when the memo moves straight from verse into chorus material)
    cmean = float(np.mean([F[i]['mean'] for i in chorus]))
    low = lambda i: F[i]['mean'] <= cmean - 2  # noqa: E731
    # and the verse comes before the chorus line is first heard (its earliest repetition), not from inside it
    cgroups = {F[i]['group'] for i in chorus}
    first_c = min([i for i in real if F[i]['group'] in cgroups] + [chorus[0]])
    pool = [i for i in real if i < first_c and low(i)][::-1] or [i for i in real if i > chorus[-1] and low(i)] \
        or [i for i in real if i < chorus[0]][::-1]
    verse = []
    for i in pool:
        if bars(verse) >= 8 or len(verse) >= 4:
            break
        verse.append(i)
    verse = sorted(verse)
    for i in verse:
        F[i]['role'] = 'verse'
    for i in chorus:
        F[i]['role'] = 'chorus'
    for i, f in enumerate(F):
        f.setdefault('role', 'fragment' if f['fragment'] else 'unused')
    return {'pulse': pulse, 'phrases': F, 'hook': hook, 'verse': verse, 'chorus': chorus,
            'similarity': [[round(float(x), 2) for x in row] for row in sim]}
