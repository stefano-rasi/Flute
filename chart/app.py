"""Serve a printable fingering chart with the pitch the model predicts.

Run with `python chart/app.py [path/to/flute.py]` and open http://localhost:5000.
The chart is computed again whenever flute.py changes, which takes about
half a minute because every fingering is searched for the best one.

/pdf/it and /pdf/en serve the one page chart engraved by lily.py. It is
engraved again when flute.py or lily.py changed since the last time.
"""

import importlib
import os
import sys
from pathlib import Path

from flask import Flask, abort, render_template, send_file

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'analysis'))

import acoustics
import fingerings
import lily

PORT = 5000

IN_TUNE_CENTS = 10
CLOSE_CENTS = 25

STRONG_DEPTH = 3.5
WEAK_DEPTH = 2.5

app = Flask(__name__)

flute_path = Path(sys.argv[1] if len(sys.argv) > 1 else acoustics.FLUTE_PATH).resolve()
cache = {}
lily_loaded = Path(lily.__file__).stat().st_mtime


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

    spectra = fingerings.spectra(model)

    rows = []
    for name, options in fingerings.CHART:
        best = fingerings.best(spectra, name, options[0])
        listed = options + [best] if best and best not in options else options

        for index, fingering in enumerate(listed):
            row = {
                'note': name,
                'kind': 'usual' if index == 0 else 'alternative' if fingering in options else 'model',
                'best': fingering == best,
                'holes': [{'-': 'open', 'h': 'half'}.get(c, 'closed') for c in fingering[:6]],
                'key': fingering.endswith('k'),
                'text': fingerings.display(fingering),
            }

            rated = fingerings.rate(spectra[fingering], name)
            if rated:
                cents, depth = rated

                row.update(
                    frequency=acoustics.note_frequency(name) * 2 ** (cents / 1200),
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
        penalty=fingerings.CHANGE_PENALTY_CENTS,
        languages=list(lily.TEXTS),
    )


@app.route('/pdf/<language>')
def pdf(language):
    global lily, lily_loaded

    if language not in lily.TEXTS:
        abort(404)

    target = lily.pdf_path(language)
    script = Path(lily.__file__)
    changed = max(flute_path.stat().st_mtime, script.stat().st_mtime)

    if not target.exists() or target.stat().st_mtime < changed:
        # Pick up edits to lily.py without restarting the server
        if script.stat().st_mtime > lily_loaded:
            lily = importlib.reload(lily)
            lily_loaded = script.stat().st_mtime
        lily.build(acoustics.Model(acoustics.load_flute(flute_path)))

    return send_file(target, mimetype='application/pdf', max_age=0)


if __name__ == '__main__':
    try:
        app.run(port=PORT)
    finally:
        # Skip the OpenCascade teardown loaded by flute.py, which crashes on exit
        sys.stdout.flush()
        os._exit(0)
