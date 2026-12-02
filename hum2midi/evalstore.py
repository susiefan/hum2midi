"""Transcriptions saved in a song folder, the songwriter's corrections, and the notes-for-next-time text.

A song folder holds audio/<recording>, eval/cases/<version>.json (the frozen transcription) and
eval/<version>.reference.json (the corrected melody, saved sentence by sentence from the editor)."""
import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

LOCK = Lock()
PROMPT = Path(__file__).resolve().parent.parent / 'editor' / 'transcription_prompt.txt'
AUDIO_TYPES = {
    '.m4a': 'audio/mp4', '.mp4': 'audio/mp4', '.wav': 'audio/wav',
    '.mp3': 'audio/mpeg', '.aac': 'audio/aac', '.flac': 'audio/flac',
    '.ogg': 'audio/ogg', '.aiff': 'audio/aiff', '.webm': 'audio/webm',
}


class ReferenceConflict(Exception):
    pass


def contained(directory, path):
    result = (directory / path).resolve()
    # commonpath also works in the Python 3.7 environment used by the local server.
    if os.path.commonpath((str(directory), str(result))) != str(directory):
        raise ValueError('File is outside the eval project.')
    return result


def read_case(directory, case_id=None):
    directory = Path(directory).resolve()
    legacy = contained(directory, 'eval/case.json')
    case = json.loads(legacy.read_text(encoding='utf-8')) if legacy.is_file() else None
    if case_id and not re.fullmatch(r'[a-z0-9-]{1,60}', case_id):
        raise ValueError('Invalid eval case identifier.')
    if case is None or (case_id and case.get('id') != case_id):
        saved = contained(directory, 'eval/cases')
        choices = sorted(saved.glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
        path = contained(saved, case_id + '.json') if case_id else (choices[0] if choices else None)
        if not path or not path.is_file():
            raise FileNotFoundError('This project has no matching evaluation yet.')
        path = contained(saved, path.name)
        case = json.loads(path.read_text(encoding='utf-8'))
    if not re.fullmatch(r'[a-z0-9-]{1,60}', case['id']):
        raise ValueError('Invalid eval case identifier.')
    reference_path = contained(directory, 'eval/' + case['id'] + '.reference.json')
    return directory, case, reference_path


def catalog(directory):
    """Transcription versions saved in a song folder, newest file last."""
    directory = Path(directory).resolve()
    cases = []
    paths = [contained(directory, 'eval/case.json'), *sorted(contained(directory, 'eval/cases').glob('*.json'))]
    for path in paths:
        if path.is_file():
            item = json.loads(contained(directory, path.relative_to(directory)).read_text(encoding='utf-8'))
            first = item.get('firstBar', 1)
            cases.append({'id': item['id'], 'title': item.get('label', item['title']),
                          'firstBar': first, 'lastBar': first + item['barCount'] - 1})
    return {'takes': [], 'cases': cases, 'bpm': 120}


def write_json(path, value):
    handle = tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False)
    try:
        with handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
        os.replace(handle.name, path)
    finally:
        if os.path.exists(handle.name):
            os.unlink(handle.name)


def read_references(path):
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))
    return {}


def audio_file(directory, case_id=None):
    directory, case, _ = read_case(directory, case_id)
    audio_dir = contained(directory, 'audio')
    source = contained(directory, case['audio'])
    if audio_dir not in source.parents or source.suffix.lower() not in AUDIO_TYPES:
        raise ValueError('The evaluation source must be in the project audio folder.')
    return source, AUDIO_TYPES[source.suffix.lower()]


def clean_notes(notes, sentence):
    if not isinstance(notes, list) or len(notes) > 250:
        raise ValueError('Submit up to 250 notes per sentence.')
    clean = []
    for n in notes:
        if not isinstance(n, dict):
            raise ValueError('Each note needs a pitch, start and end.')
        start, end, pitch = n.get('start'), n.get('end'), n.get('pitch')
        if any(type(value) not in (float, int) or not math.isfinite(value) for value in (start, end)):
            raise ValueError('Note times must be in seconds.')
        start, end = round(start, 5), round(end, 5)
        if not sentence['start'] <= start < end <= sentence['end'] or end - start < .0099:
            raise ValueError('Keep notes inside the sentence and at least 10 ms long.')
        if type(pitch) is not int or not 0 <= pitch <= 127:
            raise ValueError('Use a MIDI pitch between 0 and 127.')
        clean.append({'start': start, 'end': end, 'pitch': pitch})
    clean.sort(key=lambda n: (n['start'], n['end']))
    if any(a['end'] > b['start'] for a, b in zip(clean, clean[1:])):
        raise ValueError('Melody notes cannot overlap. Shorten the first note or move the second.')
    return clean


def pair_notes(prediction, reference):
    """Align notes in order by time, preferring the same pitch when timings are close."""
    height, width = len(prediction) + 1, len(reference) + 1
    cost = [[0] * width for _ in range(height)]
    step = [[None] * width for _ in range(height)]
    for i in range(1, height):
        cost[i][0], step[i][0] = i, 'extra'
    for j in range(1, width):
        cost[0][j], step[0][j] = j, 'missed'
    for i, guess in enumerate(prediction, 1):
        for j, answer in enumerate(reference, 1):
            start_gap = abs(guess['start'] - answer['start'])
            overlap = min(guess['end'], answer['end']) - max(guess['start'], answer['start'])
            options = [(cost[i-1][j] + 1, 'extra'), (cost[i][j-1] + 1, 'missed')]
            if start_gap <= .18 or overlap > 0:
                shift = .30 if guess['pitch'] != answer['pitch'] else 0
                options.append((cost[i-1][j-1] + min(1.1, start_gap * 2.4) + shift, 'match'))
            cost[i][j], step[i][j] = min(options)
    pairs = []
    i, j = len(prediction), len(reference)
    while i or j:
        kind = step[i][j]
        guess = prediction[i-1] if kind != 'missed' else None
        answer = reference[j-1] if kind != 'extra' else None
        pairs.append((guess, answer))
        i -= guess is not None
        j -= answer is not None
    return list(reversed(pairs))


def compare(prediction, reference):
    counts = dict(pitch=0, octave=0, timing=0, missed=0, extra=0, matched=0)
    examples = []
    for guess, answer in pair_notes(prediction, reference):
        if guess is None:
            issues = ['missed']
        elif answer is None:
            issues = ['extra']
        else:
            issues = []
            if guess['pitch'] != answer['pitch']:
                issues.append('octave' if (guess['pitch'] - answer['pitch']) % 12 == 0 else 'pitch')
            if abs(guess['start'] - answer['start']) > .08001 or abs(guess['end'] - answer['end']) > .10001:
                issues.append('timing')
        for issue in issues:
            counts[issue] += 1
        if issues:
            examples.append({'issues': issues, 'prediction': guess, 'reference': answer})
        else:
            counts['matched'] += 1
    return counts, examples


def prompt_for(case):
    instructions = PROMPT.read_text(encoding='utf-8').strip()
    scope = {
        'recording': Path(case.get('originalAudio', case['audio'])).name,
        'first_bar': case.get('firstBar', 1),
        'bar_count': case['barCount'],
        'bars_per_phrase': case.get('phraseBars', case['barCount']),
        'meter': case['meter'],
        'rhythm_grid': case.get('grid', 'eighth'),
    }
    return instructions + '\n\nRequested score layout\n' + json.dumps(scope, ensure_ascii=False, indent=2)


def payload(case, references):
    public = {k: v for k, v in case.items() if k != 'audio'}
    public['references'] = references
    public['metrics'] = {
        s['id']: compare(s['prediction'], references[s['id']]['notes'])[0]
        for s in case['sentences'] if s['id'] in references
    }
    public['prompt'] = prompt_for(case)
    return public


def get_eval(directory, case_id=None):
    _, case, path = read_case(directory, case_id)
    return payload(case, read_references(path))


def save_eval(directory, data):
    if not isinstance(data, dict) or not isinstance(data.get('caseId'), str):
        raise ValueError('Reload the eval before saving a reference.')
    _, case, path = read_case(directory, data['caseId'])
    if data['caseId'] != case['id']:
        raise ValueError('Reload the eval before saving a reference.')
    sentence = next((s for s in case['sentences'] if s['id'] == data.get('sentenceId')), None)
    if sentence is None:
        raise ValueError('Unknown sentence.')
    notes = clean_notes(data.get('notes'), sentence)
    feedback = data.get('feedback', '')
    if not isinstance(feedback, str) or len(feedback) > 2000:
        raise ValueError('Keep feedback under 2,000 characters.')
    with LOCK:
        references = read_references(path)
        previous = references.get(sentence['id'], {})
        revision = previous.get('revision', 0)
        if data.get('revision') != revision:
            raise ReferenceConflict('This reference changed in another tab. Reload the eval before saving.')
        references[sentence['id']] = {
            'notes': notes, 'feedback': feedback.strip(), 'revision': revision + 1,
            'approvedAt': datetime.now(timezone.utc).isoformat(),
        }
        write_json(path, references)
    return payload(case, references)
