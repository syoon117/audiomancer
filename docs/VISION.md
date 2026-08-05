# Vision

Where this is going. Nothing here is a commitment to build — it exists so the
long-term shape is written down and today's decisions don't accidentally block
it. The build plan lives in [STATUS.md](STATUS.md).

---

## The product

A play-along guitar trainer. You get a scrolling note lane like Guitar Hero, you
play the riff, and notes light up as you hit them. Afterwards it tells you what
actually went wrong and hands you a drill for it. Then you play it again and it
is better.

## Ideas, and what each one costs

### Play-along lane with green/red note feedback
The core UX. **This also makes the engineering easier, not harder:** a scrolling
lane means the app knows exactly which note is expected at exactly what moment,
so matching what you played to what you meant to play stops being guesswork.

### Difficulty levels
- **Easy** — graded only on notes you hit correctly. Wrong notes don't count
  against you; missed notes just stay grey.
- **Hard** — full detection. Red for a miss or wrong note, yellow for pitch or
  timing slightly off, green for clean, with full feedback afterwards.

This ladder happens to match the *technical* difficulty ladder exactly, which is
lucky and important:

- Easy mode only asks "was the expected note played?" — verifying one hypothesis
  at a time, which the current detector can nearly do already.
- Yellow needs pitch error (cents) and timing error, both of which fall out of
  data we already produce.
- Hard mode needs to hear notes that *shouldn't* be there — several strings at
  once — which is the genuinely hard problem (see CONTRACTS.md, polyphony).

So difficulty levels are the way to ship something real before the hard problem
is solved, instead of waiting for it.

### Post-run option tree
"Here are the top 3 things that went wrong — which do you want to work on?",
plus a recommendation for what to fix first and why. Then route into a practice
module for that specific problem, played through the same game UX.

Depends entirely on mistake classification being trustworthy. Comes after the
feedback engine works, not before.

### Generated drills
Practice modules built on the spot from your specific mistake pattern, so it's
never the same twice. Start with parameterised templates (tempo, string set,
interval width) rather than free generation — a drill that is musically or
physically nonsense destroys trust instantly.

### Technique diagnosis from accumulated mistakes
Over many sessions, spot the player's recurring failures and say something
useful about *why* — "try that fret with your ring finger, angling your wrist
this way" rather than just "you missed it."

Split this honestly into two halves:

- **Pattern detection is real and close.** "You consistently miss the stretch
  from fret 7 to 10 on the D string", "your notes on the B string are always
  late", "you let the G string ring whenever you play the D string" — all of
  that is statistically detectable from alignment data across sessions. This is
  the genuinely valuable part and it needs no new science.
- **The physical claim is not detectable from audio.** Nothing in the waveform
  says which finger was used or how the wrist was angled. Getting there needs
  either video, or a curated map from mistake pattern to likely physical cause,
  offered as a suggestion rather than a diagnosis.

Overclaiming here is the fastest way to lose a player's trust: one confident,
wrong statement about their hand and they stop believing the accurate parts too.

### Recording the take and layering it over the tab
Play back your own performance against the reference, both visually on the lane
and audibly, so you can see and hear exactly where you drifted.

Cheap and high-value **once alignment exists** — the audio is already being
captured, so this is mostly presentation. This is also how real practice works:
the review is where the learning happens.

### Routing mistakes to existing lessons
When a specific problem is identified, link a video that already teaches it —
send someone to Bernth for picking technique. Creators get free traffic,
the player gets a real lesson, nobody has to produce content.

**Strategically this may be the best idea in this document.** Building a drill
library and lesson videos is slow and expensive; a curated map from mistake
category to a handful of vetted videos is a data file. It is legally clean
(linking, not hosting), and it makes the eventual creator pitch concrete,
because you already send them traffic.

One rule: curate the list by hand. Auto-searching YouTube and linking whatever
comes back will eventually recommend something wrong or bad, and that costs more
trust than the feature earns.

### Getting a tab when you don't have one
Two very different paths, often confused:

- **Import an existing tab file** — Guitar Pro files or plain ASCII tabs. This
  is a parsing problem, well-understood, and covers most of the real need. Do
  this one.
- **Generate a tab from a song's audio (YouTube link or MP3)** — separate the
  guitar from the mix, transcribe overlapping notes, then decide which string
  and fret each note was played on (any pitch has several possible positions).
  Three hard steps stacked, each feeding its errors into the next. Even the best
  current tools produce a rough draft a human must correct. There are also
  serious problems downloading from YouTube and distributing transcriptions of
  commercial songs.

Not a v1 feature. Revisit only after the core loop is good, and expect
"draft you can edit" rather than "correct tab."

### Tab numbers to standard notation
Straightforward once expected events exist: string plus fret already determines
the pitch, so this is a rendering job rather than a music problem. Low priority,
low cost, nice for players learning to read.

### Creator collaboration
Named guitarists authoring beginner riffs for their genre — a metal riff taught
by a metal player, prog by a prog player — delivered as a video lesson synced to
the note lane. Creators could also sell their tones and amp sims through it.

Plus **custom difficulty presets with import codes**: a creator tweaks the
grading settings for a tab and shares a code that loads it straight into your
app.

**What this costs today: almost nothing, if two decisions are made now.**
1. Tabs/exercises are stored as plain data files with a version field, never
   hardcoded — so anyone can author one.
2. Grading settings (timing leniency, strictness, scoring weights) live in one
   settings object, never scattered as constants — so an import code is just
   that object, serialised.

Both are free now and expensive to retrofit. Everything else here is business
development, which needs a good product first.

### Hardware bundles
A starter kit with a guitar, interface, picks, strings, a setup, and the app,
in partnership with an interface maker or a retailer.

No engineering impact. Park it.

---

## Known constraints

**Tab copyright is real.** Distributing tabs of commercial songs is legally
fraught — that's why the big rhythm games license their song lists. Content
that's safe: exercises we write, riffs creators author for the platform, and
tabs a user imports for their own use. Worth designing the content strategy
around, not discovering later.

**Latency.** A play-along mode is judged on feel. Analysing a block of audio
takes time, and the Scarlett plus Windows add their own. Budget for it early and
measure it rather than assuming.

**Don't let the lane hide a weak engine.** A polished scrolling UI over
unreliable detection is worse than a plain readout that's honest, because it
teaches the player to distrust the feedback.

**Say only what the data supports.** Report what was heard and what was
expected; describe physical causes as possibilities, not findings. Confident
wrong advice about someone's hands costs more credibility than staying quiet.
