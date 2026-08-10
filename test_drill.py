"""Does the drill ladder behave like a teacher rather than a scoreboard?

All of this runs without a guitar, a soundcard or a screen, because `drill.py`
is fed verdicts rather than audio. That is the whole reason it was written as a
separate module: the question "when should the exercise get harder?" is a
question about teaching, and it can be settled at a desk.
"""

from guitar import drill, tab

RIFF = """
\\title "ladder"
\\tempo 100
:8 5.6 7.6 5.5 7.5 5.4 7.4
"""


def chart():
    return tab.parse(RIFF)


def check(name, got, want):
    if got != want:
        raise AssertionError(f"{name}: expected {want!r}, got {got!r}")


def clean_until_it_moves(coach, limit=12):
    """Feed clean passes until something changes. Returns what it said."""
    before = (coach.shape, coach.tempo, coach.done)
    for _ in range(limit):
        said = coach.result(True)
        if (coach.shape, coach.tempo, coach.done) != before:
            return said
    raise AssertionError("clean passes never advanced anything")


# --- the shapes -------------------------------------------------------------

music = chart()

wide, where = drill.fragment(music, 3, drill.WIDE)
check("wide takes three notes", len(wide.events), 3)
check("target sits in the middle", where, 1)
check("rebased to zero", wide.events[0].start, 0.0)
check("keeps its identity", (wide.events[1].string, wide.events[1].fret), (5, 7))

narrow, where = drill.fragment(music, 3, drill.TRANSITION)
check("transition takes two", len(narrow.events), 2)
check("target is the last one", where, 1)

held, where = drill.fragment(music, 3, drill.ARRIVAL)
check("arrival takes two", len(held.events), 2)
if held.events[-1].duration <= narrow.events[-1].duration:
    raise AssertionError("arrival should hold the target longer than the transition does")

# The first note of a piece has nothing before it, and that must not crash.
first, where = drill.fragment(music, 0, drill.WIDE)
check("no lead-in available", where, 0)
check("still gets an exit note", len(first.events), 2)

last, where = drill.fragment(music, len(music.events) - 1, drill.WIDE)
check("no exit available", len(last.events), 2)
check("target is last", where, 1)


# --- the ladder goes up on a streak, not on a score -------------------------

coach = drill.Coach(chart(), 3, failing_tempo=60)
check("starts well under the failing tempo", coach.tempo, 36)
check("starts wide", coach.shape, drill.WIDE)

coach.result(True)
coach.result(True)
check("two clean is not enough", coach.tempo, 36)
coach.result(True)
if coach.tempo <= 36:
    raise AssertionError("three clean in a row should raise the tempo")

# A near miss resets the streak. Seven out of ten is not the same as three in a
# row, and the whole design turns on that.
at = coach.tempo
coach.result(True)
coach.result(True)
coach.result(False)
coach.result(True)
coach.result(True)
check("a failure wipes the streak", coach.tempo, at)


# --- failing narrows the shape, passing widens it back ----------------------

coach = drill.Coach(chart(), 3, failing_tempo=60)
coach.result(False)
check("one failure is patience, not a change", coach.shape, drill.WIDE)
coach.result(False)
check("two failures narrows it", coach.shape, drill.TRANSITION)

clean_until_it_moves(coach)
check("passing the narrow shape returns you to the wide one", coach.shape, drill.WIDE)

# Failing the narrow shape too drops to the held note - the surest measurement
# we have, so if that fails the problem is real.
coach = drill.Coach(chart(), 3, failing_tempo=60)
for _ in range(4):
    coach.result(False)
check("narrows twice", coach.shape, drill.ARRIVAL)

# Having narrowed twice it must widen twice, and must not start raising the
# tempo until the whole shape is back. Passing a stripped-down version of a
# phrase is not the same as playing the phrase, and letting the tempo climb
# from the narrow shape would quietly skip the part that proves it transferred.
at = coach.tempo
clean_until_it_moves(coach)
check("widens one step", coach.shape, drill.TRANSITION)
check("without touching the tempo", coach.tempo, at)
clean_until_it_moves(coach)
check("and all the way back", coach.shape, drill.WIDE)
check("still at the same tempo", coach.tempo, at)
clean_until_it_moves(coach)
check("only now does it speed up", coach.shape, drill.WIDE)
if coach.tempo <= at:
    raise AssertionError("once the full shape is clean the tempo should rise")


# --- it stops rather than grinding ------------------------------------------

coach = drill.Coach(chart(), 3, failing_tempo=60)
for _ in range(drill.STUCK + 2):
    coach.result(False)
check("gives up rather than looping forever", coach.done, True)
check("and says so honestly", coach.outcome, "stalled")
if not coach.doubting:
    raise AssertionError("failing at the slowest, smallest drill should make it doubt itself")

# The first real drill on a guitar stalled at the worst possible moment: the
# player fought back from the narrowest shape, got six clean passes, widened all
# the way home, and was told to give up on the first attempt at the full shape.
# Counting *every* round did that. Only rounds without progress may count, so a
# drill that is going somewhere is never cut off.
coach = drill.Coach(chart(), 3, failing_tempo=60)
lived = [False] * 4 + [True] * 6 + [False]
for clean in lived:
    coach.result(clean)
if coach.done:
    raise AssertionError(
        "a drill that narrowed, recovered and widened back was killed by one "
        "later failure - progress must reset the patience"
    )

coach = drill.Coach(chart(), 3, failing_tempo=60)
for _ in range(30):
    if coach.done:
        break
    coach.result(False)
if coach.tempo < drill.SLOWEST:
    raise AssertionError("tempo fell below playable")


# --- the ladder finishes where the trouble started, and no higher -----------

coach = drill.Coach(chart(), 3, failing_tempo=60)
for _ in range(60):
    if coach.done:
        break
    coach.result(True)
check("a clean run finishes", coach.done, True)
check("and counts as passed", coach.outcome, "passed")
if coach.tempo > 60 + 0.5:
    raise AssertionError("never pushed past the tempo it was failing at")

# ...and never past the point where our own hearing gets unreliable.
coach = drill.Coach(chart(), 3, failing_tempo=140)
for _ in range(80):
    if coach.done:
        break
    coach.result(True)
if coach.tempo > drill.HONEST_CEILING + 0.5:
    raise AssertionError(
        f"climbed to {coach.tempo}, past the {drill.HONEST_CEILING} where verdicts get shaky"
    )
check("and admits why it stopped", coach.outcome, "ceiling")


# --- the player can overrule us ---------------------------------------------

coach = drill.Coach(chart(), 3, failing_tempo=60)
coach.result(False, overridden=True)
check("an override counts as clean", coach.streak, 1)
check("and is recorded", coach.overrides, 1)
check("so the blind spot can be found later", drill.summary(coach)["overrides"], 1)


# --- the same path play.py takes, on the real reference tab -----------------
#
# The logic above is fed made-up verdicts. This walks a whole drill the way the
# lane does - fragment, then re-tempo, then work out a listening window per
# note - because that is where a shape and a tempo meet the rest of the engine
# and where a mistake would only show up with a guitar in your hands.

from pathlib import Path

from guitar import verify

real = tab.section(tab.load(Path(__file__).parent / "tabs" / "somniomancer-intro.alphatex"), 2, 2)
RATE = 44100

coach = drill.Coach(real, len(real.events) // 2, failing_tempo=70)
# Two failures - enough to make it narrow - then someone who gets it right.
verdicts = [False, False] + [True] * 40
seen = set()
for clean in verdicts:
    step = coach.step()
    music, position = coach.music()
    at_speed = tab.at_tempo(music, step.tempo)

    if not music.events:
        raise AssertionError(f"{step.shape} produced nothing to play")
    if music.events[position].midi != coach.target.midi:
        raise AssertionError(f"{step.shape} lost the note it was meant to drill")
    if at_speed.events[0].start != 0.0:
        raise AssertionError("a fragment must start at zero or the lane draws it off screen")

    # Exactly what play.prepare does. A window of zero or one sample would make
    # the detector read noise and call it a miss.
    gaps = [
        (at_speed.events[i + 1].start - e.start) if i + 1 < len(at_speed.events) else 1.0
        for i, e in enumerate(at_speed.events)
    ]
    for e, gap in zip(at_speed.events, gaps):
        window = int(min(verify.WINDOW, max(verify.window_for(e.hz, RATE), 0.9 * gap * RATE)))
        if window < verify.window_for(e.hz, RATE):
            raise AssertionError(f"{e.note} at {step.tempo}bpm gets too little audio to judge")

    seen.add(step.shape)
    if coach.done:
        break
    coach.result(clean)

check("a real drill finishes", coach.done, True)
if drill.WIDE not in seen or drill.TRANSITION not in seen:
    raise AssertionError(f"expected to narrow and widen again, only saw {sorted(seen)}")

print("PASSED: the drill ladder behaves as expected.")
