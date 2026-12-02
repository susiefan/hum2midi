# Knowledge base: harmony, voice leading and song form

The rules the hum-to-song tools follow to choose chords, write a bass under a sung melody, find the verse and chorus in a voice memo, and decide which silences to keep. Parts A–C document rules used in the code. The transcription agent uses Part D to review uncertain pitches, harmony and beat placement.

- Full evidence with citations: [sources/Pop harmony and song form rules (research report).md](sources/Pop%20harmony%20and%20song%20form%20rules%20(research%20report).md), with the underlying notes in [sources/research_notes/](sources/research_notes/).
- Code: `hum2midi/songform.py` (phrases, repetition) and `hum2midi/transcriber.py` (uses Parts F and G). The harmony and bass parts are reference material for writing a bass line or chords under a transcribed melody.

**The overall picture from the research:** score chords softly and police the bass strictly. Pop harmony is mostly probabilistic, because melodies often sit on non-chord tones. The vocal–bass pair is exposed two-voice counterpoint, so a few classical prohibitions stay hard. Choruses are found by repetition, not by being higher or louder. Rests are the best phrase cue, but in a voice memo they are contaminated by breaths and hesitations.

---

## Part A: Chords under a melody (`harmonize`, `chords_for`)

| ID | Rule | Strength | Value in code | Basis |
|---|---|---|---|---|
| A1 | Never reject a chord because a strong-beat melody note isn't a chord tone; melodic fit is a weight | Hard | non-chord tone = −0.45 per beat, chord tone = +1 | "melodic-harmonic divorce" (Temperley 2007; de Clercq 2018) |
| A1b | Don't "correct" idiomatic melody notes: b7 and b3 in major, the raised 7th in minor. Keep any chromatic pitch class sung 3+ times; snap only short (< 0.35 s) one-off slips | Hard | `smooth(..., keep)`; transcription key penalty 0.2 | b7 > 7 in rock melodies; 50 of 194 songs have a minor melody over major chords (Temperley & de Clercq 2013) |
| A2 | Palette from the key and the melody. Major: I ii iii IV V vi, plus bVII only if the melody uses b7. Minor: i iv bIII bVI bVII, plus V if the melody has the leading tone (else v) | Hard default | `PALETTES`, `chords_for` | I IV V bVII vi = 87% of chords (de Clercq & Temperley 2011) |
| A3 | Chord-to-chord prior from corpus counts, e.g. I→IV .36, V .24, bVII .16; IV→I .56; V→I .53, IV .26; vi→IV .39; VI→I rare (.05) | Soft | `TRANS_BY_MODE`, bonus = 3 × p | RS 5×20 corpus (de Clercq & Temperley 2011); Hooktheory |
| A4 | Root position by default; I6 and V6 only as stepwise connectors | Hard default | bass candidate costs (B3) | Hooktheory: G/B→Am 61% |
| A5 | Chord length near 2 s: one chord per bar from 90 BPM, half-bar chords below. A bar splits in two only when its second half clearly fits another chord (+2.0) | Soft | `unit = BAR if bpm >= 90 else BAR/2` | medians 1.7–2.1 s at every tempo (de Clercq 2023) |
| A6 | Emission weights: downbeat ×2, beat 3 ×1.5, duration-weighted | Soft (design) | `fit()` | MySong; metric key-finding 91% |
| A7 | Section priors. Section starts on T or S (verses start on I 78–94%). Sections end on D or S before a chorus, else T/D/S (verses end on I only 29–52%). The song ends on T (+2) | Soft | `starts`, `ends` roles | Summach via de Clercq 2018 |
| A8 | Cadences IV–I, V–I, bVII–I and bVI–bVII–I are equally valid: never force V–I | Hard | D role = V or bVII; S role = IV (or iv/bVI) | trigram counts (de Clercq & Temperley 2011) |

## Part B: The bass line under the melody (`bassgen.generate`, `bassgen.check`)

Interval class ic = (melody − bass) mod 12, checked at every chord onset. Motion is judged at the moment the bass moves: the dyad just before against the dyad at the new note.

| ID | Rule | Strength | Value in code | Basis |
|---|---|---|---|---|
| P1 | No consecutive octaves or fifths (compound intervals included) with both voices moving the same way | **Hard** | forbidden | species counterpoint (OMT); lead–bass consecutives sound worst |
| P2 | Contrary fifths/octaves (ic 7→7 or 0→0 by contrary motion) | Medium | +6 | "generally avoided" |
| P3 | Direct fifth/octave by similar motion when the melody leaps (more than 2 semitones) | Medium | +6 (free if the melody moves by step) | outer-voice exception: upper voice by step |
| P4 | Prefer contrary or oblique motion | Soft | −0.3 / −0.15 | Ewer; species norms |
| P5 | Unequal fifths (d5→P5) with the bass moving | Low | +3 | common practice |
| S3 | Bass stays below the melody; under a 5th apart is crowded | **Hard** / medium | crossing forbidden; gap < 7 → +20; < 12 → +2 | OMT; pop keeps only "no crossing" |
| S4 | More than two octaves apart | Low | +1 | design |
| D1 | No m2/m9 against the bass on strong beats | **Hard in effect** | ic 1 → +25 | consonance classes; pop practice |
| D2 | M7 against the bass | High | ic 11 → +8 | same |
| D3 | P4 or tritone over the bass on a strong beat | Medium | ic 5 → +2.5, ic 6 → +3 | P4 dissonant in two voices |
| D4 | 9th or b7 over a held root | Low (pop colour) | ic 2/10 → +0.8 | pop practice |
| T1 | A bass leading tone resolves up to the tonic (or, in major, V6→vi down a step) | Hard in outer voices | +4 if not | OMT V7; Hooktheory |
| T2 | Never double the leading tone (bass and melody both on it) | **Hard** | +20 | doubling forces parallel octaves |
| B1 | Bass leaps: no tritone, sevenths or more than an octave. A descending m6 costs more than an ascending one | Hard / soft | forbidden; m6 +1.2 (+1 descending) | species; singability |
| B2 | Prefer steps, 4ths, 5ths and octaves | Soft | small costs table | pop root motion is fourth-based |
| B3 | Inversions approached and left by step | Soft | third member +1.0 (I6/V6) or +2.2 (others); +1 per leap into or out of it | Hooktheory inversion study |
| B4 | Second inversion only as passing, pedal or cadential | Soft | fifth member +4.0 | rare in pop |
| C1 | The last chord of a section has its root in the bass | Soft | +10 if not | cadence norms |
| C2 | V→I in the bass by falling fifth or rising fourth | Soft | +1 if not | cadence templates |
| S1/S2 | Range E1–D3 (MIDI 28–50), preferring A1–A2 (33–45) | Hard / soft | +0.5 per semitone outside the preferred range | bass register norms |

The bass is **one held note per chord**, a deliberate choice by the songwriter: busy bass lines were found distracting. Pedal points (tonic or dominant held across chords) are idiomatic in pop and can be added later as an option.

## Part C: Song form, phrases and silences (`songform.py`, `build`)

| ID | Rule | Strength | Value in code | Basis |
|---|---|---|---|---|
| F1 | Sections are 8 or 16 bars (sometimes 12); phrases come in 2-bar ideas and 4-bar units | Soft prior | phrases padded to 2-bar units, sections to 4; verse and chorus grown to about 8 bars | Stroud 2022; quadruple hypermeter |
| F2 | A 3- or 5-bar result is almost always a mis-barred 4 (held final note, or a pickup counted as a bar): re-bar before accepting it | Soft | 2-bar padding; pickups placed in the previous bar | Popular Music hypermeter study |
| F3 | Section order within a cycle is verse → prechorus → chorus → postchorus (any may be missing); a bridge comes once, before the last chorus | Hard | the verse is taken from before the chorus line's first appearance | OMT form; Summach |
| F4 | The chorus is found by **repetition**: the most repeated phrase set, boosted if it closes a repeated unit or ends on a long tonic. Register, longer notes and sparser rhythm are weak tie-breakers | Strong cue / weak cues | score: repeats ×1.0 (up to 3), long tonic ending +0.5, mean pitch 0.5, peak 0.4, note length 0.4, density −0.3, repeated notes −0.3, later in the memo +0.3 | RefraiD 80/100; Dai et al. 92%; Van Balen 2013 (pitch effect 0.10) |
| F5 | Melodic repetition in a hum is loose: two phrases are the "same line" when their transposition-invariant similarity (intervals 80%, rhythm 20%) is at least 0.5 | Soft (tuned on prior recordings) | `similarity()`, threshold 0.5 | QBH practice; tuned |
| F6 | Verse lines sit below the chorus. Choose verse phrases at least about 2 semitones lower on average, nearest the chorus first, all before the chorus line first appears | Soft | `low()`, `first_c` | Ewer: choruses usually a note or two higher |
| F7 | Fragments are false starts and noodles: under 3 notes, under 1 s, or more than 14 semitones of glitches in under 2.5 s | Soft | `fragment` | design |
| F8 | A prechorus is short (4 or 8 bars), rising, in shorter phrases, avoiding tonic | Soft | not yet detected | Summach 2011 |
| G1 | Rests are the strongest phrase-boundary cue (precision 0.99, recall 0.45), but in voice memos a boundary also needs a second cue | Strong cue | new phrase after a rest > max(0.75 s, 3 eighth notes), or after a long note (≥ 3 eighths) followed by ≥ 2 eighths of rest | Pearce et al. 2008 (GPR2a); LBDM |
| G2 | Phrases centre on about 8–10 notes | Soft | phrases over 16 notes split at their biggest internal gap | Grouper length penalty |
| G3 | Silence handling, in beats at the local tempo (rule set designed from the norms above; to be fitted on labelled memos) | Design | see the table below | Pattison; Dai; report section 6 |

**Silences (G3):**

| Silence | Extra condition | Action |
|---|---|---|
| Under ½ beat inside a phrase | no long note before it | close it (legato); not a boundary |
| ½–2 beats | after a long note, or before a pickup into a downbeat | musical rest: keep it, quantized |
| 2 beats to 1 bar | at a 2- or 4-bar seam | musical rest (a full empty bar is idiomatic) |
| Over 1–2 bars | at a section seam | section break: collapse to a 0-, 1- or 2-bar link |
| Any length that starts mid-phrase or resets tempo or key | hesitation | pause: cut it, and re-anchor the next phrase to its downbeat or pickup |

## Part D. Transcribing a melody in context

### Compare phrases before correcting pitches

Label the phrase relationships from the full section. Compare the first two phrases for a shared opening, rhythm, contour, interval pattern or cadence. For a suspected variant, line up analogous beats and scale degrees. Use the clearer statement to resolve ambiguous attacks or pitch centers. Keep an audible variation, particularly at the ending. The third and fourth phrases may introduce new material while the tonic persists. Treat an opening pair plus contrasting continuation as a hypothesis and check it against the song. [Robin Attas, “Sarah Setting the Terms: Defining Phrase in Popular Music”](https://mtosmt.org/issues/mto.11.17.3/mto.11.17.3.attas.php)

### Look up notes and chords in the current key

Count semitones from the tonic using the row below. Spell ascending scale degrees with successive note letters. Compare the suspect note with both the scale and the corresponding phrase before changing it. Check local tuning from nearby stable notes and use a diatonic target when two candidates remain plausible. [Open Music Theory, “Major Scales, Scale Degrees, and Key Signatures”](https://viva.pressbooks.pub/openmusictheory/chapter/major-scales/) · [Open Music Theory, “Triads”](https://viva.pressbooks.pub/openmusictheory/chapter/triads/)

| Key or collection | Semitones above tonic | Diatonic triads in scale order |
|---|---|---|
| Major | 0, 2, 4, 5, 7, 9, 11 | I, ii, iii, IV, V, vi, vii° |
| Natural minor | 0, 2, 3, 5, 7, 8, 10 | i, ii°, ♭III, iv, v, ♭VI, ♭VII |
| Harmonic minor | 0, 2, 3, 5, 7, 8, 11 | i, ii°, ♭III+, iv, V, ♭VI, vii° |
| Ascending melodic minor | 0, 2, 3, 5, 7, 9, 11 | i, ii, ♭III+, IV, V, vi°, vii° |

For example, E major contains **E, F♯, G♯, A, B, C♯ and D♯**. Its diatonic triads are **E, F♯m, G♯m, A, B, C♯m and D♯°**.

#### Chord-tone lookup

Read each three-degree pattern against the scale above for any key. For a seventh chord, add the next third in the scale. Spell an applied or borrowed chord with the collection it comes from. For a check from the chord root, major is 0–4–7 semitones, minor is 0–3–7, diminished is 0–3–6, augmented is 0–4–8, and a dominant seventh is 0–4–7–10. [Open Music Theory, “Triads”](https://viva.pressbooks.pub/openmusictheory/chapter/triads/)

| Scale degrees | Major chord | Natural minor chord | E-major notes | E-minor notes |
|---|---|---|---|---|
| 1–3–5 | I | i | E–G♯–B | E–G–B |
| 2–4–6 | ii | ii° | F♯–A–C♯ | F♯–A–C |
| 3–5–7 | iii | ♭III | G♯–B–D♯ | G–B–D |
| 4–6–1 | IV | iv | A–C♯–E | A–C–E |
| 5–7–2 | V | v | B–D♯–F♯ | B–D–F♯ |
| 6–1–3 | vi | ♭VI | C♯–E–G♯ | C–E–G |
| 7–2–4 | vii° | ♭VII | D♯–F♯–A | D–F♯–A |

Raising degree 7 in minor changes v to V and ♭VII to vii°. In E minor this gives B major (B–D♯–F♯), B7 (B–D♯–F♯–A) and D♯ diminished (D♯–F♯–A). B7 also works as V7 in E major. The E-minor column gives common borrowing candidates for E major, including Em (E–G–B), Am (A–C–E), C (C–E–G) and D (D–F♯–A).

Start with common harmonic patterns as alternatives. In a major key, try I–IV–V–I, I–V–vi–IV, ii–V–I and IV–I where the phrase supports them. In minor, try i–iv–V–i and the modal i–♭VI–♭VII–i. Write out the candidate chord’s actual notes, then check two or more sustained or accented melody notes and the motion into the next chord. If the pitch is ambiguous, prefer the pitch that agrees with the voicing, nearby intervals and phrase parallelism. Use short passing or neighboring tones when supported by the recorded contour. Keep more than one harmonic reading when the solo melody supports several. [Open Music Theory, “Introduction to Harmonic Schemas in Pop Music”](https://viva.pressbooks.pub/openmusictheory/chapter/intro-to-pop-schemas/) · [Open Music Theory, “Modal Schemas”](https://viva.pressbooks.pub/openmusictheory/chapter/modal-schemas/)

Use tonic, predominant and dominant behavior to test harmonic interpretations. Prefer chord hypotheses that support several notes and a plausible arrival. Consider tonic I or i, predominant IV or ii (iv or ii° in minor), and dominant V or vii°, alongside pop alternatives in A2 and A8. A stable tone can be a non-chord tone, especially in pop. A hum can support several chord readings. Treat unplayed chords as hypotheses in a melody-only transcription. [Open Music Theory, “Introduction to Harmony, Cadences, and Phrase Endings”](https://viva.pressbooks.pub/openmusictheory/chapter/intro-to-harmony/) · [Trevor de Clercq and David Temperley, “A Corpus Analysis of Rock Harmony”](https://www.midside.com/publications/declercq_temperley_2011.pdf)

### Require harmonic evidence for a new key

Resolve a chromatic pitch by testing a brief neighbor or passing tone, a borrowed degree from the parallel mode, and a temporary tonicization before inferring a new key. A repeated or sustained chromatic pitch can belong to the melody. Look for a new tonal center that is reinforced across the phrase, ideally by a cadence or recurring harmonic progression. For a pivot interpretation, name the shared chord, its function in each key, and the motion that establishes the destination. Direct modulation can establish the new tonic without a pivot. If the melody cannot distinguish these readings, keep the established key for the score and document the possible local color. [Yosef Goldenberg, “When and How Are Modulations Diatonic?”](https://theory.esm.rochester.edu/integral/32-2018/goldenberg/) · [David Temperley et al., “Mediant Mixture and ‘Blue Notes’ in Rock”](https://mtosmt.org/issues/mto.17.23.1/mto.17.23.1.temperley.html)

### Infer the downbeat from more than one accent

Compare phrase grouping, recurring rhythm, note attacks and lengths, melodic arrivals and any available harmonic rhythm. Count forward from the last reliable downbeat and test at least two candidates against several subsequent quarter-note accents. A loud note or the top of a melodic climb can fall between beats. A breath helps locate a phrase but does not define beat 1 by itself. Locate the source boundaries and pickups first. Align confirmed or inferred downbeats to the score, carry their pickups with them, and check both neighbors for crossed boundaries. [Robin Attas, “Sarah Setting the Terms: Defining Phrase in Popular Music”](https://mtosmt.org/issues/mto.11.17.3/mto.11.17.3.attas.php) · [Marcus T. Pearce, Daniel Müllensiefen, and Geraint A. Wiggins, “A Comparison of Statistical and Rule-Based Models of Melodic Segmentation”](https://archives.ismir.net/ismir2008/paper/000228.pdf)

## Known gaps (from the research)
- **Unpublished numbers:** no study gives chord-tone rates for pop melodies, verse/chorus statistics measured from the melody alone, or a method for telling musical rests from recording pauses in sung input. Those thresholds here are design choices.
- **Benchmarks don't match hums:** all segmentation benchmarks are on folk melodies or full mixes.
- **Next calibration step:** a small labelled set of the songwriter's real memos (phrase boundaries, kept rests, cut pauses, chorus) to fit G1/G3 and the F4 weights.
