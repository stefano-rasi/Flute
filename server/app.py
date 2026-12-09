"""Serve a printable fingering chart with the pitch the model predicts.

Run with `python server/app.py [path/to/flute.py]` and open http://localhost:5000.
The chart is computed again whenever flute.py changes.
"""

import math
import os
import sys
from pathlib import Path

from flask import Flask, render_template

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analysis import acoustics, fingerings

PORT = 5000

IN_TUNE_CENTS = 10
CLOSE_CENTS = 25

STRONG_DEPTH = 3.5
WEAK_DEPTH = 2.5

app = Flask(__name__)

flute_path = Path(sys.argv[1] if len(sys.argv) > 1 else acoustics.FLUTE_PATH).resolve()
cache = {}


def tuning_class(cents):
    if abs(cents) <= IN_TUNE_CENTS:
        return 'good'

    return 'close' if abs(cents) <= CLOSE_CENTS else 'off'


def strength_class(depth):
    if depth >= STRONG_DEPTH:
        return 'strong'

    return 'medium' if depth >= WEAK_DEPTH else 'weak'


def chart():
    modified = flute_path.stat().st_mtime
    if cache.get('modified') == modified:
        return cache['flute'], cache['rows']

    flute = acoustics.load_flute(flute_path)
    model = acoustics.Model(flute)

    rows = []
    for name, options in fingerings.CHART:
        target = acoustics.note_frequency(name)

        for index, fingering in enumerate(options):
            row = {
                'note': name,
                'alternative': index > 0,
                'holes': [c != '-' for c in fingering[:6]],
                'key': fingering.endswith('k'),
                'text': fingerings.display(fingering),
            }

            played = model.played(fingerings.open_holes(fingering), target)
            if played:
                frequency, depth = played
                cents = 1200 * math.log2(frequency / target)

                row.update(
                    frequency=frequency,
                    cents=cents,
                    depth=depth,
                    tuning=tuning_class(cents),
                    strength=strength_class(depth),
                )

            rows.append(row)

    cache.update(modified=modified, flute=flute, rows=rows)

    return flute, rows


@app.route('/')
def index():
    flute, rows = chart()

    return render_template(
        'fingerings.html',
        rows=rows,
        flute=flute,
        path=flute_path.name,
        source=fingerings.SOURCE,
        pitch=acoustics.REFERENCE_PITCH,
        temperature=acoustics.TEMPERATURE,
        in_tune=IN_TUNE_CENTS,
        close=CLOSE_CENTS,
    )


if __name__ == '__main__':
    try:
        app.run(port=PORT)
    finally:
        # Skip the OpenCascade teardown loaded by flute.py, which crashes on exit
        sys.stdout.flush()
        os._exit(0)
