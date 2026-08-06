"""Record guitar to a WAV file so it can be analysed offline.

Recording once and testing against the file - instead of replaying live every
time - is what made the detector debuggable. Keep doing it.

Run it with:
    venv\\Scripts\\python.exe record.py

Saves to fixtures/recording.wav. It deliberately does NOT overwrite
fixtures/guitar_test.wav, which is the pinned reference the tests check
against. To promote a new recording to be the reference, rename it yourself.
"""

import sys
import wave
from pathlib import Path

import numpy as np

from guitar import audio

# `record.py open-strings 30` saves open-strings.wav and records for 30 seconds.
name = sys.argv[1] if len(sys.argv) > 1 else "recording"
SECONDS = int(sys.argv[2]) if len(sys.argv) > 2 else 20
OUTFILE = Path(__file__).parent / "fixtures" / f"{Path(name).stem}.wav"

device = audio.find_input_device()
rate = audio.sample_rate(device)

print(f"Recording up to {SECONDS} seconds from input 1...")
print("Play whatever you're testing - a riff, single notes, whatever. GO!")
print("(Ctrl+C stops early and still saves.)")

chunks = []
with audio.open_stream(device, rate) as stream:
    try:
        for second in range(SECONDS):
            samples = audio.read_block(stream, rate)  # one second at a time
            chunks.append(samples)
            print(f"  {SECONDS - second - 1:2d}s left   volume: {audio.loudness(samples):.3f}")
    except KeyboardInterrupt:
        print("Stopped early - saving what we captured so far.")

if not chunks:
    raise SystemExit("Nothing recorded - try again.")

recording = np.clip(np.concatenate(chunks), -1.0, 1.0)
OUTFILE.parent.mkdir(exist_ok=True)
with wave.open(str(OUTFILE), "wb") as f:
    f.setnchannels(1)
    f.setsampwidth(2)  # 16-bit, the standard WAV format
    f.setframerate(rate)
    f.writeframes((recording * 32767).astype(np.int16).tobytes())

print(f"Saved to {OUTFILE}")
