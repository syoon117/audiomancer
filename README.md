# Audiomancer

A guitar practice tool that listens to you play, checks every note against the
tab, and tells you what went wrong â€” including strings ringing that shouldn't
be. When the same note keeps failing, it turns that spot into a drill.

Named after *Somniomancer* (Null Set), the song it was built to learn. A
*-mancer* divines meaning from something; this one divines a performance from
sound.

## The idea

Most pitch detectors try to work out *what note* is sounding, which is hard on a
guitar: strings ring over each other and share harmonics. Audiomancer never asks
that. It already has the tab, so it asks a much smaller question of each note â€”
*is the note the tab expects here, and does it explain the sound better than the
wrong notes near it?* If the tool knows what's right, everything outside that is
wrong.

## Status

A working prototype on one rig: Windows, a Focusrite Scarlett 2i2, a guitar in
standard tuning. Validated on real playing â€” correct notes and wrong ones never
overlapped in score â€” with the measurements and every wrong turn written up in
[docs/STATUS.md](docs/STATUS.md). The one known open issue is listed there too.

## Who did what

Built with [Claude Code](https://claude.com/claude-code). Claude wrote the code.
Sam came up with the project and its core idea, tested it on a real guitar
throughout â€” including deliberately playing wrong to try to fool it â€” and made
the product calls. Several of the bugs written up in STATUS.md were caught that way.

The Somniomancer tab used for practice is the cover guitarist's own
transcription, which they give away free. The file isn't in this repo - it's
theirs to hand out - so `tabs/demo-arpeggios.alphatex` is an original stand-in
for the tests.

## Just practising?

Double-click **Practice.bat** to play along, and **Progress.bat** to see how it
is going. Practice.bat asks what you want to play, which bars, and how fast -
nothing to edit.

While you play:

```
up / down    faster or slower
r            start the pass again
d            drill the note that keeps going wrong
esc          leave
```

**Drills.** Loop a section and the same note will start failing on pass after
pass - that is a fingering problem rather than bad luck, and `d` turns it into
an exercise. It gives you the note before, the problem note and the note after,
at 60% of the speed you were failing at, and asks for three clean repetitions in
a row. Keep failing and it takes the last note off, then holds the target note
alone. Get it clean and it hands the notes back one at a time before it lets the
tempo rise - passing a stripped-down version of a phrase is not the same as
playing the phrase.

**`k` means "I played that right".** It counts as clean and gets written down.
The detector does miss notes that were genuinely played, and a tool that makes
you argue with its own blind spot is one you stop using. Those disagreements
land in `history/<tab>-drills.jsonl`, which is exactly the list needed to fix
the ears later.

## Running things

Setting up: `python -m venv venv`, then `venv\Scripts\python.exe -m pip install -r requirements.txt`.

Always use the project's own Python (`venv\Scripts\python.exe`) â€” the machine
has several Python installs and the plain `python` command is unreliable.

```
venv\Scripts\python.exe tuner.py         live tuner: play, see notes
venv\Scripts\python.exe meter.py         raw volume meter, for "is anything arriving?"
venv\Scripts\python.exe record.py        record a WAV into fixtures/
venv\Scripts\python.exe calibrate.py     record a take with a known answer, and score it
venv\Scripts\python.exe analyse.py <tab> <wav>   compare a take against a tab
venv\Scripts\python.exe play.py <tab>            play along, notes light up as you hit them
venv\Scripts\python.exe play.py --bars 2-3 --tempo 60    loop two bars, slowly
venv\Scripts\python.exe play.py --record              also save the session to takes/, for replay
venv\Scripts\python.exe replay.py <tab> <wav>    watch a take back in the note lane
venv\Scripts\python.exe replay.py <tab> <wav> --gif out.gif    ...or render it to an animation

venv\Scripts\python.exe test_detect.py   check pitch detection still works
venv\Scripts\python.exe test_events.py   check note detection still works
venv\Scripts\python.exe test_tab.py      check the tab reader still works
venv\Scripts\python.exe test_align.py    check the comparison still works
venv\Scripts\python.exe test_feedback.py check the advice still works
venv\Scripts\python.exe test_verify.py   check "was that note really there?"
venv\Scripts\python.exe test_judge.py    check right / wrong / unsure, and why
venv\Scripts\python.exe test_drill.py    check the drill ladder still teaches
venv\Scripts\python.exe test_buffer.py   check the live lane's audio buffer
```

Run **all** of them after any change inside `guitar/`. They take seconds and
they are the reason it's safe to replace a piece.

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
  judge.py         one note in, right / wrong / unsure and why out - shared by
                   the live lane and replay, so both judge a note the same way
  feedback.py      a verdict in, ranked advice out
  drill.py         a note that keeps failing in, an exercise out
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
contracts in `docs/CONTRACTS.md` are what make that true â€” keep them honest.

## Hardware

Focusrite Scarlett 2i2, guitar in input 1, standard E tuning. The detector was
validated against ReaTune in REAPER.
