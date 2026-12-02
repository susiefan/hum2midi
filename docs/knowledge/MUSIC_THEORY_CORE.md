# Knowledge base: core music theory (curriculum level)

The music theory a university core sequence teaches, stated as rules the hum-to-song tools can run. It complements [HARMONY_VOICE_LEADING_AND_SONG_FORM.md](HARMONY_VOICE_LEADING_AND_SONG_FORM.md), whose Parts A–D hold the pop-specific harmony, bass, song-form and transcription rules the code already uses. Rule IDs here start with **T** (theory) so they don't clash.

- **Scope:** the curriculum spine taught by UChicago MUSI 15100–15300, MIT 21M.301–302 (Aldwell & Schachter order), Kostka-Payne, Laitz, Clendinning & Marvin, Caplin, Berklee Harmony 1–4 and Open Music Theory.
- **Full evidence and citations:** [sources/Core music theory curriculum rules (research report).md](sources/Core%20music%20theory%20curriculum%20rules%20(research%20report).md), with five research notes in [sources/research_notes/Core music theory curriculum rules/](sources/research_notes/Core%20music%20theory%20curriculum%20rules/).
- **Caveat:** the print textbooks could not be read online. Rules are cited to Open Music Theory, Hutchinson's open textbook and university handouts that teach the same canon. Weights are starting values to fit on the songwriter's labelled memos (the eval sets).

**Strength labels.** **Hard** is a definition or a rule every source states as "never/always". **Strong** is a near-universal norm. **Soft** is a weighted preference. **Param** means the sources disagree, so it is a setting.

**The organising idea:** a cadence anchors everything. It is the best key evidence ("cadences establish keys", OMT). It is the most strongly preferred downbeat (GTTM MPR7). It is where harmonizing starts (OMT's analysis procedure works backward from the cadence). It fixes the bass motion (5̂→1̂, ♭7̂→1̂). Find phrase endings first, then decide key, bar grid and chords around them.

---

## 1. Curriculum map: what is covered, and what the tool uses

| Tier | Topic | Where taught | Used for |
|---|---|---|---|
| 1 | Pitch, scales, keys, modes, intervals, consonance | All core courses, first weeks | Key and mode (T1) |
| 2 | Rhythm, meter, hypermeter | Core briefly; UChicago MUSI 25621 elective | Downbeats and bar lines (T6) |
| 3 | Triads, seventh chords, Roman numerals, figured bass | Core | Chord vocabulary (T2) |
| 4 | Two-voice counterpoint (species), outer-voice frame | Core (MUSI 15100, MIT 21M.301) | Bass line (T5) |
| 5 | Four-part voice leading, doubling, spacing | Core | Bass and inner-voice checks (T5) |
| 6 | Diatonic syntax T–PD–D–T, cadences, 6/4 types, harmonic rhythm | Core | Chords (T3) |
| 7 | Embellishing (non-chord) tones | Core | Splitting the melody into chord tones and embellishments (T3.6) |
| 8 | Phrase, sentence, period, hypermeter | Core (Caplin) | Downbeats and form (T6, T7) |
| 9 | Sequences | Core (MUSI 15300) | Explaining odd progressions (T3.8) |
| 10 | Applied chords, modulation | Core | Chromatic notes, key changes (T1.5, T4) |
| 11 | Mixture, Neapolitan, augmented sixths, common-tone chords | Core (end of year 2) | Chromatic colour (T4) |
| 12 | Pop/rock schemas, modal harmony, blues | Elective (MUSI 25422), Clendinning & Marvin, OMT ch. 7 | Default priors for this songwriter (T3.9) |
| 13 | Jazz chord-scales, tensions, substitutions | Berklee core | Chord colour (T4.6) |
| — | Sonata, fugue, post-tonal | Core or elective | Not needed |

---

## T1. Pitch, scales, keys and modes

| ID | Rule | Strength | Test / value |
|---|---|---|---|
| T1.1 | Major scale steps 2-2-1-2-2-2-1; natural minor 2-1-2-2-1-2-2. Harmonic minor raises 7̂; ascending melodic minor raises 6̂ and 7̂ | Hard | Semitones above tonic: major 0 2 4 5 7 9 11; minor 0 2 3 5 7 8 10 |
| T1.2 | Consonances: P1, P8, P5 (perfect); m3, M3, m6, M6 (imperfect). Dissonant: 2nds, 7ths, tritone, and P4 against the bass | Hard (in two voices) | ic ∈ {0, 3, 4, 7, 8, 9} consonant over the bass |
| T1.3 | The key comes from cadences: long phrase-final notes on 1̂ (section ends), with 2̂, 5̂ or 7̂ for half cadences; the pitch histogram is only the prior | Strong | In rock: melody-only key finder ≈ 87%, harmony-based ≈ 91%, human analysts agree 98.2% |
| T1.4 | Mode from the inflected degrees: ♯7̂→1̂ means tonal minor with V; ♭7̂ without ♯7̂ means an Aeolian or Mixolydian palette; Dorian ♮6̂, Phrygian ♭2̂, Lydian ♯4̂ | Soft | Duration of raised vs natural 7̂ (and 6̂) |
| T1.5 | A key change needs a new accidental lasting at least a phrase **and** a cadence on the new tonic. Otherwise it is a tonicization or a passing colour | Hard (definition) | Prefer closely related keys (≤ 1 accidental apart): V or vi from major, III or v from minor |
| T1.6 | In pop, ♭3̂ and ♭7̂ in the melody are not evidence against a major key (the "supermode": major plus natural minor). ♭2̂ and ♯4̂ are the rare degrees | Strong (pop) | In rock melodies ♭7̂ is more common than 7̂ |
| T1.7 | Quantize pitch against a slowly moving tuning reference, not fixed A440: unaccompanied singers drift | Engineering | Re-estimate tuning per sentence (`relative_key`) |

## T2. Chords

| ID | Rule | Strength |
|---|---|---|
| T2.1 | Triad qualities by degree. Major: I ii iii IV V vi vii°. Natural minor: i ii° III iv v VI VII. Minor's dominant takes raised 7̂: V, V7, vii° | Hard |
| T2.2 | Seventh-chord qualities. Major: Imaj7 ii7 iii7 IVmaj7 V7 vi7 viiø7. Minor (with V): i7 iiø7 IIImaj7 iv7 V7 VImaj7 vii°7 | Hard |
| T2.3 | From the root: major 0-4-7, minor 0-3-7, diminished 0-3-6, augmented 0-4-8, dominant seventh 0-4-7-10 | Hard |
| T2.4 | Inversions by bass: root position 5/3, first inversion 6/3, second inversion 6/4; for sevenths 7, 6/5, 4/3, 4/2. In pop, 94.1% of chords are in root position | Hard (labels); Strong (pop default) |
| T2.5 | Chord symbols: a bare "7" is dominant; an extension implies the ones below it; "add" adds a tone without a 7th; "sus" replaces the 3rd; a slash bass need not be a chord tone | Hard (convention) |

## T3. Diatonic syntax, cadences and harmonic rhythm

| ID | Rule | Strength | Value |
|---|---|---|---|
| T3.1 | Functions: tonic I; predominant IV, ii (and iv, ii° in minor); dominant V, vii°. vi and iii sit between I and the predominant | Strong | — |
| T3.2 | Phrase model T → (PD) → D → T. A phrase needs at least tonic and dominant, and runs left to right "almost always" | Strong (classical); Soft (pop) | Penalize D→PD as a retrogression in classical style only |
| T3.3 | Root motion, classical: down a 5th > down a 3rd > up a step. Pop is symmetric: ±4th/5th > ±2nd > 3rds | Soft | Rock: rising vs falling 4ths 2,266 vs 2,220 |
| T3.4 | Cadences. PAC = root-position V(7)–I with 1̂ in the melody. IAC = authentic but not perfect. HC = ends on V. Deceptive = V→(not I, usually vi). Plagal = IV–I. In minor, Phrygian HC = iv6–V | Hard (definitions) | Pop: IV–I, ♭VII–I and ♭VI–♭VII–I are equally valid cadences (rock IV→I 1,162 vs V→I 788) |
| T3.5 | Every 6/4 chord is cadential, passing, neighbour/pedal or arpeggiating. The cadential 6/4 is a dominant (6–5 over 4–3) on a strong beat | Hard (classical); 6/4 rare in pop | Flag any other 6/4 |
| T3.6 | Embellishing tones are the middle of a three-note gesture with consonant ends. Passing and neighbour notes step in and step out, unaccented. An appoggiatura leaps in, steps out the other way, and is accented. An escape tone steps in, leaps out, and is weak. A suspension is prepared on the same pitch, falls on a strong beat, and resolves **down** by step; a retardation resolves up. Anticipations and pedals are the exceptions | Hard (shapes) | Parser: strong-beat, long and leapt-to-and-from notes are chord tones. Strong-beat exceptions are suspension, retardation, appoggiatura and accented passing tone |
| T3.7 | Harmonic rhythm: change chords from weak to strong beats; don't hold a chord from a weak beat into the next strong beat; chords speed up into the cadence | Soft (strong) | Pop chord length about 2 s (medians 1.7–2.1 s): choose ½, 1 or 2 bars |
| T3.8 | Unusual progressions are often sequences: descending fifths (outer voices 10–7, 10–10 or 10–5), descending or ascending 5–6, parallel 6/3 | Soft | Recognize the pattern before calling it an error |
| T3.9 | Pop schemas. Doo-wop I–vi–IV–V; singer/songwriter vi–IV–I–V (its tonic is ambiguous, so the melody decides); hopscotch IV–V–vi–I; Mixolydian I–♭VII; Aeolian ♭VI–♭VII–i; Dorian i–IV; Lydian I–II; plagal blues I–IV, IV–iv–I, ♭VII–IV–I; 12-bar blues I7×4, IV7×2, I7×2, V7, IV7, I7, (V7) | Soft (loop bonus) | VI right before I is avoided in rock (.050 vs .107 overall) |

## T4. Chromatic harmony

| ID | Rule | Strength |
|---|---|---|
| T4.1 | Applied chords V/x and vii°/x resolve their leading tone up and seventh down. Tonicize any major or minor triad (never a diminished one). ii and vi are tonicized often, iii rarely. Melodic signs: ♯4̂→5̂ = V/V, ♯5̂→6̂ = V/vi, ♯1̂→2̂ = V/ii, ♯2̂→3̂ = V/iii | Strong |
| T4.2 | Berklee places applied dominants on weak metric positions just before their target. Exception: V/V before a half cadence | Soft |
| T4.3 | Mixture changes a chord's quality, not its function: iv, ii°/iiø7 and ♭VI carry ♭6̂, which falls to 5̂. More common in major. IV–iv–I is the "plagal sigh" | Strong |
| T4.4 | The Neapolitan ♭II6 is a predominant going to V; ♭2̂ falls to 7̂ | Strong |
| T4.5 | Augmented sixths (It, Fr, Ger) are predominants on ♭6̂ and ♯4̂ that resolve outward to 5̂. Avoid the German sixth's parallel 5ths via a cadential 6/4 | Strong |
| T4.6 | Jazz tensions: a scale tone a half step above a chord tone is an "avoid note" (don't sustain it over that chord). Exception: dominants take ♭9, ♯9, ♭13. A long 4̂ over I or V therefore points to IV, ii or sus | Soft |
| T4.7 | Common-tone diminished 7th: shares a tone with the next chord and embellishes it; it is not a dominant | Strong |
| T4.8 | Substitutions: tritone sub (bass falls by half step into the target), backdoor iv7–♭VII7–I, ii–V–I in major and minor (V is major in both) | Soft |

## T5. Voice leading and counterpoint (the bass under the melody)

The vocal plus bass texture *is* two-voice counterpoint, so these rules stay close to strict. `bassgen.py` implements them as Part B of the other KB; IDs there are noted in brackets.

| ID | Rule | Classical | Pop default |
|---|---|---|---|
| T5.1 | No parallel P1/P8 (compound included) with both voices moving [P1] | Hard | Hard |
| T5.2 | No parallel P5/P12 [P1] | Hard | Hard |
| T5.3 | Contrary 5ths/8ves (same ic, contrary motion) [P2] | Hard | Medium penalty |
| T5.4 | Hidden 5th/8ve: similar motion into a perfect interval [P3] | **Param**: banned in two-voice first species; allowed if the melody steps (UVM); flagged only on a melody leap (SFCM, intmus) | Low if the melody steps, medium if both leap |
| T5.5 | Unequal 5ths d5→P5 involving the bass [P5] | Hard; d5 resolves inward by step | Medium |
| T5.6 | Bass below the melody (no crossing) [S3] | Hard | Hard |
| T5.7 | Never double the leading tone or a chordal 7th; the leading tone in an outer voice goes up to 1̂ (exceptions: a 1̂–7̂–6̂–5̂ descent, or sliding down to become the next chord's 7th) [T1, T2] | Hard | Hard on V→I; not applicable on ♭VII |
| T5.8 | Chordal 7ths resolve down by step (exception: V4/3 in I–V4/3–I6) | Hard | Soft |
| T5.9 | Strong-beat consonance between melody and bass [D1–D4] | Hard (species) | Soft: 9ths and ♭7ths over a held root are colour; m2/m9 clashes stay near-hard |
| T5.10 | Second species: don't begin two consecutive bars with the same perfect interval | Hard | Medium |
| T5.11 | At most 3 of the same imperfect interval in a row | Hard (species) | Dropped; 3rds and 6ths are rewarded |
| T5.12 | Melody–bass span within a 12th, ideally a 10th or less [S4] | Soft | 19 semitones hard cap, prefer ≤ 16 |
| T5.13 | Bass leaps: no 7ths, augmented intervals or anything over an octave; a leap of a 4th or more recovers by step the other way; two leaps the same way outline a triad. Root-to-root 4ths, 5ths and octaves are free [B1, B2] | Hard / Soft | Same |
| T5.14 | Doubling preferences (double the root in root position, etc.) | **Param**: sources disagree; only "never double tendency tones" is universal | Soft |
| T5.15 | Severity order, heaviest first: outer octaves; outer 5ths and other-pair octaves; contrary perfects; unresolved or doubled tendency tone; crossing; hidden perfects with a melody leap; d5→P5; augmented melodic interval; unrecovered leap; smoothness. Resolution never excuses parallels | Synthesis | Used to rank `bassgen` costs |
| T5.16 | Cadence templates: authentic = bass 5̂→1̂ under melody 2̂→1̂ or 7̂→1̂ (melody 5̂→1̂ over it makes direct octaves); Mixolydian ♭7̂→1̂ and Aeolian ♭6̂→♭7̂→1̂ need the melody to hold or fall | Strong | Same |

## T6. Meter, downbeats and bar lines (used by `hum2midi/transcriber.py`)

| ID | Rule | Strength | In the code |
|---|---|---|---|
| T6.1 | Well-formedness: every attack sits on the smallest beat level; strong beats are 2 or 3 beats apart; the beat is evenly spaced, allowing a slowly drifting tempo (GTTM MWFR) | Hard | `track_beats`: DP whose beat length stays near the previous one (rubato) and near the memo's pulse |
| T6.2 | Decide duple vs triple before phase (duple/triple 96% from folk-melody onsets, 9 meters 75%) | Order | 4/4 assumed for now; meter check in Part C notes |
| T6.3 | Long notes start on strong beats. "Long" = time to the next onset, not sounding length (MPR5, Temperley). Melodic accents count too: a contour peak, a leap arrival, and a new pitch after repeated notes (Thomassen) | Soft, weight 1.0 | `_accents`: IOI accent plus peak 0.3, leap 0.2, goal 0.4; beat 1 ×1.0, beat 3 ×0.45, beats 2 and 4 ×−0.15 |
| T6.4 | Phrase-final long or tonic note lands on a downbeat (MPR7, "strongly preferred") | Strong | cadence bonus +2.0 on beat 1 (tuned from 1.2), +0.4 on beat 3 |
| T6.5 | Tonally stable notes (tonic, fifth, third) on beat 1 | Soft, 0.5 | +0.5 / +0.3 / +0.25 |
| T6.6 | Strong beat early in the group (MPR2, "weakly preferred") | Weak | +0.3 if the first downbeat is within 1.6 beats of the first note |
| T6.7 | A pickup is a rotation of the bar grid: 0–3 short notes moving by step (or a 4th from 5̂) into a long, stable or peak note; the same offset recurs at later phrase starts | Soft | penalty for > 3 pickup notes or a long pickup note |
| T6.8 | A beat on silence costs 4× a beat on an unaccented note (Povel & Essens) | Soft | −0.35 per silent downbeat inside a sentence |
| T6.9 | Repeated material starts at the same position in the bar (MPR1, GPR6 parallelism) | Near-hard | similar sentences (similarity ≥ 0.5) with the same bar position: +1.2 × similarity |
| T6.10 | Repetition lags are whole bars: k = 2 or 4 preferred, 1 and 8 allowed, 3 and 6 rare (Caplin sentence/period) | Strong | whole bars between sentence downbeats (−1.2 × fractional part), +0.3 for even bar counts |
| T6.11 | Hypermeter stays soft: binary-only hypermeter scored F1 0.52 against 0.89 when irregular groups were allowed. Odd section lengths (7, 9) are elisions or tags | Soft | grid re-anchors at a sentence when the phase changes (a "reset", reported) |
| T6.12 | Melody-only bar finding is uncertain (bar-line F1 ≈ 0.74 from melody alone, 0.98 with the full arrangement). Show the runner-up and let the songwriter fix bar 1 | Calibration | `confidence` margin and `runnerUp` in the result; the eval page records corrections |
| T6.13 | Phrase boundaries: a rest is the best cue (precision 0.99, recall 0.45) but needs a second cue in a hum (a long note before it, or a bar-line position) | Strong | `songform.split_phrases` (G1) |

The older meter tracker was tuned on labeled recordings. Treat its historical scores as calibration results. For an independent eval, generate a frozen prediction from the original audio without those labels or case-specific beat anchors.

## T7. Phrase and form

| ID | Rule | Strength |
|---|---|---|
| T7.1 | Sentence (Caplin): a 2-bar basic idea, repeated (exactly or in sequence) over tonic in bars 3–4; the continuation fragments into 1-bar units with faster harmonic rhythm and cadences in bar 7–8 | Strong (classical); "almost half" of pop strophes (Summach) |
| T7.2 | Period: antecedent (basic idea + contrasting idea, weak cadence, usually HC, in bar 4) then consequent (basic idea returns in bar 5, stronger cadence, usually PAC, in bar 8) | Strong |
| T7.3 | Cadences land on bar downbeats (bar 4 and bar 8 of the unit), whether phrases are heard as beginning- or end-accented | Strong |
| T7.4 | Pop sections are 8 or 16 bars, sometimes 12. A 2-bar phrase is rare unless the tempo is slow | Soft |
| T7.5 | Rothstein's phrase-rhythm exceptions: internal expansion, a prefix or lead-in before the hyperdownbeat, a suffix after the cadence, and elision (one bar is both a cadence and a new bar 1) | Soft |
| T7.6 | Section-level structure is found by repetition: matching 4–20-bar segments reproduced 92% of human labels on POP909, where most phrases are 4 or 8 bars | Strong |

---

## How the tools use this

- **Transcription and key** (`hum2song.finalize`, `relative_key`): T1.3, T1.5, T1.6 and T1.7. Each sentence gets its own tuning and key, and a key change must be paid for.
- **Downbeats** (`meter.find_meter`): T6, plus T7.1–T7.3 through the sentence relations. The 16-bar eval for each memo (`hum2song.py eval-case <project> --bars 16`) records the songwriter's corrections, so the T6 weights can be fitted.
- **Chords and bass** (`harmonize`, `bassgen`): T3 and T5 in pop settings, as already encoded in Parts A–B of the other KB.
- **Verse scoring in a requested form** (`verse_general.py`; `verse_score.py` is the earlier narrow version):
  - Cadences on downbeats (T6.4, T7.3) set bar 1 and the tempo together, from every phrase ending (an eighth-early pop anticipation counts partly), not from one note.
  - A drifting beat (T6.1): each section after a long breath gets a local tempo to decide where it re-enters; the margin is reported (T6.12).
  - Parallelism (MPR1, T6.9) and recurring pickup length (T6.7) place single notes of similar phrases; they never move a whole section's grid.
  - Long notes on strong beats (MPR5) only break ties once a section is placed.
  - Lengths: silences under half a bar inside a sentence are legato, longer ones are rests (G3); only a cadence on a downbeat holds to the bar line.
  - Written rhythm follows these structural rules more than stopwatch timing: a songwriter's beats can vary a lot from beat to beat around a steady average.

**Next calibration:** fit the T6 weights and the hidden-5th parameter (T5.4) on the eval sets once a few memos have songwriter answers. Then add cadence-first chord decoding (T3.2, working backward from T3.4).
