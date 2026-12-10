from pathlib import Path

import cadquery as cq

FLUTE_PATH = Path(__file__).with_name('flute.py')

namespace = {'__file__': str(FLUTE_PATH), '__name__': 'flute'}

exec(compile(FLUTE_PATH.read_text(encoding='utf-8').split('\nGREEN = ')[0], str(FLUTE_PATH), 'exec'), namespace)

BaroqueFlute = namespace['BaroqueFlute']

class Calibration:
    SPACING = 6

    TAB_LENGTH = 16
    TAB_PIVOT_X = 3

    PLATE_WALL = 2
    PLATE_THICKNESS = 3

    BLOCK_FLOOR = 2
    BLOCK_LENGTH = 10
    BLOCK_HEIGHT = 12
    BLOCK_PIVOT_HEIGHT = 8

    TENON_STUB_LENGTH = 5

    SLOT_CLEARANCES = (0.2, 0.3, 0.4)
    JOINT_CLEARANCES = (0.02, 0.05, 0.08)
    MAGNET_CLEARANCES = (0.05, 0.1, 0.15)

    def __init__(self):
        self.flute = BaroqueFlute()

    def variant(self, **constants):
        return type('Variant', (BaroqueFlute,), constants)()

    def socket(self, index, clearance):
        flute = self.variant(JOINT_CLEARANCE=clearance)

        socket = flute.socket(flute.JOINT_LENGTH/2, bonded_below=True, marked=False)

        for dot in range(index + 1):
            socket = socket.cut(flute.alignment_dot(flute.JOINT_LENGTH - flute.MARK_DOT_DISTANCE - dot * flute.MARK_DOT_DIAMETER * 2))

        return socket

    def tenon(self):
        flute = self.flute

        stub = flute.pipe(flute.outer_radius, flute.inner_radius, flute.JOINT_LENGTH/2 + self.TENON_STUB_LENGTH)

        return flute.shape_tenon(stub, 0, piece_above=True, marked=False)

    def magnet_plate(self):
        pitch = self.flute.MAGNET_DIAMETER + 2 * self.PLATE_WALL

        plate = cq.Workplane('XY').box(pitch * len(self.MAGNET_CLEARANCES), pitch, self.PLATE_THICKNESS, centered=(False, False, False))

        for index, clearance in enumerate(self.MAGNET_CLEARANCES):
            flute = self.variant(MAGNET_POCKET_CLEARANCE=clearance)

            pocket = (
                flute.magnet_pocket(0)
                .rotate((0, 0, 0), (0, 1, 0), 90)
                .translate((pitch * (index + 0.5) - flute.MAGNET_DISTANCE_FROM_PIVOT, pitch/2, self.PLATE_THICKNESS))
            )

            plate = plate.cut(pocket)

        return plate

    def hinge_block(self):
        flute = self.flute

        widths = [flute.KEY_WIDTH + clearance for clearance in self.SLOT_CLEARANCES]

        depth = sum(widths) + self.PLATE_WALL * (len(widths) + 1)

        block = cq.Workplane('XY').box(self.BLOCK_LENGTH, depth, self.BLOCK_HEIGHT, centered=(False, False, False))

        y = self.PLATE_WALL

        for width in widths:
            slot = (
                cq.Workplane('XY')
                .box(self.BLOCK_LENGTH, width, self.BLOCK_HEIGHT - self.BLOCK_FLOOR, centered=(False, False, False))
                .translate((0, y, self.BLOCK_FLOOR))
            )

            block = block.cut(slot)

            y += width + self.PLATE_WALL

        pivot = (
            cq.Workplane('XZ')
            .circle(flute.hinge_pivot_hole_radius)
            .extrude(-depth)
            .translate((self.BLOCK_LENGTH/2, 0, self.BLOCK_PIVOT_HEIGHT))
        )

        return block.cut(pivot)

    def key_tab(self):
        flute = self.flute

        tab = cq.Workplane('XY').box(self.TAB_LENGTH, flute.KEY_WIDTH, flute.KEY_THICKNESS, centered=(False, False, False))

        pivot = (
            cq.Workplane('XZ')
            .circle(flute.key_pivot_hole_radius)
            .extrude(-flute.KEY_WIDTH)
            .translate((self.TAB_PIVOT_X, 0, flute.KEY_THICKNESS/2))
        )

        pocket = (
            flute.magnet_pocket(0)
            .rotate((0, 0, 0), (0, 1, 0), 90)
            .translate((self.TAB_PIVOT_X, flute.KEY_WIDTH/2, flute.KEY_THICKNESS))
        )

        return tab.cut(pivot).cut(pocket)

    def pieces(self):
        rings = [self.socket(index, clearance) for index, clearance in enumerate(self.JOINT_CLEARANCES)] + [self.tenon()]

        pitch = 2 * self.flute.socket_outer_radius + self.SPACING

        pieces = [ring.translate((pitch * index, 0, 0)) for index, ring in enumerate(rings)]

        row = self.flute.socket_outer_radius + self.SPACING

        pieces.append(self.magnet_plate().translate((0, row, 0)))
        pieces.append(self.hinge_block().translate((pitch, row, 0)))
        pieces.append(self.key_tab().translate((2 * pitch, row, 0)))

        return pieces

YELLOW = 'hsl(55, 100%, 50%)'

for piece in Calibration().pieces():
    show_object(piece, YELLOW)
