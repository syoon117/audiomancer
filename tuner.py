"""Live tuner - prints the note you are playing, in real time.

Run it with:
    venv\\Scripts\\python.exe tuner.py
"""

from guitar import audio, notes, pitch

MIN_VOLUME = 0.004      # quieter than this is silence, don't bother analysing
MIN_CONFIDENCE = 0.35   # less certain than this isn't a clear note, stay quiet

device = audio.find_input_device()
rate = audio.sample_rate(device)

print(f"Listening on: {audio.device_name(device)} at {rate} Hz")
print("Play a note! (Ctrl+C to stop)")

with audio.open_stream(device, rate) as stream:
    try:
        while True:
            samples = audio.read_block(stream, pitch.DEFAULT_CHUNK)
            if audio.loudness(samples) < MIN_VOLUME:
                continue
            result = pitch.detect(samples, rate)
            if result.confidence < MIN_CONFIDENCE:
                continue
            name, cents = notes.freq_to_note(result.hz)
            print(
                f"  {name:<4} {result.hz:7.2f} Hz  {cents:+4d} cents"
                f"   confidence {result.confidence:.2f}"
            )
    except KeyboardInterrupt:
        print("\nDone listening.")
