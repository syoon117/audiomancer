# Status

Where the project actually is. Update this when something lands, so a new
session — or you, in three weeks — can pick up without re-reading everything.

Last updated: 2026-08-04

---

## Done

**Pitch detection** (`guitar/pitch.py`) — autocorrelation detector: finds the
note in a block of audio, with a confidence score. Validated against ReaTune in
REAPER on all six open strings; agrees within a few cents.

**Audio capture** (`guitar/audio.py`) — finds the Scarlett by name, opens a
stream, reads blocks.

**Note naming** (`guitar/notes.py`) — frequency to note name plus cents.

**Tools you can run** — `tuner.py` (live readout), `meter.py` (raw volume),
`record.py` (capture a WAV for offline testing).

**Note detection** (`guitar/events.py`) — turns continuous audio into a list of
discrete Events: when each note started, how long it rang, its pitch, how hard
it was hit, and how sure we are. Onsets are found by spectral flux; overlapping
notes are handled by subtracting the spectrum from just before the pick.

**Regression tests** — `test_detect.py` replays the reference recording and
checks the pitch detector; `test_events.py` builds a synthetic take with known
note times and pitches and checks note detection against it. Run both after any
change to the engine.

## The pipeline runs end to end, and now coaches

`analyse.py` takes a tab and a recording and produces ranked, explained advice:
what to work on, in what order, and why that one first. The tab reader handles
triplets, so real riffs can be written honestly, and it records technique
markers like `{h}` for later — onset detection will need them, because a
hammer-on makes no pick attack to find.



`analyse.py` takes a tab and a recording and prints a verdict: which notes were
right, which were the wrong fret, which were never played, what was played that
the tab never asked for, and how the timing drifted. Every stage is in place.

**It has not yet been shown to be *accurate* end to end**, only to be connected.
The first real run scored 4 of 16, and all three of the reasons are input
problems rather than engine problems: the test tab's frets were guessed from a
screenshot, its rhythm is even eighths standing in for triplets, and the take
is the figure repeated many times against a tab holding one pass of it.

**The next thing to do is a clean end-to-end run.** Play `tabs/open-strings.alphatex`
— six open strings, one per bar at 60bpm — and analyse it. The tab is certainly
correct and the notes are far apart, so anything that goes wrong there is the
engine's fault and worth chasing. That is the real proof, and it needs a guitar.

## Next task, in detail

**The tab format and expected events. Needs no guitar and no audio** — it can be
built and tested anywhere, which makes it the right thing to do away from the
desk.

The job: a plain text or JSON tab file in, a list of Expected Events out (see
[CONTRACTS.md](CONTRACTS.md)). Concretely that means deciding a small format
that carries tuning, tempo, and a sequence of string/fret/timing entries;
parsing it; converting string+fret+tuning into a frequency; and turning positions
in the bar into times in seconds. Tests are pure data in, data out.

Two decisions already made and worth honouring: tabs are **data files with a
version field**, never hardcoded, so creators can author them later; and all
grading settings live in **one settings object**, so a shareable difficulty
preset is just that object serialised.

Worth a look first: this is well-trodden ground. Guitar Pro's format, MusicXML,
and existing ASCII-tab parsers all exist, and the score-informed transcription
literature has conventions for representing expected notes.

## Then, in order

Ordered so that something playable arrives early, and so the hardest problem
(hearing several strings at once) is needed as late as possible. See
[VISION.md](VISION.md) for where this is heading.

1. **Tab format and expected events** — a plain, versioned data file in,
   Expected Events out. Data from day one, so creators can author tabs later.
2. **Alignment** — compare observed against expected; matched, missing, extra.
   Knowing the expected notes should also *improve* detection, since verifying
   "was 392 Hz sounding?" is far easier than working it out from scratch.
3. **Easy-mode play-along** — a scrolling note lane that lights notes green as
   they are hit, with no penalties. Only needs one-note-at-a-time detection, so
   it is reachable now, and it is the first version that is actually fun.
4. **Timing and pitch grading** — the yellow state: right note, wrong moment or
   slightly off pitch.
5. **Feedback engine** — post-run top-3 issues with explanations, then the
   option tree and drills.
6. **Hard mode** — needs polyphonic detection. Deliberately last.

## Decisions

**Python, not a JavaScript monorepo.** The audio libraries live in Python, the
working detector is already Python, and a 12-package monorepo is weeks of build
configuration before a single note gets detected. Revisit only if this needs a
real user interface, and even then the engine can stay as it is.

**Flat structure over package boundaries.** Modularity here means one job per
file and plain data between them — not many packages. Small enough to hold in
your head, easy to swap a piece out.

**Record to a file, then analyse offline.** Live debugging by ear was slow and
misleading. Every hard bug so far was solved by capturing a WAV and studying it.
Keep the reference recording pinned and test against it.

**Contracts get written before the code that fills them.** Cheap to change now,
expensive once three modules depend on them.

## It works (2026-08-09)

Three consecutive passes of bar 2 at 60bpm, on the real guitar, logged:

| played | green | amber | red |
| --- | --- | --- | --- |
| one fret hammered for every note | 1 | 4 | 7 |
| every note a semitone sharp | 0 | 1 | 11 |
| played correctly | **12** | 0 | 0 |

Correct notes scored 46 to 538. Wrong notes scored 0 to 7. **No overlap** - the
threshold could sit anywhere between 10 and 40 and behave identically, which
means this is separation rather than tuning.

The single green in the hammered pass is correct: bar 2 genuinely contains that
note. The four ambers are the open B string and the low E ringing in sympathy -
real sound, honestly labelled as present-but-uncertain rather than credited.

The semitone test passing is worth noting, because it was called physics-limited
earlier. It is - at 100bpm. At 60 the analysis window grows from 180ms to 341ms
and a semitone becomes cleanly resolvable, which is exactly why the tempo
control is a detection setting and not just a convenience.

## Two bars, not one (2026-08-09)

The lane now demands more confidence than the report does. `verify.PRESENT`
(2.0) only asks whether a pitch is audible; `play.CONFIDENT` (20.0) decides
whether the lane calls it green. Between them the note shows amber - heard, but
not confidently the note the tab asked for.

The numbers come from real logged practice rather than synthetics. Notes
actually played score 25 and up, usually well over 100. A string ringing in
sympathy with something else scores around 10. Re-scoring nine logged passes
under the two bars left honest playing untouched (12, 11, 11, 12 of 12) and cut
false greens roughly in half, with most of the rest becoming amber.

The asymmetry is deliberate and worth keeping: a missed note is visible and you
can argue with it, while a false green quietly teaches you that a mistake was
fine.

## The harmonic impostor (2026-08-09)

Found by playing bar 2 and then hammering the 1st string's 7th fret for every
note: several notes on *other strings* came back green.

That fret is B4, which sits exactly on B3's second harmonic and E3's third. The
check was scoring a note by its harmonic comb, and one note can feed another's
comb entirely. Measured, an impostor read 19.6 where the real note reads
similar - indistinguishable by that method.

What separates them cleanly is the note's **own fundamental**: 30-50 when
genuinely played, about 1.0 when another note is merely sitting on its
harmonics. The reading is now weighted by that, squared. A fixed threshold does
not work here, because the search looks at a dozen moments and noise clears any
single bar at one of them - but it cannot fake a missing fundamental twice over.

Two details that matter:

- **The requirement scales with pitch.** A guitar's low strings really do put
  little energy in their own fundamental (a low E measured 22 there against 90
  at its second harmonic), so demanding equal evidence from them rejects honest
  playing. Full strictness applies above 200 Hz, which is where impostors live
  anyway - a note must be fairly high to sit on another's harmonics.
- **It is a genuine trade, not a free win.** Hammering one fret went from 5
  wrong greens out of 12 to 2, and the real riff went from 29 confirmed notes
  out of 36 to 25. False greens were judged the worse failure: a missed note is
  visible and arguable, a false green quietly teaches you that a mistake was
  fine.

## Practice mode: loop a section (2026-08-07)

`play.py --bars 2-3 --tempo 60` takes those bars out of the tab, rebases them to
start at zero, and loops them with a count-in between passes. Each pass is
scored, the best is kept, and once a note has been missed on two passes it is
named:

    -- pass 3: 9 of 12.  sticking point: G4 on string 2 fret 8,
       beat 4.7 - missed 2 of 3 passes --

That last line is the point of the whole feature, and the reason looping beats
playing a piece top to bottom. One missed note is a slip. The same note going
wrong pass after pass is a fingering problem with a location, and it is
invisible when every note is only ever attempted once.

Tempo is adjustable live with the arrow keys, which also changes how long the
tool listens per note - slower means more certain, so the tempo control is a
detection setting as much as a practice one.

## Validated by playing it (2026-08-07)

The live lane was tested the only way that counts — by playing the riff
correctly, then playing it wrong on purpose:

- **Played right:** the notes register.
- **Spammed a wrong note throughout:** nothing lights green.
- **Fluffed the last few notes deliberately:** most are marked red.

Some wrong notes still pass, and they are always the neighbouring-fret case.
That is the resolution limit described below, not a bug to hunt: at any given
window two adjacent frets partly overlap in frequency, and the only cure is
listening longer, which costs latency. Running at a slower tempo widens the
window automatically and visibly reduces it.

The interface earned its keep too. The timing ball hops from note to note and
lands on each as it reaches the line, with a dotted arc showing which string is
next - far more readable than a static bar the player has to match unaided.
Notes are drawn as long as they are held, each string has its own colour, and
missed notes are red by default now that the detector has been shown to
deserve that trust.

## Where the live lane actually stands (2026-08-07)

Measured against real recordings rather than simulation, replaying `play.py`'s
own judging logic over `fixtures/recording.wav` (the riff played correctly) and
`fixtures/hammering.wav` (one string hit over and over, nothing from the tab):

| | correct riff | wrong playing |
| --- | --- | --- |
| judged at the written times | 14/36 | 2/36 |
| following the player's timing | **26/36** | 3/36 |

Three separate faults were found by playing it, and none of them showed up in
synthetic tests:

1. **Any string lit the lane green.** The check only asked whether the expected
   frequency was present, and a loud string splashes energy everywhere. It now
   has to explain the sound better than every wrong note within an octave.
2. **The rival list was too narrow, then too wide.** It first stopped at seven
   semitones, missing the ten-semitone mistake actually being made; widening it
   then let the guitar's 52 Hz artifact "win" against its own low E. Rivals are
   now every playable wrong note, and only playable ones.
3. **The live lane ignored tempo drift.** Every note was judged at its written
   moment, so from the second bar on it was listening in the wrong place. It now
   searches a little either side and follows where the player actually is.

Remaining and understood: a note about 1.3 semitones off can still confirm,
because at a 100ms window each frequency bin is 9.8 Hz wide and the two notes
blur. Longer windows fix it and cost latency. This is the physics described
under "verdicts land 85-204ms after each note", not an implementation gap.

## The note lane exists, as replay

`replay.py` scrolls the tab past a playhead in time with the recording, colouring
each note by what was heard: green for confirmed, amber for faint, red for
absent. It is a *review* tool, not a live one — the whole take is analysed
before playback starts, which takes about a fifth of a second.

That ordering is deliberate. Analysis runs 250x faster than real time, so
reviewing a take has no latency problem at all, while a live lane has a real
one: telling a note from its neighbour needs 204ms of audio on the low E and
51ms on the high E. Physics, not implementation. The live version will need to
flash on the attack (detectable in milliseconds) and settle the pitch verdict
shortly after — the same trick rhythm games already use.

Render a frame headlessly with `--shot 3.4 out.png`, which is how the layout
was checked without a display.

## Six of six, on real audio

`analyse.py` confirms every note of `tabs/open-strings.alphatex` from a real
recording, and `test_verify.py` locks that in. The last wall was the low E, and
the fix was to change what the measurement compares against.

**Judge each harmonic against the noise beside it, not against other pitches.**
The old method scored a note by comparing its harmonic series against pitches a
few semitones away — which quietly fails on low strings, because A2 sits five
semitones above E2 and A2's third harmonic *is* E2's fourth. The yardstick rose
with the thing being measured. Now each harmonic is compared with the spectrum
immediately either side of it, where only noise lives, so nothing musical is
used as a reference and harmonic collisions cannot corrupt the baseline.

The low E went from 1.6 (below the threshold of 2.0, unconfirmable at any
search width) to 2.5. Every other string improved too: A2 8.1 to 12.6, E4 15.0
to 17.5.

### Why that string was hard, for the record

Not a tuning problem, not mains hum, not monitoring feedback, and not tremolo
springs — all four were tested and ruled out, in that order. Three things stack
against it:

1. **Its fundamental is naturally weak.** Measured on this guitar: 22 at 82 Hz,
   but 90 at the second harmonic and 69 at the fourth. The note is unmistakably
   there; the frequency it is named after is the quietest part of it.
2. **There is a near-pure tone around 52 Hz**, several times stronger than that
   fundamental, present in every recording since the first session and only
   when low notes are played. Damping the tremolo springs with a cloth changed
   it by 9%, so the springs are not it. It sits below every note a guitar can
   play, so `FLOOR_HZ` now excludes that region from measurement.
3. **The reference neighbourhood shares harmonics with the note.** Presence is
   scored by comparing a note's harmonic series against pitches a few semitones
   away. For a low note those neighbours overlap it badly — A2 is five
   semitones above E2 and its third harmonic *is* E2's fourth — so the baseline
   rises with the note it is supposed to measure against.

Point 3 is the real ceiling, and no threshold tuning fixes it. The proper answer
is to stop scoring against neighbouring pitches and instead model what the tab
says *should* be sounding, subtract that, and ask what the residual contains —
which is how score-informed transcription actually works. That is a real piece
of work and worth doing deliberately.

Practical consequence today: verification is reliable from the A string upward,
which covers most playing. Treat a low-E result as unconfirmed rather than
wrong.

## The sixth string was never the software's fault

The open-strings take would not confirm its low E. It turned out the string was
sounding at about **50 Hz, roughly eight semitones below E2** — its harmonics
sit at 50, 101, 152, 202, which is exactly the content that had been reading as
a phantom "D3". The other five strings measured close to correct. The noise
floor before the first note was 0.00009 with no mains hum, so interference was
ruled out too.

Two things came out of chasing it:

- **`noisecheck.py`** records a few seconds of silence and reports the noise
  floor, the strongest low frequencies, and whether the hum is a 50 Hz or 60 Hz
  family — the detector's notch filter assumes 60 Hz, and would be filtering the
  wrong frequencies on a European supply.
- **The pitch floor is now a parameter.** It stays at 60 Hz by default, because
  lowering it globally makes the open D read an octave down a third of the time
  (a regression test caught that immediately). Callers who know the tuning is
  lower pass `min_hz`: `tuner.py 40` reads drop tunings, seven-strings, and
  slack strings.

## Verification beats detection on real audio (2026-08-05)

`guitar/verify.py` asks the opposite question from `events.py`: not "what was
played?" but "was *this* note sounding, around here?" On the real open-strings
take it confirms 5 of 6, **including the A string that onset detection could not
find at all** — softly picked over a still-ringing low E, almost no new energy
to detect, but 7.4x its surroundings when asked about directly.

It also answers the question the project exists for, `verify.strays()`: which of
the other strings are ringing that shouldn't be. Two rules keep that honest —
a string the tab asked for recently is *sustaining* rather than straying, and a
stray must be audible next to the real note, not merely detectable.

**And it declines to answer when it cannot know.** A ringing low E produces
247 Hz and 330 Hz as its own third and fourth harmonics, which are exactly the
open B and open high E. While the low E rings, no measurement can say whether
those strings are also sounding, so they are skipped rather than guessed at.
This is the harmonic-collision lesson, which had to be learnt twice.

Onset detection is still worth keeping for what it is good at — finding notes
without a tab, and timing — but for grading against a tab, verification is the
better instrument.

## The first honest end-to-end run (2026-08-05)

Six open strings, a tab that is certainly correct, notes four seconds apart.
Result: **4 of 6**, up from 2 of 6 before the octave fix. Two distinct causes
remain, both diagnosed.

**1. The level-rise rule eats genuine notes.** The A string was picked at 4.91s
with strong spectral flux — twice the local bar — but rejected because the low E
was still ringing at almost the same level, so the total did not rise. The rule
that kills phantom notes also kills any note played while a previous one sustains,
which on a guitar is most notes.

The fix worth trying: judge the rise **in the region where new energy appeared**,
not overall — a new string adds energy in its own band even when the total falls.
The cheapest version of that idea is a pitch-change test: shimmer inside a
decaying note keeps the same fundamental, a new string does not. That same test
is what legato detection needs anyway.

**2. Alignment assumes a constant offset.** The player started 1.9s in, then
drifted between 3.0s and 4.0s between notes against a tab asking for exactly 4.0.
No single offset fits, so the best available fit dropped the first note. Real
score-following allows the tempo to stretch as well as shift; ours does not yet.

## Fixed: phantom notes down a decaying string

Onset detection used to invent notes. On a take of ten deliberate plucks it
reported **56**. Every real note spawned a train of quieter and quieter
detections down its own decay — the shimmer of harmonics fading at different
rates looks exactly like new spectral content arriving.

The rule that fixed it: **a pick makes the sound louder, and a note fading away
cannot.** A candidate now has to show a rise in overall level across it, not
just a spike in spectral flux. Ten plucks now read as ten notes, with no
phantoms, and the synthetic test is unaffected.

This was only findable on real audio. Synthetic notes decay far too politely to
produce the bug, so the fake guitar had been quietly certifying a broken
detector. `calibrate.py` produces the real labelled takes; `test_events.py` now
checks against the saved one automatically.

### Harvesting labels from ordinary play, later

Once tabs exist, every well-played take is labelled real audio for free — the
tab says what was played and when. Two rules make that data trustworthy rather
than circular:

1. **Anchor labels to the tab, never to the detector.** Keeping only the takes
   the current detector agrees with teaches it to be more of what it already is.
   The windows where a note was expected and nothing was found are the most
   valuable examples in the set, and a detector-anchored pipeline throws exactly
   those away.
2. **Keep the gaps.** Stretches where the tab says nothing should start are
   labelled negatives, and they are precisely where the current bug lives.

To make this possible, store each take's raw audio next to its alignment result
and the detector version that produced it. Cheap now, impossible to reconstruct
later.

## Known quirks (hard-won, do not relearn)

- **The Scarlett must be opened with `channels=2`.** Asking this driver for one
  channel returns a corrupted stream — every other sample is zero — which makes
  the spectrum mirror itself and produces nonsense readings like "F#10 at 23900
  Hz". Take the stereo pair, slice channel 0. This cost an entire evening.
- **Use the venv Python**, `venv\Scripts\python.exe`. The machine has several
  Python installations and the plain `python` command is unreliable here.
- **REAPER and this tool fight over the interface.** Run one at a time.
- Confidence below ~0.35 usually means pick attack or two strings ringing —
  currently suppressed, but that suppressed data is a signal worth using later.
