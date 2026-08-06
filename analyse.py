"""Compare a recorded performance against the tab it was meant to be.

This is the whole pipeline in one place: audio in, notes out, tab in, expected
notes out, the two lined up, and a report a person can read.

    venv\\Scripts\\python.exe analyse.py tabs/open-strings.alphatex fixtures/recording.wav

With no arguments it uses the example tab and the last thing you recorded.
"""

import sys
import wave
from pathlib import Path

import numpy as np

from guitar import align, events, feedback, tab, verify

HERE = Path(__file__).parent
DEFAULT_TAB = HERE / "tabs" / "somniomancer-intro.alphatex"
DEFAULT_WAV = HERE / "fixtures" / "recording.wav"


def read_wav(path):
    with wave.open(str(path)) as f:
        rate = f.getframerate()
        raw = f.readframes(f.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32767, rate


def main():
    tab_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_TAB
    wav_path = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_WAV
    for path in (tab_path, wav_path):
        if not path.exists():
            raise SystemExit(f"Can't find {path}")

    chart = tab.load(tab_path)
    samples, rate = read_wav(wav_path)
    played = events.extract(samples, rate)
    result = align.align(chart.events, played)
    stats = align.summarise(result)

    print(f"Tab:  {chart.title or tab_path.name}   {chart.tempo:.0f}bpm, {len(chart.events)} notes")
    print(f"Take: {wav_path.name}   {len(samples) / rate:.0f}s, {len(played)} notes detected")
    print(f"You started {result.offset:.2f}s into the recording.\n")

    print("  written        you played      timing")
    print("  " + "-" * 44)
    for m in result.matched:
        if m.semitones_off is None:
            verdict = "no clear pitch"
        elif m.semitones_off == 0:
            verdict = m.observed.note
        else:
            verdict = f"{m.observed.note}  ({m.semitones_off} semitone{'s' if m.semitones_off > 1 else ''} off)"
        drift = m.timing_error
        when = "on time" if abs(drift) <= align.ON_TIME else f"{abs(drift):.2f}s {'late' if drift > 0 else 'early'}"
        print(f"  {m.expected.note:<6} fret {m.expected.fret:<2}  {verdict:<22}  {when}")

    for missed in result.missing:
        print(f"  {missed.note:<6} fret {missed.fret:<2}  {'- not played -':<22}")

    print(f"\n  {stats['clean']} of {stats['expected']} notes correct")
    if stats["wrong_note"]:
        print(f"  {stats['wrong_note']} wrong note{'s' if stats['wrong_note'] > 1 else ''}")
    if stats["unclear"]:
        print(f"  {stats['unclear']} struck but unpitched - muted or dead")
    if stats["missing"]:
        print(f"  {stats['missing']} never played")
    if stats["extra"]:
        print(f"  {stats['extra']} extra note{'s' if stats['extra'] > 1 else ''} the tab didn't ask for")
    if stats["late"] or stats["early"]:
        print(f"  timing: {stats['late']} late, {stats['early']} early")

    # Second opinion, asked the other way round: instead of working out what
    # was played and matching it up, check each written note directly. This
    # finds notes that onset detection cannot - a soft one over a ringing
    # string leaves almost nothing new to detect, but is easy to confirm.
    offset = verify.find_offset(samples, rate, chart.events)
    confirmed = verify.confirm(samples, rate, chart.events, offset=offset)
    print(f"\n  Checking each written note directly (take starts {offset:.1f}s in):")
    for c in confirmed:
        verdict = "heard" if c.played else "NOT heard"
        print(f"    {c.expected.note:<4} at {c.expected.start + offset:5.1f}s   {verdict:<10} strength {c.strength:6.1f}")
    print(f"    -> {sum(c.played for c in confirmed)} of {len(confirmed)} confirmed")

    stray = verify.strays(samples, rate, chart.events, chart.tuning, offset=offset)
    if stray:
        print("\n  Strings ringing that the tab didn't ask for:")
        for s in sorted({(x.note, x.at) for x in stray}):
            print(f"    {s[0]:<4} at {s[1]:5.1f}s")

    issues = feedback.review(result, chart)
    if not issues:
        print("\n  Nothing worth changing in this take.")
        return

    print("\n" + "=" * 46)
    print("  WHAT TO WORK ON")
    print("=" * 46)
    for rank, issue in enumerate(issues[:3], start=1):
        print(f"\n  {rank}. {issue.headline}")
        for line in _wrap(issue.detail, 66):
            print(f"     {line}")
        moments = ", ".join(f"{t:.1f}s" for t in issue.where[:6])
        print(f"     at {moments}{' ...' if len(issue.where) > 6 else ''}")

    first, why = feedback.what_first(issues)
    if first:
        print(f"\n  Start with: {first.headline.lower()}")
        for line in _wrap(f"Because {why}.", 66):
            print(f"     {line}")


def _wrap(text, width):
    words, lines, line = text.split(), [], ""
    for word in words:
        if len(line) + len(word) + 1 > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    return lines


if __name__ == "__main__":
    main()
