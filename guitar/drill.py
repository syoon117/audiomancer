"""Turning a mistake into an exercise.

Everything else in this package answers "what did you play?". This answers the
question that follows: *so what should you do about it?*

A note that fails on pass after pass is not bad luck, it is a movement your
hands have not learnt. The remedy every teacher gives is the same: shrink the
music down to the smallest piece that still contains the problem, slow it to a
speed where you get it right, and only then grow it back. This is that, run as
a state machine.

# The shapes, widest first

    wide        the note before, the problem note, the note after
    transition  the note before and the problem note
    arrival     the note before and the problem note, held long

Start wide and narrow only when you must. Wide keeps the musical context - it
teaches the arrival *and* the exit, where an isolated note teaches neither. But
narrowing is not merely an easier version: **it is an experiment**. If the
two-note transition comes out clean and the three-note version does not, you
have just learnt that the problem is the exit, not the note. That is a real
measurement. Announcing a cause we never measured would be guessing dressed up
as teaching, and one confident wrong diagnosis costs more trust than ten
honest "I don't knows".

`arrival` is last for a reason beyond difficulty: a note held long is the case
this tool judges *best*, because the verdict comes from a fixed-length window of
audio and a long note fills it with nothing but itself. When we have narrowed
that far, the measurement is as good as it ever gets - so if it still says no,
the problem is real.

# Two rules that come from the detector, not from music

**We can be wrong, and the drill must survive that.** Notes that were genuinely
played are sometimes missed - a quiet low E especially. Gate progress on clean
repetitions with no way out and our own blind spot becomes an accusation you
cannot argue with. So: a round cap, a tempo that falls when things go badly,
and above all `override` - you telling us we were wrong. Those disagreements
are logged, because a list of notes we called missed that you say you played is
exactly the data needed to fix the blind spot.

**The ladder stops where our hearing does.** Telling one note from its
neighbour needs enough audio for the two to drift apart, and the faster you
play the less of each note we get. Past roughly `HONEST_CEILING` we start
failing you for our reasons rather than yours, so the ladder stops there and
says why instead of pretending.
"""

from collections import namedtuple

# Shapes, widest first. The order *is* the narrowing order.
WIDE = "wide"
TRANSITION = "transition"
ARRIVAL = "arrival"
SHAPES = (WIDE, TRANSITION, ARRIVAL)

SLOW_START = 0.6      # of the tempo it fell apart at
STEP_UP = 1.15        # tempo rise after a clean streak
BACK_OFF = 0.85       # tempo drop when even the narrowest shape keeps failing
CLEAN_REPS = 3        # in a row, not a percentage - see below
PATIENCE = 2          # failed rounds at one shape before narrowing it

# Rounds *without progress* before we stop - not rounds in total. A drill that
# is going somewhere must never be cut off, and counting every attempt did
# exactly that on the first real run: the player fought back from the narrowest
# shape, got six clean passes, widened all the way home, and was told "we have
# gone round enough times" on the final attempt. Ending a drill at the moment
# it starts working is worse than not having one.
STUCK = 8
SLOWEST = 35.0        # below this it stops being playing
HOLD_BEATS = 2.0      # how long `arrival` rings the target note

# Above this the verdicts get less trustworthy: the analysis window is a fixed
# length, so faster notes mean more of the *next* note inside it. Measured on
# this rig, a semitone stops resolving cleanly somewhere around here.
HONEST_CEILING = 85.0

# What to play now, and why.
Step = namedtuple("Step", ["shape", "tempo", "needed", "headline", "why"])

SHAPE_WORDS = {
    WIDE: ("into it, through it, out of it", "three notes keeps the exit in - that is usually where it breaks"),
    TRANSITION: ("just the change into it", "narrowing to find out whether the problem is the arrival or the exit"),
    ARRIVAL: ("land on it and hold", "a held note is the one I hear most clearly, so this verdict is the surest one I give"),
}


def fragment(chart, index, shape):
    """The few notes around a problem note, rebased to start at zero.

    Returns (chart, position of the target within it). The target keeps its
    identity - same string, fret and pitch - so the verdicts mean the same
    thing they did in the piece.
    """
    events = chart.events
    if not 0 <= index < len(events):
        raise IndexError(f"no note {index} in a chart of {len(events)}")

    first = max(0, index - 1)
    last = index + 1 if shape == WIDE else index
    last = min(last, len(events) - 1)

    chosen = events[first : last + 1]
    begin = chosen[0].start
    rebased = [e._replace(start=round(e.start - begin, 4)) for e in chosen]

    if shape == ARRIVAL:
        # Ring it out. Partly so you hear whether it is clean, mostly so we get
        # a window full of that note and nothing else.
        hold = HOLD_BEATS * 60.0 / chart.tempo
        rebased[-1] = rebased[-1]._replace(duration=round(max(rebased[-1].duration, hold), 4))

    return chart._replace(events=rebased), index - first


class Coach:
    """Runs one problem note through the ladder until it is fixed or we stop.

    Deliberately knows nothing about audio or screens - it is fed `True` or
    `False` per pass and says what to play next, which is what makes it
    testable without a guitar in your hands. See test_drill.py.
    """

    def __init__(self, chart, index, failing_tempo):
        self.chart = chart
        self.index = index
        self.target = chart.events[index]
        self.failing_tempo = float(failing_tempo)
        self.tempo = max(SLOWEST, round(self.failing_tempo * SLOW_START))
        self.shape = WIDE
        self.streak = 0
        self.failures = 0
        self.rounds = 0
        self.fruitless = 0   # rounds since anything last went right
        self.overrides = 0
        self.done = False
        self.outcome = ""
        self.doubting = False  # we have started to suspect ourselves

    # -- what to play -------------------------------------------------------

    def step(self):
        headline, why = SHAPE_WORDS[self.shape]
        if self.doubting:
            why = "if you are getting this and I keep saying otherwise, press k - that is me being wrong, and it gets written down"
        return Step(
            shape=self.shape,
            tempo=self.tempo,
            needed=CLEAN_REPS,
            headline=headline,
            why=why,
        )

    def music(self):
        """The notes for the current step, and where the target sits in them."""
        return fragment(self.chart, self.index, self.shape)

    def progress(self):
        return f"{self.streak} of {CLEAN_REPS} clean    {self.tempo:.0f} bpm"

    # -- what happened ------------------------------------------------------

    def result(self, clean, overridden=False):
        """Take one pass's verdict and move. Returns a line to show the player.

        A *streak* rather than a percentage, on purpose. Playing something right
        seven times out of ten means you cannot yet play it - the failures are
        still live in your hands. Three in a row means the movement has stopped
        being a coin toss.
        """
        if self.done:
            return ""
        self.rounds += 1
        if overridden:
            self.overrides += 1
            clean = True

        if clean:
            return self._went_well()
        return self._went_badly()

    def _went_well(self):
        self.streak += 1
        self.failures = 0
        self.fruitless = 0
        if self.streak < CLEAN_REPS:
            return f"clean - {CLEAN_REPS - self.streak} more like that"

        self.streak = 0

        # Narrowed and now clean: give it back one piece at a time, at the same
        # speed, until the whole shape is back. The narrow version was never the
        # goal - it was how we found out what was wrong, and a fix that only
        # works with the surrounding notes removed is not a fix. Widening all
        # the way home before touching the tempo is the difference between
        # practising and collecting points.
        if self.shape != WIDE:
            self.shape = SHAPES[SHAPES.index(self.shape) - 1]
            word, _ = SHAPE_WORDS[self.shape]
            return f"that part is solid - now put it back: {word}, same speed"

        if self.tempo < self.failing_tempo - 0.5:
            ceiling = min(self.failing_tempo, HONEST_CEILING)
            raised = min(ceiling, round(self.tempo * STEP_UP))
            if raised <= self.tempo + 0.5:
                self.done, self.outcome = True, "ceiling"
                return (
                    f"clean at {self.tempo:.0f}. I would push you faster, but past about "
                    f"{HONEST_CEILING:.0f} I stop being able to tell one note from its "
                    f"neighbour - so that is my limit, not yours."
                )
            self.tempo = raised
            return f"three clean - up to {self.tempo:.0f} bpm"

        self.done, self.outcome = True, "passed"
        return f"clean at {self.tempo:.0f} bpm, which is where it was falling apart. Back to the music."

    def _went_badly(self):
        self.streak = 0
        self.failures += 1
        self.fruitless += 1
        if self.fruitless >= STUCK:
            self.done, self.outcome = True, "stalled"
            return (
                "We have gone round enough times without moving. Either this needs a "
                "break, or it needs a person - come back to it and it is often gone."
            )
        if self.failures < PATIENCE:
            return "not that time - again"

        self.failures = 0
        here = SHAPES.index(self.shape)
        if here + 1 < len(SHAPES):
            self.shape = SHAPES[here + 1]
            word, _ = SHAPE_WORDS[self.shape]
            return f"let us take the last note off and try {word}"

        # Narrowest shape, still failing. Slow down, and start doubting myself -
        # a note held this long is the easiest thing I ever judge.
        if self.tempo > SLOWEST + 0.5:
            self.tempo = max(SLOWEST, round(self.tempo * BACK_OFF))
            self.doubting = True
            return f"slower again - {self.tempo:.0f} bpm"

        self.doubting = True
        if self.fruitless >= STUCK - 2:
            self.done, self.outcome = True, "stalled"
            return "This is as slow and as small as it goes, so let us leave it there for today."
        return "This is as slow as it goes. If you are getting it and I am not hearing it, press k."


def summary(coach):
    """One line for the practice log, and for the player."""
    return {
        "note": coach.target.note,
        "string": coach.target.string,
        "fret": coach.target.fret,
        "started_at": round(max(SLOWEST, coach.failing_tempo * SLOW_START)),
        "failing_tempo": round(coach.failing_tempo, 1),
        "finished_at": round(coach.tempo, 1),
        "shape": coach.shape,
        "rounds": coach.rounds,
        "fruitless": coach.fruitless,
        "overrides": coach.overrides,
        "outcome": coach.outcome,
    }
