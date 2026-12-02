"""Transcribe a voice memo into an editable melody and open it in the editor.

    python transcribe.py ~/Downloads/my-song.m4a --song "My song"
        [--meter 4/4] [--bars-per-sentence 4] [--sentences N] [--projects DIR] [--open]

Copies the recording into projects/<song>/audio/, writes a new transcription version to
projects/<song>/eval/cases/<song>-vN.json (never overwriting an earlier one) and prints the editor link.
Run `python server.py` to open the editor, check and correct the notes, then press Save MIDI.
"""
import argparse
import json
import os
import shutil
import sys
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hum2midi import transcriber  # noqa: E402
from hum2midi.audio import slug_of  # noqa: E402

AUDIO = {'.m4a', '.mp4', '.wav', '.mp3', '.aac', '.flac', '.ogg', '.aiff', '.aif', '.webm', '.caf'}


def next_version(cases_dir, song):
    n = 1
    while os.path.exists(os.path.join(cases_dir, '%s-v%d.json' % (song, n))):
        n += 1
    return '%s-v%d' % (song, n)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('recording', help='voice memo (m4a, wav, mp3, ...)')
    ap.add_argument('--song', help='song name (default: the file name)')
    ap.add_argument('--meter', default='4/4')
    ap.add_argument('--bars-per-sentence', type=int, default=4)
    ap.add_argument('--sentences', type=int, help='number of sentences (default: estimated from the recording)')
    ap.add_argument('--projects', default=os.environ.get('HUM2MIDI_PROJECTS', os.path.join(HERE, 'projects')),
                    help='folder that holds one folder per song (default: ./projects)')
    ap.add_argument('--port', type=int, default=int(os.environ.get('HUM2MIDI_PORT', 5180)))
    ap.add_argument('--open', action='store_true', help='open the editor link in the browser (server must be running)')
    a = ap.parse_args()

    src = os.path.abspath(os.path.expanduser(a.recording))
    if not os.path.isfile(src):
        sys.exit('No recording at %s' % src)
    if os.path.splitext(src)[1].lower() not in AUDIO:
        sys.exit('Unsupported audio type %s (use one of %s)' % (os.path.splitext(src)[1], ', '.join(sorted(AUDIO))))
    num, den = (int(v) for v in a.meter.split('/'))
    song = slug_of(a.song or os.path.splitext(os.path.basename(src))[0])
    folder = os.path.join(os.path.abspath(a.projects), song)
    audio_dir, cases_dir = os.path.join(folder, 'audio'), os.path.join(folder, 'eval', 'cases')
    os.makedirs(audio_dir, exist_ok=True)
    os.makedirs(cases_dir, exist_ok=True)
    dst = os.path.join(audio_dir, os.path.basename(src))
    if not os.path.exists(dst):
        shutil.copy2(src, dst)

    case = transcriber.predict_case(dst, meter_sig=(num, den), bars_per_phrase=a.bars_per_sentence,
                                    phrases=a.sentences, project_audio='audio/' + os.path.basename(dst))
    case['id'] = next_version(cases_dir, song)
    case['title'] = a.song or case['title']
    path = os.path.join(cases_dir, case['id'] + '.json')
    with open(path, 'x', encoding='utf-8') as f:
        json.dump(case, f, ensure_ascii=False, indent=1)
        f.write('\n')

    url = 'http://localhost:%d/editor/?project=%s&case=%s' % (a.port, song, case['id'])
    sc = case['sentenceCount']
    print('Saved %s' % path)
    print('%s %s, %.0f BPM, %d notes in %d sentences%s, bar 1 at %.2f s in the recording' % (
        case['key']['tonic'], case['key']['mode'], 60 / case['sourcePeriod'], len(case['events']), sc['count'],
        ' (estimated)' if sc['estimated'] else '', case['originalDownbeat']))
    weak = [c for c in case.get('sectionChoices', []) if c['margin'] < 2]
    for c in weak:
        k = abs(c['runnerUp'] - c['eighth'])
        print('Check: the section starting at %.1f s re-enters on a close call (margin %.1f); the runner-up is %d '
              'eighth%s %s.' % (c['sourceStart'], c['margin'], k, '' if k == 1 else 's',
                                'earlier' if c['runnerUp'] < c['eighth'] else 'later'))
    print('RESULT ' + json.dumps({'project': song, 'case': case['id'], 'path': path, 'url': url}))
    print('Open: %s' % url)
    if a.open:
        webbrowser.open(url)


if __name__ == '__main__':
    main()
