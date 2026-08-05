"""Regression test for the feedback engine.

Run after any change to guitar/feedback.py:
    venv\\Scripts\\python.exe test_feedback.py

No guitar needed. It stages performances with one deliberate flaw each and
checks the review names that flaw, ranks it sensibly, and does not invent
others. The wording matters as much as the maths here - this is the part the
player actually reads.
"""

import sys

from guitar import align, feedback, notes, tab

TAB = "\\tempo 120\n:4 0.1 2.1 3.1 5.1 7.1 8.1 10.1 12.1"
EXPECTED = tab.parse(TAB).events

failures = []


def check(label, condition, detail=""):
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}{': ' + detail if detail else ''}")
    if not condition:
        failures.append(label)


class Played:
    def __init__(self, start, hz, loudness=0.05):
        self.start, self.hz, self.loudness = start, hz, loudness
        self.duration, self.confidence = 0.4, 0.8
        self.note, self.cents = notes.freq_to_note(hz) if hz > 0 else (None, None)


def perfect():
    return [Played(e.start, e.hz) for e in EXPECTED]


def review_of(played):
    return feedback.review(align.align(EXPECTED, played))


print("A clean take\n")
issues = review_of(perfect())
check("nothing is flagged", not issues, f"{[i.kind for i in issues]}")
first, why = feedback.what_first(issues)
check("and it says so rather than inventing a problem", first is None, why)

print("\nHalf the notes are dead\n")
played = perfect()
for i in (1, 3, 5):
    played[i] = Played(EXPECTED[i].start, 0.0)
issues = review_of(played)
kinds = [i.kind for i in issues]
check("dead notes are reported", "dead_notes" in kinds, f"{kinds}")
check("they are not called wrong notes", "wrong_note" not in kinds, "uncertainty is not blame")
first, why = feedback.what_first(issues)
check("and they are what to fix first", first.kind == "dead_notes", why)

print("\nUneven timing\n")
drifts = [0.0, 0.22, -0.18, 0.25, -0.20, 0.19, -0.24, 0.21]
played = [Played(e.start + d, e.hz) for e, d in zip(EXPECTED, drifts)]
issues = review_of(played)
kinds = [i.kind for i in issues]
check("unevenness is reported", "timing_uneven" in kinds, f"{kinds}")
check("and not mistaken for rushing or dragging", "rushing" not in kinds and "dragging" not in kinds)

print("\nSteadily behind the beat\n")
played = [Played(e.start + 0.2, e.hz) for e in EXPECTED]
issues = feedback.review(align.align(EXPECTED, played, offset=0.0))
kinds = [i.kind for i in issues]
check("dragging is reported", "dragging" in kinds, f"{kinds}")
check("and it is not called uneven, because it isn't", "timing_uneven" not in kinds)

print("\nThe same wrong fret, three times\n")
played = perfect()
for i in (2, 4, 6):
    played[i] = Played(EXPECTED[i].start, notes.midi_to_freq(EXPECTED[i].midi + 2))
issues = review_of(played)
wrong = [i for i in issues if i.kind == "wrong_note"]
check("wrong notes are reported", wrong, f"{[i.kind for i in issues]}")
check("with all three counted", wrong and wrong[0].count == 3, f"{wrong[0].count if wrong else 0}")

print("\nA quiet string ringing by accident\n")
played = perfect()
played.append(Played(EXPECTED[3].start + 0.1, notes.midi_to_freq(EXPECTED[3].midi + 5), loudness=0.008))
issues = review_of(played)
kinds = [i.kind for i in issues]
check("it is identified as accidental ringing", "unwanted_ringing" in kinds, f"{kinds}")
ringing = [i for i in issues if i.kind == "unwanted_ringing"][0]
check("the explanation mentions how it was spotted", "quieter" in ringing.detail.lower(), "")

print("\nA loud extra note is treated differently\n")
played = perfect()
played.append(Played(EXPECTED[3].start + 0.1, notes.midi_to_freq(EXPECTED[3].midi + 5), loudness=0.05))
kinds = [i.kind for i in review_of(played)]
check("a full-volume extra is not called accidental ringing", "unwanted_ringing" not in kinds, f"{kinds}")
check("but it is still reported", "extra" in kinds)

print("\nEvery issue is readable\n")
played = perfect()
played[0] = Played(EXPECTED[0].start, 0.0)
played[2] = Played(EXPECTED[2].start + 0.3, EXPECTED[2].hz)
issues = review_of(played)
check("each has a headline and an explanation", all(i.headline and i.detail for i in issues))
check("each says where it happened", all(i.where for i in issues))
check("they are ordered worst first", [i.priority for i in issues] == sorted((i.priority for i in issues), reverse=True))

print()
if failures:
    print(f"FAILED: {len(failures)} check(s) - {', '.join(failures)}")
    sys.exit(1)
print("PASSED: the feedback engine behaves as expected.")
