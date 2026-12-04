"""Local editor server for hum2midi (binds to 127.0.0.1 only).

    python server.py [--port 5180] [--projects ./projects]

Pages: /  (your songs and their transcription versions)   /editor/?project=<song>&case=<version>
API:   GET  /api/eval, /api/eval-audio, /api/eval-catalog, /api/projects
       POST /api/eval (save a corrected sentence), /api/save-midi (write MIDI into the song's midi/ folder)
"""
import argparse
import base64
import datetime
import html
import http.server
import json
import os
import re
import shutil
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hum2midi import evalstore  # noqa: E402

EDITOR = os.path.join(HERE, 'editor')
PROJECTS = os.path.abspath(os.environ.get('HUM2MIDI_PROJECTS', os.path.join(HERE, 'projects')))
SLUG = re.compile(r'[a-z0-9-]{1,60}')


def song_dir(slug):
    if not isinstance(slug, str) or not SLUG.fullmatch(slug):
        raise ValueError('Choose a valid song.')
    full = os.path.realpath(os.path.join(PROJECTS, slug))
    if not full.startswith(os.path.realpath(PROJECTS) + os.sep):
        raise ValueError('Choose a valid song.')
    if not os.path.isdir(full):
        raise FileNotFoundError('No song folder called %s.' % slug)
    return full


def log_episode(entry):
    """Episodic memory: append what happened to projects/memory/episodes.jsonl."""
    os.makedirs(os.path.join(PROJECTS, 'memory'), exist_ok=True)
    entry = dict({'time': datetime.datetime.now().isoformat(timespec='seconds')}, **entry)
    with open(os.path.join(PROJECTS, 'memory', 'episodes.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')


def songs():
    out = []
    if not os.path.isdir(PROJECTS):
        return out
    for name in sorted(os.listdir(PROJECTS)):
        if name == 'memory' or not SLUG.fullmatch(name) or not os.path.isdir(os.path.join(PROJECTS, name)):
            continue
        try:
            cases = evalstore.catalog(os.path.join(PROJECTS, name))['cases']
        except (OSError, ValueError, KeyError):
            cases = []
        midi_dir = os.path.join(PROJECTS, name, 'midi')
        midi = sorted(f for f in os.listdir(midi_dir) if f.endswith('.mid')) if os.path.isdir(midi_dir) else []
        out.append({'project': name, 'cases': cases, 'midi': midi})
    return out


def index_page():
    rows = []
    for s in songs():
        links = ' · '.join('<a href="/editor/?project=%s&case=%s">%s</a>' % (s['project'], c['id'], html.escape(c['id']))
                           for c in s['cases']) or '<span class="muted">no transcription yet</span>'
        midi = (' <span class="muted">· MIDI: %s</span>' % html.escape(', '.join(s['midi']))) if s['midi'] else ''
        rows.append('<li><strong>%s</strong>: %s%s</li>' % (html.escape(s['project']), links, midi))
    body = '<ul>%s</ul>' % ''.join(rows) if rows else (
        '<p>No songs yet. Transcribe a recording: <code>python transcribe.py ~/Downloads/take.m4a --song "My song"</code>'
        ' or ask Claude Code to <em>transcribe my recording</em>.</p>')
    return ('<!doctype html><meta charset="utf-8"><title>hum2midi</title><style>body{font:16px/1.6 system-ui,'
            'sans-serif;max-width:760px;margin:40px auto;padding:0 20px}code{background:#f2f1ec;padding:1px 5px;'
            'border-radius:4px}.muted{color:#777}</style><h1>hum2midi</h1><p class="muted">Songs in %s</p>%s'
            % (html.escape(PROJECTS), body))


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=HERE, **kwargs)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, fmt, *args):
        pass

    def _json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _same_origin(self):
        host = self.headers.get('Host', '')
        return self.headers.get('Origin') in ('http://' + host,) and host.split(':')[0] in ('127.0.0.1', 'localhost')

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(url.query)
        if url.path == '/':
            body = index_page().encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        if url.path == '/api/projects':
            return self._json(200, {'projects': songs()})
        if url.path in ('/api/eval', '/api/eval-audio', '/api/eval-catalog'):
            try:
                directory = song_dir(query.get('project', [''])[0])
                case = query.get('case', [None])[0]
                if url.path == '/api/eval':
                    return self._json(200, evalstore.get_eval(directory, case))
                if url.path == '/api/eval-catalog':
                    return self._json(200, evalstore.catalog(directory))
                source, content_type = evalstore.audio_file(directory, case)
                with source.open('rb') as f:
                    self.send_response(200)
                    self.send_header('Content-Type', content_type)
                    self.send_header('Content-Length', str(os.fstat(f.fileno()).st_size))
                    self.end_headers()
                    try:
                        shutil.copyfileobj(f, self.wfile)
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                return
            except (ValueError, OSError) as exc:
                return self._json(404, {'error': str(exc)})
        if url.path == '/editor':
            self.send_response(301)
            self.send_header('Location', '/editor/' + ('?' + url.query if url.query else ''))
            return self.end_headers()
        if not (url.path.startswith('/editor/')):
            return self._json(404, {'error': 'Not found.'})
        return super().do_GET()

    def do_POST(self):
        if not self._same_origin():
            return self._json(403, {'error': 'Requests must come from the hum2midi page on this machine.'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 20 * 1024 * 1024:
                return self._json(413, {'error': 'Invalid request size.'})
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('Expected a JSON object.')
            directory = song_dir(data.get('project'))
            if self.path == '/api/eval':
                return self._json(200, evalstore.save_eval(directory, data))
            if self.path == '/api/save-midi':
                case = data.get('caseId')
                if not isinstance(case, str) or not SLUG.fullmatch(case):
                    raise ValueError('Choose a valid transcription version.')
                midi = base64.b64decode(data.get('data', ''), validate=True)
                if midi[:4] != b'MThd':
                    raise ValueError('That is not a MIDI file.')
                out_dir = os.path.join(directory, 'midi')
                os.makedirs(out_dir, exist_ok=True)
                path = os.path.join(out_dir, case + '.mid')
                with open(path, 'wb') as f:          # the latest edit of this version replaces its earlier export
                    f.write(midi)
                log_episode({'event': 'saved-midi', 'song': os.path.basename(directory), 'version': case})
                return self._json(200, {'saved': os.path.relpath(path, PROJECTS)})
            return self._json(404, {'error': 'Not found.'})
        except evalstore.ReferenceConflict as exc:
            return self._json(409, {'error': str(exc)})
        except FileNotFoundError as exc:
            return self._json(404, {'error': str(exc)})
        except ValueError as exc:
            return self._json(400, {'error': str(exc)})
        except OSError:
            return self._json(500, {'error': 'The file could not be saved.'})


def main():
    global PROJECTS
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--port', type=int, default=int(os.environ.get('HUM2MIDI_PORT', 5180)))
    ap.add_argument('--projects', default=PROJECTS)
    a = ap.parse_args()
    PROJECTS = os.path.abspath(a.projects)
    os.makedirs(PROJECTS, exist_ok=True)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    print('hum2midi editor: http://localhost:%d/  (songs in %s)' % (a.port, PROJECTS), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
