"""Draw the cutting files of a kraft tube case for the flute.

Run with `python kraft/tube.py`. The pieces come from BaroqueFlute, so the
case follows any change to the flute. The pieces stand side by side in a
round kraft tube with a telescopic lid, all ending at the same height and
sticking out of the tube, so the whole flute is at hand once the lid is off.
Two piles of cardboard discs hold them:

- bottom-*.svg: the pile on the bottom of the tube, with a pocket for the
  lower end of every long piece.
- shelf-*.svg: the pile glued inside the tube halfway up, with a pocket for
  every short piece and a hole the long ones go through.
- label.svg: the band wrapped around the tube. Black lines are cuts, red
  ones are engraved.

A shorter piece gets a shallower pocket, so it stands higher. The files are
numbered from the bottom of their pile; the script prints how many times to
cut each one and the tube to buy.
"""

import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import cadquery as cq
from shapely.affinity import rotate, translate
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

FLUTE_PATH = Path(__file__).resolve().parent.parent / 'flute.py'
OUTPUT_DIR = Path(__file__).resolve().parent

class KraftTube:
    TUBE_WALL = 2
    # Room between the pieces and the lid: less than a pocket, so no piece
    # can come out of its own
    TUBE_CLEARANCE = 3
    TUBE_DIAMETERS = (50, 60, 63, 70, 76, 80, 90, 100)

    COLOR_CUT = '#000000'
    COLOR_ENGRAVE = '#ff0000'

    LABEL_FONT = 'Futura Md BT'
    LABEL_TEXT = 'Traverso'
    LABEL_HEIGHT = 165
    LABEL_OVERLAP = 10
    LABEL_FONT_SIZE = 34

    PIECE_SPACING = 2
    PIECE_PROTRUSION = 25

    DISC_CLEARANCE = 1

    POCKET_LAYERS = 5
    POCKET_CLEARANCE = 0.5

    BOARD_THICKNESS = 2

    FOOTPRINT_TOLERANCE = 0.1

    def __init__(self, flute):
        self.pieces = [
            ('head', [flute.head()]),
            ('upper body', [flute.upper_body()]),
            ('lower body', [flute.lower_body()]),
            ('foot', [flute.foot(), *flute.key()])
        ]

    def footprint(self, solids, low=None, high=None):
        """The shape a standing piece covers seen from above.

        The shape is the union of the triangles of its surface, flattened, so
        the key and its hinge count too; only its outline is kept, not the
        bore. With low and high, only that stretch of the piece counts. The
        piece axis is at the origin.
        """
        triangles = []

        for solid in solids:
            if low is not None:
                bounds = solid.BoundingBox()
                slab = cq.Solid.makeBox(
                    bounds.xlen + 2, bounds.ylen + 2, high - low,
                    cq.Vector(bounds.xmin - 1, bounds.ymin - 1, low)
                )
                solid = solid.intersect(slab)
                if solid.Volume() < 1e-6:
                    continue

            vertices, faces = solid.tessellate(self.FOOTPRINT_TOLERANCE)
            for face in faces:
                triangle = Polygon([(vertices[i].x, vertices[i].y) for i in face])
                if triangle.area > 1e-6:
                    triangles.append(triangle)

        shape = unary_union(triangles).buffer(self.POCKET_CLEARANCE)

        return Polygon(shape.exterior)

    def pocket(self, solids, flipped, depth):
        """The outline of the end the piece stands on, as deep as its pocket."""
        bounds = cq.Compound.makeCompound(solids).BoundingBox()

        if flipped:
            return self.footprint(solids, bounds.zmax - depth, bounds.zmax)
        return self.footprint(solids, bounds.zmin, bounds.zmin + depth)

    def flipped(self, solids):
        """Whether the piece stands on the end that is its top in the flute.

        The piece stands on an end of its body, the first solid, that nothing
        sticks out of, or it would rest on the key; the narrower one if both
        are free.
        """
        bounds = cq.Compound.makeCompound(solids).BoundingBox()
        body = solids[0].BoundingBox()

        low_free = bounds.zmin >= body.zmin - self.FOOTPRINT_TOLERANCE
        high_free = bounds.zmax <= body.zmax + self.FOOTPRINT_TOLERANCE

        if low_free != high_free:
            return high_free

        depth = self.POCKET_LAYERS * self.BOARD_THICKNESS
        return self.pocket(solids, True, depth).area < self.pocket(solids, False, depth).area

    def pile(self, depths, through, bottom):
        """A pile of discs glued together, its lowest face at bottom.

        depths gives how many layers deep the pocket of every piece standing
        in the pile is; the pieces in through go through all of it. The
        lowest layer has no pocket. Returns its groups of equal layers from
        the bottom, as (count, standing pieces), and the height every
        standing piece stands at.
        """
        board = self.BOARD_THICKNESS
        count = max(depths.values()) + 1
        groups = []

        for layer in range(count):
            standing = sorted(index for index, depth in depths.items() if layer >= count - depth)
            if groups and groups[-1][1] == standing:
                groups[-1][0] += 1
            else:
                groups.append([1, standing])

        return SimpleNamespace(
            bottom=bottom, top=bottom + count * board, groups=groups, through=list(through),
            floors={index: bottom + (count - depth) * board for index, depth in depths.items()},
        )

    def layout(self, footprints):
        """Put the pieces on a ring, as close as they go without touching.

        Each piece turns so that what sticks out of it points at the centre,
        where there is the most room. Returns how far each piece turns and
        where its axis goes, and the inner diameter the pieces need.
        """
        count = len(footprints)
        turns = []

        for shape in footprints:
            centroid = shape.centroid
            bulge = math.degrees(math.atan2(centroid.y, centroid.x)) if centroid.distance(Point(0, 0)) > 0.1 else 0
            turns.append(180 - bulge)

        def places(distance):
            return [
                (turns[index] + 360 * index / count,
                 distance * math.cos(2 * math.pi * index / count),
                 distance * math.sin(2 * math.pi * index / count))
                for index in range(count)
            ]

        def apart(distance):
            placed = [move(shape, place) for shape, place in zip(footprints, places(distance))]
            return all(
                a.distance(b) >= self.PIECE_SPACING
                for i, a in enumerate(placed) for b in placed[i + 1:]
            )

        low, high = 0, 200
        while high - low > 0.05:
            middle = (low + high) / 2
            low, high = (low, middle) if apart(middle) else (middle, high)

        placed = places(high)
        reach = max(Point(0, 0).hausdorff_distance(move(shape, place)) for shape, place in zip(footprints, placed))

        return placed, 2 * reach + self.DISC_CLEARANCE

    def plan(self):
        """Measure the pieces and lay out the case. Returns None if no tube
        in TUBE_DIAMETERS is wide enough."""
        plan = SimpleNamespace(names=[], solids=[], footprints=[], flipped=[], heights=[])

        for name, solids in self.pieces:
            solids = [solid.val() if hasattr(solid, 'val') else solid for solid in solids]
            plan.names.append(name)
            plan.solids.append(solids)
            plan.footprints.append(self.footprint(solids))
            plan.flipped.append(self.flipped(solids))
            plan.heights.append(cq.Compound.makeCompound(solids).BoundingBox().zlen)

        plan.places, plan.needed = self.layout(plan.footprints)
        fitting = [diameter for diameter in self.TUBE_DIAMETERS if diameter >= plan.needed]

        if not fitting:
            print(f'The pieces need a tube of {plan.needed:.1f} mm inside, wider than any in TUBE_DIAMETERS')
            return None

        plan.inner = fitting[0]
        plan.outer = plan.inner + 2 * self.TUBE_WALL
        plan.disc = plan.inner - self.DISC_CLEARANCE

        # The long pieces stand on the bottom, the short ones on the shelf: the
        # biggest jump in height splits the two groups
        heights, board = plan.heights, self.BOARD_THICKNESS
        plan.order = sorted(range(len(heights)), key=lambda index: heights[index])
        jumps = [heights[plan.order[i + 1]] - heights[plan.order[i]] for i in range(len(heights) - 1)]
        split = jumps.index(max(jumps)) + 1
        plan.short, plan.long = plan.order[:split], plan.order[split:]

        def depths(indices):
            # A taller piece sinks deeper, so all of them end level
            lowest = min(heights[index] for index in indices)
            return {index: self.POCKET_LAYERS + round((heights[index] - lowest) / board) for index in indices}

        short, long = depths(plan.short), depths(plan.long)
        plan.bottom = self.pile(long, [], self.TUBE_WALL)
        plan.top = max(plan.bottom.floors[index] + heights[index] for index in plan.long)

        shelf = self.pile(short, plan.long, 0)
        lift = plan.top - max(shelf.floors[index] + heights[index] for index in plan.short)
        plan.shelf = self.pile(short, plan.long, lift)

        plan.floors = {**plan.bottom.floors, **plan.shelf.floors}
        plan.pockets = [
            self.pocket(plan.solids[index], plan.flipped[index], {**short, **long}[index] * board)
            for index in range(len(heights))
        ]
        plan.rim = plan.top - self.PIECE_PROTRUSION
        plan.lid_top = plan.top + self.TUBE_CLEARANCE + self.TUBE_WALL

        return plan

    def write(self):
        plan = self.plan()
        if plan is None:
            return

        disc, board = plan.disc, self.BOARD_THICKNESS
        centre = Point(disc/2, disc/2)
        outline = centre.buffer(disc/2, quad_segs=64)

        def placed(shapes, indices):
            return [translate(move(shapes[index], plan.places[index]), disc/2, disc/2) for index in indices]

        for path in [*OUTPUT_DIR.glob('bottom-*.svg'), *OUTPUT_DIR.glob('shelf-*.svg')]:
            path.unlink()

        cuts = []
        for name, pile in (('bottom', plan.bottom), ('shelf', plan.shelf)):
            for number, (count, standing) in enumerate(pile.groups, 1):
                holes = placed(plan.pockets, standing) + placed(plan.footprints, pile.through)
                write_svg(OUTPUT_DIR / f'{name}-{number}.svg', disc, disc,
                          [svg_shape(shape, self.COLOR_CUT) for shape in [outline, *holes]])
                cuts.append(f'  {name}-{number}.svg: cut {count}')

        around = math.pi * plan.outer + self.LABEL_OVERLAP
        band = Polygon([(0, 0), (around, 0), (around, self.LABEL_HEIGHT), (0, self.LABEL_HEIGHT)])
        # The name runs along the tube, read from the bottom up
        x, y = (around - self.LABEL_OVERLAP)/2, self.LABEL_HEIGHT/2
        text = (f'<text x="{x:.2f}" y="{y:.2f}" transform="rotate(-90 {x:.2f} {y:.2f})" '
                f'font-family="{self.LABEL_FONT}" font-size="{self.LABEL_FONT_SIZE}" text-anchor="middle" '
                f'dominant-baseline="middle" fill="{self.COLOR_ENGRAVE}">{self.LABEL_TEXT}</text>')
        write_svg(OUTPUT_DIR / 'label.svg', around, self.LABEL_HEIGHT, [svg_shape(band, self.COLOR_CUT), text])

        wall = self.TUBE_WALL
        print(f'Tube: {plan.inner} mm inside (the pieces need {plan.needed:.1f}), {plan.rim - wall:.0f} mm deep')
        print(f'Discs: {disc:.0f} mm, board {board} mm, glued in piles numbered from the bottom')
        print('\n'.join(cuts))
        print(f'  the shelf is glued {plan.shelf.bottom - wall:.0f} mm above the bottom of the tube')
        print(f'Label: {around:.0f} x {self.LABEL_HEIGHT} mm')

        for index in plan.order[::-1]:
            end = plan.floors[index] + plan.heights[index]
            print(f'  {plan.names[index]}: {plan.heights[index]:.1f} mm high, '
                  f'sticks out {end - plan.rim:.1f} mm')


def move(shape, place):
    turn, x, y = place
    return translate(rotate(shape, turn, origin=(0, 0)), x, y)

def svg_shape(shape, color):
    rings = [shape.exterior, *shape.interiors]
    path = ' '.join('M ' + ' L '.join(f'{x:.2f},{y:.2f}' for x, y in ring.coords) + ' Z' for ring in rings)
    return f'<path d="{path}" fill="none" stroke="{color}" stroke-width="0.2"/>'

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
    KraftTube(load_flute(FLUTE_PATH)).write()

    # Skip the OpenCascade teardown, which crashes on exit
    sys.stdout.flush()
    os._exit(0)
