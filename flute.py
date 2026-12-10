import math

from enum import Enum, auto
from pathlib import Path
from functools import cached_property

import cadquery as cq

class Tenon(Enum):
    FLAT = auto()
    RECESSED = auto()

class KeyAction(Enum):
    SPRING = auto()
    MAGNETS = auto()

class BaroqueFlute:
    BORE_DIAMETER = 19

    WALL_THICKNESS = 1.5

    CORK_DISTANCE = 25
    CORK_THICKNESS = 2

    JOINT_LENGTH = 20
    JOINT_THICKNESS = 1.5
    JOINT_CLEARANCE = 0.05

    FOOT_JOINT_MARGIN = 5

    SPLIT_HOLE = 5
    SPLIT_BRIDGE_WIDTH = 1
    SPLIT_BRIDGE_DEPTH = 1
    SPLIT_BRIDGE_OFFSET = 0.3

    KEY_WIDTH = 5
    KEY_LENGTH = 40
    KEY_THICKNESS = 4
    KEY_PIVOT_OFFSET = 4
    KEY_PROFILE_FILE = Path(__file__).with_name('key.dxf')
    KEY_ANGLE_DEGREES = 6
    KEY_PIVOT_DIAMETER = 1
    KEY_PIVOT_CLEARANCE = 0.2

    KEYED_HOLE_DIAMETER = 6

    HINGE_WIDTH = 15
    HINGE_RADIAL_EXTENT = 7.5
    HINGE_SLOT_CLEARANCE = 0.4

    BODY_SPLIT_AFTER_HOLE = 3

    PAD_RADIUS = 6.5
    PAD_SEAT_WALL = 1
    PAD_SEAT_DEPTH = 2
    PAD_SEAT_HEIGHT = 1
    PAD_PLUG_LENGTH = 1.2
    PAD_PLUG_CLEARANCE = 0.1
    PAD_KEY_SLOT_CLEARANCE = 1

    LENGTH_ABOVE_BLOW_HOLE = 70
    LENGTH_BELOW_BLOW_HOLE = 513.4

    BLOW_HOLE_DIAMETER = 8
    BLOW_HOLE_RING_WIDTH = 25
    BLOW_HOLE_CHIMNEY_HEIGHT = 3

    TONE_HOLE_DIAMETER = 6
    TONE_HOLE_POSITIONS = (220.3, 254.9, 289.6, 333.6, 367.5, 402.1, 455.0)
    TONE_HOLE_INNER_DIAMETERS = (8.0, 8.0, 5.8, 3.7, 8.0, 3.7, 6.0)

    HEAD_TOP_DIAMETER = 17
    HEAD_JOINT_FROM_BLOW_HOLE = 130

    SPRING_LENGTH = 8
    SPRING_ANGLE_DEGREES = 45
    SPRING_TIP_THICKNESS = 0.5
    SPRING_BASE_THICKNESS = 1.5
    SPRING_DISTANCE_FROM_PIVOT = 10

    MAGNET_GAP = 0.5
    MAGNET_DIAMETER = 4
    MAGNET_BOSS_WALL = 1
    MAGNET_THICKNESS = 2
    MAGNET_POCKET_CLEARANCE = 0.05
    MAGNET_DISTANCE_FROM_PIVOT = 6.5

    TENON_CHAMFER = 0.5
    TENON_RECESS_DEPTH = 0.3
    TENON_RECESS_TIP_MARGIN = 1.5
    TENON_RECESS_SHOULDER_MARGIN = 1.5

    def __init__(self, key_action=KeyAction.MAGNETS, tenon=Tenon.RECESSED):
        self.key_action = key_action
        self.tenon = tenon

        self.length = self.LENGTH_ABOVE_BLOW_HOLE + self.LENGTH_BELOW_BLOW_HOLE

        self.inner_radius = self.BORE_DIAMETER/2
        self.outer_radius = self.inner_radius + self.WALL_THICKNESS

        self.keyed_hole_radius = self.KEYED_HOLE_DIAMETER/2

        self.blow_hole_top = self.inner_radius + self.BLOW_HOLE_CHIMNEY_HEIGHT

        self.socket_radius = self.outer_radius + self.JOINT_CLEARANCE
        self.socket_outer_radius = self.outer_radius + self.JOINT_THICKNESS

        self.hinge_outer_radius = self.socket_outer_radius + self.HINGE_RADIAL_EXTENT

        self.key_pivot_radius = self.socket_outer_radius + self.KEY_PIVOT_OFFSET
        self.key_pivot_hole_radius = (self.KEY_PIVOT_DIAMETER + self.KEY_PIVOT_CLEARANCE) / 2

        split = self.BODY_SPLIT_AFTER_HOLE

        self.head_joint_z = self.z(self.HEAD_JOINT_FROM_BLOW_HOLE)
        self.body_joint_z = self.z((self.TONE_HOLE_POSITIONS[split - 1] + self.TONE_HOLE_POSITIONS[split]) / 2)
        self.keyed_hole_z = self.z(self.TONE_HOLE_POSITIONS[-1])
        self.foot_joint_z = self.keyed_hole_z - self.keyed_hole_radius - self.FOOT_JOINT_MARGIN - self.JOINT_LENGTH/2

        self.key_pivot = cq.Location(
            cq.Vector(self.key_pivot_radius, 0, self.foot_joint_z),
            cq.Vector(0, -1, 0),
            self.KEY_ANGLE_DEGREES
        )

    def z(self, position_from_blow_hole):
        return self.LENGTH_ABOVE_BLOW_HOLE + position_from_blow_hole

    def bore_radius(self, position_from_blow_hole):
        """Bore radius: a parabola in the head joint from HEAD_TOP_DIAMETER at its top to BORE_DIAMETER, then cylindrical."""
        start = self.HEAD_JOINT_FROM_BLOW_HOLE
        share = max(start - position_from_blow_hole, 0) / (start + self.LENGTH_ABOVE_BLOW_HOLE)

        return self.inner_radius - (self.inner_radius - self.HEAD_TOP_DIAMETER/2) * share**2

    def pipe(self, outer_radius, inner_radius, height):
        return cq.Workplane('XY').circle(outer_radius).circle(inner_radius).extrude(height)

    def hole(self, diameter, z, top=None):
        return cq.Workplane('YZ').circle(diameter/2).extrude(top or self.outer_radius).translate((0, 0, z))

    def hole_collar(self, outer_diameter):
        """Depth of the straight top of a tapered hole: how far the tube surface drops across the hole."""
        return self.outer_radius - math.sqrt(self.outer_radius**2 - (outer_diameter/2)**2)

    def tapered_hole(self, inner_diameter, outer_diameter, z):
        """Tone hole of outer_diameter outside and inner_diameter at the bore, narrower or wider.

        The top is straight down to where the tube surface curves away at the
        sides of the hole, so the edge of the hole stays a circle.
        """
        if inner_diameter == outer_diameter:
            return self.hole(outer_diameter, z)

        inner_radius, outer_radius = inner_diameter/2, outer_diameter/2
        collar_bottom = self.outer_radius - self.hole_collar(outer_diameter)
        taper = (outer_radius - inner_radius) / (collar_bottom - self.inner_radius)

        # Start one wall thickness inside the bore so the cone cuts through the curved bore surface
        start = self.inner_radius - self.WALL_THICKNESS
        start_radius = inner_radius - taper * (self.inner_radius - start)

        cone = cq.Solid.makeCone(start_radius, outer_radius, collar_bottom - start, cq.Vector(start, 0, z), cq.Vector(1, 0, 0))
        collar = cq.Solid.makeCylinder(outer_radius, self.outer_radius + 1 - collar_bottom, cq.Vector(collar_bottom, 0, z), cq.Vector(1, 0, 0))

        return cone.fuse(collar)

    def blow_hole_ring(self):
        return self.pipe(self.blow_hole_top, self.inner_radius, self.BLOW_HOLE_RING_WIDTH).translate((0, 0, self.z(0) - self.BLOW_HOLE_RING_WIDTH/2))

    def split_hole(self, hole, outer_diameter, z):
        """Leave a bridge along the tube across the top of the hole, so one finger can cover half of it.

        The bridge sits SPLIT_BRIDGE_OFFSET off the middle: the smaller half is the one left open for F4.
        """
        hole = hole.val() if hasattr(hole, 'val') else hole

        bridge = cq.Solid.makeBox(
            self.SPLIT_BRIDGE_DEPTH + 1, self.SPLIT_BRIDGE_WIDTH, outer_diameter + 2,
            cq.Vector(self.outer_radius - self.SPLIT_BRIDGE_DEPTH, self.SPLIT_BRIDGE_OFFSET - self.SPLIT_BRIDGE_WIDTH/2, z - outer_diameter/2 - 1)
        )

        return hole.cut(bridge)

    @cached_property
    def tube(self):
        bore_profile = [(0, 0)] + [
            (self.bore_radius(position), self.z(position))
            for position in range(-self.LENGTH_ABOVE_BLOW_HOLE, self.HEAD_JOINT_FROM_BLOW_HOLE + 1, 2)
        ] + [(self.inner_radius, self.length), (0, self.length)]

        bore = cq.Workplane('XZ').polyline(bore_profile).close().revolve(360, (0, 0, 0), (0, 1, 0))
        tube = cq.Workplane('XY').circle(self.outer_radius).extrude(self.length).cut(bore)

        tube = tube.union(self.blow_hole_ring()).cut(self.hole(self.BLOW_HOLE_DIAMETER, self.z(0), self.blow_hole_top))

        cork_top = self.z(0) - self.CORK_DISTANCE

        tube = tube.union(
            cq.Workplane('XY')
            .circle(self.outer_radius)
            .extrude(self.CORK_THICKNESS)
            .translate((0, 0, cork_top - self.CORK_THICKNESS))
        )

        outer_diameters = [self.TONE_HOLE_DIAMETER] * (len(self.TONE_HOLE_POSITIONS) - 1) + [self.KEYED_HOLE_DIAMETER]

        holes = zip(self.TONE_HOLE_INNER_DIAMETERS, outer_diameters, self.TONE_HOLE_POSITIONS)

        for number, (inner_diameter, outer_diameter, position) in enumerate(holes, 1):
            hole = self.tapered_hole(inner_diameter, outer_diameter, self.z(position))

            if number == self.SPLIT_HOLE:
                hole = self.split_hole(hole, outer_diameter, self.z(position))

            tube = tube.cut(hole)

        return tube

    def segment(self, start, end=None):
        piece = self.tube

        if start > 0:
            piece = piece.faces('<Z').workplane(-start).split(keepBottom=True)

        if end is not None:
            piece = piece.faces('<Z').workplane(-(end - start)).split(keepTop=True)

        return piece

    def socket(self, z, bonded_below):
        sleeve = self.pipe(self.socket_outer_radius, self.socket_radius, self.JOINT_LENGTH)

        bond = self.pipe(self.socket_radius, self.outer_radius, self.JOINT_LENGTH/2).translate((0, 0, 0 if bonded_below else self.JOINT_LENGTH/2))

        return sleeve.union(bond).translate((0, 0, z - self.JOINT_LENGTH/2))

    def tenon_recess(self, z, piece_above):
        direction = 1 if piece_above else -1

        start = z + direction * self.TENON_RECESS_TIP_MARGIN
        end = z + direction * (self.JOINT_LENGTH/2 - self.TENON_RECESS_SHOULDER_MARGIN)

        inner = self.outer_radius - self.TENON_RECESS_DEPTH
        outer = self.socket_radius

        return (
            cq.Workplane('XZ')
            .polyline([(inner, start), (outer, start), (outer, end), (inner, end)])
            .close()
            .revolve(360, (0, 0, 0), (0, 1, 0))
        )

    def tenon_chamfer(self, z, piece_above):
        c = self.TENON_CHAMFER

        tip = z + c if piece_above else z - c

        return (
            cq.Workplane('XZ')
            .polyline([(self.outer_radius - c, z), (self.outer_radius + c, z), (self.outer_radius + c, tip), (self.outer_radius, tip)])
            .close()
            .revolve(360, (0, 0, 0), (0, 1, 0))
        )

    def shape_tenon(self, piece, z, piece_above):
        if self.tenon is Tenon.RECESSED:
            piece = piece.cut(self.tenon_chamfer(z, piece_above)).cut(self.tenon_recess(z, piece_above))

        return piece

    def pad_seat(self):
        return (
            cq.Workplane('YZ')
            .circle(self.keyed_hole_radius)
            .circle(self.keyed_hole_radius + self.PAD_SEAT_WALL)
            .extrude(self.PAD_SEAT_DEPTH + self.PAD_SEAT_HEIGHT)
            .translate((self.outer_radius - self.PAD_SEAT_DEPTH, 0, self.keyed_hole_z))
            .cut(cq.Workplane('XY').circle(self.inner_radius).extrude(self.length))
        )

    def magnet_pocket(self, x_from):
        depth = self.MAGNET_THICKNESS + self.MAGNET_POCKET_CLEARANCE

        diameter = self.MAGNET_DIAMETER + self.MAGNET_POCKET_CLEARANCE * 2

        return (
            cq.Workplane('YZ')
            .circle(diameter/2)
            .extrude(depth)
            .translate((x_from, 0, self.MAGNET_DISTANCE_FROM_PIVOT))
        )

    def magnet_seat(self):
        boss_top = -self.KEY_THICKNESS/2 - self.MAGNET_GAP
        boss_bottom = self.outer_radius - self.key_pivot_radius

        pocket_bottom = boss_top - self.MAGNET_THICKNESS - self.MAGNET_POCKET_CLEARANCE

        boss = (
            cq.Workplane('YZ')
            .circle(self.MAGNET_DIAMETER/2 + self.MAGNET_POCKET_CLEARANCE + self.MAGNET_BOSS_WALL)
            .extrude(boss_top - boss_bottom)
            .translate((boss_bottom, 0, self.MAGNET_DISTANCE_FROM_PIVOT))
        )

        return boss.val().moved(self.key_pivot), self.magnet_pocket(pocket_bottom).val().moved(self.key_pivot)

    def hinge(self):
        box_center = (self.hinge_outer_radius/2, 0, self.JOINT_LENGTH/2)

        return (
            cq.Workplane('XY')
            .circle(self.hinge_outer_radius)
            .extrude(self.JOINT_LENGTH)
            .intersect(cq.Workplane('XY').box(self.hinge_outer_radius, self.HINGE_WIDTH, self.JOINT_LENGTH).translate(box_center))
            .cut(cq.Workplane('XY').circle(self.socket_radius).extrude(self.JOINT_LENGTH))
            .cut(cq.Workplane('XY').box(self.hinge_outer_radius, self.KEY_WIDTH + self.HINGE_SLOT_CLEARANCE, self.JOINT_LENGTH).translate(box_center))
            .cut(cq.Workplane('XZ').cylinder(self.HINGE_WIDTH, self.key_pivot_hole_radius).translate((self.key_pivot_radius, 0, self.JOINT_LENGTH/2)))
            .translate((0, 0, self.foot_joint_z - self.JOINT_LENGTH/2))
        )

    def head(self):
        return self.segment(0, self.head_joint_z).union(self.socket(self.head_joint_z, bonded_below=True))

    def upper_body(self):
        upper_body = self.shape_tenon(self.segment(self.head_joint_z, self.body_joint_z), self.head_joint_z, piece_above=True)

        return upper_body.union(self.socket(self.body_joint_z, bonded_below=True))

    def lower_body(self):
        lower_body = self.segment(self.body_joint_z, self.foot_joint_z)
        lower_body = self.shape_tenon(lower_body, self.body_joint_z, piece_above=True)
        lower_body = self.shape_tenon(lower_body, self.foot_joint_z, piece_above=False)

        return lower_body

    def foot(self):
        foot = (
            self.segment(self.foot_joint_z)
            .union(self.pad_seat())
            .union(self.socket(self.foot_joint_z, bonded_below=False).union(self.hinge()))
        )

        if self.key_action is KeyAction.MAGNETS:
            boss, pocket = self.magnet_seat()
            foot = foot.union(boss).cut(pocket)

        return foot

    def key(self):
        spring = (
            cq.Workplane('XZ')
            .polyline([
                (-self.SPRING_BASE_THICKNESS/2, 0),
                (self.SPRING_BASE_THICKNESS/2, 0),
                (self.SPRING_TIP_THICKNESS/2, self.SPRING_LENGTH),
                (-self.SPRING_TIP_THICKNESS/2, self.SPRING_LENGTH)
            ])
            .close()
            .extrude(self.KEY_WIDTH)
            .translate((0, self.KEY_WIDTH/2, 0))
            .rotate((0, 0, 0), (0, -1, 0), self.SPRING_ANGLE_DEGREES)
            .translate((0, 0, -self.SPRING_DISTANCE_FROM_PIVOT))
        )

        shaft = (
            cq.importers.importDXF(self.KEY_PROFILE_FILE)
            .wires()
            .toPending()
            .mirrorY()
            .extrude(self.KEY_THICKNESS)
            .translate((0, self.KEY_LENGTH/2, -self.KEY_THICKNESS/2))
            .rotate((0, 0, 0), (0, 0, 1), 90)
            .rotate((0, 0, 0), (0, 1, 0), 90)
            .cut(cq.Workplane('XZ').cylinder(self.HINGE_WIDTH, self.key_pivot_hole_radius))
        )

        if self.key_action is KeyAction.SPRING:
            shaft = shaft.cut(spring)
        else:
            shaft = shaft.cut(self.magnet_pocket(-self.KEY_THICKNESS/2))

        pad_key_slot = cq.Workplane('YZ').box(self.KEY_WIDTH, self.KEY_LENGTH + self.PAD_KEY_SLOT_CLEARANCE, self.KEY_THICKNESS).val().moved(self.key_pivot)

        pad = (
            cq.Workplane('YZ')
            .cylinder(self.KEY_THICKNESS, self.PAD_RADIUS)
            .union(
                cq.Workplane('YZ')
                .cylinder(self.PAD_PLUG_LENGTH * 2, self.keyed_hole_radius - self.PAD_PLUG_CLEARANCE)
                .translate((-self.KEY_THICKNESS/2, 0, 0))
            )
            .translate((self.outer_radius + self.KEY_THICKNESS/2 + self.PAD_SEAT_HEIGHT, 0, self.keyed_hole_z))
            .cut(pad_key_slot)
        )

        if self.key_action is KeyAction.SPRING:
            return shaft.val().moved(self.key_pivot), spring.val().moved(self.key_pivot), pad

        return shaft.val().moved(self.key_pivot), pad

GREEN = 'hsl(120, 100%, 45%)'
YELLOW = 'hsl(55, 100%, 50%)'

OPACITY = 1

flute = BaroqueFlute()

show_object(flute.head(), GREEN, OPACITY)
show_object(flute.upper_body(), GREEN, OPACITY)
show_object(flute.lower_body(), GREEN, OPACITY)
show_object(flute.foot(), GREEN, OPACITY)

show_object(flute.key(), YELLOW, OPACITY)
