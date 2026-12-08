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
import threading
import time
from pathlib import Path

import numpy as np

import lane
from guitar import audio, drill, judge, tab, verify

HERE = Path(__file__).parent
HISTORY = HERE / "history"
COUNT_IN = 3.0        # seconds of lead before the first note
BUFFER_SECONDS = 6.0  # rolling audio kept in memory
REST_BETWEEN = 1.2       # seconds between passes when looping

# What counts as right, wrong or unsure - and the measurements behind each
# line - lives in guitar/judge.py, shared with replay.py so a take reviewed
# afterwards is judged exactly as it was while being played.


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


TAKES = HERE / "takes"


def save_take(tape, rate, tab_path, bars, passes):
    """Write a recorded session: the audio, and when each pass began.

    `takes/` is gitignored - it is your playing. Watch one back with
        venv\\Scripts\\python.exe replay.py takes/<name>.json
    """
    import wave

    TAKES.mkdir(exist_ok=True)
    stem = TAKES / time.strftime("%Y%m%d-%H%M%S")
    audio_out = np.clip(np.concatenate(tape), -1.0, 1.0)
    with wave.open(str(stem.with_suffix(".wav")), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes((audio_out * 32767).astype(np.int16).tobytes())
    stem.with_suffix(".json").write_text(json.dumps({
        "tab": str(Path(tab_path).resolve().relative_to(HERE)).replace("\\", "/"),
        "bars": list(bars) if bars else None,
        "rate": rate,
        "passes": passes,
    }, indent=2), encoding="utf-8")
    print(f"recorded {len(audio_out) / rate:.0f}s and {len(passes)} passes to {stem.with_suffix('.json')}")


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
    """A RollingBuffer fed by the audio interface.

    With `keep=True` it also keeps everything it hears, from the moment the
    stream starts - so the recording's clock and the lane's clock are the same
    clock, and a pass that started at 12.3s on screen starts at 12.3s in the
    file.
    """

    def __init__(self, device, rate, keep=False):
        super().__init__(rate)
        self.tape = [] if keep else None
        self.stream = audio.sd.InputStream(
            device=device,
            channels=2,          # never 1 - see guitar/audio.py
            samplerate=rate,
            callback=lambda indata, frames, timeinfo, status: self.hear(indata[:, 0]),
        )

    def hear(self, block):
        self.add(block)
        if self.tape is not None:
            self.tape.append(block.copy())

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
    # Keep the session's audio and the moment each pass began, so it can be
    # watched back - or rendered - by replay.py with the same verdicts.
    keep = "--record" in argv
    played_passes = []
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
        windows, slack = judge.listening(chart, rate)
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
    flash_until = 0.0
    picks = judge.Picks()   # when picks landed, on this pass's clock
    labels = [""] * len(chart.events)   # why, under each note that wasn't right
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

    with Listener(device, rate, keep=keep) as ears:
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
                        labels = [""] * len(chart.events)
                        judged = [False] * len(chart.events)
                        picks.clear()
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
            # A pick is a broadband click, detectable within a frame - which
            # is why the playhead flashes long before the pitch verdict lands.
            if picks.hear(ears.level(), now):
                flash_until = now + FLASH_TIME

            # Verdicts, once enough audio exists for each note.
            for i, want in enumerate(chart.events):
                if judged[i] or now < judge_at[i] + drift:
                    continue
                judged[i] = True
                strengths[i] = 0.0
                here = want.start + start_offset + drift
                v = judge.judge(
                    lambda shift, n: ears.slice_at(here + shift, n),
                    rate, want, windows[i], slack[i], quiet,
                    ringing=judge.ringing_before(chart, want),
                    rings=judge.rings_on(chart, i, [st == lane.HEARD for st in states]),
                    picked_near=lambda shift, tol: picks.near(want.start + drift + shift, tol),
                )
                strengths[i] = v.strength
                labels[i] = v.short
                if v.kind == judge.RIGHT:
                    states[i] = lane.HEARD
                    # Follow the player rather than the page: nobody holds a
                    # tempo exactly.
                    drift = float(np.clip(drift + v.found_at, -1.0, 1.0))
                elif v.kind == judge.WRONG:
                    states[i] = lane.MISSED if strict else lane.PENDING
                else:
                    states[i] = lane.FAINT
                # Printed so the verdicts can be argued with afterwards, rather
                # than only flashing past as a colour.
                print(
                    f"  {want.start:6.2f}s  {want.note:<4} string {want.string} fret {want.fret:<2} "
                    f" {v.reason:<19} strength {v.strength:8.2f}  rise {v.rise:5.2f}"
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
                      (title, tally, colour), footer, flash, labels=labels)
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
                played_passes.append({
                    "start": round(start_offset, 4), "bpm": bpm, "drill": coach is not None,
                    "right": sum(1 for st in states if st == lane.HEARD), "notes": len(chart.events),
                })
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
                labels = [""] * len(chart.events)
                judged = [False] * len(chart.events)
                strengths = [0.0] * len(chart.events)
                picks.clear()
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

    if keep and ears.tape:
        save_take(ears.tape, rate, args[0], bars, played_passes)


if __name__ == "__main__":
    main()
