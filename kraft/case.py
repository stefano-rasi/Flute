"""Show the kraft tube case with the flute inside, for CQ-editor.

Open this file in CQ-editor. The tube and its lid are see-through, so the
discs and the pieces inside show. Everything comes from KraftTube, so it
matches the cutting files.
"""

import sys
from pathlib import Path

import cadquery as cq

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tube import FLUTE_PATH, KraftTube, load_flute, move

class KraftCase:
    LID_HEIGHT = 50
    LID_CLEARANCE = 0.5

    TEXT_FONT = 'Georgia'
    TEXT_DEPTH = 0.4

    LABEL_THICKNESS = 0.3

    def __init__(self, tube):
        self.tube = tube
        self.plan = tube.plan()

    def tube_body(self):
        """The tube with its bottom, from the floor to its rim."""
        plan, wall = self.plan, self.tube.TUBE_WALL

        return (
            cq.Workplane('XY').circle(plan.outer/2).extrude(plan.length + wall)
            .cut(cq.Workplane('XY').circle(plan.inner/2).extrude(plan.length).translate((0, 0, wall)))
        )

    def lid(self):
        plan, wall = self.plan, self.tube.TUBE_WALL
        inner = plan.outer/2 + self.LID_CLEARANCE
        top = wall + plan.length + wall

        return (
            cq.Workplane('XY').circle(inner + wall).extrude(self.LID_HEIGHT)
            .cut(cq.Workplane('XY').circle(inner).extrude(self.LID_HEIGHT - wall))
            .translate((0, 0, top - self.LID_HEIGHT))
        )

    def label(self):
        """The paper band and the name standing out of it, on the front."""
        plan, wall = self.plan, self.tube.TUBE_WALL
        height = self.tube.LABEL_HEIGHT
        radius = plan.outer/2
        bottom = wall + (plan.length - self.LID_HEIGHT - height) / 2

        band = (
            cq.Workplane('XY').circle(radius + self.LABEL_THICKNESS).circle(radius).extrude(height)
            .translate((0, 0, bottom))
        )

        surface = radius + self.LABEL_THICKNESS
        shell = cq.Workplane('XY').circle(surface + self.TEXT_DEPTH).circle(surface).extrude(height)
        text = (
            cq.Workplane('XZ').text(
                self.tube.LABEL_TEXT, self.tube.LABEL_FONT_SIZE, 2 * surface,
                font=self.TEXT_FONT, halign='center', valign='center'
            )
            .translate((0, 0, height/2))
            .intersect(shell)
            .translate((0, 0, bottom))
        )

        return band, text

    def disc(self, holes, layers, bottom):
        """A stack of cardboard discs with holes, its lowest face at bottom."""
        plan, tube = self.plan, self.tube
        thickness = layers * tube.BOARD_THICKNESS
        disc = cq.Workplane('XY').circle(plan.disc/2).extrude(thickness)

        for shape in holes:
            disc = disc.cut(cq.Workplane('XY').polyline(list(shape.exterior.coords)[:-1]).close().extrude(thickness))

        return disc.translate((0, 0, tube.TUBE_WALL + bottom))

    def discs(self):
        plan, tube = self.plan, self.tube
        board = tube.BOARD_THICKNESS
        everything = range(len(plan.names))

        def placed(shapes, indices):
            return [move(shapes[index], plan.places[index]) for index in indices]

        return [
            self.disc([], 1, 0),
            self.disc(placed(plan.pockets, everything), tube.POCKET_LAYERS, board),
            self.disc(placed(plan.footprints, plan.long), tube.MIDDLE_LAYERS, plan.middle_bottom),
            self.disc([], 1, plan.top_bottom),
        ]

    def pieces(self):
        """Every piece standing on the bottom disc in its pocket."""
        plan, tube = self.plan, self.tube
        pieces = []

        for solids, flipped, (turn, x, y) in zip(plan.solids, plan.flipped, plan.places):
            piece = cq.Compound.makeCompound(solids)

            if flipped:
                piece = piece.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 180)

            lowest = piece.BoundingBox().zmin
            piece = (
                piece.translate(cq.Vector(0, 0, tube.TUBE_WALL + tube.BOARD_THICKNESS - lowest))
                .rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), turn)
                .translate(cq.Vector(x, y, 0))
            )
            pieces.append(piece)

        return pieces


KRAFT = 'hsl(30, 45%, 55%)'
PAPER = 'hsl(40, 40%, 92%)'
INK = 'hsl(20, 30%, 15%)'
BOARD = 'hsl(35, 30%, 45%)'
GREEN = 'hsl(120, 100%, 45%)'

SEE_THROUGH = 0.35
OPACITY = 1

case = KraftCase(KraftTube(load_flute(FLUTE_PATH)))

show_object(case.tube_body(), KRAFT, SEE_THROUGH)
show_object(case.lid(), KRAFT, SEE_THROUGH)

band, text = case.label()
show_object(band, PAPER, SEE_THROUGH)
show_object(text, INK, OPACITY)

for disc in case.discs():
    show_object(disc, BOARD, OPACITY)

for piece in case.pieces():
    show_object(piece, GREEN, OPACITY)
