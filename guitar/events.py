"""Turning continuous audio into a list of discrete notes that were played.

The tuner answers "what pitch is sounding right now?" every fraction of a
second. That is not what a lesson needs. A lesson needs "you played these
notes, at these times, this hard" - which is what this module produces.

Everything downstream (comparing against a tab, spotting mistakes, feedback)
should read Events and nothing else. See docs/CONTRACTS.md.
"""

from collections import namedtuple

import numpy as np

from . import notes, pitch

# One note that was actually played. `note` and `cents` are None when a strike
# was heard but no clear pitch came out of it - a muted or dead note, which is
# real information, not a failure.
Event = namedtuple(
    "Event", ["start", "duration", "hz", "note", "cents", "loudness", "confidence"]
)

WINDOW = 2048   # samples per analysis frame (~43ms) - enough to see the spectrum
HOP = 512       # step between frames (~11ms) - how precisely we can place an onset

MIN_GAP = 0.06        # seconds; two onsets closer than this are one pick
# These three were tuned against tests/synthetic ground truth - see
# test_events.py. Changing them without running that test is how the detector
# quietly starts reporting dozens of notes that were never played.
PEAK_GUARD = 0.12     # seconds a candidate must be the loudest burst within
RISE_WINDOW = 0.04    # seconds of level compared either side of a candidate
RISE_RATIO = 1.10     # a pick must make the sound louder; a decaying tail cannot
LOCAL_RATIO = 3.0     # a pluck must be this many times the local typical flux
FLOOR_FRACTION = 0.2  # ...and this fraction of the recording's strongest bursts
ATTACK_SKIP = 0.025   # seconds of pick noise to step over before reading pitch
MIN_ANALYSIS = 4096   # samples; fewer than this and low notes can't be measured
CONTEXT = 4096        # samples of "what was already ringing" handed to the detector
LOUDNESS_WINDOW = 0.05  # seconds after the onset used to judge how hard it was hit
SILENCE = 0.002       # RMS below this counts as nothing playing


def _frames(samples, rate):
    """Slide over the audio and measure, for each frame, its level and spectral flux.

    Spectral flux is how much the spectrum GREW since the previous frame. A
    plucked string appears as a sudden burst of new frequency content, so flux
    spikes exactly when a note starts - even mid-chord, when the overall volume
    barely changes and a simple volume test would miss it entirely.
    """
    count = 1 + max(0, (len(samples) - WINDOW) // HOP)
    window = np.hanning(WINDOW)
    flux = np.zeros(count)
    level = np.zeros(count)
    previous = np.zeros(WINDOW // 2 + 1)
    for i in range(count):
        segment = samples[i * HOP : i * HOP + WINDOW]
        level[i] = np.sqrt(np.mean(segment ** 2))
        magnitude = np.abs(np.fft.rfft(segment * window))
        flux[i] = np.sum(np.maximum(magnitude - previous, 0))  # growth only
        previous = magnitude
    return flux, level


def find_onsets(samples, rate, sensitivity=1.0):
    """Return the times, in seconds, where notes start.

    A candidate has to clear two independent bars, and this pairing is the
    whole trick:

    * **Relative** - it must stand well above the typical flux around it, so a
      soft note in a quiet passage still counts.
    * **Absolute** - it must also be a decent fraction of the strongest bursts
      anywhere in the recording, so the gentle wobble inside one long ringing
      note never qualifies.

    The relative test alone was the original bug: during a five-second sustain
    every small fluctuation is large *compared to its neighbours*, so a single
    plucked string reported dozens of phantom notes.

    `sensitivity` scales both bars: below 1.0 finds more notes (and more false
    ones), above 1.0 is stricter.
    """
    flux, level = _frames(samples, rate)
    if len(flux) == 0:
        return []

    # A high percentile rather than the maximum, so one freak spike can't set
    # the bar for the whole recording.
    strongest = float(np.percentile(flux, 95))
    floor = FLOOR_FRACTION * strongest * sensitivity
    span = int(0.5 * rate / HOP)  # half a second of context on each side
    guard_frames = max(1, int(PEAK_GUARD * rate / HOP))
    rise_frames = max(1, int(RISE_WINDOW * rate / HOP))

    onsets = []
    last = -np.inf
    for i in range(1, len(flux) - 1):
        if level[i] < SILENCE:
            continue
        # Must be the biggest burst in its immediate neighbourhood. A plucked
        # string's spectrum keeps growing for a couple of hundred milliseconds
        # after the pick hits, so without this one note reports as four.
        guard = flux[max(0, i - guard_frames) : i + guard_frames + 1]
        if flux[i] < np.max(guard):
            continue
        near = flux[max(0, i - span) : i + span + 1]
        local = LOCAL_RATIO * float(np.median(near)) * sensitivity
        if flux[i] < max(floor, local):
            continue

        # A pick makes the sound LOUDER. A note fading away cannot, no matter
        # what its spectrum is doing. Without this, every plucked note spawns a
        # train of phantom notes down its own decay - each one quieter than the
        # last, which is exactly what the calibration recording showed.
        before = float(np.median(level[max(0, i - rise_frames) : i])) if i else 0.0
        after = float(np.max(level[i : i + rise_frames + 1]))
        if before > 0 and after < RISE_RATIO * before:
            continue

        time = i * HOP / rate
        if time - last < MIN_GAP:
            continue
        onsets.append(time)
        last = time
    return onsets


def _duration(samples, rate, start_sample):
    """How long the note rang: until it decays to a quarter of its initial level."""
    initial = np.sqrt(np.mean(samples[start_sample : start_sample + WINDOW] ** 2))
    floor = max(0.25 * initial, SILENCE)
    for i in range(start_sample, len(samples) - WINDOW, HOP):
        if np.sqrt(np.mean(samples[i : i + WINDOW] ** 2)) < floor:
            return (i - start_sample) / rate
    return (len(samples) - start_sample) / rate


def extract(samples, rate, sensitivity=1.0):
    """Full pipeline: audio in, list of Events out."""
    onset_times = find_onsets(samples, rate, sensitivity)
    events = []

    for index, start in enumerate(onset_times):
        onset_sample = int(start * rate)
        analysis_start = onset_sample + int(ATTACK_SKIP * rate)

        # Read pitch from the gap before the next note, so a fast run doesn't
        # get measured across two different notes.
        if index + 1 < len(onset_times):
            available = int(onset_times[index + 1] * rate) - analysis_start
        else:
            available = len(samples) - analysis_start
        length = int(np.clip(available, MIN_ANALYSIS, pitch.DEFAULT_CHUNK))
        segment = samples[analysis_start : analysis_start + length]
        if len(segment) < MIN_ANALYSIS:
            continue  # ran off the end of the recording

        # Hand the detector the audio from just before the pick as well, so it
        # can tell the new note apart from whatever is still ringing.
        context = samples[max(0, onset_sample - CONTEXT) : onset_sample]
        found = pitch.detect_new(segment, context, rate)
        name, cents = (None, None)
        if found.hz > 0:
            name, cents = notes.freq_to_note(found.hz)

        attack = samples[onset_sample : onset_sample + int(LOUDNESS_WINDOW * rate)]
        events.append(
            Event(
                start=round(start, 3),
                duration=round(_duration(samples, rate, onset_sample), 3),
                hz=round(found.hz, 2),
                note=name,
                cents=cents,
                loudness=round(float(np.sqrt(np.mean(attack ** 2))), 4),
                confidence=round(found.confidence, 2),
            )
        )
    return events
