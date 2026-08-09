"""Regression test for the tab reader.

Run after any change to guitar/tab.py or guitar/notes.py:
    venv\\Scripts\\python.exe test_tab.py

Pure data in, data out - no guitar, no audio, no hardware. If a tab says fret 5
on the A string at 100bpm, there is exactly one right answer for what note that
is and when it happens, and this checks all of it.
"""

import sys
from pathlib import Path

from guitar import tab

HERE = Path(__file__).parent

failures = []


def check(label, condition, detail=""):
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}{': ' + detail if detail else ''}")
    if not condition:
        failures.append(label)


def expect_error(label, text, expect_words, call=None):
    try:
        call() if call else tab.parse(text)
    except tab.TabError as problem:
        helpful = any(word in str(problem).lower() for word in expect_words)
        check(label, helpful, f"said {str(problem)[:60]!r}")
    else:
        check(label, False, "no error raised at all")


print("Open strings in standard tuning\n")
open_strings = tab.parse("\\tempo 60\n:4 0.1 0.2 0.3 0.4 0.5 0.6")
got = [(e.note, e.hz) for e in open_strings.events]
want = [("E4", 329.63), ("B3", 246.94), ("G3", 196.0), ("D3", 146.83), ("A2", 110.0), ("E2", 82.41)]
check(
    "the six open strings come out right",
    all(g[0] == w[0] and abs(g[1] - w[1]) < 0.02 for g, w in zip(got, want)),
    ", ".join(f"{n} {h}Hz" for n, h in got),
)

print("\nTiming\n")
timed = tab.parse("\\tempo 120\n:4 0.1 0.1 :8 0.1 0.1")
starts = [e.start for e in timed.events]
# At 120bpm a quarter note is 0.5s and an eighth is 0.25s.
check("quarter and eighth notes land where they should", starts == [0.0, 0.5, 1.0, 1.25], f"{starts}")
check("durations are right", [e.duration for e in timed.events] == [0.5, 0.5, 0.25, 0.25])

rested = tab.parse("\\tempo 60\n:4 0.1 r 0.1")
check("a rest pushes the next note later", [e.start for e in rested.events] == [0.0, 2.0], "")

print("\nFrets, chords and tunings\n")
fretted = tab.parse("\\tempo 60\n:4 5.6 12.1")
check(
    "frets raise the pitch correctly",
    [e.note for e in fretted.events] == ["A2", "E5"],
    "fret 5 low E is A2, fret 12 high E is E5",
)

# At 60bpm a quarter note lasts exactly one second, so the note after a
# three-note chord must start at 1.0s - not 3.0s, which would mean the chord
# had been counted as three separate beats.
chord = tab.parse("\\tempo 60\n:4 (0.6 2.5 2.4) 0.1")
stack = chord.events[:3]
check("a chord's notes all start together", len({e.start for e in stack}) == 1, "")
check(
    "a chord takes one beat, not three",
    chord.events[3].start == 1.0,
    f"the note after it starts at {chord.events[3].start}s",
)

dropped = tab.parse("\\tempo 60\n\\tuning e4 b3 g3 d3 a2 d2\n:4 0.6")
check("drop D retunes the low string", dropped.events[0].note == "D2", dropped.events[0].note)

print("\nTriplets\n")
# At 60bpm a quarter note is 1s. Three eighth-note triplets fill one beat, so
# each lasts a third of a second and the next quarter note lands on 1.0s.
triplet = tab.parse("\\tempo 60\n:8 0.1{tu 3} 0.1{tu 3} 0.1{tu 3} :4 0.1")
starts = [round(e.start, 3) for e in triplet.events]
check("three triplet eighths fill one beat", starts == [0.0, 0.333, 0.667, 1.0], f"{starts}")
check(
    "each triplet note is a third of a beat",
    all(abs(e.duration - 1 / 3) < 0.001 for e in triplet.events[:3]),
    f"{triplet.events[0].duration}s each",
)

plain = tab.parse("\\tempo 60\n:8 0.1{tu 3} 0.1 0.1")
check(
    "a triplet does not leak onto the next note",
    abs(plain.events[1].duration - 0.5) < 0.001,
    f"the note after it lasts {plain.events[1].duration}s, a normal eighth",
)

print("\nTaking a section out\n")
riff = tab.load(HERE / "tabs" / "somniomancer-intro.alphatex")
check("the riff is three bars long", tab.bar_count(riff) == 3, f"{tab.bar_count(riff)} bars")
check("a bar lasts the right time", abs(tab.bar_length(riff) - 2.4) < 0.001, f"{tab.bar_length(riff):.2f}s at 100bpm")

middle = tab.section(riff, 2, 2)
check("one bar has a third of the notes", len(middle.events) == 12, f"{len(middle.events)}")
check("and is rebased to start at zero", middle.events[0].start == 0.0, f"{middle.events[0].start}")
check(
    "with the right notes in it",
    [e.note for e in middle.events] == [e.note for e in riff.events[12:24]],
)

pair = tab.section(riff, 2, 3)
check("two bars give two bars' worth", len(pair.events) == 24, f"{len(pair.events)}")
check("the second bar starts where it should", abs(pair.events[12].start - 2.4) < 0.001, f"{pair.events[12].start}")

expect_error("a section past the end is rejected", None, ["no notes"], lambda: tab.section(riff, 9, 9))
expect_error("a backwards range is rejected", None, ["not a range"], lambda: tab.section(riff, 3, 1))

print("\nPlaying it slower\n")
fast = tab.parse("\\tempo 120\n:4 0.1 2.1 3.1")
half = tab.at_tempo(fast, 60)
check("halving the tempo doubles the gaps", [e.start for e in half.events] == [0.0, 1.0, 2.0], f"{[e.start for e in half.events]}")
check("and doubles the note lengths", half.events[0].duration == 1.0, f"{half.events[0].duration}s")
check("the notes themselves do not change", [e.note for e in half.events] == [e.note for e in fast.events])
check("and the tab reports its new tempo", half.tempo == 60)

print("\nTechnique markers\n")
hammered = tab.parse("\\tempo 60\n:8 5.1 7.1{h}")
check("a hammer-on is recorded on the note", hammered.events[1].techniques == ("h",), f"{hammered.events[1].techniques}")
check("and untouched notes carry none", hammered.events[0].techniques == ())
check(
    "a technique does not change the timing",
    hammered.events[1].duration == hammered.events[0].duration,
)

print("\nBad tabs should say why\n")
expect_error("a nonsense token is rejected", ":4 banana", ["understand", "notes look like"])
expect_error("a missing string is rejected", ":4 5.9", ["string"])
expect_error("an unclosed chord is rejected", ":4 (0.6 2.5", ["closed"])
expect_error("an unknown command is rejected", "\\wibble 3\n:4 0.1", ["supported"])
expect_error("a bad note length is rejected", ":5 0.1", ["note length"])
expect_error("a tuplet with no number is rejected", ":8 0.1{tu}", ["number"])
expect_error("an effect with nothing to attach to is rejected", "{tu 3} :8 0.1", ["before it"])

print("\nThe example tabs in tabs/ still load\n")
for path in sorted(HERE.glob("tabs/*.alphatex")):
    try:
        loaded = tab.load(path)
        check(f"{path.name} loads", len(loaded.events) > 0, f"{len(loaded.events)} notes, {loaded.tempo:.0f}bpm")
    except tab.TabError as problem:
        check(f"{path.name} loads", False, str(problem))

print()
if failures:
    print(f"FAILED: {len(failures)} check(s) - {', '.join(failures)}")
    sys.exit(1)
print("PASSED: the tab reader behaves as expected.")
