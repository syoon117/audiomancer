# Guitar Coach

A tool that listens to guitar playing, compares it against what was supposed to
be played, and explains what went wrong.

Right now it does the first part: it hears a note and names it.

## Running things

Always use the project's own Python (`venv\Scripts\python.exe`) — the machine
has several Python installs and the plain `python` command is unreliable.

```
venv\Scripts\python.exe tuner.py         live tuner: play, see notes
venv\Scripts\python.exe meter.py         raw volume meter, for "is anything arriving?"
venv\Scripts\python.exe record.py        record a WAV into fixtures/
venv\Scripts\python.exe calibrate.py     record a take with a known answer, and score it
venv\Scripts\python.exe test_detect.py   check pitch detection still works
venv\Scripts\python.exe test_events.py   check note detection still works
```

Run both tests after any change inside `guitar/`. They take seconds and they
are the reason it's safe to replace a piece.

## Layout

```
guitar/          the engine - importable pieces, no printing, no decisions
  audio.py         sound card in, blocks of numbers out
  pitch.py         blocks of numbers in, frequency + confidence out
  notes.py         frequency in, note name + cents out
  events.py        continuous audio in, list of notes played out
tuner.py         \
meter.py          |  the things you actually run
record.py        /
test_detect.py   \  the safety net - run after any engine change
test_events.py   /
fixtures/        recorded audio to test against
docs/
  CONTRACTS.md     the shapes passed between modules - read this first
  STATUS.md        what's done, what's next, what was decided and why
```

Each file in `guitar/` does one job and knows as little as possible about the
others, so any one of them can be replaced without touching the rest. The
contracts in `docs/CONTRACTS.md` are what make that true — keep them honest.

## Hardware

Focusrite Scarlett 2i2, guitar in input 1, standard E tuning. The detector was
validated against ReaTune in REAPER.
