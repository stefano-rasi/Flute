"""Draw the cutting files of a cardboard box for the flute.

Run with `python box/box.py`. The pieces come from BaroqueFlute, so the box
follows any change to the flute. It writes three SVG files in millimetres:

- insert.svg: one layer of the insert, with a pocket for every piece. Cut it
  as many times as the file says and glue the layers on top of each other.
- tray.svg and lid.svg: the nets of a box and of a lid that slides over it.
  Black lines are cuts, blue lines are folds (score them).
"""

import math
import os
from pathlib import Path

import cadquery as cq
from shapely.affinity import translate
from shapely.geometry import Point, box as rectangle
from shapely.ops import unary_union

FLUTE_PATH = Path(__file__).resolve().parent.parent / 'flute.py'
OUTPUT_DIR = Path(__file__).resolve().parent

class FluteBox:
    MAT_WIDTH = 292
    MAT_LENGTH = 597

    SLICE_STEP = 1

    FLAP_WIDTH = 15
    FLAP_TAPER = 4

    CHART_SPACE = 3

    COLOR_CUT = '#000000'
    COLOR_SCORE = '#0000ff'

    LID_CLEARANCE = 1

    NOTCH_DIAMETER = 20

    TRAY_CLEARANCE = 1

    BOARD_THICKNESS = 0.6

    INSERT_MARGIN = 12
    INSERT_THICKNESS = 2

    CUTOUT_SPACING = 15
    CUTOUT_CLEARANCE = 1
    CUTOUT_SMOOTHING = 4

    def __init__(self, flute):
        self.flute = flute

        foot = [flute.foot(), *flute.key()]

        self.pieces = [
            ('head', [flute.head()]),
            ('upper body', [flute.upper_body()]),
            ('lower body', [flute.lower_body()]),
            ('foot', foot)
        ]

    def outline(self, solids):
        """The shape a piece leaves on the table when it lies on its side.

        The piece lies on the side that keeps it lowest. Small dents in the
        outline are filled, so the pocket is simpler to cut. Returns the outline
        along the length of the piece and its height.
        """
        solids = [solid.val() if hasattr(solid, 'val') else solid for solid in solids]
        bounds = cq.Compound.makeCompound(solids).BoundingBox()

        if bounds.xlen <= bounds.ylen:
            height, across = bounds.xlen, 'y'
        else:
            height, across = bounds.ylen, 'x'

        strips = []
        z = bounds.zmin

        while z < bounds.zmax:
            top = min(z + self.SLICE_STEP, bounds.zmax)
            slab = cq.Solid.makeBox(
                bounds.xlen + 2, bounds.ylen + 2, top - z,
                cq.Vector(bounds.xmin - 1, bounds.ymin - 1, z)
            )

            spans = []
            for solid in solids:
                section = solid.intersect(slab)
                if section.Volume() > 1e-6:
                    section_bounds = section.BoundingBox()
                    spans.append((getattr(section_bounds, across + 'min'), getattr(section_bounds, across + 'max')))

            if spans:
                low = min(span[0] for span in spans)
                high = max(span[1] for span in spans)
                strips.append(rectangle(z - bounds.zmin, low, top - bounds.zmin, high))

            z = top

        shape = unary_union(strips)

        shape = shape.buffer(self.CUTOUT_SMOOTHING, join_style=2).buffer(-self.CUTOUT_SMOOTHING, join_style=2)

        return shape.buffer(self.CUTOUT_CLEARANCE, join_style=2), height

    def insert(self):
        """Lay the pockets in rows, longest piece first, with a finger notch each."""
        outlines = []

        for name, solids in self.pieces:
            shape, height = self.outline(solids)
            minx, miny, maxx, maxy = shape.bounds
            outlines.append((name, shape, height, maxx - minx))

        outlines.sort(key=lambda outline: -outline[3])

        row_length = outlines[0][3]
        rows, row, used = [], [], 0

        for outline in outlines:
            length = outline[3]
            if row and used + self.CUTOUT_SPACING + length > row_length:
                rows.append(row)
                row, used = [], 0
            used += (self.CUTOUT_SPACING if row else 0) + length
            row.append(outline)

        rows.append(row)

        pockets = []
        y = self.INSERT_MARGIN

        for row in rows:
            row_width = max(outline[1].bounds[3] - outline[1].bounds[1] for outline in row)
            x = self.INSERT_MARGIN

            for name, shape, height, length in row:
                minx, miny, maxx, maxy = shape.bounds
                dx = x - minx
                dy = y + (row_width - (maxy - miny)) / 2 - miny

                placed = translate(shape, dx, dy)
                notch = Point(x + length/2, placed.bounds[3]).buffer(self.NOTCH_DIAMETER/2)

                pockets.append((name, unary_union([placed, notch]), height))
                x += length + self.CUTOUT_SPACING

            y += row_width + self.CUTOUT_SPACING

        width = row_length + 2*self.INSERT_MARGIN
        length = y - self.CUTOUT_SPACING + self.INSERT_MARGIN + self.NOTCH_DIAMETER/2

        depth = max(pocket[2] for pocket in pockets) + self.CUTOUT_CLEARANCE
        layers = math.ceil(depth / self.INSERT_THICKNESS)

        return width, length, pockets, layers

    def net(self, width, length, height):
        """The net of an open box with flaps glued inside its long walls.

        The base is width by length. Returns the cut outline and the folds.
        """
        f, t = self.FLAP_WIDTH, self.FLAP_TAPER
        w, l, h = width, length, height

        cut = [
            (0, -h), (w, -h),
            (w + f, -h + t), (w + f, -t), (w, 0),
            (w + h, 0), (w + h, l),
            (w, l), (w + f, l + t), (w + f, l + h - t), (w, l + h),
            (0, l + h),
            (-f, l + h - t), (-f, l + t), (0, l),
            (-h, l), (-h, 0),
            (0, 0), (-f, -t), (-f, -h + t), (0, -h)
        ]

        folds = [
            ((0, 0), (w, 0)), ((w, 0), (w, l)), ((w, l), (0, l)), ((0, l), (0, 0)),
            ((0, -h), (0, 0)), ((w, -h), (w, 0)), ((0, l), (0, l + h)), ((w, l), (w, l + h))
        ]

        return cut, folds

    def tray(self, insert_width, insert_length, layers):
        inside = 2*(self.TRAY_CLEARANCE + self.BOARD_THICKNESS)

        width = insert_width + inside
        length = insert_length + inside
        height = layers*self.INSERT_THICKNESS + self.CHART_SPACE

        return width, length, height

    def lid(self, tray_width, tray_length, tray_height):
        around = 2*(self.BOARD_THICKNESS + self.LID_CLEARANCE + self.BOARD_THICKNESS)

        return tray_width + around, tray_length + around, tray_height + self.LID_CLEARANCE

    def write(self):
        insert_width, insert_length, pockets, layers = self.insert()

        insert_paths = [svg_polygon(rectangle(0, 0, insert_width, insert_length).exterior.coords, self.COLOR_CUT)]
        insert_paths += [svg_polygon(pocket.exterior.coords, self.COLOR_CUT) for name, pocket, height in pockets]
        write_svg(OUTPUT_DIR / 'insert.svg', insert_width, insert_length, insert_paths)

        tray = self.tray(insert_width, insert_length, layers)
        lid = self.lid(*tray)

        for name, (width, length, height) in (('tray', tray), ('lid', lid)):
            cut, folds = self.net(width, length, height)
            paths = [svg_polygon([(x + height, y + height) for x, y in cut], self.COLOR_CUT)]
            paths += [svg_line(a, b, height, self.COLOR_SCORE) for a, b in folds]
            write_svg(OUTPUT_DIR / f'{name}.svg', width + 2*height, length + 2*height, paths)

        print(f'Insert: {insert_width:.0f} x {insert_length:.0f} mm, cut {layers} layers of {self.INSERT_THICKNESS} mm')

        for name, (width, length, height) in (('Tray', tray), ('Lid', lid)):
            sheet = sorted((width + 2*height, length + 2*height))
            fits = sheet[0] <= self.MAT_WIDTH and sheet[1] <= self.MAT_LENGTH
            print(f'{name}: {width:.0f} x {length:.0f} x {height:.0f} mm inside, sheet {sheet[0]:.0f} x {sheet[1]:.0f} mm'
                  + ('' if fits else ', too big for the mat'))

        for name, pocket, height in pockets:
            print(f'  {name}: {height:.1f} mm high')

def svg_polygon(points, color):
    path = ' '.join(f'{x:.2f},{y:.2f}' for x, y in points)
    return f'<polygon points="{path}" fill="none" stroke="{color}" stroke-width="0.2"/>'

def svg_line(a, b, offset, color):
    (x1, y1), (x2, y2) = a, b
    return (f'<line x1="{x1 + offset:.2f}" y1="{y1 + offset:.2f}" x2="{x2 + offset:.2f}" y2="{y2 + offset:.2f}" '
            f'stroke="{color}" stroke-width="0.2"/>')

def write_svg(path, width, height, elements):
    body = '\n  '.join(elements)
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.2f}mm" height="{height:.2f}mm" '
        f'viewBox="0 0 {width:.2f} {height:.2f}">\n  {body}\n</svg>\n',
        encoding='utf-8'
    )

def load_flute(path):
    source = Path(path).read_text(encoding='utf-8').split('\nflute = ')[0]
    namespace = {'__file__': str(path), '__name__': 'flute'}
    exec(compile(source, str(path), 'exec'), namespace)
    return namespace['BaroqueFlute']()

if __name__ == '__main__':
    FluteBox(load_flute(FLUTE_PATH)).write()
    os._exit(0)
