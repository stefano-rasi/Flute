"""Fingering chart of the one-keyed baroque flute.

From the chart by Clive Catterall published on woodenflute.com
(https://woodenflute.com/playing/fingerchart_baroque). Each fingering lists
holes 1 to 6 from the blow hole down: a digit is a closed hole, '-' an open
one, 'h' a split hole with one half covered, and a trailing 'k' means the
D# key is pressed open. The first fingering
of each note is the usual one, the others are alternatives.

best() looks through every combination of holes and key for the one the
acoustic model plays closest to the note, among those that speak well
enough, preferring the ones that move fewer fingers from the usual fingering.
"""

import itertools
import math

import acoustics

SOURCE = 'https://woodenflute.com/playing/fingerchart_baroque'

MIN_DEPTH = 2.5
CHANGE_PENALTY_CENTS = 5

CHART = [
    ('D4', ['123456']),
    ('D#4', ['123456k']),
    ('E4', ['12345-']),
    ('F4', ['1234h6', '1234-6']),
    ('F#4', ['1234--k', '123-56']),
    ('G4', ['123---']),
    ('G#4', ['12-456']),
    ('A4', ['12----']),
    ('A#4', ['1-345-', '1-3456k']),
    ('B4', ['1-----']),
    ('C5', ['-23---']),
    ('C#5', ['------']),
    ('D5', ['-23456']),
    ('D#5', ['123456k']),
    ('E5', ['12345-']),
    ('F5', ['1234-6']),
    ('F#5', ['1234--k', '123-56k']),
    ('G5', ['123---']),
    ('G#5', ['12-4-6k', '12-4--']),
    ('A5', ['12----']),
    ('A#5', ['1-3---', '12-456k']),
    ('B5', ['1-----']),
    ('C6', ['-2-456k']),
    # The source lists the second one as "db'", after C#6, and notes that
    # C#6 has many variants
    ('C#6', ['---45-k', '-234--k']),
    ('D6', ['-23---k']),
    ('D#6', ['123-56k']),
    ('E6', ['12--56k']),
    ('F6', ['12-4--k']),
    ('F#6', ['12-4--']),
    ('G6', ['1-3---']),
]


def open_holes(fingering):
    """Open state of holes 1 to 6 and of the key, as the acoustic model wants it."""
    return [acoustics.HALF_OPEN if c == 'h' else c == '-' for c in fingering[:6]] + [fingering.endswith('k')]


def display(fingering):
    """Fingering as 'xxx xxx', with 'k' when the key is pressed."""
    holes = ''.join({'-': 'o', 'h': 'h'}.get(c, 'x') for c in fingering[:6])

    return f'{holes[:3]} {holes[3:]}' + (' k' if fingering.endswith('k') else '')


ALL = [
    ''.join(str(index + 1) if closed else '-' for index, closed in enumerate(holes)) + ('k' if key else '')
    for *holes, key in itertools.product([True, False], repeat=7)
]


def changes(fingering, other):
    """Number of fingers that move from one fingering to the other."""
    return sum(a != b for a, b in zip(open_holes(fingering), open_holes(other)))


def spectra(model):
    """Impedance minima of every fingering, and of the chart ones that half cover a split hole."""
    charted = [fingering for _, options in CHART for fingering in options if fingering not in ALL]

    return {fingering: model.minima(open_holes(fingering)) for fingering in ALL + charted}


def rate(minima, name):
    """Cents from the note and depth of the resonance that plays it, or None."""
    target = acoustics.note_frequency(name)
    found = acoustics.nearest(minima, target)

    return found and (1200 * math.log2(found[0] / target), found[1])


def best(spectra, name, usual):
    """The fingering that plays the note best, or None if none speaks well enough."""
    def score(fingering):
        cents, _ = rate(spectra[fingering], name)
        return abs(cents) + CHANGE_PENALTY_CENTS * changes(fingering, usual)

    candidates = [
        fingering for fingering in spectra
        if (rated := rate(spectra[fingering], name)) and rated[1] >= MIN_DEPTH
    ]

    return min(candidates, key=score, default=None)
