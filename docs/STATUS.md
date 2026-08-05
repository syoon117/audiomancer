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

## Next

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

## Known issues

**Onset detection still over-reports on real audio.** The synthetic test passes
cleanly (11 notes found, none invented), but on `fixtures/guitar_test.wav` —
three deliberate plucks — the finished detector reports **24 onsets**, three of
them inside a two-second stretch where a single string is just ringing. It was
88 before the fix, so this is much better and not finished.

The cause is that a real decaying string shimmers far more than the synthetic
model of one: its harmonics fade at different rates, which produces genuine
bursts of new spectral content with no pick involved. The synthetic take is too
clean to expose this, which is a good argument for keeping both kinds of test.

Worth trying next, roughly in order of promise: require a candidate to also
show a rise in overall level, not only in spectral flux; compare against a
decaying "guard" curve after each accepted onset rather than a flat window; or
require the new energy to be spread across many frequency bands at once, since
a pick is broadband while a shimmer is narrow.

Any of those needs **labelled real audio** to tune against, which `calibrate.py`
produces: a take of a known number of separate notes, so extra detections are
countable and the ringing gaps are known-empty.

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
