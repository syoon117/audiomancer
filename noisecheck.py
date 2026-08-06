"""What is coming down the cable when you're NOT playing?

Guitar pickups are antennas. They pick up mains hum, screens, power supplies and
dimmer switches, and that noise sits underneath everything you play. Low notes
suffer worst, because the noise lives down there too.

This records a few seconds of silence - guitar plugged in, hands off - and says
what it found. Run it before a take you care about.

    venv\\Scripts\\python.exe noisecheck.py
"""

import sys

import numpy as np

from guitar import audio, notes

SECONDS = int(sys.argv[1]) if len(sys.argv) > 1 else 5
WINDOW = 32768

device = audio.find_input_device()
rate = audio.sample_rate(device)

print(f"Recording {SECONDS}s of silence. Guitar plugged in, hands off the strings.")
print("Don't play anything - we want to hear the noise, not you.\n")

blocks = []
with audio.open_stream(device, rate) as stream:
    for second in range(SECONDS):
        blocks.append(audio.read_block(stream, rate))
        print(f"  {SECONDS - second - 1}s left")

quiet = np.concatenate(blocks)
level = audio.loudness(quiet)
print(f"\nNoise floor: {level:.5f}")
if level < 0.001:
    print("  Very quiet - a clean input.")
elif level < 0.005:
    print("  Some noise, but well below a played note (about 0.05). Fine.")
else:
    print("  Loud enough to interfere with quiet notes. Worth chasing.")

magnitude = np.abs(np.fft.rfft(quiet[:WINDOW] * np.hanning(WINDOW)))
hz_per_bin = rate / WINDOW


def energy_at(freq):
    b = int(round(freq / hz_per_bin))
    if b < 2 or b + 2 >= len(magnitude):
        return 0.0
    return float(np.max(magnitude[b - 2 : b + 3]))


print("\nStrongest frequencies below 500 Hz:")
top = np.argsort(magnitude[: int(500 / hz_per_bin)])[-8:][::-1]
for b in top:
    freq = b * hz_per_bin
    if freq < 20:
        continue
    name, cents = notes.freq_to_note(freq) if freq > 20 else ("-", 0)
    print(f"  {freq:6.1f} Hz  (around {name})   strength {magnitude[b]:.1f}")

# Mains hum comes in a family: the mains frequency and whole multiples of it.
# Which family is present says which country's grid you are plugged into, and
# tells the detector which frequencies to ignore.
for mains in (50, 60):
    family = sum(energy_at(mains * h) for h in (1, 2, 3, 4))
    print(f"\n{mains} Hz mains family (hum at {mains}, {mains*2}, {mains*3}, {mains*4}): {family:.1f}")

fifty = sum(energy_at(50 * h) for h in (1, 2, 3, 4))
sixty = sum(energy_at(60 * h) for h in (1, 2, 3, 4))
print()
if max(fifty, sixty) < 1.0:
    print("No obvious mains hum. Good.")
elif fifty > sixty * 1.5:
    print("Looks like 50 Hz mains hum - the detector currently filters 60 Hz, so it")
    print("is filtering the wrong frequencies for this setup. Worth fixing.")
elif sixty > fifty * 1.5:
    print("Looks like 60 Hz mains hum, which is what the detector already filters.")
else:
    print("Both families present - probably broadband noise rather than mains hum.")

print("\nIf the noise is bad: turn away from your monitor, move the cable away from")
print("power leads, and try a different socket. Single-coil pickups hum most when")
print("pointed straight at a screen.")
