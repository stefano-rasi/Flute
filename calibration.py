from pathlib import Path

import cadquery as cq

FLUTE_PATH = Path(__file__).with_name('flute.py')

namespace = {'__file__': str(FLUTE_PATH), '__name__': 'flute'}

exec(compile(FLUTE_PATH.read_text(encoding='utf-8').split('\nGREEN = ')[0], str(FLUTE_PATH), 'exec'), namespace)

BaroqueFlute = namespace['BaroqueFlute']

class Calibration:
    SPACING = 6

    DOT_PITCH = 3

    TAB_LENGTH = 24
    TAB_PIVOT_X = 3
    TAB_DOTS_X = 18

    PLATE_WALL = 2
    PLATE_DOT_ROW = 4
    PLATE_THICKNESS = 3

    BLOCK_FLOOR = 2
    BLOCK_LENGTH = 16
    BLOCK_HEIGHT = 12
    BLOCK_PIVOT_HEIGHT = 8

    TENON_LENGTH = 40

    SOCKET_LENGTH = 40

    SLOT_CLEARANCES = (0.2, 0.3, 0.4)
    JOINT_CLEARANCES = (0.02, 0.05, 0.08)
    MAGNET_CLEARANCES = (0.05, 0.1, 0.15)
    KEY_PIVOT_CLEARANCES = (0.1, 0.2, 0.3)
    HINGE_PIVOT_CLEARANCES = (0.1, 0.2, 0.3)

    def __init__(self):
        self.flute = BaroqueFlute()

    def variant(self, **constants):
        return type('Variant', (BaroqueFlute,), constants)()

    def pivot_variant(self, part, clearance):
        return self.variant(**{f'{self.flute.pivot.name}_{part}_CLEARANCE': clearance})

    def dots(self, piece, count, origin, step, normal):
        flute = self.flute

        overshoot = 1

        radius = flute.MARK_DOT_DIAMETER/2 * (flute.MARK_DEPTH + overshoot) / flute.MARK_DEPTH

        origin = cq.Vector(*origin)
        normal = cq.Vector(*normal)
        step = cq.Vector(*step)

        for index in range(count):
            center = origin + step * (index - (count - 1) / 2)

            piece = piece.cut(cq.Solid.makeCone(0, radius, flute.MARK_DEPTH + overshoot, center - normal * flute.MARK_DEPTH, normal))

        return piece

    def socket(self, index, clearance):
        flute = self.variant(JOINT_CLEARANCE=clearance)

        z = self.SOCKET_LENGTH - flute.JOINT_LENGTH/2

        stub = flute.pipe(flute.outer_radius, flute.inner_radius, z)

        socket = flute.socket(z, bonded_below=True, marked=False).union(stub)

        for dot in range(index + 1):
            socket = socket.cut(flute.alignment_dot(z + flute.JOINT_LENGTH/2 - flute.MARK_DOT_DISTANCE - dot * flute.MARK_DOT_DIAMETER * 2))

        return socket

    def tenon(self):
        flute = self.flute

        stub = flute.pipe(flute.outer_radius, flute.inner_radius, self.TENON_LENGTH)

        return flute.shape_tenon(stub, 0, piece_above=True, marked=False)

    def magnet_plate(self):
        pitch = self.flute.MAGNET_DIAMETER + 2 * self.PLATE_WALL

        plate = cq.Workplane('XY').box(pitch * len(self.MAGNET_CLEARANCES), pitch + self.PLATE_DOT_ROW, self.PLATE_THICKNESS, centered=(False, False, False))

        for index, clearance in enumerate(self.MAGNET_CLEARANCES):
            flute = self.variant(MAGNET_POCKET_CLEARANCE=clearance)

            x = pitch * (index + 0.5)

            pocket = (
                flute.magnet_pocket(0)
                .rotate((0, 0, 0), (0, 1, 0), 90)
                .translate((x - flute.MAGNET_DISTANCE_FROM_PIVOT, pitch/2, self.PLATE_THICKNESS))
            )

            plate = self.dots(plate.cut(pocket), index + 1, (x, pitch + self.PLATE_DOT_ROW/2 - self.PLATE_WALL/2, self.PLATE_THICKNESS), (self.DOT_PITCH, 0, 0), (0, 0, 1))

        return plate

    def hinge_block(self):
        flute = self.flute

        widths = [flute.KEY_WIDTH + clearance for clearance in self.SLOT_CLEARANCES]

        depth = sum(widths) + self.PLATE_WALL * (len(widths) + 1)

        block = cq.Workplane('XY').box(self.BLOCK_LENGTH, depth, self.BLOCK_HEIGHT, centered=(False, False, False))

        y = 0

        for index, width in enumerate(widths):
            slot = (
                cq.Workplane('XY')
                .box(self.BLOCK_LENGTH, width, self.BLOCK_HEIGHT - self.BLOCK_FLOOR, centered=(False, False, False))
                .translate((0, y + self.PLATE_WALL, self.BLOCK_FLOOR))
            )

            block = self.dots(block.cut(slot), index + 1, (self.BLOCK_LENGTH/2, y + self.PLATE_WALL/2, self.BLOCK_HEIGHT), (self.DOT_PITCH, 0, 0), (0, 0, 1))

            y += width + self.PLATE_WALL

        hole_pitch = self.BLOCK_LENGTH / (len(self.HINGE_PIVOT_CLEARANCES) + 1)

        for index, clearance in enumerate(self.HINGE_PIVOT_CLEARANCES):
            x = hole_pitch * (index + 1)

            pivot = (
                cq.Workplane('XZ')
                .circle(self.pivot_variant('HINGE', clearance).hinge_pivot_hole_radius)
                .extrude(-depth)
                .translate((x, 0, self.BLOCK_PIVOT_HEIGHT))
            )

            block = self.dots(block.cut(pivot), index + 1, (x, 0, (self.BLOCK_PIVOT_HEIGHT + self.BLOCK_FLOOR) / 2 - 1), (0, 0, -2), (0, -1, 0))

        return block

    def key_tab(self, index):
        flute = self.pivot_variant('KEY', self.KEY_PIVOT_CLEARANCES[index])

        magnet = self.variant(MAGNET_POCKET_CLEARANCE=self.MAGNET_CLEARANCES[index])

        tab = cq.Workplane('XY').box(self.TAB_LENGTH, flute.KEY_WIDTH, flute.KEY_THICKNESS, centered=(False, False, False))

        pivot = (
            cq.Workplane('XZ')
            .circle(flute.key_pivot_hole_radius)
            .extrude(-flute.KEY_WIDTH)
            .translate((self.TAB_PIVOT_X, 0, flute.KEY_THICKNESS/2))
        )

        pocket = (
            magnet.magnet_pocket(0)
            .rotate((0, 0, 0), (0, 1, 0), 90)
            .translate((self.TAB_PIVOT_X, flute.KEY_WIDTH/2, flute.KEY_THICKNESS))
        )

        tab = tab.cut(pivot).cut(pocket)

        return self.dots(tab, index + 1, (self.TAB_DOTS_X, flute.KEY_WIDTH/2, flute.KEY_THICKNESS), (self.DOT_PITCH, 0, 0), (0, 0, 1))

    def pieces(self):
        rings = [self.socket(index, clearance) for index, clearance in enumerate(self.JOINT_CLEARANCES)] + [self.tenon()]

        pitch = 2 * self.flute.socket_outer_radius + self.SPACING

        row = self.flute.socket_outer_radius + self.SPACING

        tab_pitch = self.flute.KEY_WIDTH + self.SPACING

        body = [ring.translate((pitch * index, 0, 0)) for index, ring in enumerate(rings)]

        body.append(self.hinge_block().translate((pitch, row, 0)))

        key = [self.magnet_plate().translate((0, row, 0))]

        key += [self.key_tab(index).translate((2 * pitch, row + tab_pitch * index, 0)) for index in range(len(self.KEY_PIVOT_CLEARANCES))]

        return body, key

GREEN = 'hsl(120, 100%, 45%)'
YELLOW = 'hsl(55, 100%, 50%)'

body, key = Calibration().pieces()

for piece in body:
    show_object(piece, GREEN)

for piece in key:
    show_object(piece, YELLOW)
