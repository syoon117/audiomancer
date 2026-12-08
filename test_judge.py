"""Does the shared judge give the verdicts the live lane relies on?

Run after any change to guitar/judge.py:
    venv\\Scripts\\python.exe test_judge.py

Synthetic signals with a known answer, judged through the same `audio_at`
interface the live lane and the review view both use. Each case is a verdict
that was once wrong on a real guitar, and is written down in docs/STATUS.md.
"""

import sys
from pathlib import Path

import numpy as np

from guitar import judge, tab, verify

RATE = 44100
HERE = Path(__file__).parent
failures = []


def check(label, condition, detail=""):
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}{': ' + detail if detail else ''}")
    if not condition:
        failures.append(label)


def pluck(freq, seconds, amplitude=0.3, decay=1.5, seed=0):
    """A plucked string: falling harmonics, a short click, then decay."""
    t = np.arange(int(seconds * RATE)) / RATE
    out = sum((1.0 / h) * np.sin(2 * np.pi * freq * h * t + h) for h in range(1, 8) if freq * h < RATE / 2)
    click = np.random.default_rng(seed).normal(0, 1, len(t)) * np.exp(-t * 180)
    return amplitude * (out / np.max(np.abs(out)) + 0.1 * click) * np.exp(-decay * t)


def room(seconds, seed=1):
    return np.random.default_rng(seed).normal(0, 0.0004, int(seconds * RATE))


def replace_from(take, at, freq, amplitude=0.3, seed=0):
    """From `at` on, the string plays only this new pick - a pick stops what was there."""
    start = int(at * RATE)
    n = len(take) - start
    take[start:] = room((n + 1) / RATE, seed=seed + 100)[:n] + pluck(freq, (n + 1) / RATE, amplitude=amplitude, seed=seed)[:n]


def place(take, sound, at):
    start = int(at * RATE)
    end = min(len(take), start + len(sound))
    take[start:end] += sound[: end - start]


def one_note(take, want, at, rings=False, picked=False):
    """Judge `want`, written at `at` seconds, as the lane would."""
    chart = tab.Tab(title="", tempo=100, tuning=tab.STANDARD_TUNING, events=[want])
    windows, slack = judge.listening(chart, RATE)
    quiet = max(verify.SILENCE, verify.ABOVE_NOISE * verify.noise_floor(take, RATE))

    def audio_at(shift, n):
        start = int(round((at + shift) * RATE))
        return None if start < 0 or start + n > len(take) else take[start : start + n]

    return judge.judge(audio_at, RATE, want, windows[0], slack[0], quiet,
                       rings=rings, picked_near=lambda shift, tol: picked)


E3 = tab.parse(":4 2.4").events[0]       # string 4 fret 2
AT = 2.0

print("\nThe honest cases\n")
take = room(5.0)
place(take, pluck(E3.hz, 3.0), AT)
v = one_note(take, E3, AT)
check("a note played on time is right", v.kind == judge.RIGHT, f"{v.reason}, strength {v.strength:.1f}, rise {v.rise:.2f}")

v = one_note(room(5.0), E3, AT)
check("silence is wrong, and says nothing was played", (v.kind, v.reason) == (judge.WRONG, "nothing played"), v.reason)

print("\nA different note\n")
take = room(5.0)
place(take, pluck(220.0, 3.0), AT)      # A3 - the next string's note, five semitones up
v = one_note(take, E3, AT)
check("is wrong", v.kind == judge.WRONG, v.reason)
check("and names what was played", v.reason == "you played A3", v.reason)

print("\nPresent is not the same as played\n")
take = room(8.0)
place(take, pluck(E3.hz, 8.0, decay=0.3), AT - 1.5)   # struck 1.5s early, still ringing
v = one_note(take, E3, AT)
check("a note still ringing from earlier is not counted as played",
      v.kind != judge.RIGHT, f"{v.reason}, strength {v.strength:.1f}, rise {v.rise:.2f}")
check("and says why", v.reason == "ringing, not struck", v.reason)

print("\nRe-striking a string that is already ringing that note\n")
# A pick damps a ringing string before releasing it, so the note can come out
# QUIETER than a moment ago. Built here as a loud ring replaced by a softer
# pick - which the rise test reads as fading.
take = room(8.0)
place(take, pluck(E3.hz, 8.0, amplitude=0.6, decay=0.3), AT - 1.5)
replace_from(take, AT, E3.hz, amplitude=0.25, seed=4)
v = one_note(take, E3, AT)
check("without the tab's help, the rise test misses it", v.kind != judge.RIGHT, f"rise {v.rise:.2f}")
v = one_note(take, E3, AT, rings=True, picked=True)
check("when the tab says the string is ringing and a pick landed, it is right",
      v.kind == judge.RIGHT, v.reason)
v = one_note(take, E3, AT, rings=True, picked=False)
check("...but not without the pick", v.kind != judge.RIGHT, v.reason)

print("\nOne wrong note over and over, on a real guitar\n")
# fixtures/b4hammer.wav: fifteen seconds of the high E's 7th fret (B4) and
# nothing else. B4 sits on B3's second harmonic and E3's third, and bar 2 of
# the demo riff is full of both. Lay the bar over the real hammering at several
# points and judge it the way the lane judges: nothing that wasn't played may
# come out right.
#
# A real recording on purpose. A synthetic B4 made of perfectly pure harmonics
# feeds its neighbours' overtones far harder than a string does, and let E3 and
# B3 through here - while on the real take the strongest untouched note reads
# 3.7 against a bar of 8.
import wave

with wave.open(str(HERE / "fixtures" / "b4hammer.wav")) as f:
    hammer_rate = f.getframerate()
    hammered = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(float) / 32767
bar = tab.section(tab.load(HERE / "tabs" / "demo-arpeggios.alphatex"), 2, 2)
windows, slack = judge.listening(bar, hammer_rate)
quiet = max(verify.SILENCE, verify.ABOVE_NOISE * verify.noise_floor(hammered, hammer_rate))
wrongly, strongest = [], 0.0
for offset in (8.0, 10.0, 12.0, 14.0, 16.0, 18.0):
    for i, want in enumerate(bar.events):
        def audio_at(shift, n, at=want.start + offset):
            start = int(round((at + shift) * hammer_rate))
            return None if start < 0 or start + n > len(hammered) else hammered[start : start + n]
        v = judge.judge(audio_at, hammer_rate, want, windows[i], slack[i], quiet,
                        ringing=judge.ringing_before(bar, want))
        if want.note != "B4":
            strongest = max(strongest, v.strength)
            if v.kind == judge.RIGHT:
                wrongly.append(f"{want.note}@{offset}")
check("no note that wasn't played comes out right", not wrongly, f"wrongly right: {wrongly or 'none'}")
check("nor gets near the bar", strongest < judge.STRONG_ENOUGH,
      f"strongest untouched note {strongest:.2f}, bar {judge.STRONG_ENOUGH}")

print()
if failures:
    print(f"FAILED: {len(failures)} check(s) - {', '.join(failures)}")
    sys.exit(1)
print("PASSED: the judge behaves as expected.")
