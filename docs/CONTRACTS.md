# Contracts

The shapes of data that pass between modules. **This is the most important file
in the project.**

A module can be rewritten, replaced, or thrown away entirely without breaking
anything else — as long as it still takes in and hands back the shapes below.
That is what "modular" means here. Change a shape on this page and you have
changed a contract: expect other modules to need updating, and say so out loud.

---

## Built and in use

### Audio block
What the sound card hands us.

- a numpy array of floats, one channel, values between -1.0 and +1.0
- always paired with `rate`, the samples per second (48000 on the Scarlett)
- `guitar/audio.py` produces these; everything downstream consumes them

### Pitch
What the detector says about one block of audio.

```python
Pitch(hz=110.24, confidence=0.72)
```

- `hz` — the frequency, or `0.0` if no pitch was found
- `confidence` — 0.0 to 1.0, how cleanly the wave repeated. Roughly 0.5+ is a
  ringing note. Low values mean pick attack, mush, or more than one string.
- produced by `guitar/pitch.py`

### Note
A human-readable name for a frequency.

```python
("A2", 8)   # note name, cents sharp(+) or flat(-)
```

- produced by `guitar/notes.py`

### Event
One note the player actually played. **This is the seam the whole product hangs
off.** Everything downstream — alignment, mistake classification, feedback —
depends only on this, never on how the audio was analysed, so the detector
underneath can be replaced freely.

```python
Event(
    start=5.76,        # seconds from the start of the take
    duration=0.18,     # seconds until it decayed
    hz=338.9,
    note="E4",         # None when a strike was heard but no pitch was clear
    cents=48,          # None likewise
    loudness=0.074,    # how hard it was hit
    confidence=0.61,   # 0-1, how clean the pitch reading was
)
```

- produced by `guitar/events.py`
- a strike with `note=None` is real information, not a failure: it usually means
  a muted or dead note, which is itself a mistake worth reporting

---

## Proposed, not built yet

Written down early **on purpose**: agreeing on the shape before writing the code
is what stops a rewrite later. Nothing depends on these yet, so they are cheap
to change today and expensive to change once three modules read them.

### Expected event
One note the tab says *should* be played. Built — produced by `guitar/tab.py`.

```python
ExpectedEvent(
    start=0.6,        # seconds, worked out from tempo and position in the tab
    duration=0.3,
    string=1,         # 1 is the thinnest string, 6 the thickest
    fret=7,
    midi=71,
    hz=493.88,
    note="B4",
)
```

Tabs are read from a documented subset of **alphaTex** (the text format from
alphaTab) rather than a format of our own — see `guitar/tab.py` for exactly
which parts are supported. Notes are `fret.string`, lengths are `:8`, metadata
is `\tempo` and `\tuning`. Example tabs live in `tabs/`.

Not supported yet, and rejected with a clear message rather than misread:
triplets, dotted notes, repeats, and technique markers. **Triplets are the first
gap to close** — the riff we test against is written in them.

### Issue
One thing worth telling the player, produced by `guitar/feedback.py` from an
alignment result. Ranked worst-first; `kind` is the stable label a drill lookup
will key off later.

```python
Issue(
    kind="dead_notes",       # dead_notes, wrong_note, timing_uneven, rushing,
                             # dragging, unwanted_ringing, extra, missing
    count=3,
    priority=9.0,            # higher means work on it sooner
    headline="3 notes didn't ring out",
    detail="The string was struck but no clear pitch came through...",
    where=[1.2, 3.4, 5.6],   # seconds into the take
)
```

`feedback.what_first(issues)` returns the one to start with and the reason —
which is not always the biggest, because something that makes the rest easier
to hear comes first.

### Drill step
What to play right now to fix one note, produced by `guitar/drill.py`. A `Coach`
is fed one `True`/`False` per pass — clean or not — and answers with a `Step`.
It touches no audio and no screen, which is what makes the teaching decisions
testable at a desk.

```python
Step(
    shape="wide",       # wide | transition | arrival, widest first
    tempo=36.0,         # 60% of the tempo it fell apart at, then a 15% ladder
    needed=3,           # clean repetitions in a row, not a percentage
    headline="into it, through it, out of it",
    why="three notes keeps the exit in - that is usually where it breaks",
)
```

`coach.music()` returns `(chart, position of the target within it)` — an
ordinary `Tab`, so everything downstream (`at_tempo`, the lane, `verify`) treats
a drill exactly like a piece of music. `coach.result(clean, overridden=False)`
advances the ladder and returns one line to show the player.

Two rules that come from the detector rather than from music, and must survive
any rewrite: the tempo ladder stops at `HONEST_CEILING` because the verdicts get
unreliable above it, and `overridden=True` — the player saying *"I played that
right"* — counts as clean and is recorded, because our own misses must never
become an accusation the player cannot argue with.

### Alignment result
The comparison of the two lists above.

```python
{
  "matched": [(expected, observed, timing_error_seconds), ...],
  "missing": [expected, ...],   # in the tab, never played
  "extra":   [observed, ...],   # played, not in the tab  <- the ringing strings
}
```

---

## Known hard problem: polyphony

The detector finds the single strongest pitch in a block. It cannot report "A2
and also a quiet G3."

This was expected to matter only for the headline feature — *catch the string I
didn't mean to hit*. **It turned out to matter much earlier than that**, and
that discovery reshaped the plan.

In any fast passage, a note starts while the previous notes are still ringing,
so the audio is already polyphonic. Plain autocorrelation then locks onto the
shared period of the whole mixture and confidently reports a bass note nobody
played. Measured on a synthetic run at riff speed, it named 1 of 6 notes
correctly while reporting high confidence.

The current mitigation (`pitch.detect_new`) subtracts the spectrum from just
before the pick, leaving mostly the new note's energy, then uses
autocorrelation to pin the exact frequency. That took the same run to 5 of 6
within a semitone, and cut clearly-wrong readings on a real riff recording from
31% to 11%. It is a mitigation, not a solution.

What actually makes this tractable is unchanged, and now looks more important:
**we know what was supposed to be played.** Verifying a hypothesis ("was there
energy at 392 Hz just now?") is far easier than transcribing blind. Build the
expected-event side before attempting real polyphonic detection.

Practical consequence for grading: the detector currently **misses notes rather
than inventing them** (roughly 3 notes/sec found where a riff had about 5).
Easy mode, which only rewards correct hits, is unaffected by that. Any mode
that penalises "missed" notes would punish players for the detector's gaps, so
don't build one until this improves.

### Measured: verification works where transcription doesn't

Tested on synthetic audio with known ground truth (2026-08-04):

| Question | Result |
| --- | --- |
| Catch an unintended ringing string, checking only the pitches the other strings could produce | Absent string scores 1.0; a string ringing at **5% of the intended note's volume** scores 265. Caught at every level tested. |
| Identify the right fret against its immediate neighbours, separated notes | 7 of 8, true note beating the best wrong answer by a median of 46x |
| Same, during a fast run | 6 of 8, median 19x |

So the plan holds, and with more headroom than expected: **don't transcribe,
verify.** Asking "did 392 Hz start just now?" against a short list of
candidates the tab makes obvious is a different and far easier problem than
asking "what notes are these?"

Two things this measurement taught, both worth not relearning:

- **Measure fundamentals, not harmonic stacks.** The first version of this test
  summed several harmonics and reported an accidental B3 with no B3 present:
  notes a perfect fourth or fifth apart share harmonics, so a ringing E4 lit up
  the test for a silent B3. Two notes share a fundamental only if they are the
  same note.
- **Repeated notes are the weak case.** This works by spotting energy that
  *appeared*, so re-picking a string that is still ringing produces little new
  evidence — that is where both failures above came from. Onset detection is
  the answer there: we know a pick happened, so confirm the pitch by ruling the
  other candidates out rather than expecting a fresh burst.
