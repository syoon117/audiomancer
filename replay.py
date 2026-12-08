"""Watch a take back against the tab, with every note marked as it passes.

Notes scroll right to left toward a playhead while the recording plays. Each
one is coloured by what Audiomancer heard: green if it was there, amber if it
was faint, red if it never arrived.

    venv\\Scripts\\python.exe replay.py tabs/open-strings.alphatex fixtures/open-strings.wav

There is no live listening here. The whole take is analysed first - which takes
about a fifth of a second - and the verdicts are known before the first note
plays. That is the honest way to build this: the live version has a latency
budget to respect, and this one does not.

    --shot 3.2 out.png   render a single frame and quit, for checking layout
    venv\\Scripts\\python.exe replay.py takes/<name>.json   a take from play.py --record
      --pass 2             which pass of it (the last one by default)
    --gif out.gif        render the take to an animation, no window or sound
      --span 2 9           only these seconds of the recording
      --speed 2            play it back faster than it was played
      --title "..."        replace the tab's title on screen
      --caption "..."      a line of text along the bottom

Verdicts come from `guitar/judge.py`, the same code the live lane uses, so a
take reviewed here is judged exactly as it was while being played.
"""

import json
import sys
import wave
from pathlib import Path

import numpy as np

import lane
from guitar import judge, tab, verify

HERE = Path(__file__).parent


def read_wav(path):
    with wave.open(str(path)) as f:
        rate = f.getframerate()
        raw = f.readframes(f.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767, rate


def verdicts(chart, samples, rate, offset=None):
    """Judge the whole take up front, by exactly the rules the live lane uses.

    Until this went through `guitar/judge.py` the review view had rules of its
    own - older and more lenient ones - so watching a take back could show a
    different verdict from the one it got while being played.

    `offset` is where the chart starts in the recording. A take saved by
    `play.py --record` knows it exactly; anything else has it worked out.

    Returns the offset into the recording, then per note: a Verdict, a lane
    state and a short label.
    """
    if offset is None:
        offset = verify.find_offset(samples, rate, chart.events)
    quiet = max(verify.SILENCE, verify.ABOVE_NOISE * verify.noise_floor(samples, rate))
    windows, slack = judge.listening(chart, rate)
    picks = judge.Picks.from_recording(samples, rate)
    drift, found = 0.0, []
    for i, want in enumerate(chart.events):
        here = want.start + offset + drift

        def audio_at(shift, n, here=here):
            start = int(round((here + shift) * rate))
            if start < 0 or start + n > len(samples):
                return None
            return samples[start : start + n]

        v = judge.judge(
            audio_at, rate, want, windows[i], slack[i], quiet,
            ringing=judge.ringing_before(chart, want),
            rings=judge.rings_on(chart, i, [f.kind == judge.RIGHT for f in found]),
            picked_near=lambda shift, tol, here=here: picks.near(here + shift, tol),
        )
        found.append(v)
        if v.kind == judge.RIGHT:
            drift = float(np.clip(drift + v.found_at, -1.0, 1.0))
    states = [{judge.RIGHT: lane.HEARD, judge.WRONG: lane.MISSED}.get(v.kind, lane.FAINT) for v in found]
    return offset, found, states, [v.short for v in found]


def render(screen, font, small, chart, states, labels, offset, now, playing, caption=None):
    """A note keeps its verdict hidden until the playhead reaches it."""
    reached = [want.start + offset <= now for want in chart.events]
    shown = [state if r else lane.PENDING for state, r in zip(states, reached)]
    words = [label if r else "" for label, r in zip(labels, reached)]
    passed = [s for s, r in zip(states, reached) if r]
    heard = sum(1 for s in passed if s == lane.HEARD)
    tally = f"{heard} of {len(passed)} right" if passed else ""
    colour = lane.GREEN if passed and heard == len(passed) else lane.TEXT
    footer = f"{now:5.1f}s" + ("" if playing else "   paused - press space")
    lane.draw(screen, font, small, chart, shown, offset, now,
              (chart.title or "", tally, colour), footer, labels=words)
    lane.hint(screen, small, caption or "space: play/pause    r: restart    esc: quit")


def save_gif(path, screen, font, small, chart, states, labels, offset, start, end,
             fps=15, speed=1.0, scale=0.8, caption=None):
    """Render part of a take to an animated GIF, with no window and no sound.

    For showing the tool to someone without a guitar to hand: the recording is
    real, the verdicts are the live lane's, only the playback is offline.
    """
    import pygame
    from PIL import Image

    size = (int(lane.WIDTH * scale), int(lane.HEIGHT * scale))
    frames, palette = [], None
    for now in np.arange(start, end, speed / fps):
        render(screen, font, small, chart, states, labels, offset, float(now), True, caption)
        frame = Image.frombytes("RGB", screen.get_size(), pygame.image.tostring(screen, "RGB"))
        frame = frame.resize(size, Image.LANCZOS)
        # One palette for the whole animation, or the colours shimmer.
        if palette is None:
            palette = frame.quantize(colors=96)
        frames.append(frame.quantize(palette=palette))
    frames[0].save(path, save_all=True, append_images=frames[1:],
                   duration=int(1000 / fps), loop=0, optimize=True)
    return len(frames)


def take_option(args, name, count):
    """Pull `--name value...` out of the argument list. Returns (values, rest)."""
    if name not in args:
        return None, args
    i = args.index(name)
    return args[i + 1 : i + 1 + count], args[:i] + args[i + 1 + count :]


def main():
    args = list(sys.argv[1:])
    shot, args = take_option(args, "--shot", 2)
    gif, args = take_option(args, "--gif", 1)
    span, args = take_option(args, "--span", 2)
    speed, args = take_option(args, "--speed", 1)
    caption, args = take_option(args, "--caption", 1)
    title, args = take_option(args, "--title", 1)

    which, args = take_option(args, "--pass", 1)

    if args and args[0].endswith(".json"):
        # A take saved by `play.py --record`: the tab, the bars, the tempo and
        # the exact moment each pass began are all known, so nothing is guessed.
        take = json.loads(Path(args[0]).read_text(encoding="utf-8"))
        passes = [p for p in take["passes"] if not p["drill"]]
        if not passes:
            raise SystemExit("That take has no complete passes of the music.")
        chosen = passes[int(which[0]) - 1] if which else passes[-1]
        chart = tab.load(HERE / take["tab"])
        if take["bars"]:
            chart = tab.section(chart, *take["bars"])
        chart = tab.at_tempo(chart, chosen["bpm"])
        samples, rate = read_wav(Path(args[0]).with_suffix(".wav"))
        known_offset = chosen["start"]
    else:
        tab_path = Path(args[0]) if args else HERE / "tabs" / "open-strings.alphatex"
        wav_path = Path(args[1]) if len(args) > 1 else HERE / "fixtures" / "open-strings.wav"
        chart = tab.load(tab_path)
        samples, rate = read_wav(wav_path)
        known_offset = None

    if title:
        chart = chart._replace(title=title[0])
    offset, found, states, labels = verdicts(chart, samples, rate, known_offset)
    right = sum(v.kind == judge.RIGHT for v in found)
    print(f"{chart.title}: {right} of {len(found)} right, take starts {offset:.1f}s in")
    for want, v in zip(chart.events, found):
        print(f"  {want.start + offset:6.2f}s  {want.note:<4} string {want.string} fret {want.fret:<2} "
              f" {v.reason:<19} strength {v.strength:8.2f}  rise {v.rise:5.2f}")

    import os

    if shot or gif:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    pygame.init()
    screen = pygame.display.set_mode((lane.WIDTH, lane.HEIGHT))
    pygame.display.set_caption(f"Audiomancer - {chart.title}")
    font, small = lane.fonts()
    words = caption[0] if caption else None

    if shot:
        render(screen, font, small, chart, states, labels, offset, float(shot[0]), False, words)
        pygame.image.save(screen, shot[1])
        print(f"saved a frame at {shot[0]}s to {shot[1]}")
        return

    if gif:
        if span:
            start, end = float(span[0]), float(span[1])
        elif known_offset is not None:
            # A recorded take: just the chosen pass, with a moment either side.
            last = chart.events[-1]
            start, end = max(0.0, offset - 1.0), offset + last.start + last.duration + 1.5
        else:
            start, end = 0.0, len(samples) / rate
        count = save_gif(gif[0], screen, font, small, chart, states, labels, offset,
                         start, end, speed=float(speed[0]) if speed else 1.0, caption=words)
        print(f"saved {count} frames to {gif[0]}")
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

        render(screen, font, small, chart, states, labels, offset, now, playing)
        pygame.display.flip()
        clock.tick(60)

    sd.stop()
    pygame.quit()


if __name__ == "__main__":
    main()
