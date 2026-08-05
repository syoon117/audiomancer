"""Turning frequencies into note names."""

import numpy as np

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

A4_HZ = 440.0  # concert pitch: the tuning-fork A, and everything else hangs off it


def freq_to_note(freq):
    """Convert a frequency in Hz into (note name, cents off).

    Cents are hundredths of a semitone - what a tuner needle shows. +0 means
    dead in tune, +50 means halfway to the next note up.

    The maths: every octave doubles the frequency and holds 12 notes, so
    counting notes from A4 is a base-2 logarithm.
    """
    midi_exact = 12 * np.log2(freq / A4_HZ) + 69  # 440 Hz = A4 = MIDI note 69
    midi = round(midi_exact)
    cents = round((midi_exact - midi) * 100)
    return midi_to_name(midi), cents


def freq_to_midi(freq):
    """Frequency in Hz to the nearest MIDI note number."""
    return int(round(12 * np.log2(freq / A4_HZ) + 69))


def midi_to_name(midi):
    """MIDI note number to a name like 'A2'. Middle C is C4, MIDI 60."""
    return NOTE_NAMES[midi % 12] + str(midi // 12 - 1)


def midi_to_freq(midi):
    """MIDI note number to frequency in Hz - the inverse of freq_to_note."""
    return A4_HZ * 2 ** ((midi - 69) / 12)


def name_to_midi(name):
    """A name like 'A2', 'e4' or 'C#3' to a MIDI note number.

    Case-insensitive, and accepts 'b' for flats ('Eb3'), since tunings get
    written both ways.
    """
    text = name.strip()
    if len(text) < 2:
        raise ValueError(f"{name!r} is not a note name - try something like 'E2' or 'C#3'")

    letter = text[0].upper()
    rest = text[1:]
    if letter not in "ABCDEFG":
        raise ValueError(f"{name!r} does not start with a note letter A-G")

    semitone = NOTE_NAMES.index(letter)
    while rest and rest[0] in "#b":
        semitone += 1 if rest[0] == "#" else -1
        rest = rest[1:]

    try:
        octave = int(rest)
    except ValueError:
        raise ValueError(f"{name!r} has no octave number - try 'E2' rather than 'E'") from None

    return semitone + 12 * (octave + 1)
