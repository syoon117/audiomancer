"""Talking to the audio interface.

Everything hardware-specific lives in this one file: finding the Scarlett,
opening a stream, reading blocks of samples. Nothing here knows what a note
is. If you ever change interfaces, this is the only file that changes.
"""

import numpy as np
import sounddevice as sd

# Re-exported so callers that need a raw stream - the live lane keeps its own
# rolling buffer - don't have to import sounddevice separately and risk
# opening the device differently from everything else here.
sd = sd

DEFAULT_DEVICE_NAME = "Focusrite"


def find_input_device(name_contains=DEFAULT_DEVICE_NAME):
    """Return the device number of a matching audio input.

    Searches by name instead of a fixed number, because Windows renumbers
    its devices every time you plug or unplug something.
    """
    for index, device in enumerate(sd.query_devices()):
        hostapi = sd.query_hostapis(device["hostapi"])["name"]
        if (
            name_contains in device["name"]
            and device["max_input_channels"] > 0
            and "WASAPI" in hostapi
        ):
            return index
    raise RuntimeError(f"No audio input matching {name_contains!r} - is it plugged in?")


def device_name(device):
    """Human-readable name of a device number."""
    return sd.query_devices(device)["name"]


def sample_rate(device):
    """How many samples per second this device runs at (48000 for the Scarlett)."""
    return int(sd.query_devices(device)["default_samplerate"])


def open_stream(device, rate):
    """Open an input stream.

    Always channels=2, even though the guitar is only in input 1. Asking this
    driver for a single channel returns a corrupted stream where every other
    sample is zero, which turns every pitch reading into garbage. We take the
    stereo pair and slice out the channel we want - see read_block.
    """
    return sd.InputStream(device=device, channels=2, samplerate=rate)


def read_block(stream, frames, channel=0):
    """Read `frames` samples. Returns one channel, or all of them if channel is None."""
    block, _ = stream.read(frames)
    if channel is None:
        return block
    return block[:, channel]


def loudness(samples):
    """Volume of a block: 0.0 is silence, 0.05 and up is a healthy pluck."""
    return float(np.sqrt(np.mean(samples ** 2)))
