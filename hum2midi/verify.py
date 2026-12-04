"""Check a transcription against explicit rules before anyone sees it.

transcribe.py runs these checks after every attempt. A check returns "pass", "warn" or "fail"; a failing check that has
a general fix (for example "add a sentence") lets the loop try again with adjusted options. Checks read only the
transcription and the recording's sung notes, never the songwriter's corrections.
"""
from . import audio

VOICE_LOW, VOICE_HIGH = 36, 96     # C2..C7: wider than any singing voice, so only pitch-tracker errors fall outside
MAX_LEAP = 12                      # semitones between neighbouring notes; a bigger leap is usually an octave error
MIN_KEY_FIT = 0.75                 # share of sung time on notes of the key's scale
TEMPO_RANGE = (50, 200)            # BPM a sung song plausibly has
PULSE_TOLERANCE = 0.04             # the bar grid's tempo may differ this much from the memo's own note-to-note pulse
COVER_SLACK = 0.5                  # seconds of the recording's last singing the melody may leave out
CLOSE_CALL = 2.0                   # re-entry margin under which a section's placement is a close call


def _check(cid, rule, status, detail, fix=None):
    out = {'id': cid, 'rule': rule, 'status': status, 'detail': detail}
    if fix:
        out['fix'] = fix
    return out


def run(case):
    """All checks for one transcription case. Returns a list of check results."""
    ev = sorted(case['events'], key=lambda e: e['start'])
    bpb = case['meter'][0]
    spb = 60.0 / case['bpm']
    checks = []

    off = [e for e in ev if abs(e['start'] * 2 - round(e['start'] * 2)) > 1e-6 or abs(e['end'] * 2 - round(e['end'] * 2)) > 1e-6]
    checks.append(_check('grid', 'Every note starts and ends on the eighth-note grid.',
                         'fail' if off else 'pass', '%d notes off the grid' % len(off) if off else 'all %d notes on the grid' % len(ev)))

    bad = [i for i, e in enumerate(ev) if e['end'] <= e['start']]
    overlap = [i for i in range(len(ev) - 1) if ev[i]['end'] > ev[i + 1]['start'] + 1e-6]
    checks.append(_check('one-at-a-time', 'The melody plays one note at a time, and every note has a length.',
                         'fail' if bad or overlap else 'pass',
                         '%d overlaps, %d empty notes' % (len(overlap), len(bad)) if bad or overlap else 'no overlaps'))

    low = min(e['pitch'] for e in ev)
    high = max(e['pitch'] for e in ev)
    checks.append(_check('range', 'Every note sits in a singable range (C2 to C7).',
                         'pass' if VOICE_LOW <= low and high <= VOICE_HIGH else 'warn',
                         '%s to %s' % (audio.NAMES[low % 12] + str(low // 12 - 1), audio.NAMES[high % 12] + str(high // 12 - 1))))

    leaps = [(ev[i]['source'][0], ev[i + 1]['pitch'] - ev[i]['pitch']) for i in range(len(ev) - 1)
             if abs(ev[i + 1]['pitch'] - ev[i]['pitch']) > MAX_LEAP]
    checks.append(_check('leaps', 'No leap between neighbouring notes is wider than an octave.',
                         'warn' if leaps else 'pass',
                         ', '.join('%+d semitones at %.1f s' % (d, t) for t, d in leaps[:5]) if leaps else 'largest leap fits'))

    tonic = audio.NAMES.index(case['key']['tonic'].replace('♯', '#'))
    scale = audio.scale_of(tonic, case['key']['mode'])
    total = sum(e['end'] - e['start'] for e in ev) or 1.0
    fit = sum(e['end'] - e['start'] for e in ev if e['pitch'] % 12 in scale) / total
    checks.append(_check('key', 'At least %d%% of the melody uses notes of its key.' % round(100 * MIN_KEY_FIT),
                         'pass' if fit >= MIN_KEY_FIT else 'warn', '%.0f%% of the time in %s %s' % (
                             100 * fit, case['key']['tonic'], case['key']['mode'])))

    bpm = 60.0 / case['sourcePeriod']
    checks.append(_check('tempo', 'The sung tempo is between %d and %d BPM.' % TEMPO_RANGE,
                         'pass' if TEMPO_RANGE[0] <= bpm <= TEMPO_RANGE[1] else 'warn', '%.0f BPM' % bpm))

    sung = case.get('sung')
    if sung and sung.get('pulse'):
        pulse_bpm = 60.0 / (2 * sung['pulse'])
        off_by = abs(bpm - pulse_bpm) / pulse_bpm
        checks.append(_check('pulse', "The tempo agrees with the memo's own pulse (within %d%%)." % round(100 * PULSE_TOLERANCE),
                             'fail' if off_by > PULSE_TOLERANCE else 'pass',
                             '%.0f BPM against a sung pulse of %.0f BPM' % (bpm, pulse_bpm),
                             fix={'sentences': +1} if off_by > PULSE_TOLERANCE else None))
    if sung:
        last = max(e['source'][1] for e in ev)
        missing = sung['end'] - last
        checks.append(_check('coverage', 'The melody covers all the singing in the recording.',
                             'fail' if missing > COVER_SLACK else 'pass',
                             'leaves out the last %.1f s of singing' % missing if missing > COVER_SLACK else
                             'covers the singing to %.1f s' % last, fix={'sentences': +1} if missing > COVER_SLACK else None))

    sents = case['sentences']
    empty = [k for k, s in enumerate(sents) if not s['prediction']]
    trailing = bool(empty) and empty[-1] == len(sents) - 1
    checks.append(_check('sentences', 'Every sentence has notes.',
                         ('fail' if trailing else 'warn') if empty else 'pass',
                         'empty: ' + ', '.join(s['id'] for k, s in enumerate(sents) if k in empty) if empty else
                         'all %d sentences have notes' % len(sents), fix={'sentences': -1} if trailing else None))

    long_pickups = []
    for s in sents:
        lead = [n for n in s['prediction'] if n['start'] < s['barStart'] - 1e-6]
        if len(lead) > 4 or (lead and s['barStart'] - lead[0]['start'] > bpb * spb + 1e-6):
            long_pickups.append(s['id'])
    checks.append(_check('pickups', 'Each sentence leads in with at most one bar and four notes.',
                         'warn' if long_pickups else 'pass',
                         'long lead-in: ' + ', '.join(long_pickups) if long_pickups else 'all lead-ins fit'))

    close = [c for c in case.get('sectionChoices', []) if c['margin'] < CLOSE_CALL]
    checks.append(_check('close-calls', 'Each section after a long breath re-enters on a clear choice.',
                         'warn' if close else 'pass',
                         '; '.join('section at %.1f s (margin %.1f, runner-up %+d eighths)' % (
                             c['sourceStart'], c['margin'], c['runnerUp'] - c['eighth']) for c in close)
                         if close else 'every re-entry is clear'))
    return checks


def summary(checks):
    n = {s: sum(1 for c in checks if c['status'] == s) for s in ('pass', 'warn', 'fail')}
    return '%d passed, %d to check, %d failed' % (n['pass'], n['warn'], n['fail'])


def fixes(checks):
    """The option change for the next attempt. Missing singing or a squeezed tempo means the requested form is too short
    (a melody that stops early also leaves its last sentences empty), so those fixes win; otherwise the first failing
    check with a fix."""
    failing = [c for c in checks if c['status'] == 'fail' and c.get('fix')]
    for c in failing:
        if c['id'] in ('coverage', 'pulse'):
            return dict(c['fix'])
    return dict(failing[0]['fix']) if failing else {}
