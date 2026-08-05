"""The Guitar Coach engine.

Each module here does ONE job and knows as little as possible about the others:

    audio.py   talks to the sound card, hands back raw numbers
    pitch.py   turns raw numbers into a frequency
    notes.py   turns a frequency into a note name

The scripts in the project root (tuner.py, meter.py, record.py) are the
things you actually run. They import from here. Nothing in this package
prints, records, or decides what the app does - that keeps every piece
swappable on its own.
"""
