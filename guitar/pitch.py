"""Working out what pitch a block of audio contains.

This is the heart of the tool. It was validated against ReaTune in REAPER on
2026-08-03 and agreed within a few cents on all six open strings.
"""

from collections import namedtuple

import numpy as np

# ~1/6 of a second of audio: long enough to pin down a low note, short enough
# that the readout still feels live
DEFAULT_CHUNK = 8192

# What detect() hands back. It unpacks like a plain tuple - `hz, conf = ...` -
# but you can also say result.hz, which is easier to read.
Pitch = namedtuple("Pitch", ["hz", "confidence"])

NO_PITCH = Pitch(0.0, 0.0)

MIN_HZ = 60     # below the lowest guitar note
MAX_HZ = 700    # above the highest fret we care about
HUM_HZ = (60, 120, 180)  # mains hum and its echoes - pickups act as antennas


def detect(samples, rate):
    """Return Pitch(hz, confidence) for one block of audio.

    Works by autocorrelation: "how long until this wave repeats itself?" The
    repeat length is the note's period, and 1/period is its frequency. This is
    what real tuners use - far harder to fool than hunting for the tallest
    spike in the spectrum, which loses to overtones and electrical noise.

    Confidence is how cleanly the wave repeats, from 0 to 1. Around 0.5+ is a
    ringing note; low values mean pick attack, mush, or two strings at once.
    """
    x = samples - np.mean(samples)

    # Padding to double length keeps the self-similarity maths honest at long
    # lags; the Hann window fades the block's edges so they don't smear.
    spectrum = np.fft.rfft(x * np.hanning(len(x)), n=2 * len(x))
    power = np.abs(spectrum) ** 2

    hz_per_bin = rate / (2 * len(x))
    for hum in HUM_HZ:
        power[int((hum - 3) / hz_per_bin) : int((hum + 3) / hz_per_bin) + 1] = 0
    power[: int(40 / hz_per_bin)] = 0           # sub-audio rumble
    power[int(1500 / hz_per_bin) :] = 0         # above the fretboard

    # Maths shortcut: the inverse FFT of the power spectrum IS the
    # self-similarity curve, computed in one step instead of a slow loop.
    similarity = np.fft.irfft(power)[: len(x)]
    if similarity[0] <= 0:
        return NO_PITCH
    similarity = similarity / similarity[0]  # 1.0 would be a perfect repeat

    min_lag = int(rate / MAX_HZ)
    max_lag = int(rate / MIN_HZ)
    window = similarity[min_lag:max_lag]
    best = float(np.max(window))
    if best <= 0:
        return NO_PITCH

    # Anti-octave rule: a note also repeats at twice its true period, so the
    # single best peak can sit an octave too low. Take the FIRST peak that is
    # nearly as good as the best, scanning from short periods upward.
    for i in range(1, len(window) - 1):
        if window[i] >= 0.85 * best and window[i] >= window[i - 1] and window[i] >= window[i + 1]:
            lag = min_lag + i
            break
    else:
        return NO_PITCH

    # The true peak sits between two sample points; the neighbours tell us
    # where, which is the difference between 3 Hz resolution and sub-Hz.
    a, b, c = similarity[lag - 1], similarity[lag], similarity[lag + 1]
    denom = a - 2 * b + c
    shift = 0.5 * (a - c) / denom if denom else 0.0
    return Pitch(rate / (lag + shift), float(similarity[lag]))
