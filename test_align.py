"""Regression test for the alignment engine.

Run after any change to guitar/align.py:
    venv\\Scripts\\python.exe test_align.py

No guitar needed. It builds fake performances of a real tab - a perfect one, one
with a note missed, one with a wrong fret, one played late - and checks the
comparison says the right thing about each. These are the exact situations the
coaching will be built on, so they are worth pinning down hard.
"""

import sys

from guitar import align, notes, tab

TAB = "\\tempo 120\n:4 0.1 2.1 3.1 5.1"  # four notes on the high E string, one per beat
EXPECTED = tab.parse(TAB).events

failures = []


def check(label, condition, detail=""):
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}{': ' + detail if detail else ''}")
    if not condition:
        failures.append(label)


class Played:
    """Stands in for an observed event - only the fields alignment reads."""

    def __init__(self, start, hz, duration=0.4, loudness=0.05, confidence=0.8):
        self.start, self.hz = start, hz
        self.duration, self.loudness, self.confidence = duration, loudness, confidence
        self.note, self.cents = notes.freq_to_note(hz) if hz > 0 else (None, None)


def perfect(offset=0.0):
    return [Played(e.start + offset, e.hz) for e in EXPECTED]


print("A flawless performance\n")
result = align.align(EXPECTED, perfect())
stats = align.summarise(result)
check("every note is matched", len(result.matched) == 4, f"{len(result.matched)}/4")
check("all four are the right note", stats["clean"] == 4, f"{stats['clean']} clean")
check("nothing reported missing or extra", not result.missing and not result.extra)

print("\nThe same performance, started two seconds late\n")
shifted = align.align(EXPECTED, perfect(offset=2.0))
check("the late start is worked out", abs(shifted.offset - 2.0) < 0.01, f"offset {shifted.offset}s")
check("and it still reads as flawless", align.summarise(shifted)["clean"] == 4)
check(
    "the player is not blamed for the offset",
    all(abs(m.timing_error) < 0.01 for m in shifted.matched),
    "all timing errors near zero",
)

print("\nOne note skipped entirely\n")
played = perfect()
del played[2]
skipped = align.align(EXPECTED, played)
check("exactly one note is reported missing", len(skipped.missing) == 1, f"{len(skipped.missing)}")
check(
    "and it is the right one",
    skipped.missing and skipped.missing[0].note == EXPECTED[2].note,
    f"missing {skipped.missing[0].note if skipped.missing else 'nothing'}, expected {EXPECTED[2].note}",
)
check("the notes after it are not thrown off", len(skipped.matched) == 3 and not skipped.extra)

print("\nOne wrong fret - a semitone sharp\n")
played = perfect()
played[1] = Played(EXPECTED[1].start, notes.midi_to_freq(EXPECTED[1].midi + 1))
fluffed = align.align(EXPECTED, played)
wrong = [m for m in fluffed.matched if m.semitones_off]
check("it is reported as a wrong note, not a missing one", len(fluffed.missing) == 0 and len(wrong) == 1)
check(
    "and we can say what was played instead",
    wrong and wrong[0].observed.note == notes.midi_to_name(EXPECTED[1].midi + 1),
    f"played {wrong[0].observed.note} where {EXPECTED[1].note} was written" if wrong else "",
)

print("\nAn extra note nobody asked for\n")
played = perfect()
played.insert(2, Played(EXPECTED[1].start + 0.2, notes.midi_to_freq(EXPECTED[1].midi + 7)))
noisy = align.align(EXPECTED, played)
check("the extra note is flagged", len(noisy.extra) == 1, f"{len(noisy.extra)} extra")
check("and the real notes still all match", len(noisy.matched) == 4 and not noisy.missing)

print("\nPlaying behind the beat\n")
played = [Played(e.start + 0.18, e.hz) for e in EXPECTED]
dragging = align.align(EXPECTED, played, offset=0.0)
stats = align.summarise(dragging)
check("all four still match", len(dragging.matched) == 4)
check("they are reported as late", stats["late"] == 4, f"{stats['late']} late, {stats['early']} early")
check(
    "by roughly the right amount",
    all(0.15 < m.timing_error < 0.21 for m in dragging.matched),
    f"about {dragging.matched[0].timing_error}s behind",
)

print("\nA dead, unpitched note\n")
played = perfect()
played[0] = Played(EXPECTED[0].start, 0.0)
muted = align.align(EXPECTED, played)
unclear = [m for m in muted.matched if m.semitones_off is None]
check("a dead note counts as an attempt, not a miss", len(unclear) == 1 and not muted.missing)

print()
if failures:
    print(f"FAILED: {len(failures)} check(s) - {', '.join(failures)}")
    sys.exit(1)
print("PASSED: alignment behaves as expected.")
