"""Play along. Notes scroll toward the line and light up when you hit them.

    venv\\Scripts\\python.exe play.py                      the reference riff
    venv\\Scripts\\python.exe play.py tabs/open-strings.alphatex
    venv\\Scripts\\python.exe play.py --tempo 50           slow it right down
    venv\\Scripts\\python.exe play.py --bars 2-3           loop just those bars
    venv\\Scripts\\python.exe play.py <tab> --gentle        don't mark misses red

Looping a couple of bars is what practising actually is, and it is also what
makes a real problem visible. One missed note is a slip. The same note missed
on pass after pass is a fingering problem, and the run keeps count - then offers
`d`, which hands that note to `guitar/drill.py` and turns it into an exercise.
That loop, mistake to exercise and back, is the thing this tool has that a
scrolling note lane does not.

Slowing down is how you practise a hard passage, and also how you check whether
this tool is being honest: at 50bpm you can hear each note land and see for
yourself whether the verdict matches. Every judgement is printed to the
terminal as it happens, so there is a record to argue with afterwards.

Easy mode by default, which is the whole point of it: hitting a note rewards
you, missing one costs nothing. A wrong note is not punished either, because
the detector is better at confirming a note it expects than at identifying one
it does not - so a penalty would sometimes punish you for its own uncertainty.
`--strict` turns on red marks once you want them.

Two things happen at different speeds, and that is deliberate. The playhead
flashes the instant a pick lands, which takes milliseconds to detect. The
pitch verdict lands a little later, because telling a note from its neighbour
needs enough audio for the two to drift apart - 200ms on a low E, 50ms up
high. Every rhythm game does this; the flash reads as responsiveness while the
verdict catches up.
"""

import json
import sys
from collections import Counter
import threading
import time
from pathlib import Path

import numpy as np

import lane
from guitar import audio, drill, notes, tab, verify

HERE = Path(__file__).parent
HISTORY = HERE / "history"
COUNT_IN = 3.0        # seconds of lead before the first note
BUFFER_SECONDS = 6.0  # rolling audio kept in memory
LOOK_EITHER_SIDE = 0.15  # least slack around a note's written time; see prepare()
LOOK_STEP = 0.05
REST_BETWEEN = 1.2       # seconds between passes when looping

# The line between right and wrong. There is no third state in the lane.
#
# Amber existed because the detector could not always tell, and saying "heard,
# but not certainly the note you were asked for" was the honest answer. It is
# still true, and it is also not what a player needs: the tab already says what
# right is, so everything else is wrong. That is the whole idea this tool was
# built on.
#
# Removing the middle exposed something amber had been hiding. Measured on
# `fixtures/b4hammer.wav` - 32 strikes of one note, judged exactly as the lane
# judges - notes actually played read 7.65 to 29.3, while six notes never
# touched read 0 to 4.26 across 192 readings. The old bar of 20 would have
# called 26 of those 32 honest strikes wrong. Amber was quietly absorbing
# correct playing, and three states meant nobody noticed.
#
# 8.0 clears everything untouched in that recording with room to spare, and sits
# just above the worst wrong note in the earlier bar-2 validation, which topped
# out at 7. Two recordings, both directions.
#
# Ambiguity resolves to WRONG, never to right: a false green teaches you that a
# mistake was fine. `k` is the way out when that judgement is ours to fix.
RIGHT = 8.0

# How far ahead another note must be before we will name it as what you played.
#
# `_measure` scores every wrong note within an octave against the audio. Two
# apart is the same bar its distinctness gate already uses, and it maps onto
# real mistakes: a wrong string leaves the written note about sixteen times
# behind, a wrong fret only about one and a quarter. So this names wrong strings
# confidently and lets a single fret out fall to yellow - which is honest, since
# a semitone is genuinely the harder call.
CLEARLY_WRONG = 2.0


def choose(screen, font, small, title, options, footer):
    """Show a menu and return the chosen index, or None if the player quits."""
    import pygame

    chosen = 0
    clock = pygame.time.Clock()
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return None
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    return chosen
                if event.key == pygame.K_UP:
                    chosen = (chosen - 1) % len(options)
                if event.key == pygame.K_DOWN:
                    chosen = (chosen + 1) % len(options)
        lane.menu(screen, font, small, title, options, chosen, footer)
        pygame.display.flip()
        clock.tick(60)


def pick_what_to_practise(screen, font, small):
    """Which tab, which bars, how fast - without editing anything.

    Returns (path, bars, bpm), or None if the player backs out.
    """
    paths = sorted((HERE / "tabs").glob("*.alphatex"))
    if not paths:
        raise SystemExit("No tabs found in tabs/")

    titles = []
    for path in paths:
        try:
            titles.append(tab.load(path).title or path.stem)
        except tab.TabError:
            titles.append(f"{path.stem}  (unreadable)")
    picked = choose(screen, font, small, "What are you practising?", titles,
                    "up and down to choose, enter to pick, esc to quit")
    if picked is None:
        return None
    path = paths[picked]
    chart = tab.load(path)

    total = tab.bar_count(chart)
    ranges = [("the whole thing", None)]
    ranges += [(f"bar {n} on its own", (n, n)) for n in range(1, total + 1)]
    ranges += [(f"bars {n} and {n + 1}", (n, n + 1)) for n in range(1, total)]
    picked = choose(screen, font, small, f"Which part?   ({total} bars in total)",
                    [name for name, _ in ranges],
                    "looping a couple of bars is how a passage actually gets learnt")
    if picked is None:
        return None
    bars = ranges[picked][1]

    speeds = [40, 50, 60, 70, 80, 90, 100, 120]
    labels = []
    for speed in speeds:
        label = f"{speed} bpm"
        if abs(speed - chart.tempo) < 1:
            label += "   - written tempo"
        elif speed <= 60:
            label += "   - slow enough to judge every note"
        labels.append(label)
    picked = choose(screen, font, small, "How fast?", labels,
                    "slower is not only easier - it listens longer, so it is surer")
    if picked is None:
        return None

    return path, bars, float(speeds[picked])


def record_pass(name, bars, bpm, chart, states, strengths, attempt):
    """Write one pass to the history, so progress is visible across days.

    Kept as one JSON object per line, appended and never rewritten: a practice
    log is only useful if nothing quietly edits it, and a file you can read
    with your own eyes beats a database you have to query.
    """
    HISTORY.mkdir(exist_ok=True)
    path = HISTORY / f"{name}.jsonl"
    record = {
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "bars": bars,
        "tempo": round(bpm, 1),
        "attempt": attempt,
        "notes": len(chart.events),
        "heard": sum(1 for s in states if s == lane.HEARD),
        "played": [
            {
                "beat": round(e.start / (60.0 / chart.tempo) + 1, 2),
                "note": e.note,
                "string": e.string,
                "fret": e.fret,
                "verdict": state,
                "strength": round(strength, 2),
            }
            for e, state, strength in zip(chart.events, states, strengths)
        ],
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    return path


def record_drill(name, coach):
    """Write one finished drill to the history, next to the ordinary passes.

    The `overrides` count is the interesting column. It is the number of times
    you told us we were wrong about a note you had actually played - so a tab
    with a lot of them is pointing at a blind spot in the detector rather than
    at a weakness in your hands. That is the loop by which this tool gets
    better at hearing, and it only exists because the drill lets you argue.
    """
    HISTORY.mkdir(exist_ok=True)
    path = HISTORY / f"{name}-drills.jsonl"
    record = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), **drill.summary(coach)}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    return path


def sticking_point(chart, missed_on, attempts):
    """The note that keeps going wrong, once it has gone wrong enough to mean it.

    Two misses out of three passes is a pattern; one out of one is a slip. This
    is the whole point of looping a section rather than playing a piece through:
    a repeated failure at a fixed spot is a fingering problem you can practise,
    and it is invisible when every note is only attempted once.

    Returns (which note, one line about it), or (None, "") when nothing has gone
    wrong often enough to mean anything yet.
    """
    if attempts < 2:
        return None, ""
    worst = max(range(len(missed_on)), key=lambda i: missed_on[i])
    if missed_on[worst] < 2:
        return None, ""
    want = chart.events[worst]
    beat = want.start / (60.0 / chart.tempo) + 1
    return worst, (
        f"sticking point: {want.note} on string {want.string} fret {want.fret}, "
        f"beat {beat:.1f} - missed {missed_on[worst]} of {attempts} passes"
    )
ATTACK_RISE = 1.25    # level jump that counts as a pick landing
FLASH_TIME = 0.18     # seconds the playhead stays bright afterwards


class RollingBuffer:
    """The last few seconds of audio, with a clock attached.

    Deliberately free of any hardware, so it can be tested without a guitar
    plugged in - see test_buffer.py. Audio arrives on a callback thread and is
    read from the drawing loop, hence the lock.
    """

    def __init__(self, rate, seconds=BUFFER_SECONDS):
        self.rate = rate
        self.size = int(seconds * rate)
        self.buffer = np.zeros(self.size)
        self.written = 0              # total samples ever received
        self.lock = threading.Lock()

    def add(self, block):
        with self.lock:
            start = self.written % self.size
            end = start + len(block)
            if end <= self.size:
                self.buffer[start:end] = block
            else:
                split = self.size - start
                self.buffer[start:] = block[:split]
                self.buffer[: end - self.size] = block[split:]
            self.written += len(block)

    def seconds(self):
        """How much audio has been captured, in seconds."""
        return self.written / self.rate

    def slice_at(self, start_second, samples_wanted):
        """Audio starting at a given moment, or None if it has scrolled away."""
        with self.lock:
            written, buffer = self.written, self.buffer
            first_available = max(0, written - self.size)
            start = int(start_second * self.rate)
            if start < first_available or start + samples_wanted > written:
                return None
            begin = start % self.size
            end = begin + samples_wanted
            if end <= self.size:
                return buffer[begin:end].copy()
            return np.concatenate([buffer[begin:], buffer[: end - self.size]])

    def level(self, seconds_back=0.04):
        with self.lock:
            n = min(int(seconds_back * self.rate), self.written, self.size)
            if n <= 0:
                return 0.0
            end = self.written % self.size
            if end >= n:
                recent = self.buffer[end - n : end]
            else:
                recent = np.concatenate([self.buffer[end - n :], self.buffer[:end]])
            return float(np.sqrt(np.mean(recent ** 2)))


class Listener(RollingBuffer):
    """A RollingBuffer fed by the audio interface."""

    def __init__(self, device, rate):
        super().__init__(rate)
        self.stream = audio.sd.InputStream(
            device=device,
            channels=2,          # never 1 - see guitar/audio.py
            samplerate=rate,
            callback=lambda indata, frames, timeinfo, status: self.add(indata[:, 0]),
        )

    def __enter__(self):
        self.stream.start()
        return self

    def __exit__(self, *exc):
        self.stream.stop()
        self.stream.close()


def main():
    argv = sys.argv[1:]
    # Missed notes are marked red by default now. Easy mode existed because the
    # detector could not be trusted to tell a wrong note from a right one, so a
    # penalty would sometimes have punished you for its uncertainty. It can now,
    # measurably - deliberate wrong playing lights nothing - so hiding the
    # misses would just be withholding the answer.
    gentle = "--gentle" in argv
    strict = not gentle
    tempo = None
    if "--tempo" in argv:
        spot = argv.index("--tempo")
        tempo = float(argv[spot + 1])
        argv = argv[:spot] + argv[spot + 2:]
    bars = None
    if "--bars" in argv:
        spot = argv.index("--bars")
        first, _, last = argv[spot + 1].partition("-")
        bars = (int(first), int(last or first))
        argv = argv[:spot] + argv[spot + 2:]
    args = [a for a in argv if not a.startswith("--")]

    device = audio.find_input_device()
    rate = audio.sample_rate(device)

    import pygame

    pygame.init()
    screen = pygame.display.set_mode((lane.WIDTH, lane.HEIGHT))
    pygame.display.set_caption("Audiomancer")
    lane.bring_to_front()
    font, small = lane.fonts()

    # With no tab named, ask - rather than making the player edit a file to
    # practise something different.
    if not args:
        picked = pick_what_to_practise(screen, font, small)
        if picked is None:
            pygame.quit()
            return
        chosen_path, picked_bars, picked_tempo = picked
        args = [str(chosen_path)]
        bars = bars or picked_bars
        tempo = tempo or picked_tempo

    written = tab.load(Path(args[0]))
    whole = written
    if bars:
        written = tab.section(written, *bars)
        print(f"looping bars {bars[0]}-{bars[1]} of {tab.bar_count(whole)}")

    def prepare(source, bpm):
        """The tab at a given tempo, and how long to listen for each note.

        Listening runs as long as the gap to the next note allows, and never
        less than the minimum needed to tell that note from its neighbours. So
        slowing down does not merely give you more time to play - it gives the
        tool a longer look, and it becomes measurably more certain.

        `source` is whatever is being played right now: the section you chose,
        or the two or three notes of a drill.
        """
        chart = tab.at_tempo(source, bpm)
        gaps = [
            (chart.events[i + 1].start - e.start) if i + 1 < len(chart.events) else 1.0
            for i, e in enumerate(chart.events)
        ]
        windows = [
            int(min(verify.WINDOW, max(verify.window_for(e.hz, rate), 0.9 * gap * rate)))
            for e, gap in zip(chart.events, gaps)
        ]
        # How far either side of the written moment to go looking.
        #
        # Fixed slack was wrong, and the first real drill showed it: the drilled
        # note scored either zero or four figures, almost nothing between. That
        # is not a detector unsure of a pitch, it is a detector looking in the
        # wrong place - and two notes at 35bpm give a player no pulse to hang
        # timing on, so 150ms was never a fair ask.
        #
        # Half the distance to the nearer neighbour is the natural limit: any
        # wider and we would be searching in the next note's territory.
        slack = []
        for i, event in enumerate(chart.events):
            before = event.start - chart.events[i - 1].start if i else 1.0
            after = gaps[i]
            slack.append(min(0.35, max(LOOK_EITHER_SIDE, 0.5 * min(before, after))))
        judged_at = [
            e.start + s + w / rate for e, s, w in zip(chart.events, slack, windows)
        ]
        return chart, windows, judged_at, slack

    playing = written                     # the section, or a drill fragment
    bpm = float(tempo or written.tempo)
    section_bpm = bpm                     # what to come back to after a drill
    chart, windows, judge_at, slack = prepare(playing, bpm)
    print(f"{written.title}: {len(chart.events)} notes, written at {written.tempo:.0f}bpm")
    print(f"verdicts land {min(windows) / rate * 1000:.0f}-{max(windows) / rate * 1000:.0f} ms after each note")

    pygame.display.set_caption(f"Audiomancer - {chart.title}")
    clock = pygame.time.Clock()

    states = [lane.PENDING] * len(chart.events)
    judged = [False] * len(chart.events)
    last_level, flash_until = 0.0, 0.0
    attacks = []      # when picks landed, on this pass's clock
    drift = 0.0   # how far ahead or behind the written timing the player is
    finished = False
    attempt = 1
    best = 0
    # How many passes each note has been missed on. One miss is a slip; the
    # same note going repeatedly is the thing worth practising.
    missed_on = [0] * len(chart.events)
    strengths = [0.0] * len(chart.events)
    finished_at = 0.0
    log_name = Path(args[0]).stem if args else "somniomancer-intro"
    bars_label = f"{bars[0]}-{bars[1]}" if bars else "all"

    coach = None        # a drill in progress, or None while playing the music
    trouble = None      # index of the note that keeps failing, once one does
    offered = False     # whether the "press d" invitation is on screen
    said = ""           # the coach's last line, kept up between passes
    overridden = False  # you telling us we got this pass wrong
    next_up = None      # a chart swap held back until the pass actually ends

    with Listener(device, rate) as ears:
        # The clock is the audio clock, so the lane never drifts from the sound.
        start_offset = ears.seconds() + COUNT_IN
        # The count-in is also a measurement: with the guitar silent, it tells
        # us how quiet this rig is. Notes then have to stand above THAT rather
        # than an assumed level - without it, the lane lit up green while
        # nothing was being played, because a note's strength is a ratio and
        # noise has peaks too.
        quiet = verify.SILENCE
        now = -COUNT_IN  # keys can be pressed before the first frame sets this
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        # Leaving a drill is not leaving the program. Trapping
                        # someone in an exercise is how a practice tool turns
                        # into a chore.
                        if coach is not None:
                            print("\n-- drill abandoned --\n")
                            record_drill(log_name, coach)
                            coach, said, offered = None, "", False
                            next_up = (written, section_bpm, True)
                            finished, finished_at = True, now - REST_BETWEEN
                        else:
                            running = False
                    elif event.key == pygame.K_k and coach is not None:
                        # You, telling us we are wrong. The drill takes your
                        # word for it, and the disagreement gets written down -
                        # our misses are exactly the data that fixes our ears.
                        overridden = True
                        said = "taking your word for it"
                    elif event.key == pygame.K_d and coach is None and trouble is not None:
                        coach = drill.Coach(written, trouble, bpm)
                        section_bpm = bpm
                        offered = False
                        step = coach.step()
                        music, _ = coach.music()
                        next_up = (music, step.tempo, False)
                        said = step.headline
                        print(f"\n== drilling {coach.target.note} "
                              f"(string {coach.target.string} fret {coach.target.fret}) "
                              f"at {step.tempo:.0f}bpm: {step.headline} ==\n")
                        finished, finished_at = True, now - REST_BETWEEN
                    elif event.key in (pygame.K_r, pygame.K_UP, pygame.K_DOWN):
                        if event.key != pygame.K_r:
                            step = 5 if event.key == pygame.K_UP else -5
                            bpm = float(np.clip(bpm + step, 20, 300))
                            if coach is None:
                                section_bpm = bpm
                            chart, windows, judge_at, slack = prepare(playing, bpm)
                            print(f"\n-- {bpm:.0f}bpm, listening "
                                  f"{min(windows) / rate * 1000:.0f}-{max(windows) / rate * 1000:.0f} ms per note --")
                        states = [lane.PENDING] * len(chart.events)
                        judged = [False] * len(chart.events)
                        attacks.clear()
                        if finished:
                            attempt += 1   # or misses outrun the passes counted
                        start_offset = ears.seconds() + COUNT_IN
                        drift = 0.0
                        finished = False

            heard_seconds = ears.seconds()
            now = heard_seconds - start_offset

            # Take the floor reading just before the first note is due.
            if -0.25 < now < -0.2:
                room = ears.slice_at(max(0.0, heard_seconds - 2.0), int(1.5 * rate))
                if room is not None:
                    quiet = max(verify.SILENCE, verify.ABOVE_NOISE * verify.noise_floor(room, rate))

            # A pick landing: a sudden jump in level, detectable immediately.
            level = ears.level()
            if level > 0.006 and level > last_level * ATTACK_RISE:
                flash_until = now + FLASH_TIME
                # Remember when picks land. A pick is a broadband click, so this
                # says "something was struck" without saying what - which is
                # exactly the missing half when a string is re-struck while it
                # is already ringing the same note.
                attacks.append(now)
            last_level = max(level, last_level * 0.85)

            # Verdicts, once enough audio exists for each note.
            for i, want in enumerate(chart.events):
                if judged[i] or now < judge_at[i] + drift:
                    continue
                judged[i] = True
                strengths[i] = 0.0
                # Notes already ringing are excused as rivals; notes still to
                # come are not, or hitting the wrong string would be forgiven.
                ringing = [
                    other.hz
                    for other in chart.events
                    if 0 < want.start - other.start <= verify.SUSTAIN_RIVAL
                ]
                # Look a little either side of where the note is written, and
                # remember which way the player is running. Nobody holds a
                # tempo exactly, and judging every note at its written moment
                # means listening in the wrong place from the second bar on.
                strongest, found_at = 0.0, 0.0
                beaten_by, margin, loudest = None, 0.0, 0.0
                winners = []   # which note won, at each moment we looked
                steps = int(slack[i] / LOOK_STEP)
                for k in range(-steps, steps + 1):
                    shift = k * LOOK_STEP
                    block = ears.slice_at(want.start + start_offset + drift + shift, windows[i])
                    if block is None:
                        continue
                    loudest = max(loudest, float(np.sqrt(np.mean(block ** 2))))
                    strength, _, lost_to = verify._measure(
                        block, rate, 0.0, want.hz,
                        window=windows[i], quiet=quiet, also_sounding=ringing,
                        explain=True,
                    )
                    if strength > strongest:
                        strongest, found_at = strength, shift
                    # Keep the moment where some other note most clearly won.
                    # That is the evidence a red mark is made of.
                    if lost_to and lost_to[1] >= CLEARLY_WRONG:
                        winners.append(lost_to[0])
                    if lost_to and lost_to[1] > margin:
                        beaten_by, margin = lost_to, lost_to[1]

                # Present is not the same as played. A note left ringing from an
                # earlier pass scores as high as one struck on the beat - higher,
                # measured - because strength is a ratio and a lone decaying note
                # has nothing to compete with. So ask the other question too: did
                # anything actually happen here?
                at = want.start + start_offset + drift + found_at
                rise = verify.attack_ratio(
                    ears.slice_at(at, verify.ATTACK_WINDOW),
                    ears.slice_at(at - verify.ATTACK_WINDOW / rate, verify.ATTACK_WINDOW),
                    rate,
                    want.hz,
                )

                strengths[i] = strongest
                # Green and red are both EARNED; yellow is what is left over.
                #
                # The old scheme cut one number into three bands, so yellow was
                # not a meaning, it was a gap - and red was wherever anything
                # that failed a threshold ended up, which is why neither could
                # be trusted. Now a red mark has to be argued for, and when it
                # can be, it says what you played instead.
                # Was this exact note already ringing because the tab asked for
                # it, on this string, recently enough to still be sounding?
                #
                # Measured on nine real passes: bar 2 plays G4 on string 2 at
                # beat 1.3 and again at beat 4.7, and nothing else touches that
                # string. By the second one it is the loudest thing in the room
                # (strength 7576) and the rise reads 0.57 - BELOW one, because a
                # pick damps a ringing string before it releases it. The attack
                # test cannot see a re-strike, by construction, and it failed
                # that note on nine passes out of nine.
                #
                # So when the tab tells us the string is already singing this
                # note, ask the other question instead: did a pick land here?
                # That is deliberately narrow - it needs the same string AND the
                # same fret AND a confirmed earlier hit - because "a pick landed
                # somewhere" would let a sympathetically ringing string through,
                # which is the bug this all started with.
                rings_on = any(
                    other.string == want.string
                    and other.fret == want.fret
                    and 0 < want.start - other.start <= verify.SUSTAIN
                    and states[j] == lane.HEARD
                    for j, other in enumerate(chart.events)
                )
                struck_here = any(
                    abs(hit - (want.start + drift + found_at)) <= slack[i] + LOOK_STEP
                    for hit in attacks
                )

                if strongest >= RIGHT and (rise >= verify.RESTRUCK or (rings_on and struck_here)):
                    states[i] = lane.HEARD
                    drift = float(np.clip(drift + found_at, -1.0, 1.0))
                    verdict = "right"
                elif loudest < quiet:
                    states[i] = lane.MISSED if strict else lane.PENDING
                    verdict = "nothing played"
                elif margin >= CLEARLY_WRONG:
                    # Something else clearly won, so this is red either way. But
                    # only NAME it when the search agrees with itself: on a real
                    # recording of one note held throughout, the winner flipped
                    # between D4 and D#4 from moment to moment. Red we can prove;
                    # a confidently wrong name would cost more than it is worth.
                    states[i] = lane.MISSED if strict else lane.PENDING
                    agreed, votes = Counter(winners).most_common(1)[0]
                    if votes >= 0.6 * len(winners):
                        verdict = f"you played {notes.midi_to_name(want.midi + agreed)}"
                    else:
                        verdict = "a different note"
                elif strongest >= RIGHT:
                    # The note is there and loud, but it did not get any louder
                    # here - the string is ringing on rather than being played.
                    states[i] = lane.FAINT
                    verdict = "ringing, not struck"
                else:
                    states[i] = lane.FAINT
                    verdict = "can't tell"
                # Printed so the verdicts can be argued with afterwards, rather
                # than only flashing past as a colour.
                print(
                    f"  {want.start:6.2f}s  {want.note:<4} string {want.string} fret {want.fret:<2} "
                    f" {verdict:<13} strength {strongest:8.2f}  rise {rise:5.2f}"
                )

            hit = sum(1 for s in states if s == lane.HEARD)
            done = sum(judged)
            tally = f"{hit} of {done}" + (f"    best {best}" if attempt > 1 else "")
            colour = lane.GREEN if done and hit == done else lane.TEXT
            counting = now < 0
            if coach is not None:
                title = (f"drilling {coach.target.note}  -  string {coach.target.string} "
                         f"fret {coach.target.fret}")
                tally = coach.progress()
                colour = lane.GREEN if coach.streak else lane.TEXT
                footer = (
                    f"{coach.shape}    {bpm:5.0f} bpm"
                    + ("   listening" if not counting else "   get ready")
                )
            else:
                title = chart.title or ""
                footer = (
                    f"pass {attempt}    {bpm:5.0f} bpm    {max(now, 0):5.1f}s"
                    + ("   listening" if not counting else "   get ready")
                )
            # Fades from 1 to 0 over FLASH_TIME. Clamped because `now` runs
            # negative during the count-in, which otherwise makes this huge.
            flash = min(1.0, max(0.0, (flash_until - now) / FLASH_TIME))

            lane.draw(screen, font, small, chart, states, 0.0, now,
                      (title, tally, colour), footer, flash)
            if coach is not None:
                lane.hint(screen, small, "k: I played that right    esc: back to the music")
            elif offered:
                lane.hint(screen, small, "d: drill the note that keeps going    up/down: tempo    esc: quit")
            else:
                lane.hint(screen, small, "up/down: tempo    r: start again    esc: quit")

            if counting:
                lane.banner(screen, font, small, [(f"{int(-now) + 1}", True), ("play when the notes reach the line", False)])
            elif all(judged) and not finished:
                finished, finished_at = True, now
                best = max(best, hit)
                # A pass where nothing at all was heard is not an attempt - it
                # is the loop running while you fetch a coffee. Logging those
                # would drag every average down and bury the real ones.
                silent = max(strengths) < 0.5 * verify.PRESENT

                if coach is not None:
                    # Every note of the fragment, or it does not count. The
                    # fragment is two or three notes long, so this is a fair
                    # ask - and a partial pass is exactly the thing that lets a
                    # weak spot survive practice.
                    clean = not silent and all(s == lane.HEARD for s in states)
                    if silent and not overridden:
                        said = "waiting for you"
                    else:
                        said = coach.result(clean, overridden=overridden)
                        print(f"\n-- drill: {'clean' if clean or overridden else 'not clean'}"
                              + ("  [you overruled me]" if overridden else "")
                              + f".  {said} --\n")
                        overridden = False
                        if coach.done:
                            log = record_drill(log_name, coach)
                            print(f"   [drill logged to {log.parent.name}/{log.name}]")
                            next_up = (written, section_bpm, True)
                        else:
                            step = coach.step()
                            music, _ = coach.music()
                            next_up = (music, step.tempo, False)
                else:
                    if not silent:
                        # Only count a note against you on a pass you played.
                        for i, state in enumerate(states):
                            if state != lane.HEARD:
                                missed_on[i] += 1
                    trouble, trouble_text = sticking_point(chart, missed_on, attempt)
                    offered = trouble is not None
                    note = ""
                    if not silent:
                        log = record_pass(log_name, bars_label, bpm, chart, states, strengths, attempt)
                        note = f"   [logged to {log.parent.name}/{log.name}]"
                    else:
                        note = "   [nothing played - not logged]"
                    print(f"\n-- pass {attempt}: {hit} of {len(chart.events)}"
                          + (f".  {trouble_text}" if trouble_text else "") + note + " --\n")

            # Round again, automatically. Practising is repetition, and stopping
            # to press a key between attempts breaks exactly the loop that makes
            # a passage stick.
            if finished and now > finished_at + REST_BETWEEN:
                # A drill changes what you are playing, but only ever between
                # passes - swapping the music mid-pass would judge notes that
                # are no longer on screen.
                if next_up is not None:
                    playing, bpm, back_to_music = next_up
                    next_up = None
                    chart, windows, judge_at, slack = prepare(playing, bpm)
                    missed_on = [0] * len(chart.events)
                    if back_to_music:
                        coach, attempt, best, said = None, 0, 0, ""
                        trouble, offered = None, False
                attempt += 1
                states = [lane.PENDING] * len(chart.events)
                judged = [False] * len(chart.events)
                strengths = [0.0] * len(chart.events)
                attacks.clear()
                start_offset = ears.seconds() + COUNT_IN
                drift = 0.0
                finished = False

            if finished:
                if coach is not None:
                    score = f"{hit} of {len(chart.events)}"
                    lane.banner(screen, font, small,
                                [(score, True), (said, False), (coach.step().why, False)])
                else:
                    score = f"{hit} of {len(chart.events)} notes heard"
                    second = said or ("d: drill the note that keeps going" if offered else "r to go again")
                    lane.banner(screen, font, small, [(score, True), (second, False)])

            pygame.display.flip()
            clock.tick(60)

    pygame.quit()


if __name__ == "__main__":
    main()
