"""How a passage is going, across passes and across days.

    venv\\Scripts\\python.exe progress.py                  everything practised
    venv\\Scripts\\python.exe progress.py somniomancer-intro

Reads the history that `play.py` writes. Two questions it answers that a single
session cannot: are you actually getting better, and which note keeps failing
after you have moved on from the rest.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

HISTORY = Path(__file__).parent / "history"


def load(path):
    passes = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                passes.append(json.loads(line))
    return passes


def bar(score, total, width=22):
    filled = int(round(width * score / total)) if total else 0
    return "#" * filled + "." * (width - filled)


def report(path):
    passes = load(path)
    if not passes:
        return
    print(f"\n{'=' * 62}\n  {path.stem}   {len(passes)} passes recorded\n{'=' * 62}")

    # By day, so improvement across sessions is visible rather than felt.
    days = defaultdict(list)
    for p in passes:
        days[p["at"][:10]].append(p)

    print("\n  day          passes   best   average   tempo")
    for day in sorted(days):
        runs = days[day]
        scores = [r["heard"] for r in runs]
        total = runs[0]["notes"]
        tempos = sorted({r["tempo"] for r in runs})
        speed = f"{tempos[0]:.0f}" if len(tempos) == 1 else f"{tempos[0]:.0f}-{tempos[-1]:.0f}"
        print(
            f"  {day}     {len(runs):3d}    {max(scores):2d}/{total:<3d}  "
            f"{sum(scores) / len(scores):5.1f}     {speed} bpm"
        )

    latest = passes[-8:]
    print(f"\n  last {len(latest)} passes")
    for p in latest:
        print(f"    {p['at'][11:16]}  {p['tempo']:5.0f}bpm  bars {p['bars']:<5} "
              f"{p['heard']:2d}/{p['notes']:<3d} {bar(p['heard'], p['notes'])}")

    # Which notes keep failing? Counted over the most recent session only, so
    # a spot fixed last week does not haunt today's report.
    today = passes[-1]["at"][:10]
    recent = [p for p in passes if p["at"][:10] == today]
    trouble = defaultdict(lambda: [0, 0])
    for p in recent:
        for note in p["played"]:
            key = (note["beat"], note["note"], note["string"], note["fret"])
            trouble[key][1] += 1
            if note["verdict"] != "heard":
                trouble[key][0] += 1

    worst = sorted(
        ((missed / seen, missed, seen, key) for key, (missed, seen) in trouble.items() if missed),
        reverse=True,
    )[:5]
    if worst:
        print(f"\n  notes that kept failing today ({len(recent)} passes)")
        for share, missed, seen, (beat, note, string, fret) in worst:
            print(
                f"    beat {beat:4.1f}   {note:<4} string {string} fret {fret:<2}  "
                f"missed {missed} of {seen}   {bar(missed, seen, 14)}"
            )
    else:
        print("\n  nothing failed repeatedly today.")


def main():
    if not HISTORY.exists():
        raise SystemExit("No history yet - play something with play.py first.")
    wanted = sys.argv[1] if len(sys.argv) > 1 else None
    files = sorted(HISTORY.glob("*.jsonl"))
    if wanted:
        files = [f for f in files if f.stem == wanted]
        if not files:
            raise SystemExit(f"No history for {wanted!r}")
    for path in files:
        report(path)
    print()


if __name__ == "__main__":
    main()
