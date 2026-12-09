"""Find the body length and the tone hole positions that play a D major scale.

Run with `python tuning.py [path/to/flute.py]`. The model comes from
acoustics.py; the length is tuned for the lowest note, then each hole from
the bottom up for the next note of the scale, and the whole loop repeats
until the positions settle. Each position is found with the secant method
starting from the current one, so the resonance never leaves the search
window around the target note.
"""

import math
import os
import sys
from pathlib import Path

import acoustics

TARGETS = [
    ('xxx xxx', False, 'D4'),
    ('xxx xxx', True, 'D#4'),
    ('xxx xxo', False, 'E4'),
    ('xxx xoo', False, 'F#4'),
    ('xxx ooo', False, 'G4'),
    ('xxo ooo', False, 'A4'),
    ('xoo ooo', False, 'B4'),
    ('ooo ooo', False, 'C#5'),
]

PASSES = 3
SECANT_STEP = 5
SECANT_ITERATIONS = 8
TOLERANCE_CENTS = 0.1
MIN_HOLE_SPACING = 12
SEARCH_STEP = 1


def frequency_of(name):
    note, octave = name[:-1], int(name[-1])
    midi = 12 * (octave + 1) + acoustics.NOTE_NAMES.index(note)

    return acoustics.REFERENCE_PITCH * 2 ** ((midi - 69) / 12)


def open_holes(fingering, key_open):
    return [c == 'o' for c in fingering.replace(' ', '')] + [key_open]


def resonance_near(model, holes, target):
    low, high = target * 2 ** (-3 / 12), target * 2 ** (3 / 12)

    steps = int((high - low) / SEARCH_STEP)
    frequencies = [low + i * SEARCH_STEP for i in range(steps + 1)]
    magnitudes = [abs(model.input_impedance(f, holes)) for f in frequencies]

    best = min(range(1, steps), key=lambda i: magnitudes[i])

    a, b, c = (math.log(m) for m in magnitudes[best - 1:best + 2])

    return frequencies[best] + 0.5 * (a - c) / (a - 2*b + c) * SEARCH_STEP


def cents(model, fingering, key_open, target):
    return 1200 * math.log2(resonance_near(model, open_holes(fingering, key_open), target) / target)


def solve(error, start, low, high):
    x0, x1 = start, min(start + SECANT_STEP, high)
    e0, e1 = error(x0), error(x1)

    for _ in range(SECANT_ITERATIONS):
        if abs(e1) < TOLERANCE_CENTS or e1 == e0:
            break

        x0, x1 = x1, min(max(x1 - e1 * (x1 - x0) / (e1 - e0), low), high)
        e0, e1 = e1, error(x1)

    error(x1)

    return x1


def tune(model):
    radii = [radius for _, radius in model.holes]
    positions = [position for position, _ in model.holes]

    def apply():
        model.holes = list(zip(positions, radii))

    for _ in range(PASSES):
        fingering, key_open, name = TARGETS[0]
        target = frequency_of(name)

        def length_error(length):
            model.length = length
            return cents(model, fingering, key_open, target)

        model.length = solve(length_error, model.length, positions[-1] + MIN_HOLE_SPACING, 2 * model.length)

        for index in reversed(range(len(positions))):
            fingering, key_open, name = TARGETS[len(positions) - index]
            target = frequency_of(name)

            upper = (positions[index + 1] if index + 1 < len(positions) else model.length) - MIN_HOLE_SPACING
            lower = positions[index - 1] + MIN_HOLE_SPACING if index > 0 else MIN_HOLE_SPACING

            def hole_error(position):
                positions[index] = position
                apply()
                return cents(model, fingering, key_open, target)

            positions[index] = solve(hole_error, positions[index], lower, upper)
            apply()

    return model.length, positions


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name('flute.py')
    model = acoustics.Model(acoustics.load_flute(path))

    length, positions = tune(model)

    print(f'LENGTH_BELOW_BLOW_HOLE = {length:.1f}')
    print(f'TONE_HOLE_POSITIONS = ({", ".join(f"{p:.1f}" for p in positions)})')
    print()

    for fingering, key_open, name in TARGETS:
        print(f'{fingering:<12}{"open" if key_open else "":<6}{name:<5}{cents(model, fingering, key_open, frequency_of(name)):+.1f} cents')


if __name__ == '__main__':
    main()

    # Skip the OpenCascade teardown loaded by flute.py, which crashes on exit
    sys.stdout.flush()
    os._exit(0)
