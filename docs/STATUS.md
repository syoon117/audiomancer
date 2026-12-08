# Status

Where the project actually is. Update this when something lands, so a new
session — or you, in three weeks — can pick up without re-reading everything.

Last updated: 2026-12-07

---

## Published (2026-12-07)

The repo went public on GitHub. Two things were held back on purpose:

- **The Somniomancer tab.** It is the cover guitarist's transcription, which
  they give away free - theirs to hand out, not ours to republish - so the file
  stays on the practice machine (gitignored) and was removed from every commit
  in the published history. Showing a bar of it in the demo is fine by Sam. `tabs/demo-arpeggios.alphatex` is an
  original stand-in with the same shape — three bars of triplets at 100bpm, with
  B3, E3 and one B4 in bar 2 — so the tests run fully on a fresh clone.
- **The author email.** Commits now carry the GitHub no-reply address.

**Untested with a guitar:** the last change before the pause, *"Let the tab tell
us when a string is already ringing"* (the G4 re-struck on string 2 in bar 2).
Its launch crashed with exit code 4 and the log was lost. It runs cleanly in the
headless harness; the first real session will say whether it works.

## Open: the offline bar

The new demo riff caught something the old riff could not. The **offline**
checker (`verify.confirm`, behind `analyse.py` and `replay.py`) still calls a
note played at `PRESENT` = 2.0. Hammer B4 over bar 2 of the demo riff and B3 and
E3 — whose harmonic series B4 sits on — read as present right after it: 3 of 12
confirmed where 1 is right. `test_verify.py` keeps that check visible as
`[KNOWN]` rather than deleting it.

**The live lane is not affected.** It needs `RIGHT` = 8.0 *and* a rise in the
note's own fundamental, and on real hammering (`fixtures/b4hammer.wav`) no
untouched note ever passed 4.3.

Two fixes were tried and both made things worse, recorded so nobody repeats them:

- *Require the live lane's rise offline too.* The test's synthetic pick has a
  broadband click, which raises every fundamental for a few milliseconds and
  lets impostors pass anyway. Worse, measured at the moment a note reads
  clearest, honest notes fail — that moment is after the pick, so the "before"
  side contains the attack. Real open strings went from 6 of 6 to 2 of 6.
- *Blame the test's pile-up.* The synthetic added each new pick on top of the
  last (twelve B4s ringing by the end of the bar). Making it re-pick one string
  instead changed nothing: still 3 of 12.

The likely real fix is to give the offline path the live lane's judgement
outright — one judge, called from both places — rather than bolting pieces of it
on. That is also what an honest replay demo needs.

## One judge (2026-12-07)

Done: `guitar/judge.py` holds the verdict — right, wrong or unsure, with a
reason — and both `play.py` and `replay.py` call it, so a take watched back is
judged exactly as it was while being played. The thresholds and their evidence
moved there too. `test_judge.py` covers each case that was once wrong on a real
guitar, and the lane now prints a short reason under any note that wasn't right
("heard D4", "ringing", "missed").

That narrows the open issue above: **only `analyse.py`'s written report** (and
the alignment step inside `find_offset`) still uses `verify.confirm` and its 2.0
bar.

**A synthetic finding that did not hold on real audio.** A perfectly pure
synthetic B4 hammered over bar 2 let E3 and B3 through the shared judge — pure
harmonics feed a neighbour's overtones far harder than a string does. On the
real hammering take, laid over the bar at six different points, nothing that
wasn't played ever came out right and the strongest untouched note read 3.7
against a bar of 8. The test uses the real recording.

**Why the existing recordings can't make the demo.** Judged by the shared judge,
the real open-strings take scores 0 of 6 — and that is the take's doing, not the
judge's. It was played freely: picks landed 2.95, 3.5, 3.85, 4.0 and 3.12 s
apart against a tab asking for exactly 4.0, and the live rules assume you are
following the scrolling notes. Every recording in `fixtures/` was captured for
testing the detector, none played along with the lane. Loosening the rules to
make one of them look right would make the demo a fake. Freely played takes are
what `analyse.py` is for; an honest demo needs one take played along with the
lane.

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

## Next, in order

Items 1–5 of the original plan are done: tab format, alignment, the play-along
lane, pitch and timing grading, and the feedback engine with drills. What is
left is mostly the difference between *a thing that works on this desk* and *a
thing someone else could use*.

1. **Somebody else's rig.** `audio.find_input_device()` looks for a Focusrite by
   name. Anyone without one is stuck before the first note. Needs a setup flow:
   list the inputs, let them pick, play a note, confirm we heard it, remember
   the answer. The `channels=2` quirk is Scarlett-specific and may not
   generalise — probe rather than assume.
2. **Installation.** Nobody without Python can run this. One `.exe`, or it stays
   a thing only you can use. PyInstaller is the obvious first try.
3. **Getting tabs in.** Everything is hand-written alphaTex today. Guitar Pro
   import (`.gp5`/`.gpx`) or ASCII tab would open the door to actual material.
   The reference riff was transcribed from a PDF by hand, which does not scale.
4. **Several parts at once.** The full song has three guitar tracks; the reader
   rejects multi-track files loudly rather than misreading them.
5. **Drills across songs.** Once enough drill history exists, look for the
   pattern *behind* the pattern — "B to high-E crossings break down above 115" —
   and generate a neutral exercise for it. Needs data first; the log is
   accumulating it now.
6. **Hard mode.** Needs polyphonic detection. Still deliberately last.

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

## Green and red are earned; yellow is the remainder (2026-08-10)

The binary lane lasted one session. It was the right instinct applied to the
wrong layer: the problem was never how many colours there were, it was that all
three came from cutting **one number** into bands. Yellow was not a meaning, it
was a gap — and red was wherever anything that failed a threshold ended up, so
neither could be trusted.

Now both ends have to be argued for:

- **green** — the pitch is there *and* it got louder (`RIGHT` and `RESTRUCK`)
- **red** — earned by evidence: nothing was played at all (below the rig's own
  floor), or another note clearly beat the written one
- **yellow** — the genuine remainder, and it now carries a reason:
  *"ringing, not struck"* or *"can't tell"*

The evidence for red was already being computed and thrown away. `_measure`
scores every wrong note within an octave to work out distinctness, then dropped
which one won. `explain=True` returns it as `(semitones_away, how_far_ahead)`,
kept as an opt-in third value so the other callers are untouched.

**It is not reliable enough to always name the note, and that is gated.** On
`fixtures/hammering.wav` — fifteen seconds of one held D4 — the winner flipped
between D4 and D#4 from moment to moment. So the name only appears when the
search agrees with itself (a 60% plurality across the probes); otherwise the
mark is still red, and it says *"a different note"*. Red we can prove. A
confidently wrong name would cost more than it is worth, which is the lesson
from every wrong diagnosis on this project.

`CLEARLY_WRONG = 2.0` matches the distinctness gate already in `_measure`. It
maps onto real mistakes: a wrong string leaves the written note about sixteen
times behind, a wrong fret only about one and a quarter — so wrong strings get
named and a single fret out falls to yellow, which is honest.

**Validated the same session:** 12 of 12 on correct playing (strengths 40–594),
and the attack test caught two real impostors — B3 reading 107.85, well above
any threshold, rejected on a rise of 0.37 because the open B string was ringing
from the B4 played at beat 1. That is the first proof of the attack fix on real
audio rather than synthetic.

**The margin there is thin.** Honest B3 rose 1.38; the impostor 0.88; the bar is
at 1.25. B4 is B3's second harmonic, so playing B4 first puts energy at B3's
fundamental *before* B3 is played, suppressing the rise of the honest note that
follows. Rise alone is load-bearing and should not stay that way.

## Right or wrong, no third state (2026-08-10, superseded same day)

Sam's call, and it goes back to the idea the project started from: *the tab
already says what right is, so everything else is wrong*. Amber is gone from the
lane.

Amber was not dishonest — "heard, but not certainly the note you were asked
for" was a true statement. It was just not a thing a player can act on. And
removing it exposed something it had been hiding.

`fixtures/b4hammer.wav` is 32 strikes of the high E's 7th fret and nothing else,
judged exactly as the lane judges (search the slack, take the best reading):

| | weakest | median | strongest |
| --- | --- | --- | --- |
| B4, the note actually played | 7.65 | 15.51 | 29.27 |
| six notes never touched (192 readings) | 0 | 0 | 4.26 |

**The old green bar of 20 would have called 26 of those 32 honest strikes
wrong.** Three states meant nobody noticed, because they came out amber and
amber looked like a reasonable thing to be. The yellows Sam was seeing were the
other end of the same problem: untouched notes peak at 4.26 and the amber floor
sat at 2.0, so 13 of 192 poked over it.

`play.RIGHT = 8.0` clears everything untouched in that recording with room, and
sits just above the worst wrong note in the earlier bar-2 validation, which
topped out at 7. Two recordings, both directions.

**Ambiguity resolves to wrong, never to right** — a false green teaches you a
mistake was fine. What makes that safe rather than harsh is `k`: the player
overrules us, it counts, and it is written down. Binary judgement plus an appeal
is a fairer arrangement than a hedge nobody can act on.

Worth remembering: strength is a ratio, so its absolute size varies a lot
between takes — the same note read 2292 in one live pass and a median of 15.5
across this recording. A fixed line is therefore the weakest part of this
design. If it drifts, the fix is to judge each note against the others in its
own pass, the way `verify.strays()` already does with `AUDIBLE`.

## Present is not the same as played (2026-08-09)

The first real drill produced a false green, and chasing it found something
older and more important than the drill.

Sam deliberately played the 3rd string 7th fret (D4) where the drill asked for
E3, and the lane marked it correct at strength 1423. **The wrong note was never
the problem** — synthetic D4 asked about E3 scores 0.00, because the rival
contest rejects it outright. What actually happened: the search window landed on
the *tail of the previous attempt*, where E3 genuinely was still ringing with
nothing to compete against it.

Measured on signals with a known answer:

| signal | strength | rise |
| --- | --- | --- |
| E3 struck on the beat | 6524 | **3.89** |
| E3 left ringing from the last attempt | 7982 | 0.92 |
| the wrong note picked late, window sees only the tail | 7982 | 0.92 |
| open low E ringing, E3 never played | 3496 | 0.92 |

A leftover note scores *higher* than an honest one. `strength` is a ratio, and a
lone decaying note has nothing beside it to be a ratio against.

The last row is the nastier one and it is permanent: the open low E is exactly
an octave below the A string's 7th fret, so E3's entire harmonic series is
contained in E2's. **No spectrum can separate them** — and octaves are excluded
from the rival contest on purpose, or every note would be judged against itself.

Both are settled by the same question, and it is the one that fixed onset
detection: *a pick makes the sound louder; a note fading away cannot*.
`verify.attack_ratio()` compares the note's own frequency against the window
just before it. The rise separates 3.89 from 0.92 with room to spare, so
`RESTRUCK = 1.25` is a wide margin rather than a tuned constant.

Loud, correct, but no louder than a moment ago now reads **"still ringing"** and
shows amber rather than green. That is the honest label: the note is there, you
just did not play it.

**Then the fix had the same bug inside it.** The first version summed the note's
first three harmonics. Sam hammered the 1st string's 7th fret for a whole pass
and nothing else; B3 and E3 both came out green, rises 1.31 to 1.56 — over the
bar. B4 *is* B3's second harmonic and E3's third (494.43 against 493.88, two
cents apart), so "did B3 get louder?" measured at 494 Hz was asking whether the
note actually being struck got louder. It always did.

| asked | across 3 harmonics | fundamental only |
| --- | --- | --- |
| B4 struck, is B3 there? | 77.8 | **0.06** |
| B4 struck, is E3 there? | 68.9 | **0.18** |
| B3 struck, is B3 there? | 104.6 | 100.1 |
| E3 struck, is E3 there? | 101.6 | 92.6 |

So the attack test uses **the fundamental alone**. It is the one frequency a
note above cannot supply — and the separation is wide enough that it is a
structural fix rather than a tuned threshold.

Worth keeping in mind: the fundamental is also the weakest part of a low
string, which is why failing this only ever demotes a note to amber — *heard,
but not certainly by you* — rather than calling it a mistake.

**Still open:** only the live lane asks this. `verify.confirm()`, which
`analyse.py` and `replay.py` use offline, has the same hole. The primitive and
its tests are in place, so wiring it in is small — it was left out of this
change to avoid disturbing the analysis path while the lane was being fixed.

## The drill loop (2026-08-09)

`guitar/drill.py` turns a note that keeps failing into an exercise. Loop a
section; when a note has been missed on two or more passes, the lane offers
`d`; from there a `Coach` decides what to play and when it gets harder.

**Three shapes, widest first.** `wide` is the note before, the problem note and
the note after; `transition` drops the exit note; `arrival` holds the target
long. Start wide, narrow only after two failed rounds, and — the part that is
easy to get wrong — **widen all the way back before raising the tempo**. An
early version widened one step and then started laddering, so a double-narrowed
drill could be "passed" without ever replaying the full shape. Caught by the
headless smoke test, fixed, and now asserted in `test_drill.py`.

Narrowing is an experiment, not a prescription. If the two-note transition comes
out clean and the three-note version does not, the problem is the exit — that is
a measurement. Announcing a cause we never measured (*"your picking hand is
late"*) would be guessing dressed as teaching, and audio alone cannot separate a
fretting problem from a picking one anyway. What it *can* separate is struck-but-
silent from never-struck, which `feedback.py` already does.

**A streak, not a percentage.** Three clean in a row, then the tempo rises 15%.
Seven right out of ten means the failures are still live in your hands.

**Two limits that come from the detector, not from music.**

1. *The ladder stops at `HONEST_CEILING` (85bpm).* The analysis window is a
   fixed length, so faster notes put more of the *next* note inside it. Past
   about 85 we would start failing the player for our reasons. It stops there
   and says so.
2. *`k` — "I played that right".* Our misses are real: a quiet low E especially.
   Gate progress on clean reps with no way out and our blind spot becomes an
   accusation that cannot be argued with. The override counts as clean and is
   written to `history/<tab>-drills.jsonl`, so a tab with many overrides is
   pointing at a detector weakness rather than a player one. That is the loop by
   which the ears get better, and it only exists because the drill lets you
   argue.

Also landed: an in-app picker (tab, bars, tempo) so practising something else no
longer means editing `Practice.bat`; `esc` leaves a drill rather than the
program; and `test_drill.py`, which walks a whole drill through `at_tempo` and
the per-note window sizing — the seam where a shape and a tempo meet the engine.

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
