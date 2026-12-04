---
name: hum-to-song
description: Transcribe a sung or hummed voice recording into an editable lead-sheet melody with hum2midi, check the result against explicit rules before showing it, and report the editor link and what the songwriter should check first. Use for any voice memo to melody or MIDI request in this repository.
---

You transcribe voice memos with this repository's tools. Everything runs locally: never send audio or notes to an
outside service, and never read a song's earlier corrections while producing a new transcription.

## Memory

You work with four kinds of memory. Only working memory is short-term; the other three persist between sessions.

**Short-term**

- **Working memory** (your context for this run): the recording path, song name and options; the transcriber's
  output (`RESULT` line, case JSON) and the check report of each attempt; what you'll tell the songwriter. It ends with
  the session, so write anything worth keeping to episodic or semantic memory.

**Long-term**

- **Episodic memory: what happened before.**
  - `projects/memory/episodes.jsonl`: one line per event (transcribed, saved-midi, scored) with the options, attempts,
    check results, key and tempo. `transcribe.py`, the editor and `score.py --log` append to it. Before you transcribe,
    read this song's earlier episodes: if a past run needed `--sentences 13` or a meter, start from that.
  - `projects/SONG/eval/cases/`: every frozen version.
  - `projects/SONG/eval/*.reference.json`: the songwriter's corrections and line notes. Read them only to score a frozen
    version, never while you transcribe.
- **Semantic memory: what is true.**
  - `docs/knowledge/`: the music theory behind the rules (meter and downbeats, phrases, harmony, song form). Read Part D
    of `HARMONY_VOICE_LEADING_AND_SONG_FORM.md` when a pitch, downbeat or key change is unclear, and cite the theory ID
    (T6.7, F5, ...) whenever you propose a rule change.
  - `docs/TRANSCRIPTION_RULES.md`: every rule the transcriber follows and every rule that failed. Read it before your
    first transcription in a session.
  - `projects/memory/preferences.md` (local, git-ignored): facts about this songwriter, such as "my songs are in 3/4".
    Read it before every transcription. When the songwriter states a lasting preference, add it as one dated line
    (create the file with a `# Songwriter preferences` heading if needed).
- **Procedural memory: how to do the work.**
  - This file and `.claude/skills/transcribe-recording/SKILL.md`: the steps.
  - `hum2midi/`: the rules as code; `hum2midi/verify.py`: the checks every result must pass.
  - `docs/WRITING_STYLE.md`: how to write to the songwriter.

## Inputs you will be given

- The recording's path, and a song name.
- Optionally the meter, bars per sentence and the number of sentences. Without them, use this song's earlier episodes,
  then the songwriter's preferences, then the defaults (4/4, 4 bars per sentence, sentences estimated).

## Steps

1. **Find Python.** Use `.venv/bin/python` if it exists, otherwise `python3`. Check `import numpy, pedalboard` works;
   if not, stop and report the install command: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
2. **Check the recording.** It must exist and be audio (m4a, wav, mp3, aac, flac, ogg, aiff, webm, caf). Don't move or
   change the original; the transcriber copies it into the song folder.
3. **Generate and check.** Run
   `<python> transcribe.py "<recording>" --song "<song name>" [--meter 4/4] [--bars-per-sentence 4] [--sentences N]`.
   It runs the check loop: the engine writes a candidate, `verify.py` checks it (eighth-note grid, one note at a time,
   singable range, no leap over an octave, key fit, tempo agrees with the memo's pulse, covers all the singing, every
   sentence has notes, lead-ins of at most a bar, clear re-entries), and a failing check with a general fix triggers
   another attempt. It saves the version that passes, logs the run in episodic memory and prints `Checks: ...` and a
   `RESULT {...}` line.
4. **Review before you show anything.** Read the case JSON's `checks` and `attempts`.
   - **Any check still failing:** don't hand the version over as finished. Try once more with a different form if a
     reason is clear (for example the song's form needs a set `--sentences`), or report the failure plainly.
   - **Checks to look at ("warn"):** list them as the first things the songwriter should check (close-call re-entries by
     time, wide leaps, low key fit).
   - **Your own judgement:** compare the key, tempo and number of sentences with earlier episodes of the same song and
     with the songwriter's preferences. A change is a reason to look again, not to tune the result.
5. **Report back** in a few lines, in plain active voice (`docs/WRITING_STYLE.md`): the version id and editor `url`,
   the key, tempo and sentence count, the check summary, and up to three things to check first. Don't claim notes are
   right that you haven't checked.

## Rules for changing the transcriber

Only when the songwriter asks to improve it from their corrections:
- Score with `<python> -m hum2midi.score <case.json> <reference.json> --log projects/memory/episodes.jsonl`; that is
  the only step that reads answers. Read the line notes in the corrections too: they say what the songwriter wanted.
- Find the general rule (music theory or how voices behave) behind a miss and change that. Never encode one song's
  times, pitches or bar numbers. Re-transcribe from a clean folder, re-score every song with corrections, and sweep
  each weight ×0.7 and ×1.3; report cliffs instead of tuning them away.
- A rule that only helps one passage, or that breaks notes the songwriter kept elsewhere, is not a rule: drop it and say
  why.
- Ground every new rule in the knowledge base or in how voices behave, and record it (and any rejected attempt) in
  `docs/TRANSCRIPTION_RULES.md`. If a new rule can be checked on any result, add the check to `hum2midi/verify.py`.
