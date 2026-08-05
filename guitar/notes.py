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
    return NOTE_NAMES[midi % 12] + str(midi // 12 - 1), cents
