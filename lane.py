"""Drawing the note lane.

Shared by `replay.py`, which reviews a finished take, and `play.py`, which
judges notes as you play them. Both show the same picture; they differ only in
where the verdicts come from.

Kept out of the `guitar/` package on purpose: that package is the engine and
knows nothing about screens. This file knows nothing about audio.
"""

import numpy as np
import pygame

WIDTH, HEIGHT = 1100, 620
GUTTER = 62
LANE_TOP, LANE_GAP = 190, 62   # room above for the timing ball's arc
HOP_HEIGHT = 34                # how high the ball arcs between notes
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

# A tint per string, so a glance tells you which lane you are looking at
# without reading the labels. Thin strings bright and cool, thick strings warm.
STRING_TINT = [
    (108, 176, 255),
    (126, 200, 226),
    (150, 214, 170),
    (222, 200, 128),
    (226, 160, 118),
    (216, 130, 130),
]


def note_position(want, offset, now):
    """Where a note is drawn on screen at this moment."""
    x = PLAYHEAD + (want.start + offset - now) * PIXELS_PER_SECOND
    y = LANE_TOP + (want.string - 1) * LANE_GAP
    return x, y


def ball_path(chart, offset, now, steps=14):
    """The timing ball's position, and the arc it is about to travel.

    It hops from note to note, landing on each one exactly as that note reaches
    the line - so it shows which note is next, on which string, and how long
    until it arrives. Bouncing in place at the playhead only ever told you what
    a metronome would.

    Returns (position, trail) or None before the first note.
    """
    events = chart.events
    if not events:
        return None

    # Which note has just gone, and which is coming.
    coming = next((i for i, e in enumerate(events) if e.start + offset > now), None)
    if coming is None:
        return None
    if coming == 0:
        # Before the first note: fall in from above, arriving with it.
        target = events[0]
        tx, ty = note_position(target, offset, now)
        lead = min(1.0, max(0.0, (target.start + offset - now) / 1.0))
        here = (tx, ty - 90 * lead)
        trail = [(tx, ty - 90 * lead * (1 - k / steps)) for k in range(steps + 1)]
        return here, trail

    last, nxt = events[coming - 1], events[coming]
    span = (nxt.start - last.start) or 0.001
    progress = min(1.0, max(0.0, (now - (last.start + offset)) / span))

    def at(p):
        ax, ay = note_position(last, offset, now)
        bx, by = note_position(nxt, offset, now)
        x = ax + (bx - ax) * p
        y = ay + (by - ay) * p
        return x, y - HOP_HEIGHT * 4 * p * (1 - p)  # arc over, land on the note

    return at(progress), [at(progress + (1 - progress) * k / steps) for k in range(steps + 1)]


def bring_to_front():
    """Put the window in front of whatever is already on screen.

    A practice tool that opens behind your editor is a practice tool you think
    failed to start - which happened twice before this existed. Raised rather
    than focus-stolen, so it appears without swallowing your next keystroke.

    Windows-specific and deliberately silent if anything goes wrong: a window
    that opens in the wrong place is a nuisance, a crash on startup is not.
    """
    try:
        import ctypes

        hwnd = pygame.display.get_wm_info()["window"]
        user32 = ctypes.windll.user32
        user32.ShowWindow(hwnd, 9)                              # SW_RESTORE
        keep = 0x0001 | 0x0002                                  # NOSIZE | NOMOVE
        user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, keep)         # HWND_TOPMOST
        user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, keep)         # ...and release
        user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def fonts():
    return (
        pygame.font.SysFont("Segoe UI", 26, bold=True),
        pygame.font.SysFont("Consolas", 16),
    )


def draw(screen, font, small, chart, states, offset, now, header, footer, flash=0.0, labels=None):
    """Render one frame.

    `states` is one of PENDING/HEARD/FAINT/MISSED per note in `chart.events`.
    `flash` is 0..1, a brief brightening of the playhead when a pick lands -
    immediate feedback while the pitch verdict is still being worked out.
    `labels`, if given, is a few words per note - "heard D4", "ringing" - shown
    under any note that has been judged. A red note that says what you played
    instead is something you can act on; a red note alone is only a score.
    """
    screen.fill(INK)

    for i in range(6):
        y = LANE_TOP + i * LANE_GAP
        pygame.draw.rect(screen, PANEL, (0, y - NOTE_H // 2 - 4, WIDTH, NOTE_H + 8))
        pygame.draw.line(screen, LINE, (GUTTER, y), (WIDTH, y))

    for index, (want, state) in enumerate(zip(chart.events, states)):
        x = PLAYHEAD + (want.start + offset - now) * PIXELS_PER_SECOND
        # Notes are as long as they are held, so the shape shows how long to
        # let each one ring rather than only when to strike it.
        held = max(NOTE_W, int(want.duration * PIXELS_PER_SECOND) - 4)
        if x + held < 0 or x > WIDTH + NOTE_W:
            continue
        y = LANE_TOP + (want.string - 1) * LANE_GAP
        rect = (int(x - NOTE_W / 2), int(y - NOTE_H / 2), held, NOTE_H)
        colour = COLOURS.get(state)
        if colour:
            pygame.draw.rect(screen, colour, rect, border_radius=8)
            text = font.render(str(want.fret), True, INK)
        else:
            tint = STRING_TINT[want.string - 1]
            body = tuple(int(p + (t - p) * 0.18) for p, t in zip(PANEL, tint))
            pygame.draw.rect(screen, body, rect, border_radius=8)
            pygame.draw.rect(screen, tint, rect, width=2, border_radius=8)
            text = font.render(str(want.fret), True, BRIGHT)
        screen.blit(
            text,
            (rect[0] + (NOTE_W - text.get_width()) // 2, rect[1] + (NOTE_H - text.get_height()) // 2),
        )
        label = labels[index] if labels and index < len(labels) else ""
        if label and colour:
            words = small.render(label, True, colour)
            screen.blit(words, (rect[0], rect[1] + NOTE_H + 1))

    # The gutter sits on top so notes leaving the screen slide behind the
    # string names rather than over them.
    pygame.draw.rect(screen, INK, (0, 0, GUTTER, HEIGHT))
    for i in range(6):
        y = LANE_TOP + i * LANE_GAP
        label = small.render(STRING_NAMES[i], True, TEXT)
        screen.blit(label, (14, y - label.get_height() // 2))

    top, bottom = LANE_TOP - 46, LANE_TOP + 5 * LANE_GAP + 46

    # The timing ball, hopping from note to note and landing on each as it
    # reaches the line. The dotted arc ahead shows where it is going next -
    # which string, and how soon - so the next note is readable before it
    # arrives rather than only as it passes.
    ball = ball_path(chart, offset, now)
    if ball:
        (bx, by), trail = ball
        for i, (tx, ty) in enumerate(trail):
            if tx < GUTTER or tx > WIDTH:
                continue
            fade = 1 - i / max(1, len(trail) - 1)
            shade = tuple(int(p + (b - p) * (0.25 + 0.5 * fade)) for p, b in zip(PANEL, BRIGHT))
            pygame.draw.circle(screen, shade, (int(tx), int(ty)), 2)
        if GUTTER < bx < WIDTH:
            pygame.draw.circle(screen, (90, 104, 124), (int(bx), int(by)), 12)
            pygame.draw.circle(screen, BRIGHT, (int(bx), int(by)), 9)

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


def menu(screen, font, small, title, options, chosen, footer):
    """A list to pick from, driven by the arrow keys.

    Exists so practising something different does not mean editing a file. A
    tool you have to configure before using is a tool you use less.
    """
    screen.fill(INK)
    heading = font.render(title, True, BRIGHT)
    screen.blit(heading, (60, 60))

    for i, text in enumerate(options):
        y = 140 + i * 46
        if i == chosen:
            pygame.draw.rect(screen, PANEL, (44, y - 8, WIDTH - 120, 40), border_radius=6)
            pygame.draw.rect(screen, PLAY, (44, y - 8, 4, 40))
        colour = BRIGHT if i == chosen else TEXT
        screen.blit(font.render(text, True, colour), (60, y))

    screen.blit(small.render(footer, True, LINE), (60, HEIGHT - 60))


def banner(screen, font, small, lines):
    """A centred message - used for the count-in and the final score."""
    box = pygame.Surface((WIDTH, 200), pygame.SRCALPHA)
    box.fill((14, 18, 24, 225))
    screen.blit(box, (0, HEIGHT // 2 - 100))
    for i, (text, big) in enumerate(lines):
        surface = (font if big else small).render(text, True, BRIGHT if big else TEXT)
        screen.blit(surface, ((WIDTH - surface.get_width()) // 2, HEIGHT // 2 - 70 + i * 44))
