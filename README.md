# Audiomancer

A tool that listens to guitar playing, compares it against what was supposed to
be played, and explains what went wrong.

Named on 2026-08-05, after *Somniomancer* — the song this was built to learn.
A *-mancer* divines meaning from something: cards, bones, dreams. This one
divines a performance from sound.

It now runs end to end: it hears the notes, reads a tab, checks one against the
other, catches strings ringing that shouldn't be, and says what to work on
first.

## Just practising?

Double-click **Practice.bat** to play along, and **Progress.bat** to see how it
is going. Open Practice.bat in Notepad to change which bars and what tempo -
the two settings are at the top with a note on each.

## Running things

Always use the project's own Python (`venv\Scripts\python.exe`) — the machine
has several Python installs and the plain `python` command is unreliable.

```
venv\Scripts\python.exe tuner.py         live tuner: play, see notes
venv\Scripts\python.exe meter.py         raw volume meter, for "is anything arriving?"
venv\Scripts\python.exe record.py        record a WAV into fixtures/
venv\Scripts\python.exe calibrate.py     record a take with a known answer, and score it
venv\Scripts\python.exe analyse.py <tab> <wav>   compare a take against a tab
venv\Scripts\python.exe play.py <tab>            play along, notes light up as you hit them
venv\Scripts\python.exe play.py --bars 2-3 --tempo 60    loop two bars, slowly
venv\Scripts\python.exe replay.py <tab> <wav>    watch a take back in the note lane

venv\Scripts\python.exe test_detect.py   check pitch detection still works
venv\Scripts\python.exe test_events.py   check note detection still works
venv\Scripts\python.exe test_tab.py      check the tab reader still works
venv\Scripts\python.exe test_align.py    check the comparison still works
venv\Scripts\python.exe test_feedback.py check the advice still works
venv\Scripts\python.exe test_buffer.py   check the live lane's audio buffer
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
  tab.py           a tab file in, the notes that should be played out
  align.py         those two lists in, a verdict out
  verify.py        the tab plus audio in, "was this note actually there?" out
  feedback.py      a verdict in, ranked advice out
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
