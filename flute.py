import math

from enum import Enum, auto
from functools import cached_property

import cadquery as cq

class Tenon(Enum):
    FLAT = auto()
    TAPERED = auto()
    RECESSED = auto()

class Pivot(Enum):
    BRASS = auto()
    FILAMENT = auto()

class KeyAction(Enum):
    SPRING = auto()
    MAGNETS = auto()

class BaroqueFlute:
    BORE_DIAMETER = 19

    WALL_THICKNESS = 1.5

    CORK_DISTANCE = 26
    CORK_THICKNESS = 2

    JOINT_LENGTH = 20
    JOINT_THICKNESS = 1.5
    JOINT_CLEARANCE = 0.1

    FOOT_JOINT_MARGIN = 5

    KEY_WIDTH = 5
    KEY_LENGTH = 40
    KEY_THICKNESS = 4
    KEY_PIVOT_OFFSET = 4
    KEY_PADDLE_FLARE = 9
    KEY_ANGLE_DEGREES = 6
    KEY_STOP_DIAMETER = 4
    KEY_STOP_DISTANCE = 13
    KEY_PADDLE_RADIUS = 5.2
    KEY_TRAVEL_DEGREES = 8
    KEY_PADDLE_DISTANCE = 21
    KEY_PADDLE_JOIN_DEGREES = 15

    MARK_DEPTH = 0.5
    MARK_WIDTH = 1
    MARK_LENGTH = 4
    MARK_DOT_DIAMETER = 1.5
    MARK_DOT_DISTANCE = 3
    MARK_ANGLE_DEGREES = 180

    SPLIT_HOLE = 5
    SPLIT_BRIDGE_WIDTH = 1
    SPLIT_BRIDGE_DEPTH = 1
    SPLIT_BRIDGE_OFFSET = 0.3

    KEYED_HOLE_DIAMETER = 6

    HINGE_WIDTH = 15
    HINGE_RADIAL_EXTENT = 7.5
    HINGE_SLOT_CLEARANCE = 0.3

    BODY_SPLIT_AFTER_HOLE = 3

    BRASS_DIAMETER = 1
    BRASS_KEY_CLEARANCE = 0.2
    BRASS_HINGE_CLEARANCE = 0.2

    LENGTH_ABOVE_BLOW_HOLE = 70
    LENGTH_BELOW_BLOW_HOLE = 518.4

    BLOW_HOLE_DIAMETER = 8
    BLOW_HOLE_RING_WIDTH = 25
    BLOW_HOLE_CHIMNEY_HEIGHT = 3

    FILAMENT_DIAMETER = 1.75
    FILAMENT_KEY_CLEARANCE = 0.3
    FILAMENT_HINGE_CLEARANCE = 0.1

    TONE_HOLE_DIAMETER = 6
    TONE_HOLE_POSITIONS = (219.9, 256.7, 293.9, 337.9, 370.7, 406.2, 452.0)
    TONE_HOLE_INNER_DIAMETERS = (8.0, 8.0, 6.6, 3.9, 8.0, 3.7, 6.0)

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
    MAGNET_POCKET_CLEARANCE = 0.1
    MAGNET_DISTANCE_FROM_PIVOT = 6.5

    ENGRAVING_FONT = 'Futura Md BT'
    ENGRAVING_TEXT = 'Traverso'
    ENGRAVING_DEPTH = 0.4
    ENGRAVING_VERSION = 'v0.1.0'
    ENGRAVING_FONT_SIZE = 6
    ENGRAVING_LINE_SPACING = 6
    ENGRAVING_ANGLE_DEGREES = 180
    ENGRAVING_VERSION_FONT_SIZE = 4

    PAD_RADIUS = 6.5
    PAD_SEAT_WALL = 1.5
    PAD_SEAT_DEPTH = 2
    PAD_SEAT_HEIGHT = 1
    PAD_PLUG_LENGTH = 1.2
    PAD_FACE_CLEARANCE = 0.3
    PAD_KEY_SLOT_CLEARANCE = 1
    PAD_PLUG_HALF_ANGLE_DEGREES = 45

    TENON_TAPER = 0.2
    TENON_CHAMFER = 0.5
    TENON_RECESS_DEPTH = 0.3
    TENON_RECESS_TIP_MARGIN = 1.5
    TENON_RECESS_SHOULDER_MARGIN = 1.5

    def __init__(self, key_action=KeyAction.MAGNETS, tenon=Tenon.TAPERED, pivot=Pivot.BRASS):
        self.tenon = tenon

        self.pivot = pivot

        self.length = self.LENGTH_ABOVE_BLOW_HOLE + self.LENGTH_BELOW_BLOW_HOLE

        self.key_action = key_action

        self.inner_radius = self.BORE_DIAMETER/2
        self.outer_radius = self.inner_radius + self.WALL_THICKNESS

        self.blow_hole_top = self.inner_radius + self.BLOW_HOLE_CHIMNEY_HEIGHT

        self.keyed_hole_radius = self.KEYED_HOLE_DIAMETER/2

        self.socket_radius = self.outer_radius + self.JOINT_CLEARANCE
        self.socket_outer_radius = self.outer_radius + self.JOINT_THICKNESS

        self.hinge_outer_radius = self.socket_outer_radius + self.HINGE_RADIAL_EXTENT

        self.key_pivot_radius = self.socket_outer_radius + self.KEY_PIVOT_OFFSET

        if pivot is Pivot.BRASS:
            self.key_pivot_hole_radius = (self.BRASS_DIAMETER + self.BRASS_KEY_CLEARANCE) / 2

            self.hinge_pivot_hole_radius = (self.BRASS_DIAMETER + self.BRASS_HINGE_CLEARANCE) / 2
        else:
            self.key_pivot_hole_radius = (self.FILAMENT_DIAMETER + self.FILAMENT_KEY_CLEARANCE) / 2

            self.hinge_pivot_hole_radius = (self.FILAMENT_DIAMETER + self.FILAMENT_HINGE_CLEARANCE) / 2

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

    def pipe(self, outer_radius, inner_radius, height):
        return cq.Workplane('XY').circle(outer_radius).circle(inner_radius).extrude(height)

    def hole(self, diameter, z, top=None):
        return cq.Workplane('YZ').circle(diameter/2).extrude(top or self.outer_radius).translate((0, 0, z))

    def hole_collar(self, outer_diameter):
        return self.outer_radius - math.sqrt(self.outer_radius**2 - (outer_diameter/2)**2)

    def tapered_hole(self, inner_diameter, outer_diameter, z):
        if inner_diameter == outer_diameter:
            return self.hole(outer_diameter, z)

        inner_radius = inner_diameter/2
        outer_radius = outer_diameter/2

        collar_bottom = self.outer_radius - self.hole_collar(outer_diameter)

        start = self.inner_radius - self.WALL_THICKNESS

        bottom = cq.Solid.makeCylinder(inner_radius, self.inner_radius - start, cq.Vector(start, 0, z), cq.Vector(1, 0, 0))

        cone = cq.Solid.makeCone(inner_radius, outer_radius, collar_bottom - self.inner_radius, cq.Vector(self.inner_radius, 0, z), cq.Vector(1, 0, 0))

        collar = cq.Solid.makeCylinder(outer_radius, self.outer_radius + 1 - collar_bottom, cq.Vector(collar_bottom, 0, z), cq.Vector(1, 0, 0))

        return bottom.fuse(cone).fuse(collar)

    def blow_hole_ring(self):
        return self.pipe(self.blow_hole_top, self.inner_radius, self.BLOW_HOLE_RING_WIDTH).translate((0, 0, self.z(0) - self.BLOW_HOLE_RING_WIDTH/2))

    def split_hole(self, hole, outer_diameter, z):
        hole = hole.val() if hasattr(hole, 'val') else hole

        bridge = cq.Solid.makeBox(
            self.SPLIT_BRIDGE_DEPTH + 1, self.SPLIT_BRIDGE_WIDTH, outer_diameter + 2,
            cq.Vector(self.outer_radius - self.SPLIT_BRIDGE_DEPTH, self.SPLIT_BRIDGE_OFFSET - self.SPLIT_BRIDGE_WIDTH/2, z - outer_diameter/2 - 1)
        )

        return hole.cut(bridge)

    @cached_property
    def tube(self):
        tube = self.pipe(self.outer_radius, self.inner_radius, self.length)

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

    def alignment_dot(self, z):
        overshoot = 1

        top_radius = self.MARK_DOT_DIAMETER/2 * (self.MARK_DEPTH + overshoot) / self.MARK_DEPTH

        dot = cq.Solid.makeCone(0, top_radius, self.MARK_DEPTH + overshoot, cq.Vector(self.socket_outer_radius - self.MARK_DEPTH, 0, z), cq.Vector(1, 0, 0))

        return dot.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), self.MARK_ANGLE_DEGREES)

    def alignment_line(self, shoulder, direction):
        end = shoulder + direction * self.MARK_LENGTH

        line = (
            cq.Workplane('XY')
            .box(2 * self.MARK_DEPTH, self.MARK_WIDTH, self.MARK_LENGTH)
            .translate((self.outer_radius, 0, (shoulder + end) / 2))
        )

        return line.rotate((0, 0, 0), (0, 0, 1), self.MARK_ANGLE_DEGREES)

    def socket(self, z, bonded_below, marked=True):
        sleeve = self.pipe(self.socket_outer_radius, self.socket_radius, self.JOINT_LENGTH)

        bond = self.pipe(self.socket_radius, self.outer_radius, self.JOINT_LENGTH/2).translate((0, 0, 0 if bonded_below else self.JOINT_LENGTH/2))

        socket = sleeve.union(bond)

        if self.tenon is Tenon.TAPERED:
            mouth = self.JOINT_LENGTH if bonded_below else 0

            wedge = (
                cq.Workplane('XZ')
                .polyline([
                    (self.socket_radius - self.TENON_TAPER, self.JOINT_LENGTH/2),
                    (self.socket_radius, self.JOINT_LENGTH/2),
                    (self.socket_radius, mouth)
                ])
                .close()
                .revolve(360, (0, 0, 0), (0, 1, 0))
            )

            socket = socket.union(wedge)

        socket = socket.translate((0, 0, z - self.JOINT_LENGTH/2))

        if marked:
            rim = z + (1 if bonded_below else -1) * self.JOINT_LENGTH/2

            inside = -1 if bonded_below else 1

            socket = socket.cut(self.alignment_dot(rim + inside * self.MARK_DOT_DISTANCE))

        return socket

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

    def tenon_taper(self, z, piece_above):
        shoulder = z + (1 if piece_above else -1) * self.JOINT_LENGTH/2

        outer = self.outer_radius + 1

        return (
            cq.Workplane('XZ')
            .polyline([(self.outer_radius - self.TENON_TAPER, z), (outer, z), (outer, shoulder), (self.outer_radius, shoulder)])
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

    def shape_tenon(self, piece, z, piece_above, marked=True):
        if self.tenon is Tenon.RECESSED:
            piece = piece.cut(self.tenon_chamfer(z, piece_above)).cut(self.tenon_recess(z, piece_above))
        elif self.tenon is Tenon.TAPERED:
            piece = piece.cut(self.tenon_chamfer(z, piece_above)).cut(self.tenon_taper(z, piece_above))

        if marked:
            direction = 1 if piece_above else -1

            shoulder = z + direction * self.JOINT_LENGTH/2

            piece = piece.cut(self.alignment_line(shoulder, direction))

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
            .cut(cq.Workplane('XZ').cylinder(self.HINGE_WIDTH, self.hinge_pivot_hole_radius).translate((self.key_pivot_radius, 0, self.JOINT_LENGTH/2)))
            .translate((0, 0, self.foot_joint_z - self.JOINT_LENGTH/2))
        )

    def engraving(self, text, font_size, z, line):
        letters = (
            cq.Workplane('YZ')
            .text(text, font_size, self.outer_radius + 1, font=self.ENGRAVING_FONT, halign='center', valign='center')
            .translate((0, 0, line))
            .rotate((0, 0, 0), (1, 0, 0), 90)
            .translate((0, 0, z))
        )

        shell = self.pipe(self.outer_radius + 1, self.outer_radius - self.ENGRAVING_DEPTH, self.length)

        return letters.intersect(shell).rotate((0, 0, 0), (0, 0, 1), self.ENGRAVING_ANGLE_DEGREES)

    def head(self):
        head = self.segment(0, self.head_joint_z).union(self.socket(self.head_joint_z, bonded_below=True))

        top = self.z(0) + self.BLOW_HOLE_RING_WIDTH/2
        bottom = self.head_joint_z - self.JOINT_LENGTH/2

        center = (top + bottom) / 2

        name = self.engraving(self.ENGRAVING_TEXT, self.ENGRAVING_FONT_SIZE, center, self.ENGRAVING_LINE_SPACING/2)

        version = self.engraving(self.ENGRAVING_VERSION, self.ENGRAVING_VERSION_FONT_SIZE, center, -self.ENGRAVING_LINE_SPACING/2)

        return head.cut(name).cut(version)

    def upper_body(self):
        upper_body = self.shape_tenon(self.segment(self.head_joint_z, self.body_joint_z), self.head_joint_z, piece_above=True)

        return upper_body.union(self.socket(self.body_joint_z, bonded_below=True))

    def lower_body(self):
        lower_body = self.segment(self.body_joint_z, self.foot_joint_z)
        lower_body = self.shape_tenon(lower_body, self.body_joint_z, piece_above=True)
        lower_body = self.shape_tenon(lower_body, self.foot_joint_z, piece_above=False, marked=False)

        return lower_body

    def foot(self):
        foot = (
            self.segment(self.foot_joint_z)
            .union(self.pad_seat())
            .union(self.socket(self.foot_joint_z, bonded_below=False, marked=False).union(self.hinge()))
        )

        if self.key_action is KeyAction.MAGNETS:
            boss, pocket = self.magnet_seat()
            foot = foot.union(boss).cut(pocket)

        return foot

    def key_profile(self):
        half_width = self.KEY_WIDTH/2

        flare_start = self.KEY_PADDLE_FLARE - self.KEY_PADDLE_DISTANCE

        join = math.radians(self.KEY_PADDLE_JOIN_DEGREES)

        join_x = self.KEY_PADDLE_RADIUS * math.cos(join)
        join_y = self.KEY_PADDLE_RADIUS * math.sin(join) - self.KEY_PADDLE_DISTANCE

        start = (join_x - half_width, join_y - flare_start)
        end = (math.sin(join), -math.cos(join))

        tip = -self.KEY_PADDLE_DISTANCE - self.KEY_PADDLE_RADIUS

        return (
            cq.Workplane('XY')
            .moveTo(-half_width, self.KEY_LENGTH/2)
            .lineTo(half_width, self.KEY_LENGTH/2)
            .lineTo(half_width, flare_start)
            .spline([(join_x, join_y)], tangents=[start, end], includeCurrent=True)
            .threePointArc((0, tip), (-join_x, join_y))
            .spline([(-half_width, flare_start)], tangents=[(end[0], -end[1]), (start[0], -start[1])], includeCurrent=True)
            .close()
        )

    def key_stop(self):
        angle = math.radians(self.KEY_ANGLE_DEGREES - self.KEY_TRAVEL_DEGREES)

        center = -self.KEY_STOP_DISTANCE
        contact = center - self.KEY_STOP_DIAMETER/2
        bottom = (self.outer_radius - self.key_pivot_radius + contact * math.sin(angle)) / math.cos(angle)

        return (
            cq.Workplane('YZ')
            .circle(self.KEY_STOP_DIAMETER/2)
            .extrude(-self.KEY_THICKNESS/2 - bottom + 1)
            .translate((bottom, 0, center))
        )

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
            self.key_profile()
            .extrude(self.KEY_THICKNESS)
            .translate((0, 0, -self.KEY_THICKNESS/2))
            .rotate((0, 0, 0), (0, 0, 1), 90)
            .rotate((0, 0, 0), (0, 1, 0), 90)
            .union(self.key_stop())
            .cut(cq.Workplane('XZ').cylinder(self.HINGE_WIDTH, self.key_pivot_hole_radius))
        )

        if self.key_action is KeyAction.SPRING:
            shaft = shaft.cut(spring)
        else:
            shaft = shaft.cut(self.magnet_pocket(-self.KEY_THICKNESS/2))

        pad_key_slot = cq.Workplane('YZ').box(self.KEY_WIDTH, self.KEY_LENGTH + self.PAD_KEY_SLOT_CLEARANCE, self.KEY_THICKNESS).val().moved(self.key_pivot)

        face = self.outer_radius + self.PAD_SEAT_HEIGHT + self.PAD_FACE_CLEARANCE

        slope = math.tan(math.radians(self.PAD_PLUG_HALF_ANGLE_DEGREES))

        face_radius = self.keyed_hole_radius + self.PAD_FACE_CLEARANCE * slope

        tip_radius = face_radius - self.PAD_PLUG_LENGTH * slope

        plug = cq.Solid.makeCone(tip_radius, face_radius, self.PAD_PLUG_LENGTH, cq.Vector(face - self.PAD_PLUG_LENGTH, 0, self.keyed_hole_z), cq.Vector(1, 0, 0))

        pad = (
            cq.Workplane('YZ')
            .cylinder(self.KEY_THICKNESS, self.PAD_RADIUS)
            .translate((face + self.KEY_THICKNESS/2, 0, self.keyed_hole_z))
            .union(plug)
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
