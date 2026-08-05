"""Turning a comparison into something worth reading.

`align.py` says what happened, note by note. That is a list of facts, and a list
of facts is not teaching. This ranks what went wrong, explains each one in a
sentence a player can act on, and says what to work on first and why.

Two rules run through all of it.

**Never confuse "you played it wrong" with "I couldn't tell."** A note we could
not measure gets described as unmeasured, not as a mistake. A tool that blames
you for its own uncertainty is one you stop trusting, and then stop using.

**Patterns beat incidents.** One late note is noise. Six late notes in a row is
a lesson. Ranking rewards things that happened repeatedly, because those are
the ones worth spending practice time on.
"""

from collections import Counter, namedtuple

from . import align as alignment_module

# kind      - a stable label, for routing to drills later
# count     - how many notes are involved
# priority  - higher means work on this sooner
# headline  - one line, addressed to the player
# detail    - the evidence, so the claim can be checked
# where     - the times in the take where this shows up
Issue = namedtuple("Issue", ["kind", "count", "priority", "headline", "detail", "where"])

# How much each kind of problem matters per occurrence. Timing and clarity beat
# wrong notes because they persist across every piece you will ever play.
WEIGHTS = {
    "dead_notes": 3.0,
    "timing_uneven": 3.0,
    "wrong_note": 2.5,
    "unwanted_ringing": 2.5,
    "dragging": 2.0,
    "rushing": 2.0,
    "missing": 1.5,
    "extra": 1.0,
}

SPREAD_LIMIT = 0.06  # seconds of timing scatter that counts as "even enough"


def _plural(count, word):
    return f"{count} {word}{'' if count == 1 else 's'}"


def review(alignment, tab=None):
    """Return the issues in a performance, worst first."""
    issues = []
    matched = alignment.matched
    total = len(matched) + len(alignment.missing)
    if not total:
        return issues

    # --- notes struck but not sounding: muting and fretting pressure ---
    dead = [m for m in matched if m.semitones_off is None]
    if dead:
        issues.append(
            Issue(
                kind="dead_notes",
                count=len(dead),
                priority=WEIGHTS["dead_notes"] * len(dead),
                headline=f"{_plural(len(dead), 'note')} didn't ring out",
                detail=(
                    "The string was struck but no clear pitch came through - usually a "
                    "finger not quite behind the fret, or another finger resting on the "
                    "string. Worth fixing first: it makes everything else easier to hear."
                ),
                where=[m.observed.start for m in dead],
            )
        )

    # --- wrong notes, and whether they cluster on one spot ---
    wrong = [m for m in matched if m.semitones_off not in (0, None)]
    if wrong:
        spots = Counter((m.expected.string, m.expected.fret) for m in wrong)
        (string, fret), worst = spots.most_common(1)[0]
        if worst > 1:
            detail = (
                f"{_plural(worst, 'time')} it was fret {fret} on string {string} that "
                f"went astray. A spot that fails repeatedly is a fingering problem, not "
                f"bad luck - slow that move down on its own."
            )
        else:
            near = [m for m in wrong if m.semitones_off == 1]
            detail = (
                f"{_plural(len(near), 'of them')} landed one fret out, which usually "
                f"means the hand arrived a little short or long."
                if near
                else "Scattered rather than clustered, so likely reading rather than fingering."
            )
        issues.append(
            Issue(
                kind="wrong_note",
                count=len(wrong),
                priority=WEIGHTS["wrong_note"] * len(wrong),
                headline=f"{_plural(len(wrong), 'note')} came out as a different pitch",
                detail=detail,
                where=[m.observed.start for m in wrong],
            )
        )

    # --- timing: evenness first, then direction ---
    measured = [m for m in matched if m.semitones_off is not None]
    if len(measured) >= 4:
        errors = [m.timing_error for m in measured]
        average = sum(errors) / len(errors)
        spread = (sum((e - average) ** 2 for e in errors) / len(errors)) ** 0.5

        if spread > SPREAD_LIMIT:
            issues.append(
                Issue(
                    kind="timing_uneven",
                    count=len(measured),
                    priority=WEIGHTS["timing_uneven"] * (spread / SPREAD_LIMIT) * 4,
                    headline="Your timing is uneven",
                    detail=(
                        f"Notes land anywhere from {min(errors):+.2f}s to {max(errors):+.2f}s "
                        f"against the beat. Evenness matters more than speed, and it is the "
                        f"thing a metronome actually fixes."
                    ),
                    where=[m.observed.start for m in measured],
                )
            )
        elif average > alignment_module.ON_TIME:
            issues.append(
                Issue(
                    kind="dragging",
                    count=len(measured),
                    priority=WEIGHTS["dragging"] * len(measured) * 0.5,
                    headline="You're playing behind the beat",
                    detail=(
                        f"Consistently about {average:.2f}s late, but evenly so - which is "
                        f"a steady tempo in the wrong place rather than a timing problem. "
                        f"Usually fixed by starting the phrase earlier than feels right."
                    ),
                    where=[m.observed.start for m in measured],
                )
            )
        elif average < -alignment_module.ON_TIME:
            issues.append(
                Issue(
                    kind="rushing",
                    count=len(measured),
                    priority=WEIGHTS["rushing"] * len(measured) * 0.5,
                    headline="You're rushing",
                    detail=(
                        f"Consistently about {abs(average):.2f}s ahead of the beat, and "
                        f"evenly so. Rushing usually means the hand is tense - the fix is "
                        f"slower practice, not more counting."
                    ),
                    where=[m.observed.start for m in measured],
                )
            )

    # --- notes played that the tab never asked for ---
    if alignment.extra:
        quiet = [e for e in alignment.extra if e.loudness < 0.5 * _typical_loudness(matched)]
        if quiet and len(quiet) >= len(alignment.extra) / 2:
            issues.append(
                Issue(
                    kind="unwanted_ringing",
                    count=len(quiet),
                    priority=WEIGHTS["unwanted_ringing"] * len(quiet),
                    headline=f"{_plural(len(quiet), 'string')} rang that shouldn't have",
                    detail=(
                        "Quieter than the notes around them, which is the signature of a "
                        "string caught by accident rather than played on purpose - a "
                        "brushing pick or a finger not muting behind."
                    ),
                    where=[e.start for e in quiet],
                )
            )
        else:
            issues.append(
                Issue(
                    kind="extra",
                    count=len(alignment.extra),
                    priority=WEIGHTS["extra"] * len(alignment.extra),
                    headline=f"{_plural(len(alignment.extra), 'note')} weren't in the tab",
                    detail="Played at full volume, so these look deliberate - a misread rather than a slip.",
                    where=[e.start for e in alignment.extra],
                )
            )

    # --- notes never played at all ---
    if alignment.missing:
        share = len(alignment.missing) / total
        issues.append(
            Issue(
                kind="missing",
                count=len(alignment.missing),
                priority=WEIGHTS["missing"] * len(alignment.missing),
                headline=f"{_plural(len(alignment.missing), 'note')} never arrived",
                detail=(
                    "More than half the piece, so this is likely a different take than the "
                    "tab, or the tab is wrong."
                    if share > 0.5
                    else "Either skipped, or played too quietly to register."
                ),
                where=[e.start for e in alignment.missing],
            )
        )

    issues.sort(key=lambda i: i.priority, reverse=True)
    return issues


def _typical_loudness(matched):
    played = [m.observed.loudness for m in matched if m.observed.loudness]
    if not played:
        return 0.0
    return sorted(played)[len(played) // 2]


def what_first(issues):
    """Which issue to work on first, and why that one.

    Not simply the biggest. Something that makes the rest easier to hear or
    play comes first, because fixing it improves everything downstream.
    """
    if not issues:
        return None, "Nothing worth changing - play it again faster."

    foundational = {
        "dead_notes": "clean notes come before everything else - you cannot judge timing on notes that never sounded",
        "unwanted_ringing": "stray strings muddy everything else, and muting is a habit worth building early",
        "timing_uneven": "evenness underpins every other thing you will play",
    }
    for issue in issues:
        if issue.kind in foundational:
            return issue, foundational[issue.kind]
    return issues[0], "it is the most common problem in this take"
