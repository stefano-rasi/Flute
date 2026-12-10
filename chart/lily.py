"""Engrave a one page A4 fingering chart with LilyPond, for beginners.

Run with `python chart/lily.py [path/to/flute.py]`. It writes the chart
in every language of TEXTS to chart/pdf, as traverso-it.pdf and so on; the
web chart in app.py serves them too. Every note of the chart stands on the
staff with a drawing of the holes under it, so no note names are needed;
a few easy tunes fill the rest of the page.

Each note gets the fingering the acoustic model plays best, like the star
in the web chart, so the page follows any change to flute.py. LilyPond is
looked up on the PATH, then in LILYPOND_PATH.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'analysis'))

import acoustics
import fingerings

OUTPUT_DIR = Path(__file__).resolve().parent / 'pdf'
LILYPOND_PATH = 'C:/lilypond-2.26.0/bin/lilypond.exe'

TITLE = 'Traverso'
FONT = 'Futura Md BT'
TITLE_SIZE = 7


TEXTS = {
    'it': {
        'closed': 'Foro chiuso',
        'open': 'Foro aperto',
        'half': 'Foro chiuso a metà',
        'tunes': ['Inno alla gioia', 'Il mattino'],
    },
    'en': {
        'closed': 'Hole closed',
        'open': 'Hole open',
        'half': 'Hole half closed',
        'tunes': ['Ode to Joy', 'Morning Mood'],
    },
}

STAFF_SIZE = 16
NOTES_PER_LINE = 10

TUBE_STROKE = 0.13
TUBE_PADDING = 0.6
TUBE_END_PADDING = 0.75

HOLE_RADIUS = 0.6
HOLE_STROKE = 0.12
HOLE_GAP = 0.95
HAND_GAP = 1.6

KEY_GAP = 1.2
KEY_RADIUS = 0.45

SEPARATOR_WIDTH = 1.4

ALTERNATIVE_CENTS = 15
ALTERNATIVE_SPACING = 0.8
ALTERNATIVE_GREY = 0.55

DIAGRAM_SCALE = 1.4
DIAGRAM_PADDING = 3.6

TITLE_SPACING = 1.6
LEGEND_PADDING = 1.5
SYSTEM_PADDING = 3
TUNE_TITLE_SPACING = 0.3
TUNES_SPACING = 1.5
TUNE_SPACING = 11

LEGEND_SPACING = 4
LEGEND_FONT_SIZE = 1.5
LEGEND_SYMBOL_SCALE = 1.4

# The LilyPond name of each pitch, from the chart's names
PITCHES = {'C': 'c', 'C#': 'cis', 'D': 'd', 'D#': 'dis', 'E': 'e', 'F': 'f',
           'F#': 'fis', 'G': 'g', 'G#': 'gis', 'A': 'a', 'A#': 'ais', 'B': 'b'}

# Tunes in the public domain, in keys the flute plays easily:
# key, time signature, starting pitch and notes in LilyPond's relative
# mode, or None and absolute pitches. Their titles are in TEXTS, in the
# same order.
TUNES = [
    ('g', '4/4', "g'", r'''
        b4 b c d | d c b a | g g a b | b4. a8 a2 |
        b4 b c d | d c b a | g g a b | a4. g8 g2 |
        a4 a b g | a b8 c b4 g | a b8 c b4 a | g a d,2 |
        b'4 b c d | d c b a | g g a b | a4. g8 g2 \bar "|."
    '''),
    # Grieg's Morning Mood, a flute solo in Peer Gynt, a tone lower than
    # the original E major: the flute's phrase, the oboe's answer and the
    # flute's phrase again
    ('d', '6/8', None, r"""
        a'8 fis' e' d' e' fis' | a' fis' e' d' e'16 fis' e' fis' |
        a'8 fis' a' b' fis' b' | a' fis' e' d'4. |
        cis''8 a' gis' fis' gis' a' | cis'' a' gis' fis' gis'16 a' gis' a' |
        cis''8 a' cis'' d'' a' d'' | cis'' a' gis' fis'4. |
        a'8 fis' e' d' e' fis' | a' fis' e' d' e'16 fis' e' fis' |
        a'8 fis' a' b' fis' b' | a' fis' e' d'4. \bar "|."
    """),
]


def pitch(name):
    """LilyPond's absolute pitch for a note like 'F#4'."""
    step, octave = name[:-1], int(name[-1])

    return PITCHES[step] + "'" * (octave - 3)


def hole(state, split):
    """One hole of the drawing: filled when closed, a half moon when half
    covered. The split hole shows its bridge whenever it is not closed."""
    circle = f'\\draw-circle #{HOLE_RADIUS} #{HOLE_STROKE} ##{"t" if state == "closed" else "f"}'
    layers = [circle]

    if state == 'half':
        r, k = HOLE_RADIUS, HOLE_RADIUS * 1.33
        layers.append(
            f"\\override #'(filled . #t) \\path #{HOLE_STROKE} "
            f"#'((moveto 0 {-r}) (curveto {-k} {-r} {-k} {r} 0 {r}) (closepath))"
        )

    if split and state != 'closed':
        layers.append(f"\\translate #'(0 . {-HOLE_RADIUS}) \\draw-line #'(0 . {2 * HOLE_RADIUS})")

    return '\\overlay { ' + ' '.join(layers) + ' }'


def key(closed):
    return f'\\draw-circle #{KEY_RADIUS} #{HOLE_STROKE} ##{"t" if closed else "f"}'


def diagram(fingering, split_hole):
    """The flute seen from its foot, as the key on top shows: the key,
    filled while it stays closed, then the right hand on holes 6 to 4 and
    the left hand on holes 3 to 1, with a short line between the key and
    each hand.

    Every piece is placed by hand from the top edge down, at y = 0, so the
    drawing is exactly as tall as the gaps make it.
    """
    states = [{'-': 'open', 'h': 'half'}.get(c, 'closed') for c in fingering[:6]]

    y = -TUBE_END_PADDING - KEY_RADIUS
    pieces = [(y, key(not fingering.endswith('k')))]
    edge = y - KEY_RADIUS

    for row, number in enumerate(range(6, 0, -1)):
        gap = KEY_GAP if row == 0 else HAND_GAP if row == 3 else HOLE_GAP

        if row in (0, 3):
            line = f"\\translate #'({-SEPARATOR_WIDTH / 2} . 0) \\draw-line #'({SEPARATOR_WIDTH} . 0)"
            pieces.append((edge - gap / 2, line))

        y = edge - gap - HOLE_RADIUS
        pieces.append((y, hole(states[number - 1], number == split_hole)))
        edge = y - HOLE_RADIUS

    bottom = edge - TUBE_END_PADDING
    half = HOLE_RADIUS + TUBE_PADDING
    outline = (
        f"\\path #{TUBE_STROKE} #'((moveto {-half} 0) (lineto {half} 0) "
        f"(lineto {half} {bottom}) (lineto {-half} {bottom}) (closepath))"
    )

    placed = ' '.join(f"\\translate #'(0 . {y}) {piece}" for y, piece in pieces)

    return f'\\overlay {{ {outline} {placed} }}'


def chosen_fingerings(model):
    """The note, the fingering the chart shows for it and an alternative,
    or None. The alternative is the closest in tune of the other fingerings
    of the chart, if the model plays it within ALTERNATIVE_CENTS."""
    spectra = fingerings.spectra(model)
    chosen = []

    for name, options in fingerings.CHART:
        best = fingerings.best(spectra, name, options[0]) or options[0]
        alternatives = []

        for option in options:
            rated = fingerings.rate(spectra[option], name) if option != best and option in spectra else None
            if rated and abs(rated[0]) <= ALTERNATIVE_CENTS:
                alternatives.append((abs(rated[0]), option))

        chosen.append((name, best, min(alternatives)[1] if alternatives else None))

    return chosen


def legend(text):
    closed, open_, half = hole('closed', False), hole('open', False), hole('half', True)

    items = [(closed, 'closed'), (open_, 'open'), (half, 'half')]
    scale = f"\\scale #'({LEGEND_SYMBOL_SCALE} . {LEGEND_SYMBOL_SCALE})"
    entries = f' \\hspace #{LEGEND_SPACING} '.join(
        f'{scale} {symbol} \\hspace #0.8 \\vcenter \\fontsize #{LEGEND_FONT_SIZE} "{text[name]}"' for symbol, name in items
    )

    return rf'''
\markup \vspace #{TITLE_SPACING}
\markup \fill-line {{ \line {{ {entries} }} }}
'''


def chart_score(chosen, split_hole):
    notes = []

    for index, (name, fingering, alternative) in enumerate(chosen):
        if index and index % NOTES_PER_LINE == 0:
            notes.append('\\break')

        drawing = diagram(fingering, split_hole)
        if alternative:
            grey = ALTERNATIVE_GREY
            drawing = (
                f'\\line {{ {drawing} \\hspace #{ALTERNATIVE_SPACING} '
                f'\\with-color #(rgb-color {grey} {grey} {grey}) {diagram(alternative, split_hole)} }}'
            )

        notes.append(f"{pitch(name)}1_\\markup {{ \\scale #'({DIAGRAM_SCALE} . {DIAGRAM_SCALE}) {drawing} }}")

    body = '\n    '.join(notes)

    # Every drawing hangs at the same height, so neighbours never push each
    # other down: its top edge DIAGRAM_PADDING spaces under the staff, which
    # is 2 spaces under the middle line
    top = -(2 + DIAGRAM_PADDING)

    return rf'''
\score {{
  \new Staff \with {{
    \omit TimeSignature
    \omit BarLine
  }} {{
    \cadenzaOn
    \textLengthOn
    \override TextScript.self-alignment-X = #CENTER
    \override TextScript.parent-alignment-X = #CENTER
    \override TextScript.outside-staff-priority = ##f
    \override TextScript.Y-offset = #{top}
    {body}
  }}
  \layout {{ indent = 0 }}
}}
'''


def tune_score(title, key, time, start, notes):
    mode = f'\\relative {start} ' if start else ''

    return rf'''
\markup \column {{ \bold "{title}" \vspace #{TUNE_TITLE_SPACING} }}
\score {{
  {mode}{{
    \key {key} \major
    \time {time}
    {notes.strip()}
  }}
  \layout {{ indent = 0 }}
}}
'''


def source(split_hole, chosen, language):
    text = TEXTS[language]
    tunes = ''.join(tune_score(title, *tune) for title, tune in zip(text['tunes'], TUNES))

    return rf'''\version "2.24.0"

#(set-global-staff-size {STAFF_SIZE})

\paper {{
  #(set-paper-size "a4")
  property-defaults.fonts.serif = "{FONT}"
  property-defaults.fonts.sans = "{FONT}"
  top-margin = 12\mm
  bottom-margin = 12\mm
  left-margin = 15\mm
  right-margin = 15\mm
  ragged-last-bottom = ##t
  system-system-spacing.padding = #{SYSTEM_PADDING}
  markup-system-spacing.padding = #{LEGEND_PADDING}
  score-markup-spacing.basic-distance = #{TUNE_SPACING}
  score-markup-spacing.padding = #0.5
  print-page-number = ##f
}}

\header {{
  title = \markup \fontsize #{TITLE_SIZE} "{TITLE}"
  tagline = ##f
}}
{legend(text)}
{chart_score(chosen, split_hole)}
\markup \vspace #{TUNES_SPACING}
{tunes}'''


def lilypond():
    found = shutil.which('lilypond')
    if found:
        return found
    if Path(LILYPOND_PATH).exists():
        return LILYPOND_PATH

    sys.exit('LilyPond not found: put it on the PATH or set LILYPOND_PATH')


def pdf_path(language):
    return OUTPUT_DIR / f'traverso-{language}.pdf'


def build(model):
    """Engrave the chart in every language; the fingerings are searched once."""
    split_hole = getattr(model.flute, 'SPLIT_HOLE', None)
    chosen = chosen_fingerings(model)
    OUTPUT_DIR.mkdir(exist_ok=True)

    for language in TEXTS:
        ly = pdf_path(language).with_suffix('.ly')
        ly.write_text(source(split_hole, chosen, language), encoding='utf-8')
        subprocess.run(
            [lilypond(), '--pdf', '-o', str(ly.with_suffix('')), str(ly)],
            check=True, capture_output=True
        )


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else acoustics.FLUTE_PATH
    build(acoustics.Model(acoustics.load_flute(path)))


if __name__ == '__main__':
    main()

    # Skip the OpenCascade teardown loaded by flute.py, which crashes on exit
    sys.stdout.flush()
    os._exit(0)
