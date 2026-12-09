"""Fingering chart of the one-keyed baroque flute.

From the chart by Clive Catterall published on woodenflute.com
(https://woodenflute.com/playing/fingerchart_baroque). Each fingering lists
holes 1 to 6 from the blow hole down: a digit is a closed hole, '-' an open
one, and a trailing 'k' means the D# key is pressed open. The first fingering
of each note is the usual one, the others are alternatives.
"""

SOURCE = 'https://woodenflute.com/playing/fingerchart_baroque'

CHART = [
    ('D4', ['123456']),
    ('D#4', ['123456k']),
    ('E4', ['12345-']),
    ('F4', ['1234-6']),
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
    return [c == '-' for c in fingering[:6]] + [fingering.endswith('k')]


def display(fingering):
    """Fingering as 'xxx xxx', with 'k' when the key is pressed."""
    holes = ''.join('o' if c == '-' else 'x' for c in fingering[:6])

    return f'{holes[:3]} {holes[3:]}' + (' k' if fingering.endswith('k') else '')
