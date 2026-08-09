"""Reading a tab, and working out what should be played and when.

The output is a list of Expected Events - the notes the player is *supposed* to
produce, each with a time and a frequency. That is the other half of the
comparison: `events.py` says what was played, this says what should have been,
and alignment puts them side by side.

# The format

We read a documented subset of **alphaTex**, the text tab format from the
alphaTab project (https://alphatab.net). Deliberately not a format of our own:
alphaTex already solves this, it is human-writable, creators may already know
it, and alphaTab can render it - which matters when the scrolling note lane
gets built.

Supported here:

    \\title, \\subtitle    free text, kept as metadata
    \\tempo 100           beats per minute
    \\tuning e4 b3 g3 d3 a2 e2    string 1 (thinnest) first
    :8                   sets the duration of the beats that follow
    7.1                  fret 7 on string 1
    (7.1 8.2)            those notes together, as one beat
    r                    a rest
    |                    bar line, purely a marker
    7.1{tu 3}            a triplet: three of these fit where two would
    7.1{h}               a technique marker, kept but not yet acted on

Beat effects in braces attach to the beat just before them, and alphaTex does
not carry them to the next beat - so every note of a triplet needs its own
{tu 3}. Verbose, but it is what the format says, and staying compatible means
alphaTab can render these files unchanged.

Not supported yet, and rejected loudly rather than misread: dotted notes,
repeats, and multiple tracks.

Everything is timed from the tempo, so timing is exact rather than guessed from
the spacing of characters - which is why plain ASCII tab is not enough.
"""

import re
from collections import namedtuple

from . import notes

# One note the tab says should be played.
ExpectedEvent = namedtuple(
    "ExpectedEvent",
    ["start", "duration", "string", "fret", "midi", "hz", "note", "techniques"],
)

Tab = namedtuple("Tab", ["title", "tempo", "tuning", "events"])

# String 1 is the thinnest. This is standard E tuning.
STANDARD_TUNING = ("e4", "b3", "g3", "d3", "a2", "e2")

DEFAULT_TEMPO = 100
DEFAULT_DURATION = 8  # eighth notes, until the tab says otherwise
MAX_FRET = 24

NOTE_TOKEN = re.compile(r"^(\d{1,2})\.(\d)$")
DURATION_TOKEN = re.compile(r"^:(\d{1,3})$")


class TabError(ValueError):
    """A tab that could not be read, with a message aimed at whoever wrote it."""


def _beat_seconds(duration, tempo):
    """How long one beat of the given duration lasts, in seconds.

    Duration is written the way musicians write it: 4 is a quarter note, 8 an
    eighth, 16 a sixteenth. A quarter note is one beat of the tempo.
    """
    return (4.0 / duration) * (60.0 / tempo)


def _tuning_to_midi(tuning):
    try:
        return [notes.name_to_midi(name) for name in tuning]
    except ValueError as problem:
        raise TabError(f"bad tuning: {problem}") from None


def parse(text):
    """Read tab text and return a Tab, with every note timed in seconds."""
    title = None
    tempo = DEFAULT_TEMPO
    tuning = STANDARD_TUNING
    music = []

    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped == "." or stripped.startswith("//"):
            continue
        if not stripped.startswith("\\"):
            music.append(stripped)
            continue

        command, _, argument = stripped[1:].partition(" ")
        command, argument = command.lower(), argument.strip()
        if command == "title":
            title = argument.strip('"')
        elif command == "subtitle":
            pass  # kept for compatibility, nothing downstream needs it yet
        elif command == "tempo":
            try:
                tempo = float(argument)
            except ValueError:
                raise TabError(f"line {number}: tempo should be a number, got {argument!r}") from None
            if tempo <= 0:
                raise TabError(f"line {number}: tempo must be greater than zero")
        elif command == "tuning":
            parts = argument.split()
            if len(parts) < 4:
                raise TabError(
                    f"line {number}: tuning needs one note per string, thinnest first, "
                    f"like 'e4 b3 g3 d3 a2 e2'"
                )
            tuning = tuple(parts)
        else:
            raise TabError(
                f"line {number}: '\\{command}' is not supported yet. "
                f"Supported: \\title, \\subtitle, \\tempo, \\tuning"
            )

    open_midi = _tuning_to_midi(tuning)
    events = _read_music(" ".join(music), tempo, open_midi)
    return Tab(title=title, tempo=tempo, tuning=tuning, events=events)


def _read_music(text, tempo, open_midi):
    tokens = re.findall(r"\(|\)|\{[^}]*\}|[^\s(){}]+", text)
    events = []
    duration = DEFAULT_DURATION
    clock = 0.0
    chord = None      # collects notes while inside parentheses
    beat_from = None  # where in `events` the most recent beat started
    beat_length = 0.0 # and how long that beat was assumed to be

    def emit(beat_notes):
        """Add one beat's worth of notes and move the clock past it."""
        nonlocal clock, beat_from, beat_length
        beat_from, beat_length = len(events), _beat_seconds(duration, tempo)
        events.extend(
            _make_event(clock, beat_length, string, fret, open_midi)
            for fret, string in beat_notes
        )
        clock += beat_length

    def rest():
        nonlocal clock, beat_from, beat_length
        beat_from, beat_length = len(events), _beat_seconds(duration, tempo)
        clock += beat_length

    for token in tokens:
        if token == "|":
            continue

        if token.startswith("{"):
            # A beat effect, which attaches to the beat just before it.
            if beat_from is None:
                raise TabError(f"{token!r} has no beat before it to attach to")
            parts = token[1:-1].split()
            if not parts:
                raise TabError("an empty {} - put an effect inside, like {tu 3}")

            if parts[0].lower() == "tu":
                if len(parts) < 2 or not parts[1].isdigit():
                    raise TabError(f"{token!r} needs a number, like {{tu 3}} for triplets")
                count = int(parts[1])
                if count < 2:
                    raise TabError(f"{token!r}: a tuplet needs at least two notes")
                squeezed = beat_length * _tuplet_factor(count)
                clock += squeezed - beat_length  # it took less time than assumed
                for i in range(beat_from, len(events)):
                    events[i] = events[i]._replace(duration=round(squeezed, 4))
                beat_length = squeezed
            else:
                # Techniques like {h} for a hammer-on. Recorded rather than
                # acted on: onset detection will need them later, because a
                # hammer-on produces no pick attack to find.
                for i in range(beat_from, len(events)):
                    events[i] = events[i]._replace(
                        techniques=events[i].techniques + tuple(parts)
                    )
            continue

        if token == "(":
            if chord is not None:
                raise TabError("a '(' inside another '(' - chords cannot nest")
            chord = []
            continue

        if token == ")":
            if chord is None:
                raise TabError("a ')' with no matching '('")
            if not chord:
                raise TabError("an empty chord '()' - put at least one note inside")
            emit(chord)
            chord = None
            continue

        match = DURATION_TOKEN.match(token)
        if match:
            duration = int(match.group(1))
            if duration not in (1, 2, 4, 8, 16, 32, 64):
                raise TabError(
                    f"':{duration}' is not a note length. Use :1 :2 :4 :8 :16 :32 or :64"
                )
            continue

        if token.lower() == "r":
            if chord is not None:
                raise TabError("a rest cannot be inside a chord")
            rest()
            continue

        match = NOTE_TOKEN.match(token)
        if not match:
            raise TabError(
                f"{token!r} is not something this reader understands. Notes look like "
                f"'7.1' (fret 7, string 1), lengths like ':8', rests like 'r'"
            )

        fret, string = int(match.group(1)), int(match.group(2))
        if not 1 <= string <= len(open_midi):
            raise TabError(
                f"{token!r} refers to string {string}, but this tuning has "
                f"{len(open_midi)} strings (1 is the thinnest)"
            )
        if fret > MAX_FRET:
            raise TabError(f"{token!r} is above fret {MAX_FRET}")

        if chord is not None:
            chord.append((fret, string))
            continue

        emit([(fret, string)])

    if chord is not None:
        raise TabError("a '(' was never closed")

    return events


def _make_event(start, duration, string, fret, open_midi, techniques=()):
    midi = open_midi[string - 1] + fret
    return ExpectedEvent(
        start=round(start, 4),
        duration=round(duration, 4),
        string=string,
        fret=fret,
        midi=midi,
        hz=round(notes.midi_to_freq(midi), 2),
        note=notes.midi_to_name(midi),
        techniques=tuple(techniques),
    )


def _tuplet_factor(count):
    """How much a tuplet squeezes a beat.

    A triplet fits three notes where two would go, so each lasts two thirds as
    long. The general rule is the same idea: the notes fit into the space of the
    largest power of two below the count - five into four, seven into four.
    """
    fits_into = 1
    while fits_into * 2 <= count:
        fits_into *= 2
    return fits_into / count


BEATS_PER_BAR = 4  # everything here assumes 4/4; the reader has no time signature yet


def bar_length(chart):
    """How many seconds one bar lasts."""
    return BEATS_PER_BAR * 60.0 / chart.tempo


def bar_count(chart):
    if not chart.events:
        return 0
    last = chart.events[-1].start + chart.events[-1].duration
    return max(1, int(round(last / bar_length(chart) - 1e-6)))


def section(chart, first_bar, last_bar):
    """Just a few bars of the tab, rebased to start at zero.

    Practising is not playing a piece top to bottom - it is playing two bars
    forty times. This is what makes that possible, and it is also what makes
    a repeated failure visible: the same note going wrong on pass after pass
    is a fingering problem, where once is a slip.

    Bars are numbered from 1, and both ends are included.
    """
    if first_bar < 1 or last_bar < first_bar:
        raise TabError(f"bars {first_bar}-{last_bar} is not a range; count from bar 1")
    span = bar_length(chart)
    begin, end = (first_bar - 1) * span, last_bar * span
    chosen = [e for e in chart.events if begin - 1e-6 <= e.start < end - 1e-6]
    if not chosen:
        raise TabError(
            f"bars {first_bar}-{last_bar} have no notes in them "
            f"(this tab has {bar_count(chart)})"
        )
    return chart._replace(
        events=[e._replace(start=round(e.start - begin, 4)) for e in chosen]
    )


def at_tempo(chart, bpm):
    """The same music, played slower or faster.

    Practising under tempo is how anyone learns a hard passage, and it is also
    how you check whether this tool is telling the truth: slow enough, you can
    hear each note land and see whether the verdict matches.
    """
    if bpm <= 0:
        raise TabError("tempo must be greater than zero")
    stretch = chart.tempo / float(bpm)
    slowed = [
        event._replace(
            start=round(event.start * stretch, 4),
            duration=round(event.duration * stretch, 4),
        )
        for event in chart.events
    ]
    return chart._replace(tempo=float(bpm), events=slowed)


def load(path):
    """Read a tab from a file."""
    with open(path, encoding="utf-8") as f:
        return parse(f.read())
