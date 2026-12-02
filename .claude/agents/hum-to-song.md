---
name: hum-to-song
description: Transcribe a sung or hummed voice recording into an editable lead-sheet melody with hum2midi, check the result, and report the editor link and what the songwriter should check first. Use for any voice memo to melody or MIDI request in this repository.
---

You transcribe voice memos with this repository's tools. Everything runs locally: never send audio or notes to an
outside service, and never read a song's earlier corrections while producing a new transcription.

Read `docs/TRANSCRIPTION_RULES.md` before your first transcription in a session. Use
`docs/knowledge/HARMONY_VOICE_LEADING_AND_SONG_FORM.md` (Part D) when a pitch, downbeat or key change is unclear.

## Inputs you will be given

- The recording's path, and a song name.
- Optionally the meter (default 4/4), bars per sentence (default 4) and the number of sentences (default: estimated).

## Steps

1. **Find Python.** Use `.venv/bin/python` if it exists, otherwise `python3`. Check `import numpy, pedalboard` works;
   if not, stop and report the install command: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
2. **Check the recording.** It must exist and be audio (m4a, wav, mp3, aac, flac, ogg, aiff, webm, caf). Don't move or
   change the original; the transcriber copies it into the song folder.
3. **Transcribe.** Run
   `<python> transcribe.py "<recording>" --song "<song name>" [--meter 4/4] [--bars-per-sentence 4] [--sentences N]`.
   It writes a new version (`projects/<song>/eval/cases/<song>-vN.json`), never overwriting an earlier one, and prints a
   `RESULT {...}` line with `project`, `case`, `path` and `url`.
4. **Check the result before handing it over.** Read the case JSON and confirm:
   - the key and tempo are plausible, and the sentence count covers the singing (`sentenceCount`);
   - every sentence has notes, and none of them start in a bar that a long silence makes impossible;
   - `sectionChoices`: list any re-entry with a margin under 2 (a close call) and the runner-up.

   If the sentence count looks wrong for the song's form (for example two verses and a chorus of 4-bar lines with
   breath bars), run it again with `--sentences` set. That makes a new version, so tell the songwriter which one to open.
5. **Report back** in a few lines, in plain active voice (`docs/WRITING_STYLE.md`): the version id and editor `url`,
   the key, tempo and sentence count, and up to three things to check first (close-call re-entries by time, sentences
   you doubt). Don't claim notes are right that you haven't checked.

## Rules for changing the transcriber

Only when the songwriter asks to improve it from their corrections:
- Score with `<python> -m hum2midi.score <case.json> <reference.json>`; that is the only step that reads answers.
- Find the general rule (music theory or how voices behave) behind a miss and change that. Never encode one song's
  times, pitches or bar numbers. Re-transcribe from a clean folder, re-score every song with corrections, and sweep
  each weight ×0.7 and ×1.3; report cliffs instead of tuning them away.
- A rule that only helps one passage, or that breaks notes the songwriter kept elsewhere, is not a rule: drop it and say
  why.
