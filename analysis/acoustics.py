"""Predict the notes of the flute with a transfer matrix model.

Run with `python analysis/acoustics.py [path/to/flute.py]`. The geometry comes from
BaroqueFlute; the flute plays near the minima of the input impedance seen
from the blow hole, which is the parallel of the cork cavity and of the
body with its tone holes, in series with the blow hole chimney.

Every function takes the frequency as a number or as a numpy array, so a
whole spectrum is computed in one pass.
"""

import math
import os
import sys
from pathlib import Path

import numpy as np

FLUTE_PATH = Path(__file__).resolve().parent.parent / 'flute.py'

TEMPERATURE = 25
REFERENCE_PITCH = 440

LIP_COVERAGE = 0.25
HOLE_RADIATION_FACTOR = 0.7
BLOW_HOLE_RADIATION_FACTOR = 0.82

# Open state of a split hole with one of its halves covered
HALF_OPEN = 0.5

SLICE_LENGTH = 5

MIN_FREQUENCY = 200
MAX_FREQUENCY = 3500
FREQUENCY_STEP = 1

RESONANCES = 3

SPECTRUM_LOW = 240
SPECTRUM_HIGH = 2500
SPECTRUM_STEP_CENTS = 4

SEARCH_SEMITONES = 3

NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

FINGERINGS = [
    ('xxx xxx', False),
    ('xxx xxx', True),
    ('xxx xxo', False),
    ('xxx xoo', False),
    ('xxx ooo', False),
    ('xxo ooo', False),
    ('xoo ooo', False),
    ('ooo ooo', False),
]

SPEED_OF_SOUND = 331.45 * math.sqrt(1 + TEMPERATURE / 273.15)
AIR_DENSITY = 1.2929 * 273.15 / (273.15 + TEMPERATURE)


def load_flute(path):
    source = Path(path).read_text(encoding='utf-8').split('\nflute = ')[0]
    namespace = {'__file__': str(path)}
    exec(compile(source, str(path), 'exec'), namespace)

    return namespace['BaroqueFlute']()


def wavenumber(frequency, radius):
    omega = 2 * math.pi * frequency
    root = np.sqrt(frequency)

    return omega / SPEED_OF_SOUND * (1 + 1.65e-3 / (radius * root)) - 2.95e-5j * root / radius


def impedance(radius):
    return AIR_DENSITY * SPEED_OF_SOUND / (math.pi * radius**2)


def cylinder(load, frequency, radius, length):
    k = wavenumber(frequency, radius)
    zc = impedance(radius)

    cos, sin = np.cos(k * length), np.sin(k * length)

    if load is None:
        return -1j * zc * cos / sin

    return zc * (load * cos + 1j * zc * sin) / (zc * cos + 1j * load * sin)


def open_end(frequency, radius):
    k = 2 * math.pi * frequency / SPEED_OF_SOUND

    return impedance(radius) * (0.25 * (k * radius)**2 + 1j * 0.6133 * k * radius)


def inner_correction(hole_radius, bore_radius):
    d = hole_radius / bore_radius

    return hole_radius * (0.822 - 0.095*d - 1.566*d**2 + 2.138*d**3 - 1.640*d**4 + 0.502*d**5)


def segment_area(radius, distance):
    """Area of the part of a circle beyond a chord at distance from the centre."""
    return radius**2 * math.acos(distance / radius) - distance * math.sqrt(radius**2 - distance**2)


def tone_hole(load, frequency, bore_radius, hole_radius, outer_radius, chimney, is_open, collar=0, top_radius=None):
    """Tone hole of hole_radius at the bore and outer_radius outside, wider or narrower.

    The chimney is a cone from the bore up to a straight collar of
    outer_radius at the top. A cone has the inertance of a cylinder of
    hole_radius shortened by the ratio of the radii, and the volume of a
    cylinder of hole_radius lengthened by the mean ratio of the areas; the
    collar counts with the square of the ratio. A split hole has a collar of
    top_radius, the radius of a circle of the same area as its open part.
    """
    k = wavenumber(frequency, hole_radius)
    zh = impedance(hole_radius)

    inner = inner_correction(hole_radius, bore_radius)
    ratio = hole_radius / outer_radius
    top = outer_radius if top_radius is None else top_radius
    top_ratio = hole_radius / top

    if is_open:
        length = (chimney - collar) * ratio + collar * top_ratio**2 + inner + HOLE_RADIATION_FACTOR * top * top_ratio**2
        shunt = 1j * zh * np.tan(k * length) + zh * (np.real(k) * hole_radius)**2 / 4
    else:
        volume = (chimney - collar) * (1 + 1/ratio + 1/ratio**2) / 3 + collar / top_ratio**2
        shunt = -1j * zh / np.tan(k * volume) + 1j * zh * k * inner

    series = 1j * zh * k * -0.28 * hole_radius * (hole_radius / bore_radius)**2

    return series + shunt * load / (shunt + load)


class Model:
    def __init__(self, flute):
        self.flute = flute

        bore_radius = getattr(flute, 'bore_radius', lambda position: flute.inner_radius)
        self.bore_radius = lambda position: bore_radius(position) / 1000

        # Holes are (position, radius at the bore, radius outside)
        count = len(flute.TONE_HOLE_POSITIONS)
        inner = getattr(flute, 'TONE_HOLE_INNER_DIAMETERS', None) or getattr(flute, 'TONE_HOLE_DIAMETERS', None) or [flute.TONE_HOLE_DIAMETER] * count
        outer = inner

        if hasattr(flute, 'TONE_HOLE_INNER_DIAMETERS'):
            outer = [flute.TONE_HOLE_DIAMETER] * (count - 1) + [getattr(flute, 'KEYED_HOLE_DIAMETER', flute.TONE_HOLE_DIAMETER)]

        self.holes = [(position, a / 2000, b / 2000) for position, a, b in zip(flute.TONE_HOLE_POSITIONS, inner, outer)]

        self.length = flute.LENGTH_BELOW_BLOW_HOLE
        self.cork = flute.CORK_DISTANCE

        self.blow_hole_radius = flute.BLOW_HOLE_DIAMETER / 2000
        self.blow_hole_top = getattr(flute, 'blow_hole_top', flute.outer_radius)

    def chimney(self, position, top):
        return (top - self.bore_radius(position) * 1000) / 1000

    def slices(self, start, end):
        """(radius, length) in m of the cylinders that make up the bore from start to end.

        Neighbouring slices of the same radius merge into one cylinder,
        which gives the same result as chaining them.
        """
        count = max(1, math.ceil((end - start) / SLICE_LENGTH))
        step = (end - start) / count

        merged = []
        for i in range(count):
            radius = self.bore_radius(start + (i + 0.5) * step)

            if merged and merged[-1][0] == radius:
                merged[-1][1] += step / 1000
            else:
                merged.append([radius, step / 1000])

        return merged

    def bore(self, load, frequency, start, end):
        for radius, length in reversed(self.slices(start, end)):
            load = cylinder(load, frequency, radius, length)

        return load

    def body(self, frequency, open_holes):
        position = self.length
        load = open_end(frequency, self.bore_radius(position))

        keyed = len(self.holes) - 1

        for index in reversed(range(len(self.holes))):
            hole_position, hole_radius, outer_radius = self.holes[index]

            load = self.bore(load, frequency, hole_position, position)
            position = hole_position

            top = self.flute.outer_radius
            chimney = self.chimney(hole_position, top)

            if index == keyed:
                chimney += self.flute.PAD_SEAT_HEIGHT / 1000

                if not open_holes[index]:
                    chimney = max(chimney - self.flute.PAD_PLUG_LENGTH / 1000, 1e-4)

            collar = getattr(self.flute, 'hole_collar', lambda diameter: 0)(outer_radius * 2000) / 1000
            top_radius = None

            # The bridge of the split hole takes a strip out of its top, and
            # half covering it leaves one of the two halves open
            if index + 1 == getattr(self.flute, 'SPLIT_HOLE', None):
                offset = getattr(self.flute, 'SPLIT_BRIDGE_OFFSET', 0) / 1000
                half_width = self.flute.SPLIT_BRIDGE_WIDTH / 2000

                if open_holes[index] == HALF_OPEN:
                    area = segment_area(outer_radius, offset + half_width)
                else:
                    area = math.pi * outer_radius**2 - segment_area(outer_radius, offset - half_width) + segment_area(outer_radius, offset + half_width)

                top_radius = math.sqrt(area / math.pi)
                collar = max(collar, self.flute.SPLIT_BRIDGE_DEPTH / 1000)

            load = tone_hole(load, frequency, self.bore_radius(hole_position), hole_radius, outer_radius, chimney, bool(open_holes[index]), collar, top_radius)

        return self.bore(load, frequency, 0, position)

    def cork_cavity(self, frequency):
        load = None
        for radius, length in self.slices(-self.cork, 0):
            load = cylinder(load, frequency, radius, length)

        return load

    def blow_hole(self, frequency):
        radius = self.blow_hole_radius * math.sqrt(1 - LIP_COVERAGE)

        k = wavenumber(frequency, radius)
        zh = impedance(radius)

        length = self.chimney(0, self.blow_hole_top) + inner_correction(radius, self.bore_radius(0)) + BLOW_HOLE_RADIATION_FACTOR * radius

        return 1j * zh * np.tan(k * length) + zh * (np.real(k) * radius)**2 / 4

    def input_impedance(self, frequency, open_holes):
        body = self.body(frequency, open_holes)
        cork = self.cork_cavity(frequency)

        return self.blow_hole(frequency) + body * cork / (body + cork)

    def log_magnitudes(self, frequencies, open_holes):
        """Natural log of |Z| at each frequency, as a list."""
        return np.log(np.abs(self.input_impedance(np.asarray(frequencies, dtype=float), open_holes))).tolist()

    def resonances(self, open_holes):
        frequencies = [MIN_FREQUENCY + i * FREQUENCY_STEP for i in range(int((MAX_FREQUENCY - MIN_FREQUENCY) / FREQUENCY_STEP) + 1)]
        magnitudes = self.log_magnitudes(frequencies, open_holes)

        found = []
        for i in range(1, len(frequencies) - 1):
            a, b, c = magnitudes[i - 1], magnitudes[i], magnitudes[i + 1]

            if b < a and b < c:
                offset = 0.5 * (a - c) / (a - 2*b + c)
                found.append(frequencies[i] + offset * FREQUENCY_STEP)

                if len(found) == RESONANCES:
                    break

        return found


    def minima(self, open_holes):
        """Every minimum of the input impedance with its depth.

        The depth is how far, in natural log of |Z|, the minimum sits below
        the lower of its two neighbouring maxima: deep minima speak easily,
        shallow ones barely sound.
        """
        steps = int(1200 * math.log2(SPECTRUM_HIGH / SPECTRUM_LOW) / SPECTRUM_STEP_CENTS)
        frequencies = [SPECTRUM_LOW * 2 ** (i * SPECTRUM_STEP_CENTS / 1200) for i in range(steps + 1)]
        magnitudes = self.log_magnitudes(frequencies, open_holes)

        found = []
        for i in range(1, steps):
            a, b, c = magnitudes[i - 1:i + 2]
            if not (b < a and b < c):
                continue

            offset = 0.5 * (a - c) / (a - 2*b + c)

            left = i
            while left > 0 and magnitudes[left - 1] >= magnitudes[left]:
                left -= 1

            right = i
            while right < steps and magnitudes[right + 1] >= magnitudes[right]:
                right += 1

            found.append((frequencies[i] * 2 ** (offset * SPECTRUM_STEP_CENTS / 1200), min(magnitudes[left], magnitudes[right]) - b))

        return found


def nearest(minima, target):
    """The minimum closest to the target within SEARCH_SEMITONES, or None."""
    close = [m for m in minima if abs(1200 * math.log2(m[0] / target)) <= SEARCH_SEMITONES * 100]

    return min(close, key=lambda m: abs(math.log2(m[0] / target)), default=None)


def note_frequency(name):
    note, octave = name[:-1], int(name[-1])
    midi = 12 * (octave + 1) + NOTE_NAMES.index(note)

    return REFERENCE_PITCH * 2 ** ((midi - 69) / 12)


def note(frequency):
    midi = 69 + 12 * math.log2(frequency / REFERENCE_PITCH)
    nearest = round(midi)

    return f'{NOTE_NAMES[nearest % 12]}{nearest // 12 - 1}', round((midi - nearest) * 100)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else FLUTE_PATH
    model = Model(load_flute(path))

    print(f'Reference A4 = {REFERENCE_PITCH} Hz, {TEMPERATURE} C, lip coverage {LIP_COVERAGE:.0%}')
    print()
    print(f'{"Fingering":<12}{"Key":<6}{"1st":>14}{"2nd":>14}{"3rd":>14}{"Octave":>10}{"Twelfth":>10}')

    for fingering, key_open in FINGERINGS:
        open_holes = [c == 'o' for c in fingering.replace(' ', '')] + [key_open]

        found = model.resonances(open_holes)

        columns = []
        for frequency in found:
            name, cents = note(frequency)
            columns.append(f'{name} {cents:+d}'.rjust(14))

        columns += [''.rjust(14)] * (RESONANCES - len(found))

        octave = f'{1200 * math.log2(found[1] / found[0]) - 1200:+.0f}' if len(found) > 1 else ''
        twelfth = f'{1200 * math.log2(found[2] / found[0]) - 1902:+.0f}' if len(found) > 2 else ''

        print(f'{fingering:<12}{"open" if key_open else "":<6}{"".join(columns)}{octave:>10}{twelfth:>10}')


if __name__ == '__main__':
    main()

    # Skip the OpenCascade teardown loaded by flute.py, which crashes on exit
    sys.stdout.flush()
    os._exit(0)
