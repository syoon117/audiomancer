"""Drawing the note lane.

Shared by `replay.py`, which reviews a finished take, and `play.py`, which
judges notes as you play them. Both show the same picture; they differ only in
where the verdicts come from.

Kept out of the `guitar/` package on purpose: that package is the engine and
knows nothing about screens. This file knows nothing about audio.
"""

import pygame

WIDTH, HEIGHT = 1100, 620
GUTTER = 62
LANE_TOP, LANE_GAP = 150, 62
PLAYHEAD = 330
PIXELS_PER_SECOND = 240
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
FLASH = (255, 255, 255)

# What a note can be, and how it looks once the playhead has passed it.
PENDING = "pending"
HEARD = "heard"
FAINT = "faint"
MISSED = "missed"
COLOURS = {HEARD: GREEN, FAINT: AMBER, MISSED: RED}

STRING_NAMES = ["1 e", "2 B", "3 G", "4 D", "5 A", "6 E"]


def fonts():
    return (
        pygame.font.SysFont("Segoe UI", 26, bold=True),
        pygame.font.SysFont("Consolas", 16),
    )


def draw(screen, font, small, chart, states, offset, now, header, footer, flash=0.0):
    """Render one frame.

    `states` is one of PENDING/HEARD/FAINT/MISSED per note in `chart.events`.
    `flash` is 0..1, a brief brightening of the playhead when a pick lands -
    immediate feedback while the pitch verdict is still being worked out.
    """
    screen.fill(INK)

    for i in range(6):
        y = LANE_TOP + i * LANE_GAP
        pygame.draw.rect(screen, PANEL, (0, y - NOTE_H // 2 - 4, WIDTH, NOTE_H + 8))
        pygame.draw.line(screen, LINE, (GUTTER, y), (WIDTH, y))

    for want, state in zip(chart.events, states):
        x = PLAYHEAD + (want.start + offset - now) * PIXELS_PER_SECOND
        if x < -NOTE_W or x > WIDTH + NOTE_W:
            continue
        y = LANE_TOP + (want.string - 1) * LANE_GAP
        rect = (int(x - NOTE_W / 2), int(y - NOTE_H / 2), NOTE_W, NOTE_H)
        colour = COLOURS.get(state)
        if colour:
            pygame.draw.rect(screen, colour, rect, border_radius=6)
            text = font.render(str(want.fret), True, INK)
        else:
            pygame.draw.rect(screen, PANEL, rect, border_radius=6)
            pygame.draw.rect(screen, LINE, rect, width=2, border_radius=6)
            text = font.render(str(want.fret), True, BRIGHT)
        screen.blit(
            text,
            (rect[0] + (NOTE_W - text.get_width()) // 2, rect[1] + (NOTE_H - text.get_height()) // 2),
        )

    # The gutter sits on top so notes leaving the screen slide behind the
    # string names rather than over them.
    pygame.draw.rect(screen, INK, (0, 0, GUTTER, HEIGHT))
    for i in range(6):
        y = LANE_TOP + i * LANE_GAP
        label = small.render(STRING_NAMES[i], True, TEXT)
        screen.blit(label, (14, y - label.get_height() // 2))

    top, bottom = LANE_TOP - 46, LANE_TOP + 5 * LANE_GAP + 46
    flash = min(1.0, max(0.0, flash))  # a colour channel over 255 is not a colour
    if flash > 0:
        glow = tuple(int(p + (f - p) * flash) for p, f in zip(PLAY, FLASH))
        pygame.draw.line(screen, glow, (PLAYHEAD, top), (PLAYHEAD, bottom), 3 + int(4 * flash))
    else:
        pygame.draw.line(screen, PLAY, (PLAYHEAD, top), (PLAYHEAD, bottom), 3)

    title, tally, tally_colour = header
    screen.blit(font.render(title, True, BRIGHT), (24, 28))
    if tally:
        screen.blit(font.render(tally, True, tally_colour), (24, 60))
    status = small.render(footer, True, TEXT)
    screen.blit(status, (WIDTH - status.get_width() - 24, 32))


def hint(screen, small, text):
    screen.blit(small.render(text, True, LINE), (24, HEIGHT - 30))


def banner(screen, font, small, lines):
    """A centred message - used for the count-in and the final score."""
    box = pygame.Surface((WIDTH, 200), pygame.SRCALPHA)
    box.fill((14, 18, 24, 225))
    screen.blit(box, (0, HEIGHT // 2 - 100))
    for i, (text, big) in enumerate(lines):
        surface = (font if big else small).render(text, True, BRIGHT if big else TEXT)
        screen.blit(surface, ((WIDTH - surface.get_width()) // 2, HEIGHT // 2 - 70 + i * 44))
