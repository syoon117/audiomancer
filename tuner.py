"""Live tuner - prints the note you are playing, in real time.

Run it with:
    venv\\Scripts\\python.exe tuner.py
    venv\\Scripts\\python.exe tuner.py 40    to reach notes below standard tuning

The default only looks as low as 60 Hz, which covers standard tuning. Pass a
lower floor to read a drop tuning, a seven-string, or a string you suspect has
gone slack - but expect the occasional octave-down reading in exchange.
"""

import sys

from guitar import audio, notes, pitch

MIN_VOLUME = 0.004      # quieter than this is silence, don't bother analysing
MIN_CONFIDENCE = 0.35   # less certain than this isn't a clear note, stay quiet

LOWEST = float(sys.argv[1]) if len(sys.argv) > 1 else pitch.MIN_HZ

device = audio.find_input_device()
rate = audio.sample_rate(device)

print(f"Listening on: {audio.device_name(device)} at {rate} Hz")
print(f"Reading notes down to {LOWEST:.0f} Hz. Play a note! (Ctrl+C to stop)")

with audio.open_stream(device, rate) as stream:
    try:
        while True:
            samples = audio.read_block(stream, pitch.DEFAULT_CHUNK)
            if audio.loudness(samples) < MIN_VOLUME:
                continue
            result = pitch.detect(samples, rate, min_hz=LOWEST)
            if result.confidence < MIN_CONFIDENCE:
                continue
            name, cents = notes.freq_to_note(result.hz)
            print(
                f"  {name:<4} {result.hz:7.2f} Hz  {cents:+4d} cents"
                f"   confidence {result.confidence:.2f}"
            )
    except KeyboardInterrupt:
        print("\nDone listening.")
