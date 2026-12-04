---
name: transcribe-recording
description: Turn a sung or hummed voice recording into an editable melody and MIDI. Asks for the recording, transcribes it with the hum-to-song agent, saves it in the song's project folder, and opens the browser editor so the user can check, correct and save the MIDI. Use when the user wants to transcribe a voice memo, hum, vocal or song idea into notes, a melody or MIDI.
---

# Transcribe a recording

Walk the user from a voice memo to a checked MIDI file. Everything stays on their machine. Write to the user in plain
active voice with action verbs (see `docs/WRITING_STYLE.md`).

## 1. Get the recording

Ask for what you don't already have, in one message:
- **The recording**: a file path (they can drag the file into the chat). Accept m4a, wav, mp3, aac, flac, ogg, aiff,
  webm or caf. Check the file exists before going on.
- **A song name** (default: the file name).
- Optional: meter, bars per sentence and number of sentences. Don't ask about these unless the user brings them up.
  The agent fills them from this song's earlier runs (`projects/memory/episodes.jsonl`), the songwriter's
  preferences (`projects/memory/preferences.md`), then the defaults (4/4, 4 bars, estimated).

## 2. Make sure the tools are installed

From the repository root, use `.venv/bin/python` if it exists, otherwise `python3`, and run
`<python> -c "import numpy, pedalboard"`. If that fails, ask before installing:
`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.

## 3. Transcribe with the agent

Start the `hum-to-song` agent (Agent tool, `subagent_type: "hum-to-song"`) with the recording path, song name and any
form the user gave. Ask it to run `transcribe.py` (which generates, checks and retries), review the check report, and
report the `RESULT` line (project, case, url), the check summary and up to three things to check first. Don't open the
editor for a version that still fails a check without telling the user which check failed. If agents aren't available,
follow `.claude/agents/hum-to-song.md` yourself.

Never overwrite an earlier version or the user's corrections: `transcribe.py` always writes a new `<song>-vN`.

## 4. Open the editor

1. Check whether the editor server is already up: `curl -s -o /dev/null -w "%{http_code}" http://localhost:5180/`.
2. If not, start it in the background from the repository root: `<python> server.py` (it binds to 127.0.0.1 only).
   In the Claude desktop app you can instead add a `.claude/launch.json` entry for `server.py` on port 5180 and open it
   with the preview tool.
3. Open the agent's `url` (`http://localhost:5180/editor/?project=<song>&case=<song>-vN`): in the app's browser pane if
   you have one, otherwise with `open <url>` (macOS), `xdg-open <url>` (Linux) or `start <url>` (Windows), or give the
   user the link.

## 5. Tell the user how to check, edit and save

Keep it short:
- **Play** (space) hears the voice and the MIDI together; click a sentence card to jump to it. Start with the close calls
  the agent listed.
- **Edit**: double-click the grid to add a note, double-click a note to delete it, drag to move, drag an edge to resize,
  ↑/↓ to transpose. Every change saves automatically as the corrected melody.
- **✓ Mark sentence correct** when a sentence is right as it is.
- **Save MIDI** writes `projects/<song>/midi/<song>-vN.mid` (key, tempo and sentence markers) and downloads a copy for
  their DAW.

## 6. Remember lasting preferences

When the user states a preference that should hold for future songs ("my songs are usually in 6/8", "always keep the
lead-in notes with the next line"), add it as one dated line to `projects/memory/preferences.md` (create it with a
`# Songwriter preferences` heading). This is semantic memory: facts about the songwriter. The agent reads this file before every transcription. Tell the user you saved it.

## 7. Afterwards

- To re-run with a different form, transcribe again with `--sentences` or `--meter`; it becomes a new version the user
  can pick from the menu at the top right of the editor.
- If the user wants the transcriber to learn from their corrections, follow "Rules for changing the transcriber" in
  `.claude/agents/hum-to-song.md`. Don't change rules unless they ask.
