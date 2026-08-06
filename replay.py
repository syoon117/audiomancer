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

from guitar import tab, verify

HERE = Path(__file__).parent
WIDTH, HEIGHT = 1100, 620
LANE_TOP, LANE_GAP = 150, 62
GUTTER = 62              # left strip holding the string names
PLAYHEAD = 330           # where "now" sits on screen
# Wide enough that triplets at 100bpm - a note every 0.2s - do not collide.
PIXELS_PER_SECOND = 250
NOTE_W, NOTE_H = 40, 34

INK = (14, 18, 24)
PANEL = (22, 28, 36)
LINE = (48, 58, 70)
TEXT = (150, 162, 176)
BRIGHT = (228, 234, 240)
GREEN = (78, 190, 138)
AMBER = (222, 168, 70)
RED = (206, 92, 78)
PLAY = (120, 190, 255)

STRING_NAMES = ["1 e", "2 B", "3 G", "4 D", "5 A", "6 E"]


def read_wav(path):
    with wave.open(str(path)) as f:
        rate = f.getframerate()
        raw = f.readframes(f.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767, rate


def verdicts(chart, samples, rate):
    """Analyse the whole take up front. Returns offset and a colour per note."""
    offset = verify.find_offset(samples, rate, chart.events)
    checked = verify.confirm(samples, rate, chart.events, offset=offset)
    marks = []
    for c in checked:
        if c.strength >= 2 * verify.PRESENT:
            marks.append((GREEN, "clean"))
        elif c.played:
            marks.append((GREEN, "ok"))
        elif c.strength >= 0.75 * verify.PRESENT:
            marks.append((AMBER, "faint"))
        else:
            marks.append((RED, "missed"))
    return offset, checked, marks


def draw(screen, font, small, chart, checked, marks, offset, now, playing):
    import pygame

    screen.fill(INK)

    # Lanes, one per string, thinnest at the top.
    for i in range(6):
        y = LANE_TOP + i * LANE_GAP
        pygame.draw.rect(screen, PANEL, (0, y - NOTE_H // 2 - 4, WIDTH, NOTE_H + 8))
        pygame.draw.line(screen, LINE, (GUTTER, y), (WIDTH, y))

    # Notes, scrolling toward the playhead.
    for want, (colour, label) in zip(chart.events, marks):
        x = PLAYHEAD + (want.start + offset - now) * PIXELS_PER_SECOND
        if x < -NOTE_W or x > WIDTH + NOTE_W:
            continue
        y = LANE_TOP + (want.string - 1) * LANE_GAP
        passed = want.start + offset <= now
        rect = (int(x - NOTE_W / 2), int(y - NOTE_H / 2), NOTE_W, NOTE_H)
        if passed:
            pygame.draw.rect(screen, colour, rect, border_radius=6)
            fret = font.render(str(want.fret), True, INK)
        else:
            pygame.draw.rect(screen, PANEL, rect, border_radius=6)
            pygame.draw.rect(screen, LINE, rect, width=2, border_radius=6)
            fret = font.render(str(want.fret), True, BRIGHT)
        screen.blit(fret, (rect[0] + (NOTE_W - fret.get_width()) // 2,
                           rect[1] + (NOTE_H - fret.get_height()) // 2))

    # The gutter goes on top, so notes sliding off the left disappear behind
    # the string names instead of running over them.
    pygame.draw.rect(screen, INK, (0, 0, GUTTER, HEIGHT))
    for i in range(6):
        y = LANE_TOP + i * LANE_GAP
        label = small.render(STRING_NAMES[i], True, TEXT)
        screen.blit(label, (14, y - label.get_height() // 2))

    # The playhead.
    pygame.draw.line(screen, PLAY, (PLAYHEAD, LANE_TOP - 46), (PLAYHEAD, LANE_TOP + 5 * LANE_GAP + 46), 3)

    # Running tally of what has gone past.
    done = [m for want, m in zip(chart.events, marks) if want.start + offset <= now]
    clean = sum(1 for c, _ in done if c is GREEN)
    title = font.render(chart.title or "", True, BRIGHT)
    screen.blit(title, (24, 28))
    if done:
        score = font.render(f"{clean} of {len(done)} clean", True, GREEN if clean == len(done) else TEXT)
        screen.blit(score, (24, 60))
    status = f"{now:5.1f}s" + ("" if playing else "   paused - press space")
    clock = small.render(status, True, TEXT)
    screen.blit(clock, (WIDTH - clock.get_width() - 24, 32))
    hint = small.render("space: play/pause    r: restart    esc: quit", True, LINE)
    screen.blit(hint, (24, HEIGHT - 30))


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
    offset, checked, marks = verdicts(chart, samples, rate)
    heard = sum(c.played for c in checked)
    print(f"{chart.title}: {heard} of {len(checked)} notes confirmed, take starts {offset:.1f}s in")

    import os

    if shot_at is not None:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    import pygame

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(f"Audiomancer - {chart.title}")
    font = pygame.font.SysFont("Segoe UI", 26, bold=True)
    small = pygame.font.SysFont("Consolas", 16)

    if shot_at is not None:
        draw(screen, font, small, chart, checked, marks, offset, shot_at, False)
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

        draw(screen, font, small, chart, checked, marks, offset, now, playing)
        pygame.display.flip()
        clock.tick(60)

    sd.stop()
    pygame.quit()


if __name__ == "__main__":
    main()
