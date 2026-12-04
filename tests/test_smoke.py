"""Smoke tests: a synthetic hummed melody goes through the transcriber, the song folder, a saved correction and the
scorer. Run: python -m unittest discover tests"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from hum2midi import evalstore, score, transcriber, verify  # noqa: E402

SR = 22050
BEAT = 0.5                                     # 120 BPM
# E major line in quarter notes with a held ending; a breath before the second phrase
MELODY = [(64, 1), (66, 1), (68, 1), (69, 1), (71, 2), (68, 1), (64, 1),
          (66, 1), (68, 1), (69, 1), (71, 1), (68, 2), (64, 2)]


def hum(path, start=0.5):
    """Write a voice-like hum: harmonics, light vibrato, soft attacks, a short gap between notes."""
    out = np.zeros(int(SR * (start + sum(b for _, b in MELODY) * BEAT + 1.0)))
    t0 = start
    for midi, beats in MELODY:
        dur = beats * BEAT - 0.06
        n = int(dur * SR)
        t = np.arange(n) / SR
        f = 440 * 2 ** ((midi - 69) / 12) * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t))
        ph = 2 * np.pi * np.cumsum(f) / SR
        tone = sum(np.sin(k * ph) / k for k in (1, 2, 3))
        env = np.minimum(1, t / 0.03) * np.minimum(1, (dur - t) / 0.05)
        a = int(t0 * SR)
        out[a:a + n] += 0.3 * tone * env
        t0 += beats * BEAT
    pcm = (np.clip(out, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


class SmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.song = os.path.join(cls.dir, 'test-song')
        os.makedirs(os.path.join(cls.song, 'audio'))
        os.makedirs(os.path.join(cls.song, 'eval', 'cases'))
        cls.wav = os.path.join(cls.song, 'audio', 'hum.wav')
        hum(cls.wav)
        cls.case = transcriber.predict_case(cls.wav, project_audio='audio/hum.wav')
        cls.case['id'] = 'test-song-v1'
        with open(os.path.join(cls.song, 'eval', 'cases', 'test-song-v1.json'), 'w') as f:
            json.dump(cls.case, f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def test_pitches_and_key(self):
        pitches = [e['pitch'] for e in self.case['events']]
        self.assertEqual(pitches, [m for m, _ in MELODY])
        self.assertEqual((self.case['key']['tonic'], self.case['key']['mode']), ('E', 'major'))

    def test_rhythm_on_the_grid(self):
        starts = [e['start'] for e in self.case['events']]
        gaps = np.diff(starts)                  # event positions are in beats
        self.assertEqual(list(np.round(gaps).astype(int)), [b for _, b in MELODY[:-1]])

    def test_checks_pass(self):
        checks = verify.run(self.case)
        self.assertEqual([c['id'] for c in checks if c['status'] == 'fail'], [])
        self.assertEqual(verify.fixes(checks), {})

    def test_checks_catch_a_short_form(self):
        short = dict(self.case, sung=dict(self.case['sung'], end=self.case['sung']['end'] + 5))
        checks = verify.run(short)
        self.assertIn('coverage', [c['id'] for c in checks if c['status'] == 'fail'])
        self.assertEqual(verify.fixes(checks), {'sentences': 1})

    def test_correction_and_score(self):
        payload = evalstore.get_eval(self.song, 'test-song-v1')
        s = payload['sentences'][0]
        saved = evalstore.save_eval(self.song, {'caseId': 'test-song-v1', 'sentenceId': s['id'], 'revision': 0,
                                                'notes': s['prediction'], 'feedback': ''})
        self.assertIn(s['id'], saved['references'])
        ref = json.load(open(os.path.join(self.song, 'eval', 'test-song-v1.reference.json')))
        res = score.score(self.case, ref)
        self.assertAlmostEqual(res['pitch_start_f1'], 1.0)


if __name__ == '__main__':
    unittest.main()
