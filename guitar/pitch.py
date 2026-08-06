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

# The default floor suits standard tuning. Lowering it globally is not free:
# with a wider search, ordinary notes start being reported an octave down, so
# the open D reads as D2 a third of the time. Callers who know the tuning is
# lower - a drop tuning, a seven-string, or a slack string being investigated -
# pass min_hz explicitly rather than everyone paying for it.
MIN_HZ = 60
MAX_HZ = 700    # above the highest fret we care about
HUM_HZ = (60, 120, 180)  # mains hum and its echoes - pickups act as antennas

# How much weaker the spectrum at a claimed pitch may be than at a multiple of
# it before we conclude the claimed pitch isn't really sounding.
SUPPORT_RATIO = 0.2

# How nearly as good a lower pitch must be before we prefer it over a higher
# one. Guards against reporting a note's own second harmonic as the note.
OCTAVE_TOLERANCE = 0.8


def _autocorrelation(samples, rate):
    """Shared machinery: how strongly the block repeats itself at each delay.

    Returns the normalised similarity curve, the raw spectrum, and the width of
    one spectrum bin in Hz.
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
        return None, spectrum, hz_per_bin
    return similarity / similarity[0], spectrum, hz_per_bin  # 1.0 = perfect repeat


def _interpolate(similarity, lag):
    """The true peak sits between two sample points; the neighbours say where."""
    a, b, c = similarity[lag - 1], similarity[lag], similarity[lag + 1]
    denom = a - 2 * b + c
    return 0.5 * (a - c) / denom if denom else 0.0


def detect(samples, rate, min_hz=MIN_HZ):
    """Return Pitch(hz, confidence) for one block of audio.

    Works by autocorrelation: "how long until this wave repeats itself?" The
    repeat length is the note's period, and 1/period is its frequency. This is
    what real tuners use - far harder to fool than hunting for the tallest
    spike in the spectrum, which loses to overtones and electrical noise.

    Confidence is how cleanly the wave repeats, from 0 to 1. Around 0.5+ is a
    ringing note; low values mean pick attack, mush, or two strings at once.
    """
    similarity, spectrum, hz_per_bin = _autocorrelation(samples, rate)
    if similarity is None:
        return NO_PITCH

    min_lag = int(rate / MAX_HZ)
    max_lag = int(rate / min_hz)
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

    # Sub-Hz precision instead of the 3 Hz the raw grid would give.
    freq = rate / (lag + _interpolate(similarity, lag))

    # Sanity check against the spectrum. When two notes ring together their
    # waveform repeats at a shared, much lower period, so autocorrelation
    # confidently reports a bass note nobody played - and it does this during
    # any fast run, where the previous note is still sounding. A real note has
    # actual energy at its own frequency, so if there is none there but plenty
    # at a multiple of it, that multiple is the note actually being played.
    magnitude = np.abs(spectrum)

    def support(f):
        centre = f / hz_per_bin
        low, high = int(centre) - 2, int(centre) + 3
        if low < 1 or high >= len(magnitude):
            return 0.0
        return float(np.max(magnitude[low:high]))

    here = support(freq)
    for multiple in (2, 3, 4):
        candidate = freq * multiple
        if candidate > MAX_HZ:
            break
        if here < SUPPORT_RATIO * support(candidate):
            freq = candidate
            here = support(freq)

    return Pitch(freq, float(similarity[lag]))


def _strongest_fundamental(magnitude, rate, window, low=70.0, high=MAX_HZ):
    """Find the pitch whose harmonic series best explains this spectrum.

    The catch, and it bit hard: a note an octave up explains the spectrum
    almost as well, because its harmonics are a subset of the real note's. On
    a guitar the fundamental is routinely quieter than the second harmonic, so
    scoring alone picks the octave above and reports B3 as A#4.

    So: score everything, then take the LOWEST pitch that explains the
    spectrum nearly as well as the best one does. Same principle the
    autocorrelation search uses - when two answers fit, the lower is the note
    and the higher is its own harmonic.
    """
    hz_per_bin = rate / window
    candidates = []
    freq = low
    while freq <= high:
        score = 0.0
        for harmonic in range(1, 6):
            centre = int(round(freq * harmonic / hz_per_bin))
            if centre + 2 >= len(magnitude):
                break
            score += float(np.max(magnitude[centre - 2 : centre + 3])) / harmonic
        candidates.append((freq, score))
        freq *= 2 ** (1 / 48)  # quarter-semitone steps

    if not candidates:
        return 0.0
    winner, best = max(candidates, key=lambda pair: pair[1])
    if best <= 0:
        return 0.0

    # Only octaves get second-guessed. An earlier version preferred *any*
    # lower pitch that scored well, which promptly read A2 as E2 - the two
    # share a harmonic, so E2 explained A2's spectrum well enough to win. The
    # error being corrected here is specifically "reported its own harmonic",
    # so only halves and quarters are considered.
    for divisor in (4, 2):
        target = winner / divisor
        if target < low:
            continue
        nearby = [
            (freq, score)
            for freq, score in candidates
            if abs(12 * np.log2(freq / target)) <= 1.0  # within a semitone
        ]
        if nearby:
            lower, lower_score = max(nearby, key=lambda pair: pair[1])
            if lower_score >= OCTAVE_TOLERANCE * best:
                return lower
    return winner


def detect_new(samples, previous, rate, window=4096, min_hz=MIN_HZ):
    """Pitch of the note that just STARTED, ignoring notes already ringing.

    `previous` is the audio from just before the pick landed. Whatever was
    already sounding appears in both blocks, so subtracting one spectrum from
    the other leaves mostly the new note behind.

    This matters more than it sounds. In any fast passage the previous notes
    are still ringing, and plain autocorrelation locks onto the shared period
    of the whole mixture - confidently reporting a bass note nobody played.

    The two methods are used for what each is good at: the subtraction decides
    *which* note it is, then autocorrelation pins down exactly where it sits,
    since the spectrum's frequency grid is far too coarse for low notes.
    """
    if previous is None or len(previous) < window or len(samples) < window:
        return detect(samples, rate, min_hz)

    shape = np.hanning(window)
    after = np.abs(np.fft.rfft(samples[:window] * shape))
    before = np.abs(np.fft.rfft(previous[-window:] * shape))
    appeared = np.maximum(after - before, 0)  # energy that wasn't there before

    # Only widen the coarse search when the caller actually asked for a lower
    # floor. Widening it by default costs accuracy on ordinary notes for no
    # benefit, which a regression test caught the moment it was tried.
    coarse_low = min_hz if min_hz < MIN_HZ else 70.0
    coarse = _strongest_fundamental(appeared, rate, window, low=coarse_low)
    if coarse <= 0:
        return detect(samples, rate, min_hz)

    similarity, _, _ = _autocorrelation(samples, rate)
    if similarity is None:
        return NO_PITCH

    # How far either side of the coarse estimate to search. The spectrum's grid
    # is a fixed number of Hz per bin, which is coarse for low notes and fine
    # for high ones - so low notes need a wide search to be pinned down, while
    # high notes need a narrow one, or the search escapes to a neighbouring
    # peak belonging to a different string that is still ringing.
    bin_semitones = 12 * np.log2(1 + (rate / window) / coarse)
    span = 2 ** (float(np.clip(1.5 * bin_semitones, 0.4, 2.5)) / 12)
    low_lag = max(1, int(rate / (coarse * span)))
    high_lag = min(len(similarity) - 2, int(rate / (coarse / span)) + 1)
    if high_lag <= low_lag:
        return detect(samples, rate, min_hz)

    lag = low_lag + int(np.argmax(similarity[low_lag:high_lag]))
    # Similarity can come out negative when the block isn't really periodic.
    # Clamp it: a negative confidence is meaningless to every reader of it.
    confidence = max(0.0, float(similarity[lag]))
    return Pitch(rate / (lag + _interpolate(similarity, lag)), confidence)
