"""Lining up what was played against what the tab asked for.

Given observed events from `events.py` and expected events from `tab.py`, work
out which played note corresponds to which written note, and what is left over
on each side:

    matched  - a written note we believe was played (rightly or wrongly)
    missing  - a written note with nothing played for it
    extra    - something played that the tab never asked for

Everything downstream reads this. "You rushed bar 2", "you keep muting the
third note", "the G string is ringing when it shouldn't" are all statements
about this result, not about audio.

# How it lines them up

Not by nearest-in-time, which falls apart the moment a note is missed - every
later note then pairs with the wrong neighbour and one mistake looks like
thirty. Instead it uses dynamic programming over the two sequences, the same
approach used to line up DNA or diff two files: consider every way of pairing
them that keeps the order intact, and take the cheapest.

Cost is deliberately shaped so that a *wrong note played at the right moment*
comes out cheaper than a missing note plus an unrelated extra one. That way a
fluffed fret is reported as "you played C instead of B", which is useful, rather
than "you missed a note and also played a random one", which is not.
"""

from collections import namedtuple

from . import notes

Match = namedtuple("Match", ["expected", "observed", "timing_error", "semitones_off"])
Alignment = namedtuple("Alignment", ["offset", "matched", "missing", "extra"])

# Timing tolerances, in seconds.
ON_TIME = 0.08      # within this, timing is not worth mentioning
MAX_SKEW = 1.00     # beyond this, two notes cannot be the same note at all

# Costs. The only thing that matters is their relation to each other.
WRONG_NOTE = 6.0    # matched, but the wrong pitch
NEAR_MISS = 3.0     # matched, one semitone out - the classic wrong fret
SKIP = 4.0          # a written note with nothing played, or the reverse
LATE = 2.0          # worst-case penalty for bad timing on a matched note


def _pair_cost(expected, observed, offset):
    """What it costs to call this observed note an attempt at this expected one."""
    gap = observed.start - (expected.start + offset)
    if abs(gap) > MAX_SKEW:
        return None  # too far apart in time to be the same note

    timing = LATE * min(1.0, max(0.0, abs(gap) - ON_TIME) / MAX_SKEW)

    if observed.hz <= 0:
        # A strike with no clear pitch - a muted or dead note. Treat it as a
        # plausible attempt rather than as noise; that is what it usually is.
        return NEAR_MISS + timing

    apart = abs(notes.freq_to_midi(observed.hz) - expected.midi)
    if apart == 0:
        pitch = 0.0
    elif apart == 1:
        pitch = NEAR_MISS
    else:
        pitch = WRONG_NOTE
    return pitch + timing


def _align_at(expected, observed, offset):
    """Cheapest ordered pairing for one assumed start offset. Returns (cost, Alignment)."""
    n, m = len(expected), len(observed)
    big = float("inf")

    # cost[i][j] = cheapest way to account for the first i written notes and
    # the first j played ones.
    cost = [[big] * (m + 1) for _ in range(n + 1)]
    move = [[None] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(1, n + 1):
        cost[i][0] = i * SKIP
        move[i][0] = "miss"
    for j in range(1, m + 1):
        cost[0][j] = j * SKIP
        move[0][j] = "extra"

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            best, chosen = cost[i - 1][j] + SKIP, "miss"
            if cost[i][j - 1] + SKIP < best:
                best, chosen = cost[i][j - 1] + SKIP, "extra"
            pair = _pair_cost(expected[i - 1], observed[j - 1], offset)
            if pair is not None and cost[i - 1][j - 1] + pair < best:
                best, chosen = cost[i - 1][j - 1] + pair, "pair"
            cost[i][j], move[i][j] = best, chosen

    matched, missing, extra = [], [], []
    i, j = n, m
    while i > 0 or j > 0:
        step = move[i][j]
        if step == "pair":
            want, got = expected[i - 1], observed[j - 1]
            apart = (
                abs(notes.freq_to_midi(got.hz) - want.midi) if got.hz > 0 else None
            )
            matched.append(
                Match(
                    expected=want,
                    observed=got,
                    timing_error=round(got.start - (want.start + offset), 3),
                    semitones_off=apart,
                )
            )
            i, j = i - 1, j - 1
        elif step == "miss":
            missing.append(expected[i - 1])
            i -= 1
        else:
            extra.append(observed[j - 1])
            j -= 1

    matched.reverse()
    missing.reverse()
    extra.reverse()
    return cost[n][m], Alignment(round(offset, 3), matched, missing, extra)


def align(expected, observed, offset=None):
    """Line up a performance against a tab.

    `offset` is how long after the recording started the player began. Leave it
    as None to work it out: players rarely start exactly on zero, and guessing
    wrong makes every note look badly timed.
    """
    if not expected or not observed:
        return Alignment(0.0, [], list(expected), list(observed))

    if offset is not None:
        return _align_at(expected, observed, offset)[1]

    # Try the offsets implied by pairing early played notes with early written
    # ones, and keep whichever explains the performance most cheaply.
    candidates = {
        round(got.start - want.start, 3)
        for got in observed[:6]
        for want in expected[:4]
    }
    candidates.add(0.0)

    best = None
    for candidate in sorted(candidates):
        score, result = _align_at(expected, observed, candidate)
        if best is None or score < best[0]:
            best = (score, result)
    return best[1]


def summarise(alignment):
    """Plain counts, for whoever has to explain this to a human."""
    clean = [m for m in alignment.matched if m.semitones_off == 0]
    wrong = [m for m in alignment.matched if m.semitones_off not in (0, None)]
    unclear = [m for m in alignment.matched if m.semitones_off is None]
    late = [m for m in alignment.matched if m.timing_error > ON_TIME]
    early = [m for m in alignment.matched if m.timing_error < -ON_TIME]
    return {
        "expected": len(alignment.matched) + len(alignment.missing),
        "clean": len(clean),
        "wrong_note": len(wrong),
        "unclear": len(unclear),
        "missing": len(alignment.missing),
        "extra": len(alignment.extra),
        "late": len(late),
        "early": len(early),
        "offset": alignment.offset,
    }
