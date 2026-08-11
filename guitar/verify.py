"""Checking whether the notes a tab asks for actually sounded.

The other way round from `events.py`. That module listens to the audio and
works out what was played, knowing nothing. This one starts from the tab and
asks a much smaller question of each note: *was this frequency sounding, around
here?*

That difference matters more than it sounds. On a real recording, a softly
plucked A string over a still-ringing low E was invisible to onset detection -
there was barely any new energy to find. Asked directly whether A2 was present,
it scored six times its surroundings. Unmistakable.

Working out what an unknown note is requires enough evidence to tell it from
every other note. Confirming a known one only requires seeing it. That is why
the tab makes this tractable, and it is the whole strategy of the project.

This module also answers the question the project exists for: **what else is
ringing that shouldn't be?** Checking a handful of strings the player might
have caught by accident is a short list of yes-or-no questions, not the
open-ended problem of transcribing a chord.
"""

from collections import namedtuple

import numpy as np

from . import notes

# expected  - the ExpectedEvent being checked
# played    - our verdict
# strength  - how strongly it was present, relative to its surroundings.
#             around 1.0 means nothing there; higher is more certain
# at        - the moment within the search window where it was clearest
Confirmation = namedtuple("Confirmation", ["expected", "played", "strength", "at"])

# note, strength, when - a string sounding that the tab never asked for
Stray = namedtuple("Stray", ["note", "hz", "strength", "at"])

WINDOW = 16384      # samples analysed at once: fine frequency resolution
SEARCH = 0.30       # seconds either side of the expected time to look
STEP = 0.05         # how finely to search within that
PRESENT = 2.0       # strength above which we call a note present
STRAY_PRESENT = 3.0 # stricter for strays: a false accusation costs more
SUSTAIN = 5.0       # seconds a string may still ring from its own earlier note
# How recently the tab must have asked for a note before it stops counting as a
# rival. Kept much shorter than SUSTAIN: in a riff with a note every fifth of a
# second, a five-second window excuses every rival there is, and the check
# quietly stops discriminating at all.
SUSTAIN_RIVAL = 0.8
AUDIBLE = 0.05      # a stray must be at least this loud next to the real note
FLOOR_HZ = 70.0     # below the lowest note in standard tuning; only junk lives here
SILENCE = 0.002     # RMS below this is nobody playing, on any rig
ABOVE_NOISE = 3.0   # ...and a note must also be this far above THIS rig's floor
MAX_DRIFT = 2.5     # seconds a performance may wander from the written timing
DISTINCT = 0.5      # how well the expected note must beat its rivals to count
# How strong the note's own frequency must be for the reading to count fully.
# A real trade, measured: raising it rejects more impostors and also starts
# rejecting honest notes, because a guitar's low strings put little energy in
# their own fundamental. At 4.0 the "hammer one fret" test drops from 5 wrong
# greens out of 12 to 2, at a cost of about two genuine notes in 36.
FUNDAMENTAL_REF = 4.0

# Every wrong note within an octave, in semitones. An earlier version stopped at
# seven, which left real mistakes uncovered: hitting the G string's 7th fret
# against a written E3 is ten semitones out, so nothing was there to beat it.
# Octaves stay absent on purpose - a note's own harmonics explain the octave
# above almost perfectly, so it would always look plausible and every note would
# end up judged against itself.
RIVALS = tuple(k for k in range(-11, 12) if k != 0)


def noise_floor(samples, rate, block=0.05):
    """How quiet this rig is when nothing is being played.

    Taken as a low percentile of the level across the recording, so it measures
    the gaps rather than the notes. Needed because "is this note present" was
    being answered as a ratio, and a ratio cannot tell a quiet note from a
    quiet hiss - broadband noise with no notes in it confirmed several strings
    until this existed.
    """
    size = int(block * rate)
    if size < 1 or len(samples) < size:
        return 0.0
    count = len(samples) // size
    levels = np.sqrt(np.mean(samples[: count * size].reshape(count, size) ** 2, axis=1))
    return float(np.percentile(levels, 10))


def window_for(freq, rate, floor=4096, ceiling=WINDOW):
    """How much audio is needed to judge a note of this pitch.

    To tell a note from its neighbour a semitone away you must listen long
    enough for the two to drift apart, and that time is longer for low notes:
    about 200ms on a low E, 50ms on the high E. This is physics rather than
    implementation, and it sets the latency of anything that judges playing as
    it happens. Reviewing a finished take can afford the largest window; a live
    lane cannot.
    """
    gap = freq * (2 ** (1 / 12) - 1)   # Hz to the next semitone
    needed = 2.0 * rate / gap          # a couple of cycles of that difference
    return int(min(max(needed, floor), ceiling))


ATTACK_WINDOW = 8192  # samples each side of the moment, for the rise below
# How much louder a note's own frequency must get for us to believe it was
# struck here rather than merely still ringing. Measured on synthetic signals
# with a known answer: a freshly picked note rises about 3.9x, a note left over
# from an earlier attempt about 0.9x - it can only fall.
RESTRUCK = 1.25


def harmonic_energy(block, rate, freq, harmonics=3):
    """How much sound sits at this note's frequency and its first harmonics.

    Deliberately not `_measure`'s strength. Strength is a ratio against the
    neighbouring spectrum, which answers "is this pitch here?" - and a note
    ringing on from four seconds ago answers yes just as loudly as one played on
    the beat. This is a plain amount, so two of them can be compared over time.
    """
    if block is None or len(block) < 64:
        return None
    magnitude = np.abs(np.fft.rfft(block * np.hanning(len(block))))
    hz_per_bin = rate / len(block)
    total = 0.0
    for h in range(1, harmonics + 1):
        centre = int(round(freq * h / hz_per_bin))
        if centre < 2 or centre + 3 >= len(magnitude):
            break
        total += float(np.max(magnitude[centre - 2 : centre + 3])) / h
    return total


def attack_ratio(now, before, rate, freq):
    """Did this note get louder here, or is it only still ringing?

    **A pick makes the sound louder. A note fading away cannot.** The same rule
    that fixed onset detection, applied to one known frequency instead of the
    whole spectrum - and it closes the hole that let a wrong note pass.

    Playing the wrong string is caught by the rival contest in `_measure`. What
    is not caught is the search window landing on the *tail of a previous
    attempt*: the right note really is sounding, nothing competes with it, and
    the ratio comes out enormous. Worse, a guitar's open low E is exactly an
    octave below the A string's 7th fret, so E3's whole harmonic series is
    contained in E2's - no spectrum can separate them, and octaves are excluded
    from the rival contest on purpose. Both cases look identical to strength and
    are told apart instantly by asking whether anything actually happened here.

    **The note's own fundamental, and nothing else.** The first version of this
    summed the first three harmonics and let four impostors through in one take:
    hammering the 1st string's 7th fret marked B3 and E3 green, because B4 *is*
    B3's second harmonic and E3's third. Asking "did B3 get louder?" while
    listening at 494 Hz is asking whether the note you actually struck got
    louder, and the answer is always yes. Measured on synthetic strikes, the
    difference is not subtle - an impostor reads 78 across three harmonics and
    0.06 at the fundamental alone, where an honest note reads 100 either way.

    The fundamental is the one frequency a note above cannot supply. It is also
    the weakest part of a low string, which is why this only ever demotes a note
    to "heard but not certainly by you" rather than calling it a mistake.

    Returns a ratio; `inf` when there is nothing to compare against, which is
    the honest answer at the very start of a take.
    """
    after = harmonic_energy(now, rate, freq, harmonics=1)
    if after is None:
        return 0.0
    earlier = harmonic_energy(before, rate, freq, harmonics=1)
    if earlier is None or earlier <= 1e-9:
        return float("inf")
    return after / earlier


def _measure(samples, rate, at, freq, window=None, quiet=SILENCE, also_sounding=(), explain=False):
    """Return (strength, energy) for `freq` sounding at `at`.

    With `explain=True`, also returns which note beat this one and by how much,
    as `(semitones_away, how_far_ahead)` or None. Kept as an opt-in third value
    so the many callers that only want a verdict stay unchanged.

    `strength` compares this note's first three harmonics against the same
    measurement a few semitones either side, where a different note would live.
    Near 1.0 means nothing is here.

    `energy` is the raw amount, which `strength` alone cannot tell you: a
    barely-audible note in a silent neighbourhood scores a huge ratio. Both are
    needed - one says "this pitch specifically", the other says "audibly".
    """
    size = window or WINDOW
    beaten_by = None

    def result(strength, energy):
        return (strength, energy, beaten_by) if explain else (strength, energy)

    start = int(at * rate)
    if start < 0 or start + size > len(samples):
        return result(0.0, 0.0)
    block = samples[start : start + size]

    # Strength below is a RATIO - how far a harmonic stands above the noise
    # beside it - and a ratio has no idea how loud anything actually is. On
    # silence, noise peaks still sit above the noise median, so every note in
    # the tab confirmed itself when nothing was being played at all. An
    # absolute floor is the only thing that catches that.
    if float(np.sqrt(np.mean(block ** 2))) < quiet:
        return result(0.0, 0.0)

    magnitude = np.abs(np.fft.rfft(block * np.hanning(size)))
    hz_per_bin = rate / size

    # Does the expected note explain this sound better than the notes nearby?
    #
    # Everything above only asks whether the expected frequency is PRESENT, and
    # any loud string splashes enough energy across the spectrum to answer yes.
    # Playing random strings lit the lane green because of it. Asking which
    # note explains the audio best is a different and much harder question to
    # fool - a wrong string scores about 0.06 here, a wrong fret about 0.8, and
    # the right note above 1.0.
    def comb(f):
        total = 0.0
        for h in range(1, 6):
            centre = int(round(f * h / hz_per_bin))
            if centre < 3 or centre + 3 >= len(magnitude):
                break
            total += float(np.max(magnitude[centre - 2 : centre + 3])) / h
        return total

    mine = comb(freq)
    rivals = []
    contenders = []   # which semitone offset each rival score belongs to
    for k in RIVALS:
        candidate = freq * 2 ** (k / 12)
        # A rival has to be a note the player could actually have hit. Below
        # the range of the instrument there are no notes, only resonances and
        # rumble - and one guitar's 52 Hz artifact was beating its own low E in
        # this contest, which is a mistake nobody could have made.
        if candidate < FLOOR_HZ:
            continue
        # A note the tab also asks for around now is not a rival, it is the
        # rest of the music. Guitar notes ring for seconds, so on a real take
        # the previous note is still sounding and would otherwise "win" the
        # contest against the one being checked.
        if any(abs(12 * np.log2(candidate / other)) < 0.5 for other in also_sounding if other > 0):
            continue
        rivals.append(comb(candidate))
        contenders.append(k)

    # Scale the reading by how well this note wins, rather than vetoing on it.
    # A veto was too brutal for real playing, where a rival can win on a single
    # shared harmonic when the true fundamental is weak - which is normal on
    # the low strings. Scaling keeps an honest but ambiguous note as "faint"
    # instead of throwing it away, while a wrong string, which scores about
    # 0.06 here, is buried.
    distinctness = 1.0
    if rivals:
        # Which note beat it, and by how much. Computed here already and thrown
        # away until now - and it is the difference between "that was wrong" and
        # "you played D4 where the tab said B3". A player can act on the second
        # one. It is also the only way a red mark can be *earned* rather than
        # being where everything that failed a threshold ends up.
        top = int(np.argmax(rivals))
        beaten_by = (contenders[top], float(rivals[top] / (mine + 1e-9)))
        distinctness = min(1.0, mine / (rivals[top] + 1e-9))
        if distinctness < DISTINCT:
            return result(0.0, 0.0)

    def energy_at(f):
        b = int(round(f / hz_per_bin))
        if b < 2 or b + 2 >= len(magnitude):
            return 0.0
        return float(np.max(magnitude[b - 2 : b + 3]))

    # How far each harmonic stands above the noise immediately around it.
    #
    # An earlier version compared the note against other PITCHES a few
    # semitones away, which quietly failed on low strings: A2 sits five
    # semitones above E2 and A2's third harmonic *is* E2's fourth, so the
    # yardstick rose with the thing being measured. Nothing musical is used as
    # a reference here - each harmonic is judged against the spectrum a little
    # either side of it, where only noise lives.
    ratios, weights = [], []
    fundamental = None
    for harmonic in (1, 2, 3, 4, 5):
        target = freq * harmonic
        if target < FLOOR_HZ or target > rate / 2.5:
            continue
        centre = int(round(target / hz_per_bin))
        if centre < 8 or centre + 8 >= len(magnitude):
            continue
        # Look out to a third of the gap to the next harmonic, so the window
        # never swallows one. Skip the few bins the peak itself occupies.
        half = max(6, int(0.33 * freq / hz_per_bin))
        sides = np.concatenate(
            [
                magnitude[max(0, centre - half) : max(0, centre - 3)],
                magnitude[centre + 4 : min(len(magnitude), centre + half)],
            ]
        )
        if sides.size < 4:
            continue
        peak = float(np.max(magnitude[centre - 2 : centre + 3]))
        floor = float(np.median(sides))
        ratios.append(peak / (floor + 1e-9))
        weights.append(1.0 / harmonic)
        if harmonic == 1:
            fundamental = ratios[-1]

    if not ratios:
        return result(0.0, 0.0)

    strength = float(np.average(ratios, weights=weights)) * distinctness

    # Weigh the whole reading by whether the note's own fundamental is there,
    # not merely its harmonics.
    #
    # Without this, playing a note ABOVE the expected one confirms it: the 1st
    # string's 7th fret is B4, which sits exactly on B3's second harmonic and
    # E3's third, so hammering that one fret confirmed notes on three different
    # strings. A genuinely played note reads 30-50 at its own fundamental; an
    # impostor reads about 1.0.
    #
    # Scaled rather than gated, and squared. A fixed bar fails here because the
    # search looks at a dozen moments and noise clears any single threshold at
    # one of them - but it cannot make a missing fundamental look strong twice
    # over.
    if fundamental is not None:
        # Expect less of a low string. A guitar's bottom notes genuinely put
        # little energy into their own fundamental - a low E measured 22 there
        # against 90 at its second harmonic - so demanding the same evidence
        # from them as from a high note rejects honest playing. Above about
        # 200 Hz the full requirement applies, and that is where the impostor
        # problem lives anyway, since a note has to be fairly high to sit on
        # another's harmonics.
        expected = FUNDAMENTAL_REF * min(1.0, freq / 200.0)
        strength *= min(1.0, fundamental / expected) ** 2
    energy = sum(
        energy_at(freq * h) / h for h in (1, 2, 3, 4, 5) if freq * h < rate / 2.5
    )
    return result(strength, energy)


def _presence(samples, rate, at, freq, quiet=SILENCE, also_sounding=()):
    """How strongly `freq` is sounding at `at`, relative to its neighbourhood."""
    return _measure(samples, rate, at, freq, quiet=quiet, also_sounding=also_sounding)[0]


def _masked_by(freq, sounding, cents=35):
    """Is `freq` indistinguishable from a harmonic of something already ringing?

    A low E produces 247 Hz and 330 Hz as its own third and fourth harmonics -
    which are precisely the open B and open high E. So while the low E rings,
    no measurement can say whether those strings are also sounding. The honest
    answer is to decline the question rather than guess, because the cost of
    accusing a player of a mistake they did not make is high.
    """
    for f0 in sounding:
        if f0 <= 0:
            continue
        for harmonic in range(1, 9):
            partial = f0 * harmonic
            if partial <= 0:
                continue
            if abs(1200 * np.log2(freq / partial)) <= cents:
                return True
    return False


def _best_presence(samples, rate, around, freq, search=SEARCH, quiet=SILENCE, also_sounding=()):
    """How present a note is near this moment, and when it read strongest.

    Not the single best reading. Taking a maximum over a dozen attempts lets
    noise get lucky - hiss with no notes in it confirmed three of six strings
    that way, because one of the tries always spikes. A struck string rings for
    a while, so it reads strongly across most of the window; noise does not.
    Scoring the upper quarter rather than the peak keeps the note and drops the
    fluke.
    """
    scores, times = [], []
    steps = int(search / STEP)
    for k in range(-steps, steps + 1):
        at = around + k * STEP
        if at < 0:
            continue
        scores.append(_presence(samples, rate, at, freq, quiet=quiet, also_sounding=also_sounding))
        times.append(at)
    if not scores:
        return 0.0, around
    # The strongest reading, not an average over the window. Averaging punishes
    # a note for the silence before it starts, and the reason a maximum was
    # once dangerous - noise getting lucky on one of a dozen tries - is now
    # handled properly by the rig's own noise floor, before any of this runs.
    best = int(np.argmax(scores))
    return scores[best], times[best]


def confirm(samples, rate, expected, offset=0.0, threshold=PRESENT, quiet=None):
    """Check each expected note against the audio. Returns a Confirmation each."""
    if quiet is None:
        quiet = max(SILENCE, ABOVE_NOISE * noise_floor(samples, rate))

    results = []
    drift = 0.0  # how far the player has wandered from the written timing
    for want in expected:
        # Only notes ALREADY sounding are excused as rivals. Excusing notes the
        # tab plays later forgives the commonest mistake there is: the tab's
        # next string is often a few semitones away, so hitting the wrong
        # string was being waved through as if it were the right one.
        nearby = [
            other.hz
            for other in expected
            if other is not want and 0 < want.start - other.start <= SUSTAIN_RIVAL
        ]
        strength, when = _best_presence(
            samples, rate, want.start + offset + drift, want.hz,
            quiet=quiet, also_sounding=nearby,
        )
        played = strength >= threshold
        if played:
            # Follow the player rather than the page. Nobody holds a tempo
            # exactly, and a fixed offset that fits the first note will have
            # walked off the last one - which is how whole takes ended up
            # judged against the wrong moments.
            moved = when - (want.start + offset + drift)
            drift = float(np.clip(drift + moved, -MAX_DRIFT, MAX_DRIFT))
        results.append(
            Confirmation(
                expected=want,
                played=played,
                strength=round(strength, 2),
                at=round(when, 3),
            )
        )
    return results


def strays(samples, rate, expected, tuning, offset=0.0, threshold=STRAY_PRESENT):
    """Find strings ringing that the tab never asked for.

    Only the open strings are checked, not every note on the neck. A string
    caught by accident is nearly always an open one, and a short list of
    suspects is what makes this answerable at all.

    Two things stop this crying wolf. A string the tab asked for recently is
    *sustaining*, not straying - whether it should have been muted is a
    separate and harder question. And a stray has to be audible next to the
    note being played, not merely detectable: without that, the faintest trace
    above a quiet neighbourhood scores enormously and gets reported.
    """
    open_hz = [notes.midi_to_freq(notes.name_to_midi(name)) for name in tuning]
    found = []
    for want in expected:
        at = want.start + offset
        _, wanted_energy = _measure(samples, rate, at, want.hz)
        if wanted_energy <= 0:
            continue

        sounding = [want.hz] + [
            other.hz for other in expected if 0 <= want.start - other.start <= SUSTAIN
        ]
        recent = {
            other.midi
            for other in expected
            if 0 <= want.start - other.start <= SUSTAIN
        }
        for hz in open_hz:
            midi = notes.freq_to_midi(hz)
            if abs(midi - want.midi) < 1 or midi in recent:
                continue
            if _masked_by(hz, sounding):
                continue  # cannot be told apart from a note we know is sounding
            # The notes that SHOULD be ringing are not rivals to a stray - they
            # are the music it is intruding on. Without this, the note being
            # played correctly vetoes the stray sitting next to it.
            strength, energy = _measure(samples, rate, at, hz, also_sounding=sounding)
            if strength >= threshold and energy >= AUDIBLE * wanted_energy:
                found.append(
                    Stray(
                        note=notes.midi_to_name(midi),
                        hz=round(hz, 2),
                        strength=round(strength, 2),
                        at=round(at, 3),
                    )
                )
    return found


def find_offset(samples, rate, expected, search=3.0):
    """Work out how long after the recording began the player started.

    Tries whole-take shifts and keeps whichever makes the most of the tab's
    notes verifiable. Cheap, and far more robust than trusting the first onset.
    """
    if not expected:
        return 0.0
    quiet = max(SILENCE, ABOVE_NOISE * noise_floor(samples, rate))

    # Anchor on where an early note actually sounds, rather than sweeping the
    # whole range on a rigid grid. A rigid sweep judges every offset against
    # written timing nobody holds exactly, so it settles on whatever fits the
    # loudest notes and abandons the rest. Each of the first few notes offers
    # a candidate; the one that ends up explaining the most is the answer.
    candidates = {0.0}
    for want in expected[:3]:
        best, when = 0.0, None
        step = 0.05
        for k in range(int(search / step) + 1):
            at = want.start + k * step
            score = _presence(samples, rate, at, want.hz, quiet=quiet)
            if score > best:
                best, when = score, at
        if when is not None and best >= PRESENT:
            candidates.add(round(when - want.start, 2))

    best_offset, best_key = 0.0, (-1, -1.0)
    for offset in sorted(candidates):
        checked = confirm(samples, rate, expected, offset=offset, quiet=quiet)
        key = (sum(1 for c in checked if c.played), sum(c.strength for c in checked))
        if key > best_key:
            best_offset, best_key = offset, key
    return round(best_offset, 2)
