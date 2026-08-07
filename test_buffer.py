"""Regression test for the live lane's rolling audio buffer.

Run after any change to play.py:
    venv\\Scripts\\python.exe test_buffer.py

No guitar and no interface needed. The buffer is the one part of the live lane
that is easy to get subtly wrong - it wraps around, it is written from the
audio thread and read from the drawing loop, and if it hands back the wrong
slice the lane silently judges the wrong moment. So it is tested on its own,
fed known numbers instead of a guitar.
"""

import sys

import numpy as np

from play import RollingBuffer

RATE = 1000  # a slow, easy-to-count rate
failures = []


def check(label, condition, detail=""):
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}{': ' + detail if detail else ''}")
    if not condition:
        failures.append(label)


def counting_buffer(seconds=2.0, add=0):
    """A buffer holding `seconds` of audio, filled with 0,1,2,3... so any slice
    can be checked against the numbers it should contain."""
    ring = RollingBuffer(RATE, seconds)
    if add:
        ring.add(np.arange(add, dtype=float))
    return ring


print("Reading back what was written\n")
ring = counting_buffer(add=1500)
check("the clock counts what arrived", ring.seconds() == 1.5, f"{ring.seconds()}s")

got = ring.slice_at(1.0, 200)
check("a slice starts where asked", got is not None and got[0] == 1000.0, f"starts at {got[0] if got is not None else None}")
check("and runs the right length", got is not None and len(got) == 200 and got[-1] == 1199.0)

print("\nWrapping around the end\n")
ring = counting_buffer(add=1500)
ring.add(np.arange(1500, 3200, dtype=float))  # past the 2000-sample capacity
check("the clock keeps counting past capacity", ring.seconds() == 3.2, f"{ring.seconds()}s")

got = ring.slice_at(2.5, 300)
check(
    "a slice spanning the wrap is still correct",
    got is not None and got[0] == 2500.0 and got[-1] == 2799.0,
    f"{got[0]}..{got[-1]}" if got is not None else "None",
)

print("\nAsking for audio that is gone or has not arrived\n")
check("audio older than the buffer returns nothing", ring.slice_at(0.5, 100) is None)
check("audio from the future returns nothing", ring.slice_at(3.1, 500) is None)
check("the newest audio is available", ring.slice_at(3.0, 200) is not None)

print("\nArriving in odd-sized blocks, as a real device does\n")
ring = RollingBuffer(RATE, 2.0)
sent, n = [], 0
rng = np.random.default_rng(0)
while n < 5000:
    size = int(rng.integers(37, 260))
    ring.add(np.arange(n, n + size, dtype=float))
    sent.append(size)
    n += size
check("everything arrived", ring.written == n, f"{ring.written} of {n}")
got = ring.slice_at((n - 500) / RATE, 400)
check(
    "and a late slice is still exact",
    got is not None and got[0] == float(n - 500) and got[-1] == float(n - 101),
    f"blocks of {min(sent)}-{max(sent)} samples",
)

print("\nLevel\n")
ring = RollingBuffer(RATE, 2.0)
ring.add(np.zeros(1000))
check("silence reads as silent", ring.level(0.1) == 0.0)
ring.add(np.ones(200) * 0.5)
check("a loud block raises the level", abs(ring.level(0.1) - 0.5) < 1e-9, f"{ring.level(0.1):.3f}")

print()
if failures:
    print(f"FAILED: {len(failures)} check(s) - {', '.join(failures)}")
    sys.exit(1)
print("PASSED: the rolling buffer behaves as expected.")
