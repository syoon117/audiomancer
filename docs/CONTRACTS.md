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
