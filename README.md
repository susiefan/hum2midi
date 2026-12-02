# hum2midi

Sing or hum a song idea into your phone, and hum2midi turns it into a clean melody you can edit and save as MIDI.

hum2midi runs on your own computer. It writes the melody your producer needs: notes on an eighth-note grid, in a key,
grouped into the lines of your song. It leaves out the slides and wobbles in your voice, and it tells you where it is
unsure so you know what to check first.

## The problem

Songwriters often capture a new melody by singing it into a phone. To turn that idea into a track, they or their
producer need the melody as MIDI: notes in a key, at a tempo, lined up with the bars. Getting from a voice memo to
usable MIDI still takes hours of manual work.

- **Audio-to-MIDI tools write down every slide and wobble.** Singers slide into notes and add small ornaments. Most
  tools turn each of these into an extra note that sits off the beat, so songwriters spend their time deleting notes
  and dragging the rest onto the grid.
- **Voice memos have no beat to follow.** Songwriters usually sing alone, without a click track or a band. Over a memo,
  their pitch drifts, their tempo slows, and after a breath they come back in a little early or late. With no steady
  beat or reference pitch, the tools pick wrong notes and can't tell where each bar starts.
- **Songwriters can't hear the MIDI and their voice together.** Most tools play one or the other, so songwriters miss
  mistakes until their producer hears them.

## Who it is for

- **Songwriters and topliners** who write melodies by singing and hand them to a producer or band.
- **Producers** who receive voice memos and need the melody in their DAW.
- **Music technologists** who want a transcriber they can read, test and improve with their own corrections.

## The solution

1. **A transcriber built for sung and hummed melodies** (`hum2midi/transcriber.py`). It follows rules from music theory
   and from how people sing (see [docs/TRANSCRIPTION_RULES.md](docs/TRANSCRIPTION_RULES.md)):
   - It reads each note against your drifting pitch, so a song you sang a semitone flat by the end stays in one key.
   - It writes the song, not the performance: it folds slides, scoops and quick passing notes into the note you meant.
   - It finds bar 1 and the tempo from where your lines land, and it notices when you slow down through a section.
   - It groups notes into the lines of your song (the editor calls them sentences), each with its lead-in notes, and it
     uses a line you repeat to settle the rhythm and pitch of the repeat.
   - It lists the places where it made a close call instead of hiding them.
2. **A browser editor** (`editor/`). You play your voice and the MIDI together on one timeline, with a waveform, a piano
   roll and sheet music, line by line. You fix a note, mark a line correct, and press **Save MIDI**.
3. **A Claude Code skill and agent** (`.claude/`). You say *"transcribe my recording"*; Claude asks for the memo, runs
   the transcriber, opens the editor and tells you what to check.
4. **A feedback loop.** The editor saves every correction you make next to the transcription. `hum2midi.score`
   measures how close the transcriber came, so you can improve the rules without tuning them to one song.

## Why not the tools we already tried

We tried three other ways to turn our voice memos into MIDI before we built hum2midi. For the numbers below, we ran
Basic Pitch and hum2midi on the same 100-second memo of an original song (two verses and a chorus) and compared their
notes with the songwriter's corrected melody of 153 notes. The pitch score compares the notes in order and ignores
timing, which favors tools that don't place notes on a grid.

| | Spotify Basic Pitch | ChatGPT | Codex | hum2midi |
|---|---|---|---|---|
| **What you get** | Notes in seconds, with no tempo, bars or key | Notes in seconds at about 118 BPM, with no bars | A transcription tuned to the songwriter's own corrections | A melody on an eighth-note grid, with bars, tempo, key and lines |
| **Notes written for 153 sung notes** | 249 | not measured on this memo | not comparable | 154 |
| **Pitch accuracy** | 54% (31% in the chorus) | not measured on this memo | 100%, but only after it saw the answer | 98% (96% in the chorus) |
| **Timing accuracy (pitch and start on the grid)** | none: no grid | none: no grid | not comparable | 99% / 90% / 89% (verse 1 / verse 2 / chorus) |
| **Check against your voice** | Waveform in the Melody First app | Not built in | Not built in | Voice and MIDI on one timeline, line by line |
| **Where your memo goes** | Stays on your computer | Goes to an outside service | Goes to an outside service | Stays on your computer |

**Spotify Basic Pitch** (we built it into the Melody First app). Basic Pitch hears pitch well, but it writes the
performance. It turned 153 sung notes into 249, mostly by splitting slides, wobbles and repeated syllables into extra
notes. It reads every note against standard tuning, so when the singer drifted flat through the chorus, it wrote many
chorus notes a semitone or two low, and its pitch score fell to 31% there. It gives no tempo, bars or key, so you
still quantize every note yourself.

**ChatGPT.** On another memo, ChatGPT ran Basic Pitch with a second pitch tracker and cleaned up the result. It joined
split notes and rejected octave errors, but it kept the notes in seconds instead of on a grid, kept the vocal
inflections and chromatic notes, and left several semitone choices for you to decide. It also sends your unreleased
song to an outside service. We stopped using it.

**Codex.** Codex reached 100% on a verse only by fitting its rhythm to the songwriter's corrected answer for that same
recording. It couldn't produce the same result from the recording alone, so it can't transcribe a new song you haven't
corrected yet.

**hum2midi** produces the melody from the recording alone and freezes it before anyone looks at the answer. It reads
pitch relative to the singer's drift, writes the song instead of the performance, places every note in a bar and a
line, and shows you its close calls. It runs on your computer, and it improves only through rules that hold for any
song.

We haven't benchmarked other commercial tools (for example Song Cage, ACE Music or Songscription) on these memos, so
this table makes no claims about them.

## End-to-end experience

1. **Record.** You sing or hum the song into your phone, the way you always do.
2. **Ask.** You open this folder in Claude Code and say *"transcribe my recording"* (or you run the command yourself,
   below). Claude asks you for the file and a song name.
3. **Transcribe.** The `hum-to-song` agent runs the transcriber. The transcriber copies your memo into
   `projects/<song>/` and saves the melody as a new version (`<song>-v1`, `-v2`, ...); it never overwrites an earlier
   one. The agent tells you the key, the tempo, the number of lines and any close calls, for example *"the section at
   64 s comes back in on a close call"*.
4. **Check.** The editor opens in your browser at `http://localhost:5180/editor/?project=<song>&case=<song>-v1`. You
   play a line and hear your voice with the MIDI, and the sheet music shows you the rhythm.
5. **Edit.** You drag, add or delete notes. The editor saves each change as your corrected melody. You mark each line
   correct as you go.
6. **Save MIDI.** You press **Save MIDI**. The editor writes `projects/<song>/midi/<song>-v1.mid`, with the key, tempo
   and line markers, and downloads a copy for your DAW.

## Architecture

```mermaid
flowchart LR
    U([Songwriter]) -->|"transcribe my recording"| S[Claude Code skill<br/>transcribe-recording]
    S -->|recording + form| A[hum-to-song agent]
    A -->|runs| T[transcribe.py]
    subgraph Engine["hum2midi package (Python, local)"]
        direction TB
        AU[audio.py<br/>load · YIN pitch · notes · drifting key] --> TR[transcriber.py<br/>ornaments · bar 1 + tempo · section drift<br/>Viterbi on eighth grid · sentences]
        SF[songform.py<br/>phrases · repetition] --> TR
    end
    T --> Engine
    T -->|copies memo, writes version| P[("projects/song/<br/>audio · eval/cases · corrections · midi")]
    SV[server.py<br/>127.0.0.1:5180] <-->|read / save| P
    SV -->|serves| E[Browser editor<br/>waveform · piano roll · score]
    U -->|check, edit| E
    E -->|corrections| SV
    E -->|Save MIDI| SV
    P -->|corrections| SC[hum2midi.score<br/>pitch + start F1]
    SC -.->|general rule changes| TR
```

| Part | What it does |
|---|---|
| `hum2midi/audio.py` | Loads audio; YIN pitch every 5 ms; cuts notes at silences, loudness dips and pitch changes; estimates the key per sentence against a drifting tuning. |
| `hum2midi/transcriber.py` | Notes → lead-sheet melody: re-attacks, slides and ornaments; bar 1 and tempo; section re-entries and tempo drift; eighth-note Viterbi with parallel phrases; sentences, pickups and lengths. |
| `hum2midi/songform.py` | Phrase splitting, melodic similarity and repetition. |
| `hum2midi/evalstore.py` | Reads and writes a song's transcription versions and corrections. |
| `hum2midi/score.py` | Scores a frozen transcription against the corrections. |
| `transcribe.py` | Command line: recording → `projects/<song>/eval/cases/<song>-vN.json` + editor link. |
| `server.py` | Local-only web server for the song list, editor and save endpoints. |
| `editor/` | The browser editor (vanilla JS, VexFlow for notation, Web Audio for playback, MIDI writer). |
| `.claude/` | The `transcribe-recording` skill and the `hum-to-song` agent for Claude Code. |

Each song gets its own folder. Git ignores everything under `projects/`, so your songs stay on your machine:

```
projects/my-song/
  audio/my-song.m4a                 the original memo (copied, never changed)
  eval/cases/my-song-v1.json        the transcription (frozen)
  eval/my-song-v1.reference.json    your corrections, sentence by sentence
  midi/my-song-v1.mid               the saved MIDI
```

## Quick start

Requires Python 3.9+ on macOS, Linux or Windows.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/python transcribe.py ~/Downloads/my-song.m4a --song "My song"
```

```bash
.venv/bin/python server.py
```

Then open the link that `transcribe.py` printed, or go to http://localhost:5180/ to see all your songs.

You can set `--meter 3/4`, `--bars-per-sentence 2` or `--sentences 8` (otherwise the transcriber estimates the number
of lines from the recording's length), and `--projects <folder>` to keep your songs somewhere else.

**With Claude Code:** open this folder in Claude Code and say *"transcribe my recording"*. The skill in
`.claude/skills/transcribe-recording/` handles the rest.

## Measuring and improving

```bash
.venv/bin/python -m hum2midi.score projects/my-song/eval/cases/my-song-v1.json projects/my-song/eval/my-song-v1.reference.json
```

`hum2midi.score` reports pitch + start F1 and strict note F1 for the lines you corrected, and lists every difference.
On the development recording (two verses and a chorus, 52 bars), the current rules reach 99% / 90% / 89% pitch +
start against the songwriter's corrections. [docs/TRANSCRIPTION_RULES.md](docs/TRANSCRIPTION_RULES.md) explains how to
change the rules without tuning them to one song.

```bash
.venv/bin/python -m unittest discover tests
```

## Contributing

Read [docs/WRITING_STYLE.md](docs/WRITING_STYLE.md) before you write docs, messages or editor text, and
[docs/TRANSCRIPTION_RULES.md](docs/TRANSCRIPTION_RULES.md) before you change a rule.

## Limits

- hum2midi transcribes one voice singing one melody. It doesn't handle chords, instruments or full mixes.
- It writes on an eighth-note grid. You fix triplets and sixteenths in the editor.
- It decides where you come back in after a long breath from the melody alone. It prints its close calls, so check
  those first.
- When you smooth out a syncopation (you sing a push on the beat), it writes the note on the beat.

## License

hum2midi uses the [MIT License](LICENSE): anyone can use, copy and change the code if they keep the copyright
notice. The bundled VexFlow and Bravura font keep their own licenses.

## Credits

The editor draws sheet music with [VexFlow](https://www.vexflow.com/) (MIT) and the Bravura font (SIL OFL); this
repository includes both in `editor/vendor/vexflow/` with their licenses. hum2midi reads audio files with
[pedalboard](https://github.com/spotify/pedalboard).
