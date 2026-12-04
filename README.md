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
3. **A generate-and-check loop** (`hum2midi/verify.py`). Before you see anything, a checker tests each candidate
   melody against explicit rules (on the grid, covers all your singing, tempo agrees with your pulse, and more). When a
   check fails, the loop fixes the options and tries again.
4. **A Claude Code skill and agent with memory** (`.claude/`). You say *"transcribe my recording"*; Claude asks for the
   memo, runs the loop, opens the editor and tells you what to check. It remembers your past runs and your lasting
   preferences (such as the meter you usually write in), and reads the music theory knowledge base when a note is
   unclear.
5. **A feedback loop.** The editor saves every correction you make next to the transcription. `hum2midi.score`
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
3. **Transcribe and check.** The `hum-to-song` agent runs the transcriber. The transcriber copies your memo into
   `projects/<song>/`, writes a candidate melody, checks it against its rules and retries when a check fails. It saves
   the version that passes as `<song>-v1` (then `-v2`, ...; it never overwrites an earlier one). The agent tells you the
   key, the tempo, the number of lines, the check results and any close calls, for example *"the section at 64 s comes
   back in on a close call"*.
4. **Check.** The editor opens in your browser at `http://localhost:5180/editor/?project=<song>&case=<song>-v1`. You
   play a line and hear your voice with the MIDI, and the sheet music shows you the rhythm.
5. **Edit.** You drag, add or delete notes. The editor saves each change as your corrected melody. You mark each line
   correct as you go.
6. **Save MIDI.** You press **Save MIDI**. The editor writes `projects/<song>/midi/<song>-v1.mid`, with the key, tempo
   and line markers, and downloads a copy for your DAW.

## Architecture

hum2midi has three working parts and a memory. Claude Code talks with the songwriter, a generate-and-check loop writes
the melody and tests it against explicit rules before anyone sees it, and a local editor lets the songwriter check and
save it. Memory follows the four types used for AI agents (working, episodic, semantic and procedural), split into
short-term and long-term.

### How a transcription runs

![hum2midi architecture: seven steps down the middle, short-term working memory on the left and long-term semantic, procedural and episodic memory on the right, each beside the step that uses it](docs/architecture.svg)

### The check loop

The checker (`hum2midi/verify.py`) reads only the transcription and the recording's sung notes, never the songwriter's
corrections. Each check passes, asks for a look, or fails:

| Check | Rule | If it fails |
|---|---|---|
| grid | Every note starts and ends on the eighth-note grid. | Fail: a bug, reported |
| one note at a time | The melody never overlaps itself, and every note has a length. | Fail: a bug, reported |
| range | Every note sits between C2 and C7. | Look: likely a pitch-tracking error |
| leaps | No leap between neighbouring notes is wider than an octave. | Look: likely an octave error |
| key | At least 75% of the melody uses notes of its key. | Look: the key may be wrong |
| tempo | The sung tempo is between 50 and 200 BPM. | Look |
| pulse | The bar grid's tempo agrees with the memo's own note-to-note pulse within 4%. | Fail: try one more sentence |
| coverage | The melody covers all the singing in the recording. | Fail: try one more sentence |
| sentences | Every sentence has notes. | Fail if the last ones are empty: try one fewer |
| lead-ins | Each sentence leads in with at most one bar and four notes. | Look |
| re-entries | Each section after a long breath re-enters on a clear choice. | Look: listed for the songwriter |

On the development memo, asking for 11, 13 or 15 sentences all ends on the same correct transcription: the loop adds
or removes sentences until every check passes.

### Who does what

The **skill** owns the conversation: it asks for the memo, opens the editor, explains how to check and save, and saves
lasting preferences. The **agent** owns the transcription: it reads memory, runs the loop, reviews the checks and
reports what to look at first. Splitting the work this way keeps the agent's job repeatable and lets you run it on its
own.

### Memory

![Memory: short-term working memory for the current run; long-term episodic memory (what happened), semantic memory (what is true) and procedural memory (how to do the work), each with what it holds, where it lives and who writes and reads it](docs/memory.svg)

| Type | Term | What it holds | Where it lives | Written by | Read by |
|---|---|---|---|---|---|
| **Working** | Short-term | The current memo, song name and options; tool output (the `RESULT` line, each candidate and its check report); what to tell the songwriter | The agent's context during the session | The agent | The agent, this session only |
| **Episodic** | Long-term | What happened: every run's options, tries, checks, key and tempo; every MIDI save and score; every frozen version; the songwriter's corrections and line notes | `projects/memory/episodes.jsonl`, `projects/SONG/eval/` | `transcribe.py`, the editor, `score.py --log` | The agent, to reuse a song's past runs; corrections only when improving rules |
| **Semantic** | Long-term | What is true: music theory, the transcription rules and the ones that failed, facts about this songwriter | `docs/knowledge/`, `docs/TRANSCRIPTION_RULES.md`, `projects/memory/preferences.md` | Maintainers, the agent on request, the skill | The agent, before each run and when a note is unclear |
| **Procedural** | Long-term | How to do the work: the conversation, the run-review-report steps, the rules as code, the checks, the writing style | `.claude/skills/`, `.claude/agents/`, `hum2midi/`, `docs/WRITING_STYLE.md` | Maintainers, through reviewed rule changes | The skill and the agent, every run |

The engine reads none of this at run time: its rules live in its code, so a transcription depends only on the recording
and the options. Semantic and episodic memory change the code only through reviewed rule changes, and they shape the
options the agent passes in. Everything under `projects/` stays on your machine, so your preferences, runs and
corrections never go to GitHub.

### Parts

| Part | What it does |
|---|---|
| `hum2midi/audio.py` | Loads audio; tracks pitch every 5 ms; cuts notes at silences, loudness dips and pitch changes; estimates the key line by line against a drifting tuning. |
| `hum2midi/transcriber.py` | Turns notes into a lead-sheet melody: re-attacks, slides and ornaments; bar 1 and tempo; section re-entries and tempo drift; notes on an eighth-note grid with parallel phrases; lines, pickups and lengths. |
| `hum2midi/songform.py` | Splits phrases and measures how similar two phrases are. |
| `hum2midi/evalstore.py` | Reads and writes a song's transcription versions and corrections. |
| `hum2midi/verify.py` | Checks every candidate against explicit rules and proposes a fix when one fails. |
| `hum2midi/score.py` | Scores a frozen transcription against the corrections. |
| `transcribe.py` | Command line: runs the generate-and-check loop, saves `projects/SONG/eval/cases/SONG-vN.json`, logs the run and prints the editor link. |
| `server.py` | Local-only web server for the song list, the editor and saving. |
| `editor/` | The browser editor (JavaScript, VexFlow for sheet music, Web Audio for playback, MIDI writer). |
| `.claude/` | The `transcribe-recording` skill and the `hum-to-song` agent for Claude Code. |

Each song gets its own folder. Git ignores everything under `projects/`, so your songs stay on your machine:

```
projects/
  memory/
    preferences.md                  semantic memory: your lasting preferences
    episodes.jsonl                  episodic memory: every run, save and score
  my-song/
    audio/my-song.m4a               the original memo (copied, never changed)
    eval/cases/my-song-v1.json      the transcription (frozen)
    eval/my-song-v1.reference.json  your corrections and notes, line by line
    midi/my-song-v1.mid             the saved MIDI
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
