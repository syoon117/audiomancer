"""Live volume meter for both Scarlett inputs.

The "is any sound arriving at all?" tool - the first thing to reach for when
something seems broken, because it has no pitch logic to go wrong.

Run it with:
    venv\\Scripts\\python.exe meter.py
"""

from guitar import audio

device = audio.find_input_device()
rate = audio.sample_rate(device)

print("Live volume meter - play your guitar! (Ctrl+C to stop)")

with audio.open_stream(device, rate) as stream:
    try:
        while True:
            block = audio.read_block(stream, rate // 10, channel=None)  # both inputs
            vol1 = audio.loudness(block[:, 0])
            vol2 = audio.loudness(block[:, 1])
            bar1 = "#" * min(int(vol1 * 400), 40)
            bar2 = "#" * min(int(vol2 * 400), 40)
            print(f"in1 {vol1:.4f} |{bar1:<40}|   in2 {vol2:.4f} |{bar2:<40}|")
    except KeyboardInterrupt:
        print("\nDone.")
