"""Checking whether the notes a tab asks for actually sounded.

The other way round from `events.py`. That module listens to the audio and
works out what was played, knowing nothing. This one starts from the tab and
asks a much smaller question of each note: *was this frequency sounding, around
here?*

That difference matters more than it sounds. On a real recording, a softly
plucked A string over a still-ringing low E was invisible to onset detection -
there was barely any new energy to find. Asked directly whether A2 was present,
it scored six times its surroundings. Unmistakable.

Working out what an unknown note is requires enough evidence to tell it from
every other note. Confirming a known one only requires seeing it. That is why
the tab makes this tractable, and it is the whole strategy of the project.

This module also answers the question the project exists for: **what else is
ringing that shouldn't be?** Checking a handful of strings the player might
have caught by accident is a short list of yes-or-no questions, not the
open-ended problem of transcribing a chord.
"""

from collections import namedtuple

import numpy as np

from . import notes

# expected  - the ExpectedEvent being checked
# played    - our verdict
# strength  - how strongly it was present, relative to its surroundings.
#             around 1.0 means nothing there; higher is more certain
# at        - the moment within the search window where it was clearest
Confirmation = namedtuple("Confirmation", ["expected", "played", "strength", "at"])

# note, strength, when - a string sounding that the tab never asked for
Stray = namedtuple("Stray", ["note", "hz", "strength", "at"])

WINDOW = 16384      # samples analysed at once: fine frequency resolution
SEARCH = 0.30       # seconds either side of the expected time to look
STEP = 0.05         # how finely to search within that
PRESENT = 2.0       # strength above which we call a note present
STRAY_PRESENT = 3.0 # stricter for strays: a false accusation costs more
SUSTAIN = 5.0       # seconds a string may still ring from its own earlier note
AUDIBLE = 0.05      # a stray must be at least this loud next to the real note
FLOOR_HZ = 70.0     # below the lowest note in standard tuning; only junk lives here


def _measure(samples, rate, at, freq):
    """Return (strength, energy) for `freq` sounding at `at`.

    `strength` compares this note's first three harmonics against the same
    measurement a few semitones either side, where a different note would live.
    Near 1.0 means nothing is here.

    `energy` is the raw amount, which `strength` alone cannot tell you: a
    barely-audible note in a silent neighbourhood scores a huge ratio. Both are
    needed - one says "this pitch specifically", the other says "audibly".
    """
    start = int(at * rate)
    if start < 0 or start + WINDOW > len(samples):
        return 0.0, 0.0
    magnitude = np.abs(np.fft.rfft(samples[start : start + WINDOW] * np.hanning(WINDOW)))
    hz_per_bin = rate / WINDOW

    def energy_at(f):
        b = int(round(f / hz_per_bin))
        if b < 2 or b + 2 >= len(magnitude):
            return 0.0
        return float(np.max(magnitude[b - 2 : b + 3]))

    def series(f):
        # Five harmonics, not three. A guitar's low strings put very little
        # energy in the fundamental itself - a low E measured here had 22 at
        # 82 Hz but 90 at its second harmonic - so a measurement leaning on the
        # fundamental is leaning on the weakest evidence available, exactly
        # where the notes are hardest to confirm.
        return sum(energy_at(f * h) / h for h in (1, 2, 3, 4, 5))

    here = series(freq)
    # Compare against several pitches either side, and take a low quantile
    # rather than the middle. One or two of those neighbours can be polluted by
    # something unrelated - a resonance, a rattle, another string's harmonic -
    # and a median of four is easily dragged upward by two of them, which is
    # enough to hide a note that really is there.
    #
    # Neighbours below FLOOR_HZ are skipped entirely. Instruments and rooms put
    # all sorts of junk down there - one guitar tested against this had a
    # persistent tone at 52 Hz, several times louder than the note that excited
    # it - and none of it is a note anyone can play. Comparing a low string
    # against that region hid the string.
    candidates = [
        series(freq * 2 ** (k / 12))
        for k in (-6, -5, -4, -3, 3, 4, 5, 6)
        if freq * 2 ** (k / 12) >= FLOOR_HZ
    ]
    if not candidates:
        return 0.0, here
    around = sorted(candidates)
    baseline = around[len(around) // 4]
    return here / (baseline + 1e-9), here


def _presence(samples, rate, at, freq):
    """How strongly `freq` is sounding at `at`, relative to its neighbourhood."""
    return _measure(samples, rate, at, freq)[0]


def _masked_by(freq, sounding, cents=35):
    """Is `freq` indistinguishable from a harmonic of something already ringing?

    A low E produces 247 Hz and 330 Hz as its own third and fourth harmonics -
    which are precisely the open B and open high E. So while the low E rings,
    no measurement can say whether those strings are also sounding. The honest
    answer is to decline the question rather than guess, because the cost of
    accusing a player of a mistake they did not make is high.
    """
    for f0 in sounding:
        if f0 <= 0:
            continue
        for harmonic in range(1, 9):
            partial = f0 * harmonic
            if partial <= 0:
                continue
            if abs(1200 * np.log2(freq / partial)) <= cents:
                return True
    return False


def _best_presence(samples, rate, around, freq, search=SEARCH):
    """Strongest presence within a window, and when it occurred."""
    best, when = 0.0, around
    steps = int(search / STEP)
    for k in range(-steps, steps + 1):
        at = around + k * STEP
        if at < 0:
            continue
        score = _presence(samples, rate, at, freq)
        if score > best:
            best, when = score, at
    return best, when


def confirm(samples, rate, expected, offset=0.0, threshold=PRESENT):
    """Check each expected note against the audio. Returns a Confirmation each."""
    results = []
    for want in expected:
        strength, when = _best_presence(samples, rate, want.start + offset, want.hz)
        results.append(
            Confirmation(
                expected=want,
                played=strength >= threshold,
                strength=round(strength, 2),
                at=round(when, 3),
            )
        )
    return results


def strays(samples, rate, expected, tuning, offset=0.0, threshold=STRAY_PRESENT):
    """Find strings ringing that the tab never asked for.

    Only the open strings are checked, not every note on the neck. A string
    caught by accident is nearly always an open one, and a short list of
    suspects is what makes this answerable at all.

    Two things stop this crying wolf. A string the tab asked for recently is
    *sustaining*, not straying - whether it should have been muted is a
    separate and harder question. And a stray has to be audible next to the
    note being played, not merely detectable: without that, the faintest trace
    above a quiet neighbourhood scores enormously and gets reported.
    """
    open_hz = [notes.midi_to_freq(notes.name_to_midi(name)) for name in tuning]
    found = []
    for want in expected:
        at = want.start + offset
        _, wanted_energy = _measure(samples, rate, at, want.hz)
        if wanted_energy <= 0:
            continue

        sounding = [want.hz] + [
            other.hz for other in expected if 0 <= want.start - other.start <= SUSTAIN
        ]
        recent = {
            other.midi
            for other in expected
            if 0 <= want.start - other.start <= SUSTAIN
        }
        for hz in open_hz:
            midi = notes.freq_to_midi(hz)
            if abs(midi - want.midi) < 1 or midi in recent:
                continue
            if _masked_by(hz, sounding):
                continue  # cannot be told apart from a note we know is sounding
            strength, energy = _measure(samples, rate, at, hz)
            if strength >= threshold and energy >= AUDIBLE * wanted_energy:
                found.append(
                    Stray(
                        note=notes.midi_to_name(midi),
                        hz=round(hz, 2),
                        strength=round(strength, 2),
                        at=round(at, 3),
                    )
                )
    return found


def find_offset(samples, rate, expected, search=3.0):
    """Work out how long after the recording began the player started.

    Tries whole-take shifts and keeps whichever makes the most of the tab's
    notes verifiable. Cheap, and far more robust than trusting the first onset.
    """
    if not expected:
        return 0.0
    best_offset, best_score = 0.0, -1.0
    steps = int(search / 0.1)
    for k in range(steps + 1):
        offset = k * 0.1
        score = sum(
            _presence(samples, rate, want.start + offset, want.hz) for want in expected
        )
        if score > best_score:
            best_offset, best_score = offset, score
    return round(best_offset, 2)
