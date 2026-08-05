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

Not supported yet, and rejected loudly rather than misread: dotted notes,
tuplets, repeats, multiple tracks, and technique markers like {h}. Triplets
matter for real riffs and are the first thing to add.

Everything is timed from the tempo, so timing is exact rather than guessed from
the spacing of characters - which is why plain ASCII tab is not enough.
"""

import re
from collections import namedtuple

from . import notes

# One note the tab says should be played.
ExpectedEvent = namedtuple(
    "ExpectedEvent", ["start", "duration", "string", "fret", "midi", "hz", "note"]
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
    tokens = re.findall(r"\(|\)|[^\s()]+", text)
    events = []
    duration = DEFAULT_DURATION
    clock = 0.0
    chord = None  # collects notes while inside parentheses

    for token in tokens:
        if token == "|":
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
            length = _beat_seconds(duration, tempo)
            for fret, string in chord:
                events.append(_make_event(clock, length, string, fret, open_midi))
            clock += length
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
            clock += _beat_seconds(duration, tempo)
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

        length = _beat_seconds(duration, tempo)
        events.append(_make_event(clock, length, string, fret, open_midi))
        clock += length

    if chord is not None:
        raise TabError("a '(' was never closed")

    return events


def _make_event(start, duration, string, fret, open_midi):
    midi = open_midi[string - 1] + fret
    return ExpectedEvent(
        start=round(start, 4),
        duration=round(duration, 4),
        string=string,
        fret=fret,
        midi=midi,
        hz=round(notes.midi_to_freq(midi), 2),
        note=notes.midi_to_name(midi),
    )


def load(path):
    """Read a tab from a file."""
    with open(path, encoding="utf-8") as f:
        return parse(f.read())
