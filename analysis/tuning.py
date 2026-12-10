"""Find the body length and the tone holes that play a D major scale.

Run with `python analysis/tuning.py [path/to/flute.py]`. The model comes from
acoustics.py; the length is tuned for the lowest note, then each hole from
the bottom up for the next note of the scale, and the whole loop repeats
until the positions settle. Each position is found with the secant method
starting from the current one, so the resonance never leaves the search
window around the target note.

balance() then trades a few cents on each note for evenly spaced holes:
it moves the holes, the cork and changes the bore side diameter of each
finger hole until the spacings within the hands are as equal as they can be
with every note of the scale within BALANCE_CENTS. It also keeps the
chromatic and second octave notes in EXTRA_NOTES within EXTRA_CENTS, each on
the fingering the model plays best at the start; going further costs
EXCESS_WEIGHT per square cent instead of being forbidden.
"""

import functools
import itertools
import math
import multiprocessing
import os
import sys

from scipy.optimize import minimize

import acoustics
import fingerings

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

PASSES = 4
SEARCH_STEP = 1
FINGER_SPACING = (25, 45)
SOCKET_MARGIN = 8
POSITION_STEP = 5
DIAMETER_STEP = 0.5
TOLERANCE_CENTS = 0.1
MAX_HOLE_DIAMETER = 8
MIN_HOLE_SPACING = 12
MIN_HOLE_DIAMETER = 3
SECANT_ITERATIONS = 8
HAND_SPACING_MAX = 55
BALANCE_CENTS = 8
BALANCE_STEP = 0.02
BALANCE_ITERATIONS = 100
BALANCE_SEARCH_CENTS = 200
BALANCE_SEARCH_STEP_CENTS = 5
REFINE_CENTS = 1
DIAMETER_WEIGHT = 1
EXTRA_CENTS = 12
CORK_DISTANCES = range(18, 29)
FEASIBLE_CENTS = 0.5
CORK_TIMEOUT = 300
RIGHT_HAND_SPREAD = 4

EXTRA_NOTES = [
    'F4', 'G#4', 'A#4', 'C5',
    'D5', 'D#5', 'E5', 'F5', 'F#5', 'G5', 'G#5', 'A5', 'A#5', 'B5', 'C6', 'C#6',
]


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
    magnitudes = model.log_magnitudes(frequencies, holes)

    best = min(range(1, steps), key=lambda i: magnitudes[i])

    a, b, c = magnitudes[best - 1:best + 2]

    return frequencies[best] + 0.5 * (a - c) / (a - 2*b + c) * SEARCH_STEP


def cents(model, fingering, key_open, target):
    return 1200 * math.log2(resonance_near(model, open_holes(fingering, key_open), target) / target)


def solve(error, start, low, high, step):
    x0, x1 = start, min(start + step, high)
    if x1 == x0:
        x1 = max(start - step, low)
    e0, e1 = error(x0), error(x1)

    for _ in range(SECANT_ITERATIONS):
        if abs(e1) < TOLERANCE_CENTS or e1 == e0:
            break

        x0, x1 = x1, min(max(x1 - e1 * (x1 - x0) / (e1 - e0), low), high)
        e0, e1 = e1, error(x1)

    final = error(x1)

    return x1, final


def spacing_limits(flute, index):
    """Center distance limits between finger hole index and the one below it."""
    if index == flute.BODY_SPLIT_AFTER_HOLE - 1:
        # The body joint sleeve sits halfway between the hands
        return flute.JOINT_LENGTH + MAX_HOLE_DIAMETER + 2 * SOCKET_MARGIN, HAND_SPACING_MAX

    return FINGER_SPACING


def sleeve_top(flute, key_position, key_diameter):
    """Position of the upper edge of the foot joint sleeve."""
    return key_position - key_diameter/2 - flute.FOOT_JOINT_MARGIN - flute.JOINT_LENGTH


def foot_limit(flute, key_position, key_diameter):
    """Lowest position of the last finger hole that clears the foot joint sleeve."""
    return sleeve_top(flute, key_position, key_diameter) - MAX_HOLE_DIAMETER/2 - SOCKET_MARGIN


def arrange(flute, reach, limit):
    """Move holes up from their reach until every spacing is within its limits.

    A hole can only move up, toward the blow hole, by shrinking. Lowering
    each position to the tightest bound until nothing changes gives the
    arrangement closest to the reach, so the holes stay as large as possible.
    """
    positions = list(reach)
    positions[-1] = min(positions[-1], limit)

    changed = True
    while changed:
        changed = False

        for index in range(len(positions) - 1):
            low, high = spacing_limits(flute, index)

            if positions[index + 1] - positions[index] > high + 1e-9:
                positions[index + 1] = positions[index] + high
                changed = True

            if positions[index + 1] - positions[index] < low - 1e-9:
                positions[index] = positions[index + 1] - low
                changed = True

    return positions


def tune(model):
    flute = model.flute
    positions = [position for position, _, _ in model.holes]
    diameters = [radius * 2000 for _, radius, _ in model.holes]
    outer_radii = [radius for _, _, radius in model.holes]
    fingers = len(positions) - 1

    # Tapered holes keep their outer size; plain holes are as wide outside as at the bore
    tapered = hasattr(flute, 'TONE_HOLE_INNER_DIAMETERS')

    def apply():
        model.holes = [(position, diameter / 2000, outer if tapered else diameter / 2000) for position, diameter, outer in zip(positions, diameters, outer_radii)]

    def target(index):
        fingering, key_open, name = TARGETS[len(positions) - index]
        return fingering, key_open, frequency_of(name)

    def bounds(index):
        upper = (positions[index + 1] if index + 1 < len(positions) else model.length) - MIN_HOLE_SPACING
        lower = positions[index - 1] + MIN_HOLE_SPACING if index > 0 else MIN_HOLE_SPACING
        return lower, upper

    def tune_position(index):
        fingering, key_open, frequency = target(index)

        def error(position):
            positions[index] = position
            apply()
            return cents(model, fingering, key_open, frequency)

        positions[index], _ = solve(error, positions[index], *bounds(index), POSITION_STEP)
        apply()

    def tune_diameter(index):
        fingering, key_open, frequency = target(index)

        def error(diameter):
            diameters[index] = diameter
            apply()
            return cents(model, fingering, key_open, frequency)

        diameters[index], final = solve(error, diameters[index], MIN_HOLE_DIAMETER, MAX_HOLE_DIAMETER, DIAMETER_STEP)
        apply()

        # Out of range: keep the clamped diameter and move the hole instead
        if abs(final) > TOLERANCE_CENTS:
            tune_position(index)

    for _ in range(PASSES):
        fingering, key_open, name = TARGETS[0]
        frequency = frequency_of(name)

        def length_error(length):
            model.length = length
            return cents(model, fingering, key_open, frequency)

        model.length, _ = solve(length_error, model.length, positions[-1] + MIN_HOLE_SPACING, 2 * model.length, POSITION_STEP)

        tune_position(fingers)

        # Where each finger hole would sit at the largest diameter
        reach = []
        for index in range(fingers):
            saved = positions[index], diameters[index]
            diameters[index] = MAX_HOLE_DIAMETER
            tune_position(index)
            reach.append(positions[index])
            positions[index], diameters[index] = saved
            apply()

        goal = arrange(flute, reach, foot_limit(flute, positions[-1], diameters[-1]))

        for index in reversed(range(fingers)):
            positions[index] = goal[index]
            apply()
            tune_diameter(index)

    return model.length, positions, diameters


def quick_cents(model, fingering, key_open, target):
    """Like cents(), on a coarser grid in cents, fast enough for the optimizer."""
    return quick_cents_holes(model, open_holes(fingering, key_open), target)


def quick_cents_holes(model, holes, target):
    steps = BALANCE_SEARCH_CENTS // BALANCE_SEARCH_STEP_CENTS
    offsets = [i * BALANCE_SEARCH_STEP_CENTS for i in range(-steps, steps + 1)]
    magnitudes = model.log_magnitudes([target * 2 ** (c / 1200) for c in offsets], holes)

    best = min(range(1, len(offsets) - 1), key=lambda i: magnitudes[i])
    a, b, c = magnitudes[best - 1:best + 2]
    rough = offsets[best] + 0.5 * (a - c) / (a - 2*b + c) * BALANCE_SEARCH_STEP_CENTS

    # A parabola over the coarse grid is off by a fraction of a cent, and the
    # error jumps when the grid point changes, which upsets the optimizer's
    # gradients: a second parabola over REFINE_CENTS around it is smooth
    a, b, c = model.log_magnitudes([target * 2 ** ((rough + d) / 1200) for d in (-REFINE_CENTS, 0, REFINE_CENTS)], holes)

    return rough + 0.5 * (a - c) / (a - 2*b + c) * REFINE_CENTS


def balance(model):
    """Even out the finger hole spacings, keeping every note within BALANCE_CENTS.

    The variables are the body length, the positions of all holes and the
    bore side diameters of the finger holes; the keyed hole keeps its size.
    The cost is the spread of the spacings within the hands around their
    mean, minus DIAMETER_WEIGHT for each mm of diameter, so the holes stay
    as large as the spacing allows.
    """
    flute = model.flute
    holes = len(model.holes)
    fingers = holes - 1
    split = flute.BODY_SPLIT_AFTER_HOLE
    outer_radii = [radius for _, _, radius in model.holes]
    tapered = hasattr(flute, 'TONE_HOLE_INNER_DIAMETERS')
    key_radius = model.holes[-1][1]

    within_hands = [index for index in range(fingers - 1) if index != split - 1]

    # Each extra note keeps the fingering the model plays best at the start
    spectra = fingerings.spectra(model)
    usual = dict((name, chart[0]) for name, chart in fingerings.CHART)
    extras = []
    for name in EXTRA_NOTES:
        # A half covered split hole is not among the fingerings best() tries
        fingering = usual[name] if 'h' in usual[name] else fingerings.best(spectra, name, usual[name]) or usual[name]
        extras.append((name, fingering, fingerings.open_holes(fingering), frequency_of(name)))
    targets = [(fingering, key_open, frequency_of(name)) for fingering, key_open, name in TARGETS]

    # x is the length, the hole positions and the finger hole diameters
    def unpack(x):
        return x[0], list(x[1:1 + holes]), list(x[1 + holes:])

    def apply(x):
        length, positions, diameters = unpack(x)
        model.length = length
        model.holes = [
            (position, diameter / 2000, outer if tapered else diameter / 2000)
            for position, diameter, outer in zip(positions, diameters + [key_radius * 2000], outer_radii)
        ]

    def spacings(x):
        _, positions, _ = unpack(x)
        return [b - a for a, b in zip(positions, positions[1:])]

    def cost(x):
        gaps = [spacings(x)[index] for index in within_hands]
        mean = sum(gaps) / len(gaps)
        _, _, diameters = unpack(x)
        return sum((gap - mean)**2 for gap in gaps) - DIAMETER_WEIGHT * sum(diameters)

    def tuning_margins(x):
        apply(x)
        errors = [quick_cents(model, *target) for target in targets]
        extra = [quick_cents_holes(model, holes, target) for _, _, holes, target in extras]

        return (
            [BALANCE_CENTS - error for error in errors] + [BALANCE_CENTS + error for error in errors]
            + [EXTRA_CENTS - error for error in extra] + [EXTRA_CENTS + error for error in extra]
        )

    def spacing_margins(x):
        gaps = spacings(x)
        margins = []

        for index in range(fingers - 1):
            low, high = spacing_limits(flute, index)
            margins += [gaps[index] - low, high - gaps[index]]

        # The right hand spacings may differ by at most RIGHT_HAND_SPREAD
        right = gaps[flute.BODY_SPLIT_AFTER_HOLE:fingers - 1]
        margins += [RIGHT_HAND_SPREAD - abs(a - b) for a, b in itertools.combinations(right, 2)]

        _, positions, _ = unpack(x)
        margins.append(foot_limit(flute, positions[-1], key_radius * 2000) - positions[-2])

        return margins

    x0 = [model.length] + [position for position, _, _ in model.holes] + [radius * 2000 for _, radius, _ in model.holes[:fingers]]
    bounds = [(None, None)] * (1 + holes) + [(MIN_HOLE_DIAMETER, MAX_HOLE_DIAMETER)] * fingers

    result = minimize(
        cost, x0, method='SLSQP', bounds=bounds,
        constraints=[{'type': 'ineq', 'fun': tuning_margins}, {'type': 'ineq', 'fun': spacing_margins}],
        options={'eps': BALANCE_STEP, 'maxiter': BALANCE_ITERATIONS},
    )

    apply(result.x)
    length, positions, diameters = unpack(result.x)

    model.balance_cost = result.fun
    model.balance_violation = -min(min(tuning_margins(result.x)), min(spacing_margins(result.x)), 0)
    model.balance_message = result.message
    model.extra_cents = [(name, fingering, quick_cents_holes(model, holes, target)) for name, fingering, holes, target in extras]

    return length, positions, diameters + [key_radius * 2000]


def report(model, length, positions, diameters):
    print(f'CORK_DISTANCE = {model.cork:g}')
    print(f'LENGTH_BELOW_BLOW_HOLE = {length:.1f}')
    print(f'TONE_HOLE_INNER_DIAMETERS = ({", ".join(f"{d:.1f}" for d in diameters)})')
    print(f'TONE_HOLE_POSITIONS = ({", ".join(f"{p:.1f}" for p in positions)})')
    print(f'Spacings: {", ".join(f"{b - a:.1f}" for a, b in zip(positions, positions[1:]))}')
    print(f'Foot sleeve clearance: {sleeve_top(model.flute, positions[-1], diameters[-1]) - positions[-2] - 1000 * model.holes[-2][2]:.1f}')
    print()

    for fingering, key_open, name in TARGETS:
        print(f'{fingering:<12}{"open" if key_open else "":<6}{name:<5}{cents(model, fingering, key_open, frequency_of(name)):+.1f} cents')


def balance_cork(path, cork):
    """Tune and balance the flute at one cork distance, in a worker process."""
    model = acoustics.Model(acoustics.load_flute(path))
    model.cork = cork

    if not tune(model):
        return cork, None

    length, positions, diameters = balance(model)

    return cork, {
        'cost': model.balance_cost,
        'violation': model.balance_violation,
        'extra_cents': model.extra_cents,
        'result': (length, positions, diameters),
    }


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else acoustics.FLUTE_PATH

    # The cork moves every note at once, so each distance gets its own tuning
    # and balance; they are independent, so each runs on its own core
    pool = multiprocessing.Pool(min(len(CORK_DISTANCES), os.cpu_count()))
    best = None

    results = pool.imap_unordered(functools.partial(balance_cork, path), CORK_DISTANCES)

    for _ in CORK_DISTANCES:
        # Now and then the optimizer never ends on one cork: give up on it
        # rather than wait forever, the others are done by then
        try:
            cork, found = results.next(timeout=CORK_TIMEOUT)
        except multiprocessing.TimeoutError:
            print(f'The other corks took over {CORK_TIMEOUT} s: skipped')
            break

        if found is None:
            print(f'Cork {cork:2} mm: the scale does not tune')
            continue

        worst = max(abs(cents) for _, _, cents in found['extra_cents'])
        print(f'Cork {cork:2} mm: cost {found["cost"]:8.1f}, worst extra note {worst:+5.1f} cents, violation {found["violation"]:.1f}')

        # SLSQP often stops at the edge of the constraints: keep only the corks that respect them
        if found['violation'] <= FEASIBLE_CENTS and (best is None or found['cost'] < best[1]['cost']):
            best = cork, found

    # The workers would crash in the OpenCascade teardown on a clean exit
    pool.terminate()

    if best is None:
        print('No cork keeps every note within its limits')
        return

    cork, found = best
    length, positions, diameters = found['result']

    model = acoustics.Model(acoustics.load_flute(path))
    model.cork = cork
    model.length = length
    tapered = hasattr(model.flute, 'TONE_HOLE_INNER_DIAMETERS')
    model.holes = [
        (position, diameter / 2000, outer if tapered else diameter / 2000)
        for (_, _, outer), position, diameter in zip(model.holes, positions, diameters)
    ]

    print()
    print(f'Balanced within {BALANCE_CENTS} cents:')
    report(model, length, positions, diameters)
    print()

    for name, fingering, cents in found['extra_cents']:
        print(f'{fingerings.display(fingering):<12}{name:<5}{cents:+.1f} cents')


if __name__ == '__main__':
    main()

    # Skip the OpenCascade teardown loaded by flute.py, which crashes on exit
    sys.stdout.flush()
    os._exit(0)
