"""Regression test for tab-informed verification.

Run after any change to guitar/verify.py:
    venv\\Scripts\\python.exe test_verify.py

Builds synthetic performances of a real tab where the truth is known exactly -
every note played, one skipped, one string caught by accident - and checks the
verdicts. Then repeats the check against the real open-strings recording, where
the note onset detection could not find is the one that matters most.
"""

import sys
import wave
from pathlib import Path

import numpy as np

from guitar import notes, tab, verify

HERE = Path(__file__).parent
RATE = 48000

CHART = tab.load(HERE / "tabs" / "open-strings.alphatex")

failures = []


def check(label, condition, detail=""):
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}{': ' + detail if detail else ''}")
    if not condition:
        failures.append(label)


def pluck(freq, samples, amplitude=1.0, seed=0):
    t = np.arange(samples) / RATE
    out = np.zeros(samples)
    for harmonic in range(1, 8):
        if freq * harmonic > RATE / 2:
            break
        out += (1.0 / harmonic) * np.sin(2 * np.pi * freq * harmonic * t) * np.exp(
            -t * (0.7 + 0.3 * harmonic)
        )
    noise = np.random.default_rng(seed).normal(0, 1, samples) * np.exp(-t * 180)
    return amplitude * 0.25 * (out + 0.3 * noise)


def perform(skip=(), extras=(), offset=0.0, length=28.0):
    audio = np.zeros(int(length * RATE))
    for i, e in enumerate(CHART.events):
        if i in skip:
            continue
        begin = int((e.start + offset) * RATE)
        audio[begin:] += pluck(e.hz, len(audio) - begin, seed=i)
    for j, (when, freq, level) in enumerate(extras):
        begin = int(when * RATE)
        audio[begin:] += pluck(freq, len(audio) - begin, amplitude=level, seed=50 + j)
    return np.clip(audio + np.random.default_rng(3).normal(0, 0.0004, len(audio)), -1, 1)


print("Every note played\n")
audio = perform()
results = verify.confirm(audio, RATE, CHART.events)
check("all six are confirmed", all(r.played for r in results), f"{sum(r.played for r in results)}/6")
check(
    "and confidently, not marginally",
    min(r.strength for r in results) > 2 * verify.PRESENT,
    f"weakest was {min(r.strength for r in results):.1f}, threshold {verify.PRESENT}",
)

print("\nThe fourth note skipped\n")
audio = perform(skip=(3,))
results = verify.confirm(audio, RATE, CHART.events)
missed = [r for r in results if not r.played]
check("exactly one note is reported unplayed", len(missed) == 1, f"{len(missed)}")
check(
    "and it is the right one",
    missed and missed[0].expected.note == CHART.events[3].note,
    f"said {missed[0].expected.note if missed else 'none'}, expected {CHART.events[3].note}",
)
check(
    "the others are still confirmed",
    sum(r.played for r in results) == 5,
    f"{sum(r.played for r in results)}/5",
)

print("\nA late start is worked out\n")
audio = perform(offset=2.5)
found = verify.find_offset(audio, RATE, CHART.events)
check("the offset is found", abs(found - 2.5) < 0.2, f"said {found}s, actually 2.5s")
results = verify.confirm(audio, RATE, CHART.events, offset=found)
check("and then every note verifies", all(r.played for r in results), f"{sum(r.played for r in results)}/6")

print("\nA string caught by accident\n")
# While the G string should be sounding, the open B rings quietly too. Note the
# claim being tested: not "reports nothing on a clean take" - in a take where
# nothing is ever muted, earlier strings really are still ringing - but that it
# can tell the accidental B apart from its absence.
accidental = verify.strays(
    perform(extras=[(CHART.events[3].start + 0.05, 246.94, 0.3)]),
    RATE, CHART.events, CHART.tuning,
)
clean = verify.strays(perform(), RATE, CHART.events, CHART.tuning)
check(
    "the accidental B string is caught",
    any(s.note == "B3" for s in accidental),
    f"{sorted({s.note for s in accidental})}",
)
check(
    "and is not reported when it wasn't played",
    not any(s.note == "B3" for s in clean),
    f"clean take reported {sorted({s.note for s in clean})}",
)

print("\nThe real recording of this tab\n")
wav = HERE / "fixtures" / "open-strings.wav"
if wav.exists():
    with wave.open(str(wav)) as f:
        rate = f.getframerate()
        raw = f.readframes(f.getnframes())
    real = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767

    offset = verify.find_offset(real, rate, CHART.events)
    results = verify.confirm(real, rate, CHART.events, offset=offset)
    heard = sum(r.played for r in results)
    check(
        "all six strings are confirmed on real audio",
        heard == 6,
        f"{heard}/6 - " + ", ".join(f"{r.expected.note} {r.strength:.1f}" for r in results),
    )

    # The A string was invisible to onset detection - softly picked over a
    # ringing low E. The low E was the last to be confirmed, because its
    # fundamental is weak and a 52 Hz artifact sits underneath it. Both are
    # named here so a regression points straight at the cause.
    by_note = {r.expected.note: r for r in results}
    check(
        "including the one onset detection missed entirely",
        by_note["A2"].played,
        f"A2 at strength {by_note['A2'].strength:.1f}",
    )
    check(
        "including the low E, whose fundamental is barely there",
        by_note["E2"].played,
        f"E2 at strength {by_note['E2'].strength:.1f}",
    )
else:
    print("  (skipped - no open-strings.wav recorded yet)")

print()
if failures:
    print(f"FAILED: {len(failures)} check(s) - {', '.join(failures)}")
    sys.exit(1)
print("PASSED: verification behaves as expected.")
