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
