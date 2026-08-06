# Audiomancer — vision

## Where it came from

The project exists because of one song: *Somniomancer* by Null Set, from
Arknights. The intro riff was hard in a specific way — coming to electric from
acoustic, every stray touch is audible, and a phrase that would forgive you on
an acoustic leaves you exposed. Wanting to hear *what exactly* was going wrong
is the whole reason this tool exists.

The tab came from a guitarist who had posted a cover with a few hundred views
and shared his settings and his transcription for nothing. `tabs/somniomancer-intro.alphatex`
is that transcription, and it is the project's reference riff.

That is worth remembering when the creator features get built: this thing began
with a musician giving away his work to a stranger who asked politely.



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

### Making it work for fast, heavy playing

Currently good on separated notes, mediocre on fast runs (about 44 notes found
in an 18-second riff that contains closer to 90). Metal specifically stacks
several hard properties at once, and they need different answers.

**Why it's hard**

- *Density.* Sixteenths at 180bpm are 83ms apart, and measuring a low pitch
  needs roughly that long. The measuring window swallows the whole note.
- *Distortion.* High gain is a non-linear process: it manufactures frequencies
  that belong to neither note, and it compresses dynamics — which flattens the
  level rise that phantom-note rejection currently depends on.
- *Palm muting.* A chug is closer to percussion than to a pitched note. Short
  decay, weak fundamental, mostly attack.
- *Legato.* Hammer-ons, pull-offs, slides and tapping produce notes with no
  pick attack at all. Onset detection assumes a pick lands. It won't see them.
- *Downtuning.* Lower fundamentals need longer windows, which fights density.

**What to do about it, in order of leverage**

1. **Analyse the clean signal, never the distorted one.** The guitar reaching
   the interface is already clean; distortion is added afterwards in software.
   Keep it that way and the distortion problem mostly disappears — the player
   hears whatever amp sim they like while the analysis sees the dry signal. The
   one rule this imposes: no distortion pedal before the interface. If someone
   insists on one, take the amp's DI or effects-loop send.
2. **Verification needs less time than estimation.** Working out an unknown
   pitch requires enough audio to tell candidates apart. Confirming a known one
   — "is there energy at 392 Hz?" — needs only enough to see that frequency at
   all, which is a few of its cycles. So the tab doesn't just shrink the search
   space, it shrinks the *window*, which is exactly the constraint that binds at
   speed.
3. **Use expected timing as a prior.** If the tab and tempo say notes land every
   83ms, look hard for an onset near each expected moment and demand more
   evidence elsewhere. A dense passage becomes a series of small, well-posed
   questions instead of open-ended searching.
4. **Add a second onset detector for legato.** Pitch changing while the level
   stays continuous is a hammer-on or a slide, and it is a different mechanism
   from a pick attack. Both are needed; neither subsumes the other.
5. **Finer time resolution.** The analysis currently steps 10.7ms at a time,
   which is 13% of a note at metal speed. Halving the step is cheap.
6. **Learn the detector, once there is data.** Hand-tuned rules are near their
   ceiling. A small model trained on real labelled guitar would beat them — and
   the labelled data comes from ordinary practice, if the harvesting rules above
   are respected.

**And a reframe worth considering before any of that.** At twelve notes a
second, a human listener cannot pick out individual note errors either. What
they hear is whether the passage is even, clean and in time. So the honest
product answer at extreme speed may be to grade the *phrase* — evenness of
timing, consistency of attack, absence of unwanted noise — rather than chasing
per-note identity that nobody can perceive anyway. That is a cheaper problem and
arguably a more useful lesson.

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
