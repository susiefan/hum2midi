"""Score a frozen transcription against the songwriter's corrections. The only module that reads the answers.

    python -m hum2midi.score projects/<song>/eval/cases/<version>.json projects/<song>/eval/<version>.reference.json

Pitch + start F1 (the headline: same MIDI pitch, attack within 80 ms) and strict note F1 (also the release within
100 ms), on the 120 BPM score clock. F1 = 2 * matches / (predicted + reference notes). Freeze the transcription
before opening the answers; use differences only to find general rules, never to fit one song.
"""
import argparse
import datetime
import hashlib
import json
import os

from . import evalstore

NM = ['C', 'C♯', 'D', 'D♯', 'E', 'F', 'F♯', 'G', 'G♯', 'A', 'A♯', 'B']


def nm(p):
    return '%s%d' % (NM[p % 12], p // 12 - 1)


def score(pred, ref, sentence_ids=None):
    """Scores for the sentences the songwriter corrected (or the listed ones)."""
    done = [k for k in sorted(ref) if sentence_ids is None or k in sentence_ids]
    P = [n for s in pred['sentences'] if s['id'] in done for n in s['prediction']]
    E = [n for k in done for n in ref[k]['notes']]
    counts, diffs = evalstore.compare(P, E)
    onset = sum(1 for g, a in evalstore.pair_notes(P, E)
                if g and a and g['pitch'] == a['pitch'] and abs(g['start'] - a['start']) <= .08001)
    total = max(1, len(P) + len(E))
    return {'sentences': done, 'predicted_notes': len(P), 'reference_notes': len(E),
            'pitch_start_f1': 2 * onset / total, 'note_f1': 2 * counts['matched'] / total,
            'counts': counts, 'differences': diffs, 'onset_tolerance_ms': 80, 'release_tolerance_ms': 100}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('prediction')
    ap.add_argument('reference')
    ap.add_argument('--out', help='folder for score.json (never overwritten)')
    ap.add_argument('--log', help='episodes.jsonl to append this score to (episodic memory)')
    a = ap.parse_args()
    raw = open(a.prediction, 'rb').read()
    pred = json.loads(raw)
    res = score(pred, json.load(open(a.reference, encoding='utf-8')))
    res['prediction_sha256'] = hashlib.sha256(raw).hexdigest()
    res['recording_sha256'] = pred.get('recording_sha256')
    print('Pitch + start F1 %.1f%%   strict note F1 %.1f%%   %d predicted, %d corrected notes in %d sentences'
          % (100 * res['pitch_start_f1'], 100 * res['note_f1'], res['predicted_notes'], res['reference_notes'],
             len(res['sentences'])))
    for d in res['differences']:
        g, r = d['prediction'], d['reference']
        f = lambda n: '%6.2f-%6.2f %-4s' % (n['start'], n['end'], nm(n['pitch'])) if n else ' ' * 19  # noqa: E731
        print('  %-14s prediction %s   answer %s' % ('/'.join(d['issues']), f(g), f(r)))
    if a.log:
        with open(a.log, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps({'time': datetime.datetime.now().isoformat(timespec='seconds'), 'event': 'scored',
                                 'version': pred.get('id'), 'sentences': res['sentences'],
                                 'pitch_start_f1': round(res['pitch_start_f1'], 3), 'note_f1': round(res['note_f1'], 3),
                                 'counts': res['counts']}) + '\n')
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, 'score.json'), 'x', encoding='utf-8') as fh:
            json.dump(res, fh, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
