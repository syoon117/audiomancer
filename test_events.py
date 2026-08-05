"""Regression test for note detection, against ground truth we control.

Run after ANY change to guitar/events.py or guitar/pitch.py:
    venv\\Scripts\\python.exe test_events.py

Real recordings can't test this properly - we don't know exactly when each
note was struck, so there is nothing to check against. So this builds a
synthetic take instead: notes placed at exact times, at exact pitches. If the
detector says something different, the detector is wrong, with no argument
about what was played.

This is what caught the worst bug in this module: an early version reported
88 separate notes for a recording containing three plucks, because it mistook
the wobble inside one ringing string for new notes.
"""

import json
import sys
import wave
from pathlib import Path

import numpy as np

from guitar import events

RATE = 48000
TIMING_TOLERANCE = 0.05  # seconds an onset may be out by and still count

# (time in seconds, frequency, note name)
SCORE = [
    # separated notes, ringing freely - the easy case
    (0.50, 82.41, "E2"),
    (1.60, 110.00, "A2"),
    (2.70, 146.83, "D3"),
    (3.80, 196.00, "G3"),
    (4.60, 246.94, "B3"),
    # a fast run at riff speed: triplets at 100bpm, and the hard case, because
    # each note starts while the previous ones are still sounding
    (5.40, 329.63, "E4"),
    (5.58, 392.00, "G4"),
    (5.76, 493.88, "B4"),
    (5.94, 392.00, "G4"),
    (6.12, 329.63, "E4"),
    (6.30, 261.63, "C4"),
]
SUSTAINED = SCORE[:5]
FAST_RUN = SCORE[5:]
LENGTH = 8.0


def pluck(freq, samples, rate=RATE):
    """A crude but plausible plucked string: decaying harmonics plus pick noise."""
    t = np.arange(samples) / rate
    out = np.zeros(samples)
    for harmonic in range(1, 8):
        if freq * harmonic > rate / 2:
            break
        decay = np.exp(-t * (1.2 + 0.35 * harmonic))  # high harmonics die first
        out += (1.0 / harmonic) * np.sin(2 * np.pi * freq * harmonic * t) * decay
    attack = np.random.default_rng(0).normal(0, 1, samples) * np.exp(-t * 180)
    return 0.25 * (out + 0.4 * attack)


def build_take():
    audio = np.zeros(int(LENGTH * RATE))
    for start, freq, _ in SCORE:
        begin = int(start * RATE)
        audio[begin:] += pluck(freq, len(audio) - begin)
    audio += np.random.default_rng(1).normal(0, 0.0004, len(audio))
    return np.clip(audio, -1, 1)


def match(found, expected_time):
    near = [e for e in found if abs(e.start - expected_time) <= TIMING_TOLERANCE]
    return min(near, key=lambda e: abs(e.start - expected_time)) if near else None


def semitones_apart(note_a, note_b):
    """How many semitones lie between two note names, or None if unparseable."""
    order = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}
    def midi(name):
        if not name:
            return None
        octave = int(name[-1])
        return order[name[:-1]] + 12 * (octave + 1)
    first, second = midi(note_a), midi(note_b)
    return None if first is None or second is None else abs(first - second)


def check_real_recording():
    """Score the detector against calibrate.py's take, if one has been made.

    Returns (detected, expected) or None when there is no calibration recording.
    """
    labels = Path(__file__).parent / "fixtures" / "calibration.json"
    if not labels.exists():
        return None
    info = json.loads(labels.read_text(encoding="utf-8"))
    wav = labels.parent / info["file"]
    if not wav.exists():
        return None
    with wave.open(str(wav)) as f:
        rate = f.getframerate()
        raw = f.readframes(f.getnframes())
    take = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767
    return len(events.extract(take, rate)), info["expected_notes"]


def main():
    audio = build_take()
    found = events.extract(audio, RATE)
    print(f"{len(found)} events detected, {len(SCORE)} notes played\n")

    failures = []

    def check(label, condition, detail):
        print(f"  [{'PASS' if condition else 'FAIL'}] {label}: {detail}")
        if not condition:
            failures.append(label)

    matched = [(expected, match(found, expected[0])) for expected in SCORE]
    hits = [pair for pair in matched if pair[1] is not None]
    check("every note is found", len(hits) == len(SCORE), f"{len(hits)}/{len(SCORE)} matched")

    extras = len(found) - len(hits)
    check("no phantom notes", extras == 0, f"{extras} unexplained events")

    # Separated notes must be named exactly right - this is the core case and
    # there is no excuse for getting it wrong.
    named = [
        pair for pair in matched
        if pair[0] in SUSTAINED and pair[1] and pair[1].note == pair[0][2]
    ]
    check(
        "separated notes are named correctly",
        len(named) == len(SUSTAINED),
        f"{len(named)}/{len(SUSTAINED)} correct",
    )

    # The fast run is the known weak spot: overlapping notes confuse a detector
    # that can only hear one pitch at a time. The bar is deliberately low, and
    # it is here to catch a REGRESSION, not to certify that this works well.
    # See docs/CONTRACTS.md, "polyphony".
    def within_a_semitone(pair):
        if pair[0] not in FAST_RUN or pair[1] is None:
            return False
        gap = semitones_apart(pair[1].note, pair[0][2])
        # Explicit None check: a gap of 0 is a perfect hit, and `gap or 99`
        # would quietly turn that into a failure, because 0 is falsy.
        return gap is not None and gap <= 1

    close = [pair for pair in matched if within_a_semitone(pair)]
    check(
        "fast-run notes land within a semitone",
        len(close) >= 4,
        f"{len(close)}/{len(FAST_RUN)} within one semitone (known weak spot)",
    )

    timing = [abs(pair[1].start - pair[0][0]) for pair in hits]
    worst = max(timing) if timing else 99
    check("onset timing is accurate", worst <= TIMING_TOLERANCE, f"worst {worst * 1000:.0f}ms")

    # Real audio, where the count is known because it was played to order.
    # Synthetic notes decay far too politely to expose the phantom-note bug -
    # only a real string's uneven fade does that, so this check matters.
    real = check_real_recording()
    if real is not None:
        count, expected_count = real
        check(
            "real recording: note count is right",
            abs(count - expected_count) <= 1,
            f"{count} detected, {expected_count} played",
        )

    print()
    if failures:
        print(f"FAILED: {len(failures)} check(s) - {', '.join(failures)}")
        return 1
    print("PASSED: note detection behaves as expected.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
