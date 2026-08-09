"""Watch a take back against the tab, with every note marked as it passes.

Notes scroll right to left toward a playhead while the recording plays. Each
one is coloured by what Audiomancer heard: green if it was there, amber if it
was faint, red if it never arrived.

    venv\\Scripts\\python.exe replay.py tabs/somniomancer-intro.alphatex fixtures/recording.wav

There is no live listening here. The whole take is analysed first - which takes
about a fifth of a second - and the verdicts are known before the first note
plays. That is the honest way to build this: the live version has a latency
budget to respect, and this one does not.

    --shot 3.2 out.png   render a single frame and quit, for checking layout
"""

import sys
import wave
from pathlib import Path

import numpy as np

import lane
from guitar import tab, verify

HERE = Path(__file__).parent


def read_wav(path):
    with wave.open(str(path)) as f:
        rate = f.getframerate()
        raw = f.readframes(f.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767, rate


def verdicts(chart, samples, rate):
    """Analyse the whole take up front. Returns the offset and a state per note."""
    offset = verify.find_offset(samples, rate, chart.events)
    checked = verify.confirm(samples, rate, chart.events, offset=offset)
    states = []
    for c in checked:
        if c.played:
            states.append(lane.HEARD)
        elif c.strength >= 0.75 * verify.PRESENT:
            states.append(lane.FAINT)
        else:
            states.append(lane.MISSED)
    return offset, checked, states


def render(screen, font, small, chart, states, offset, now, playing):
    """A note keeps its verdict hidden until the playhead reaches it."""
    shown = [
        state if want.start + offset <= now else lane.PENDING
        for want, state in zip(chart.events, states)
    ]
    passed = [s for w, s in zip(chart.events, states) if w.start + offset <= now]
    heard = sum(1 for s in passed if s == lane.HEARD)
    tally = f"{heard} of {len(passed)} clean" if passed else ""
    colour = lane.GREEN if passed and heard == len(passed) else lane.TEXT
    footer = f"{now:5.1f}s" + ("" if playing else "   paused - press space")
    lane.draw(screen, font, small, chart, shown, offset, now,
              (chart.title or "", tally, colour), footer, tempo=chart.tempo)
    lane.hint(screen, small, "space: play/pause    r: restart    esc: quit")


def main():
    args = [a for a in sys.argv[1:]]
    shot_at, shot_path = None, None
    if "--shot" in args:
        i = args.index("--shot")
        shot_at, shot_path = float(args[i + 1]), args[i + 2]
        args = args[:i] + args[i + 3:]

    tab_path = Path(args[0]) if args else HERE / "tabs" / "somniomancer-intro.alphatex"
    wav_path = Path(args[1]) if len(args) > 1 else HERE / "fixtures" / "recording.wav"

    chart = tab.load(tab_path)
    samples, rate = read_wav(wav_path)
    offset, checked, states = verdicts(chart, samples, rate)
    heard = sum(c.played for c in checked)
    print(f"{chart.title}: {heard} of {len(checked)} notes confirmed, take starts {offset:.1f}s in")

    import os

    if shot_at is not None:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    pygame.init()
    screen = pygame.display.set_mode((lane.WIDTH, lane.HEIGHT))
    pygame.display.set_caption(f"Audiomancer - {chart.title}")
    font, small = lane.fonts()

    if shot_at is not None:
        render(screen, font, small, chart, states, offset, shot_at, False)
        pygame.image.save(screen, shot_path)
        print(f"saved a frame at {shot_at}s to {shot_path}")
        return

    import sounddevice as sd

    clock = pygame.time.Clock()
    now, playing, started = 0.0, False, None
    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_SPACE:
                    playing = not playing
                    if playing:
                        sd.play(samples[int(now * rate):], rate)
                        started = pygame.time.get_ticks() / 1000 - now
                    else:
                        sd.stop()
                elif event.key == pygame.K_r:
                    sd.stop()
                    now, playing = 0.0, False

        if playing:
            now = pygame.time.get_ticks() / 1000 - started
            if now > len(samples) / rate:
                playing = False

        render(screen, font, small, chart, states, offset, now, playing)
        pygame.display.flip()
        clock.tick(60)

    sd.stop()
    pygame.quit()


if __name__ == "__main__":
    main()
