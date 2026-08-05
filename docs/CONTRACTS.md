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

---

## Proposed, not built yet

Written down early **on purpose**: agreeing on the shape before writing the code
is what stops a rewrite later. Nothing depends on these yet, so they are cheap
to change today and expensive to change once three modules read them.

### Observed event
One note the player actually played. **This is the seam the whole product hangs
off.** Everything downstream — alignment, mistake classification, feedback —
should depend only on this shape, never on how the audio was analysed. Get this
right and the detector underneath can be replaced freely.

```python
{
  "start": 4.91,       # seconds from the start of the take
  "duration": 1.20,    # seconds it rang for
  "hz": 110.24,
  "note": "A2",
  "cents": 8,
  "loudness": 0.043,   # how hard it was hit
  "confidence": 0.72,
}
```

### Expected event
One note the tab says *should* be played, at a given tempo.

```python
{
  "start": 4.90,       # seconds, derived from tempo + position in the tab
  "string": 5,         # 6 = low E, 1 = high E
  "fret": 0,
  "note": "A2",
  "hz": 110.0,
}
```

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

Everything above assumes **one note at a time**. The detector currently finds the
single strongest pitch in a block; it cannot yet report "A2 and also a quiet G3."

That matters, because the whole original idea — *catch the string I didn't mean
to hit* — is by definition about hearing two notes at once. Detecting arbitrary
simultaneous notes is a genuinely hard, research-grade problem.

The thing that makes it tractable: **we know what was supposed to be played.**
Verifying a hypothesis ("was there energy at 110 Hz and nothing else?") is far
easier than transcribing blind. So the tab-aware design isn't just a feature —
it is what turns the hard problem into a solvable one. Build the expected-event
side before attempting polyphonic detection.
