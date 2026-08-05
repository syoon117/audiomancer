"""Regression test for the pitch detector.

Run this after ANY change to guitar/pitch.py:
    venv\\Scripts\\python.exe test_detect.py

It replays fixtures/guitar_test.wav - a real recording of open low E, A and D,
verified against ReaTune in REAPER - and checks the detector still reads it
correctly. If you break something, this tells you instead of your ears.

Green PASS means the change was safe. That is what makes it possible to rip a
piece out and replace it without fear.
"""

import sys
import wave
from pathlib import Path

import numpy as np

from guitar import notes, pitch

FIXTURE = Path(__file__).parent / "fixtures" / "guitar_test.wav"

MIN_VOLUME = 0.004
MIN_CONFIDENCE = 0.35


def read_wav(path):
    with wave.open(str(path)) as f:
        rate = f.getframerate()
        raw = f.readframes(f.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767, rate


def analyse(samples, rate):
    """Run the detector across the whole file. Returns [(seconds, note, cents), ...]."""
    readings = []
    for start in range(0, len(samples) - pitch.DEFAULT_CHUNK, pitch.DEFAULT_CHUNK):
        block = samples[start : start + pitch.DEFAULT_CHUNK]
        if np.sqrt(np.mean(block ** 2)) < MIN_VOLUME:
            continue
        result = pitch.detect(block, rate)
        if result.confidence < MIN_CONFIDENCE:
            continue
        name, cents = notes.freq_to_note(result.hz)
        readings.append((start / rate, name, cents, result.hz))
    return readings


def between(readings, start, end):
    return [r for r in readings if start <= r[0] <= end]


def main():
    if not FIXTURE.exists():
        print(f"FAIL: reference recording missing at {FIXTURE}")
        return 1

    samples, rate = read_wav(FIXTURE)
    readings = analyse(samples, rate)
    print(f"{len(readings)} confident readings from {len(samples) / rate:.1f}s of audio\n")

    failures = []

    def check(label, condition, detail):
        status = "PASS" if condition else "FAIL"
        print(f"  [{status}] {label}: {detail}")
        if not condition:
            failures.append(label)

    # The A string section: should be a solid block of A2, roughly in tune.
    a_section = between(readings, 5.6, 8.7)
    a_hits = [r for r in a_section if r[1] == "A2"]
    share = len(a_hits) / len(a_section) if a_section else 0
    check("open A reads as A2", share >= 0.9, f"{len(a_hits)}/{len(a_section)} readings ({share:.0%})")

    median_cents = float(np.median([r[2] for r in a_hits])) if a_hits else 999
    check("open A is close to in tune", abs(median_cents) <= 30, f"median {median_cents:+.0f} cents")

    # The D string section: mostly D3, with some sympathetic G string ringing
    # mixed in - which is real, and is exactly what the next module must handle.
    d_section = between(readings, 9.6, 11.0)
    d_hits = [r for r in d_section if r[1] == "D3"]
    share = len(d_hits) / len(d_section) if d_section else 0
    check("open D reads as D3", share >= 0.7, f"{len(d_hits)}/{len(d_section)} readings ({share:.0%})")

    # The low E was plucked softly, so one clean reading is the bar.
    e_hits = [r for r in between(readings, 0, 5.5) if r[1] == "E2"]
    check("open low E is detected", len(e_hits) >= 1, f"{len(e_hits)} E2 readings")

    # Nothing should ever be reported outside the range a guitar can produce.
    out_of_range = [r for r in readings if not (pitch.MIN_HZ <= r[3] <= pitch.MAX_HZ)]
    check("all readings are in guitar range", not out_of_range, f"{len(out_of_range)} outliers")

    print()
    if failures:
        print(f"FAILED: {len(failures)} check(s) - {', '.join(failures)}")
        print("The detector changed behaviour. Undo the change, or update this test on purpose.")
        return 1
    print("PASSED: the detector still reads the reference recording correctly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
