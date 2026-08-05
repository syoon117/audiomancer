"""Record a take where we KNOW the answer, so the detector can be measured on real audio.

The problem this solves: synthetic audio has ground truth but is unrealistically
clean, and real recordings are realistic but unlabelled - so there is nothing to
check the detector against. This produces real audio with a known answer, by
asking for a take simple enough that the truth is not in doubt.

You play a fixed number of separate notes, letting each ring out. That gives two
kinds of ground truth at once:

  * how many notes there are - so extra detections are countable
  * long stretches where NOTHING starts - which is exactly where the detector
    currently invents notes

Run it with:
    venv\\Scripts\\python.exe calibrate.py          (10 notes, the default)
    venv\\Scripts\\python.exe calibrate.py 6        (or however many you like)
"""

import json
import sys
import wave
from pathlib import Path

import numpy as np

from guitar import audio, events, notes

SECONDS = 40
HERE = Path(__file__).parent
WAV = HERE / "fixtures" / "calibration.wav"
LABELS = HERE / "fixtures" / "calibration.json"

expected = int(sys.argv[1]) if len(sys.argv) > 1 else 10

device = audio.find_input_device()
rate = audio.sample_rate(device)

print(f"Play exactly {expected} separate notes.")
print("Let each one ring out fully before the next. Any notes you like.")
print("The long ringing gaps are the point - that is where the bug lives.")
print(f"\nRecording up to {SECONDS}s. Press Ctrl+C when you have played all {expected}.\n")

chunks = []
with audio.open_stream(device, rate) as stream:
    try:
        for second in range(SECONDS):
            block = audio.read_block(stream, rate)
            chunks.append(block)
            bar = "#" * min(int(audio.loudness(block) * 300), 40)
            print(f"  {SECONDS - second - 1:2d}s left  |{bar:<40}|")
    except KeyboardInterrupt:
        print("\nStopped - saving.")

if not chunks:
    raise SystemExit("Nothing recorded - try again.")

take = np.clip(np.concatenate(chunks), -1.0, 1.0)
WAV.parent.mkdir(exist_ok=True)
with wave.open(str(WAV), "wb") as f:
    f.setnchannels(1)
    f.setsampwidth(2)
    f.setframerate(rate)
    f.writeframes((take * 32767).astype(np.int16).tobytes())

LABELS.write_text(
    json.dumps({"file": WAV.name, "expected_notes": expected, "rate": rate}, indent=2),
    encoding="utf-8",
)

# Immediately score the detector against what we know.
found = events.extract(take, rate)
print(f"\nSaved {WAV.name} ({len(take) / rate:.0f}s) and its labels.\n")
print(f"  you played:   {expected} notes")
print(f"  detector saw: {len(found)} notes")

if len(found) > expected:
    print(f"\n  {len(found) - expected} too many. Every note after a real one, in a gap,")
    print("  is the shimmer-inside-a-sustain bug we are hunting.")
elif len(found) < expected:
    print(f"\n  {expected - len(found)} missing - the opposite problem, also worth knowing.")
else:
    print("\n  Exact match on real audio.")

print("\n  what it reported:")
for e in found:
    print(f"    {e.start:6.2f}s  {str(e.note):<5} loud {e.loudness:.3f}  conf {e.confidence:.2f}")
