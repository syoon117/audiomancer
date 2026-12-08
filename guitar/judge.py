"""The verdict on one note: right, wrong, or not sure - and why.

Used by both the live lane (`play.py`) and the review view (`replay.py`), so a
take watched back afterwards is judged exactly as it was while being played.
Until this existed the two had separate rules, and the review view was still
running the older, more lenient ones - which a demo made from it would have
shown as if they were the tool's.

Everything here works from a way to fetch audio near the note's written moment
(`audio_at`) rather than from any particular source of audio. The live lane
hands it a rolling buffer; the review view hands it a whole recording. Neither
the judgement nor its tests care which.

# How a note is judged

**Green and red are both earned; yellow is what is left over.** An earlier
version cut one number into three bands, so yellow was not a meaning but a gap,
and red was wherever anything that failed a threshold ended up. Now:

- *right* needs the pitch to be strongly present AND to have got louder here -
  or, when the tab says the same string is already ringing that same note, a
  pick landing here instead (see `rings_on`)
- *wrong* needs evidence: nothing was played at all, or another note clearly
  explained the sound better - and then it says which, when it can
- *unsure* is everything else, with a reason: ringing but not struck, or can't
  tell
"""

from collections import Counter, namedtuple

import numpy as np

from . import notes, verify

# The line between right and wrong.
#
# Measured on `fixtures/b4hammer.wav` - 32 strikes of one note, judged exactly
# as here - notes actually played read 7.65 to 29.3, while six notes never
# touched read 0 to 4.26 across 192 readings. An older bar of 20 would have
# called 26 of those 32 honest strikes wrong. 8.0 clears everything untouched
# with room, and sits just above the worst wrong note in the bar-2 validation
# (2026-08-09), which topped out at 7. Two recordings, both directions.
#
# Ambiguity resolves away from green: a false green teaches you a mistake was
# fine.
STRONG_ENOUGH = 8.0

# How far ahead another note must be before we call this one wrong because of
# it. The same bar `verify._measure` uses for distinctness. A wrong string
# leaves the written note about sixteen times behind, a wrong fret only about
# one and a quarter - so wrong strings get called, and a single fret out falls
# to "unsure", which is honest: a semitone is genuinely the harder call.
CLEARLY_WRONG = 2.0

# Only name the note that won when the search agrees with itself this often.
# On a real recording of one held D4 the winner flipped between D4 and D#4 from
# moment to moment. Red we can prove; a confidently wrong name costs more than
# it is worth.
AGREEMENT = 0.6

LEAST_SLACK = 0.15  # seconds either side of the written moment, at the least
MOST_SLACK = 0.35   # ...and at the most
LOOK_STEP = 0.05    # how finely to search within that

# What a verdict can be.
RIGHT = "right"
WRONG = "wrong"
UNSURE = "unsure"

# kind      - RIGHT, WRONG or UNSURE
# reason    - a few words for a person: "you played D4", "ringing, not struck"
# short     - the same, short enough to print under a note on screen
# strength  - how strongly the note read, at its best moment
# rise      - how much its own fundamental grew there; below 1 means fading
# found_at  - seconds from the written moment to where it read best
Verdict = namedtuple("Verdict", ["kind", "reason", "short", "strength", "rise", "found_at"])


def listening(chart, rate):
    """How long to listen to each note, and how far either side to look.

    Listening runs as long as the gap to the next note allows, and never less
    than the minimum needed to tell that note from its neighbours. So slowing
    down does not merely give you more time to play - it gives the tool a
    longer look, and it becomes measurably more certain.

    The slack is half the distance to the nearer neighbour: any wider and we
    would be searching in the next note's territory. A fixed 150ms was wrong -
    the first real drill showed it - because two notes at 35bpm give a player
    no pulse to hang timing on.

    Returns (windows in samples, slack in seconds), one of each per note.
    """
    events = chart.events
    gaps = [
        (events[i + 1].start - e.start) if i + 1 < len(events) else 1.0
        for i, e in enumerate(events)
    ]
    windows = [
        int(min(verify.WINDOW, max(verify.window_for(e.hz, rate), 0.9 * gap * rate)))
        for e, gap in zip(events, gaps)
    ]
    slack = []
    for i, event in enumerate(events):
        before = event.start - events[i - 1].start if i else 1.0
        slack.append(min(MOST_SLACK, max(LEAST_SLACK, 0.5 * min(before, gaps[i]))))
    return windows, slack


def ringing_before(chart, want):
    """Pitches the tab asked for just before this note, still sounding.

    These are excused from the rival contest - they are the rest of the music,
    not mistakes. Only notes already played count: excusing notes still to
    come would forgive hitting the next string early, the commonest slip there
    is.
    """
    return [
        other.hz
        for other in chart.events
        if 0 < want.start - other.start <= verify.SUSTAIN_RIVAL
    ]


def rings_on(chart, index, heard):
    """Is this exact note already ringing because it was just played?

    True when the tab asked for the same string and fret earlier, recently
    enough to still be sounding, and that earlier note was judged right.
    `heard[j]` says whether note j was judged right.

    Why it matters: bar 2 of the riff this was found on played one note on
    string 2 twice, with nothing else touching that string in between. By the
    second, the string was the loudest thing in the room and its "rise" read
    0.57 - below one, because a pick damps a ringing string before releasing
    it. The rise test cannot see a re-strike, so here a pick landing is asked
    for instead. Deliberately narrow - same string, same fret, an earlier hit we
    confirmed - because "a pick landed somewhere" would let a sympathetically
    ringing string through.
    """
    want = chart.events[index]
    for j, other in enumerate(chart.events[:index]):
        if (
            other.string == want.string
            and other.fret == want.fret
            and 0 < want.start - other.start <= verify.SUSTAIN
            and j < len(heard)
            and heard[j]
        ):
            return True
    return False


def judge(audio_at, rate, want, window, slack, quiet, ringing=(), rings=False, picked_near=None):
    """Judge one note.

    audio_at(shift, n)  samples starting `shift` seconds after the note's
                        written moment (negative is before), or None if that
                        audio is not available
    want                the ExpectedEvent being judged
    window, slack       from `listening`
    quiet               the loudness below which nothing was played on this rig
    ringing             from `ringing_before`
    rings               from `rings_on`
    picked_near(shift, tolerance)
                        did a pick land within `tolerance` seconds of that
                        moment? Only consulted when `rings` is True.
    """
    strongest, found_at = 0.0, 0.0
    beaten_by, margin, loudest = None, 0.0, 0.0
    winners = []
    steps = int(slack / LOOK_STEP)
    for k in range(-steps, steps + 1):
        shift = k * LOOK_STEP
        block = audio_at(shift, window)
        if block is None:
            continue
        loudest = max(loudest, float(np.sqrt(np.mean(block ** 2))))
        strength, _, lost_to = verify._measure(
            block, rate, 0.0, want.hz,
            window=window, quiet=quiet, also_sounding=ringing, explain=True,
        )
        if strength > strongest:
            strongest, found_at = strength, shift
        if lost_to and lost_to[1] >= CLEARLY_WRONG:
            winners.append(lost_to[0])
        if lost_to and lost_to[1] > margin:
            beaten_by, margin = lost_to, lost_to[1]

    # Present is not the same as played. A note left ringing from an earlier
    # pass scores as high as one struck on the beat - higher, measured -
    # because strength is a ratio and a lone decaying note has nothing to
    # compete with. So ask the other question too: did it get louder here?
    span = verify.ATTACK_WINDOW / rate
    rise = verify.attack_ratio(
        audio_at(found_at, verify.ATTACK_WINDOW),
        audio_at(found_at - span, verify.ATTACK_WINDOW),
        rate,
        want.hz,
    )
    struck = rise >= verify.RESTRUCK or (
        rings and picked_near is not None and picked_near(found_at, slack + LOOK_STEP)
    )

    def verdict(kind, reason, short):
        return Verdict(kind, reason, short, strongest, rise, found_at)

    if strongest >= STRONG_ENOUGH and struck:
        return verdict(RIGHT, "right", "")
    if loudest < quiet:
        return verdict(WRONG, "nothing played", "missed")
    if margin >= CLEARLY_WRONG:
        agreed, votes = Counter(winners).most_common(1)[0]
        if votes >= AGREEMENT * len(winners):
            played = notes.midi_to_name(want.midi + agreed)
            return verdict(WRONG, f"you played {played}", f"heard {played}")
        return verdict(WRONG, "a different note", "wrong")
    if strongest >= STRONG_ENOUGH:
        return verdict(UNSURE, "ringing, not struck", "ringing")
    return verdict(UNSURE, "can't tell", "?")


# A pick landing, by the rule the playhead flash has always used: the level
# jumps by a quarter within one frame. A pick is a broadband click, so this
# says "something was struck" without saying what.
PICK_FLOOR = 0.006   # quieter than this is not a pick on any rig
PICK_RISE = 1.25
PICK_DECAY = 0.85    # how fast the remembered level falls between frames
LEVEL_SPAN = 0.04    # seconds of audio the level is measured over
FRAME = 1 / 60       # the live lane checks once a frame


class Picks:
    """Where picks landed, by the same rule live and offline."""

    def __init__(self):
        self.last = 0.0
        self.times = []

    def hear(self, level, now):
        """Feed one frame's level. True if a pick landed."""
        landed = level > PICK_FLOOR and level > self.last * PICK_RISE
        if landed:
            self.times.append(now)
        self.last = max(level, self.last * PICK_DECAY)
        return landed

    def near(self, at, tolerance):
        return any(abs(t - at) <= tolerance for t in self.times)

    def clear(self):
        self.times.clear()

    @classmethod
    def from_recording(cls, samples, rate):
        """Replay a whole recording through the rule, a frame at a time."""
        picks = cls()
        span = int(LEVEL_SPAN * rate)
        for i in range(1, int(len(samples) / rate / FRAME)):
            end = int(i * FRAME * rate)
            recent = samples[max(0, end - span) : end]
            if len(recent):
                picks.hear(float(np.sqrt(np.mean(recent ** 2))), end / rate)
        return picks
