"""Make the AutoFOV case: two printed shells and four spacer rings, drawn round
the all-in-one board as it is in ../carrier-sideways/board.json (written by
make_explorer.py), so that a change to the board moves the openings with it.

How the case works
  back shell    a tub. The board, with the screen soldered to it and the
                Feather plugged in, drops into it from the front and is held by
                four screws that go through the screen's four corner holes,
                through a spacer ring and the board, into four posts. Every
                socket on the board's left edge, the power button and the three
                LEDs sit in notches cut down from the tub's rim, so nothing has
                to be threaded through a hole. The tripod thread (1/4"-20,
                printed, the sizes of the old case's) is in a thick ribbed boss
                on its back wall, so a tripod carries the tub, and the tub
                carries the electronics by those four screws.
  bezel         the front. It carries nothing: it covers the screen's edges and
                closes the tub. It snaps on the way the old case's lid did: a
                triangular rib along the inside of the tub's rim, in the middle
                of each end, clicks into a V groove in a thick lip that stands
                up from the bezel just inside that wall. The end wall is a thin
                panel there, so that it can spring out to let the rib pass. A
                tongue on the tub's rim down one side fits a groove in the bezel
                and keeps it square. Four magnets over the heads of the four
                screws can be added to pull it home.
  spacers       four rings that go between the two boards at the screws, so
                that tightening a screw cannot bend a board.

Run it with the Python in .venv (./make_case.sh does that and makes .venv the
first time). It writes case_back.stl, case_bezel.stl and case_spacer.stl, each
lying the way it prints, case_test_pieces.stl (the thread and a length of the
joint, to try on the printer before the whole case), and case_view.html to
look at them on the board.

Everything is in millimetres in the board's own frame: x to the right and y
DOWN as seen from the Feather's side, z = 0 on the face of the board that the
Feather is on, z rising toward the back of the case (the screen is at negative
z). That frame is left-handed, so the finished solids are mirrored in y on the
way out.
"""
import base64
import gzip
import json
import math
import os
import struct
import tempfile
import subprocess
import sys

import numpy as np
from manifold3d import CrossSection, JoinType, Manifold, OpType

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "..", "carrier-sideways", "board.json")
D = json.load(open(BOARD))

# ================================================================ the things the case is built round
xs, ys = [p[0] for p in D["outline"]], [p[1] for p in D["outline"]]
HW, HH = max(xs), max(ys)                       # half the board's width and height
if abs(min(xs) + HW) > 0.01 or abs(min(ys) + HH) > 0.01:
    sys.exit("the board is not centred on its own origin")
HOLES = [(h[0], h[1]) for h in D["holes"]]      # the four corner holes, shared with the screen
PART = {p["ref"]: p for p in D["parts"]}

# The stack behind and in front of the board. Sources: the board is 1.6 mm; the screen stands on
# 2.5 mm of header plastic; the display's maker gives its module as 50.0 x 69.2 x 4.0 mm, with a
# picture area of 43.2 x 57.6 mm that starts 3.0 mm from the end away from its flat cable and a
# viewing window in its black border of 44.2 x 58.6 mm (DT280QV10-CT drawing); Adafruit's board
# file puts that module 0.16 mm off centre along the board.
BOARD_T, GAP, SCREEN_T, MODULE_T = 1.6, 2.5, 1.6, 4.0
Z_SCREEN_FACE = -(BOARD_T + GAP + SCREEN_T)     # the screen board's front face
Z_GLASS = Z_SCREEN_FACE - MODULE_T - 0.15       # the front of the glass; 0.15 for the tape under the display
MODULE = (-25.0, -34.44, 25.0, 34.76)           # x1, y1, x2, y2
VIEW = (-22.1, -31.94, 22.1, 26.66)             # the clear window in the glass's black border
if D.get("screen_turned"):                      # the screen sits half a turn round on this board
    MODULE = (-MODULE[2], -MODULE[3], -MODULE[0], -MODULE[1])
    VIEW = (-VIEW[2], -VIEW[3], -VIEW[0], -VIEW[1])
SOCKET_H, FEATHER_T = D.get("socket_h", 8.5), 1.6        # the Feather's sockets (the board says how high); its own board
# The case can also be built as it would be on sockets of another height: case_view.html shows the
# two side by side, and gets the other one by running this script again with CASE_SOCKET_H set.
# The board's own drawing of the socket strips is stretched to that height and the Feather lifted.
if os.environ.get("CASE_SOCKET_H"):
    was, SOCKET_H = SOCKET_H, float(os.environ["CASE_SOCKET_H"])
    Z_AT = {"b": 5, "r": 5, "h": 5, "g": 5, "c": 3, "s": 3, "t": 3}       # where each kind of solid keeps its height above the board

    def lifted(shapes, dz, stretch_to=None):
        out = []
        for sh in shapes:
            sh, i = list(sh), Z_AT[sh[0]]
            if stretch_to is not None and sh[0] in ("b", "r") and sh[i] < stretch_to - 0.01 and abs(sh[i] + sh[i + 1] - stretch_to) < 0.01:
                sh[i + 1] += dz                          # the strip's body: from the board up to its top
            elif stretch_to is None or sh[i] >= stretch_to - 0.01:
                sh[i] += dz                              # whatever sits on top of it
            out.append(sh)
        return out

    for part in D["parts"]:
        if part["ref"] in D.get("feather_pins", ()):
            part["shapes"] = lifted(part["shapes"], SOCKET_H - was, stretch_to=was)
    D["neighbours"]["feather"]["shapes"] = lifted(D["neighbours"]["feather"]["shapes"], SOCKET_H - was)
Z_FEATHER = SOCKET_H + 2.5                      # the Feather's underside (its header plastic is 2.5 mm)
FEATHER_TALLEST = 5.5                           # the tallest thing on the Feather (its battery socket), a generous guess
F = D["neighbours"]["feather"]                  # where the middle of its USB end is, and which way it runs
if abs(F["rot"]) > 0.01:
    sys.exit("make_case.py expects the Feather to lie left to right with its USB end on the left")
FEATHER_Y = F["y"]
FEATHER_USB_OUT = 1.6                           # how far its USB socket's shell may stand past its own end (1.1 to 1.6 by its maker's picture: measure)

# ================================================================ the choices
# The case is printed in resin, which is strong in bulk and brittle in thin sections, so nothing
# here is thinner than it has to be and nothing has to bend far. The side walls are 4 mm so that
# the joint between the shells can be two 2 mm thicknesses side by side.
CLR = 0.35                  # air between the board's edge and the walls
WALL = 4.0                  # side walls
BACK_T = 2.0                # back wall (ribbed; it was 3.0 until the owner asked for the case as slim as it can be)
BEZEL_T = 1.8               # the front plate (the old case's was 2.4)
GLASS_GAP = 0.35            # air between the glass and the bezel (the display's thickness is +/- 0.2)
R_OUT = 3.0                 # outside corner radius
FEATHER_AIR = 0.6                               # between the tallest thing on the Feather and the back wall
Z_BACK_IN = round(Z_FEATHER + FEATHER_T + FEATHER_TALLEST + FEATHER_AIR, 2)         # inside of the back wall
Z_BACK_OUT = Z_BACK_IN + BACK_T
Z_BEZEL_IN = Z_GLASS - GLASS_GAP
Z_FRONT = Z_BEZEL_IN - BEZEL_T
IX, IY = HW + CLR, HH + CLR                     # the cavity's half width and height
OX, OY = IX + WALL, IY + WALL                   # the outside's

# The joint. Down the button side a tongue 1.9 mm thick and 3 mm tall stands on the tub's rim,
# inside a groove in the bezel whose outer wall is 1.95 mm thick: it keeps the bezel square.
TONGUE_T, TONGUE_H, LAP_GAP = 1.9, 3.0, 0.15    # and the air round the tongue in its groove
# The catch, made the way the old case's was (measured from its files: a triangular rib 1.0 mm
# proud and 2 mm tall along the middle 20 mm of each long side of the tub's rim, a V groove for it
# in the lid's lip, which was 3 mm thick there, and a tub wall 1.6 mm thick and 17 mm tall that
# sprang out to let the rib pass). Here the two catches are in the two END walls, the only walls
# with nothing else in them. In the middle of each, the wall is a panel PANEL_T thick from the rim
# almost to the back, so that it can spring; the rib is on the inside of its rim; and a lip stands
# up from the bezel just inside the panel, with the V groove in its outer face.
CATCH = 0.8                 # how far the rib stands out of the panel, which is how far the panel has to spring
CATCH_LEN = 20.0            # the rib's length along the wall
CATCH_Z = (0.5, 1.6, 2.7)   # the rib, measured into the tub from its rim: where it starts, its tip, where it ends
PANEL_W, PANEL_T = 44.0, 1.6                    # the springy panel: its width and its thickness
# How far it runs before thickening again. It thickens along a slope as tall as the step is deep,
# and that slope has to end 0.2 mm short of the back wall: run into it, it would leave a sharp
# notch at the root of the part that bends. (At 13.0 it did, once the case was made slimmer.)
PANEL_H = round(Z_BACK_IN - (WALL - PANEL_T) - 0.2, 2)
LIP_T, LIP_H = WALL - PANEL_T - LAP_GAP, 3.6    # the bezel's lip: 2.25 mm thick (1.5 mm left behind the groove), and how far it stands up

# The connector bay: the left wall is thinned to this where the sockets are, so that the two
# jacks' collars (which stand 1.85 mm past the board's edge) come flush with it and a plug's
# body seats fully.
BAY_WALL = 1.5
BAY_Z = (-3.2, 6.9)
BAY_JACK_TOP = 8.5          # higher round the two jacks, for a plug body up to 12 mm across
PLUG_JACK = 12.0            # the widest plug body that has to seat on either jack (check() tries it)
PLUG_USB = (13.2, 7.8)      # room for a USB-C plug's moulded body (12.35 x 6.5 at most by the standard): width, height

# The four screws: M2.5 x 12 pan head, in ordinary (magnetic) steel, not stainless, because the
# bezel's magnets hold on to their heads. M2.5 and not M3: the screen's corner holes are drawn as
# 3.0 mm, which an M3 only just enters, and four screws that have to find four printed holes 57 by
# 76 mm apart want some slack. (SCREW = "M3" is still here; its head just clears the bezel.)
SCREW = "M2.5"
SCREW_PILOT, SCREW_HEAD = {"M3": (2.5, (5.8, 2.5)), "M2.5": (2.1, (5.0, 2.1))}[SCREW]     # hole to cut a thread in; head diameter, height
SCREW_DEPTH = 9.0
EDGE = 1.2                  # the bevel on the case's outside edges, back and front
POST_R = 3.5
SPACER = (5.4, 2.9 if SCREW == "M2.5" else 3.4, 2.4)    # outer diameter, hole, height (the gap is 2.5; a hole is 2.54 mm from the board's end)

MAGNETS = True              # pockets in the bezel for a magnet over each screw head: fit them or not
MAGNET = (6.0, 2.0)         # diameter, thickness
MAGNET_FIT = 0.15           # added to the pocket's diameter and depth
MAGNET_AIR = 0.35           # between a magnet and its screw head

# The tripod mount: a 1/4"-20 thread printed in the back. The two diameters are the old case's
# (measured from its file), which fitted the owner's tripod; the pitch is 1/20 inch. Round it is
# a boss three times the thread's width, closed at its inner end so that a long screw cannot
# reach the Feather, with a rib to the nearest end wall and one right across the back.
THREAD_MINOR, THREAD_MAJOR, THREAD_PITCH = 5.03, 6.56, 25.4 / 20
THREAD_L = 7.0              # how far a screw can go in (tripod screws stand 4.5 to 6.5 mm proud). It was 8.0; with the slimmer
                            # back the boss would have met the big capacitor (7.7 mm tall) that stands under it
THREAD_CAP = 1.0            # what closes the hole's inner end
BOSS_D = 22.0
TRIPOD_AT = (0.0, None)     # x; y is worked out below: as near the middle as the Feather allows
RIB_T, RIB_DEPTH = 2.5, 6.0

VENTS = True                # slots in the tub's button-side wall, by the back: the motor driver makes about 2 W
VENT = (7.0, 1.6, 3)        # length, width, how many
BUTTON_HOLES = True         # two holes in the back over the Feather's RESET and BOOT buttons, for a pencil point

EPS = 0.02
SEG = 72


# ================================================================ solids
def box(x1, y1, x2, y2, z1, z2):
    return Manifold.cube([abs(x2 - x1), abs(y2 - y1), abs(z2 - z1)]).translate([min(x1, x2), min(y1, y2), min(z1, z2)])


def rod_z(x, y, z1, z2, r, r_top=None):
    return Manifold.cylinder(z2 - z1, r, r if r_top is None else r_top, SEG).translate([x, y, z1])


def rod_x(x1, x2, y, z, r):
    return Manifold.cylinder(abs(x2 - x1), r, r, SEG).rotate([0, 90, 0]).translate([min(x1, x2), y, z])


def rounded(x1, y1, x2, y2, r):
    r = min(r, (x2 - x1) / 2 - 0.01, (y2 - y1) / 2 - 0.01)
    return CrossSection.square([x2 - x1 - 2 * r, y2 - y1 - 2 * r]).translate([x1 + r, y1 + r]).offset(r, JoinType.Round, 2.0, SEG)


def prism(section, z1, z2):
    return section.extrude(z2 - z1).translate([0, 0, z1])


def bevelled(section, z1, z2, at_top):
    """A prism with a 45-degree bevel round one end."""
    small = section.offset(-EDGE, JoinType.Round, 2.0, SEG)
    if at_top:
        return prism(section, z1, z2 - EDGE) + Manifold.batch_hull([prism(section, z2 - EDGE - 0.01, z2 - EDGE), prism(small, z2 - 0.01, z2)])
    return prism(section, z1 + EDGE, z2) + Manifold.batch_hull([prism(section, z1 + EDGE, z1 + EDGE + 0.01), prism(small, z1, z1 + 0.01)])


def together(solids):
    return Manifold.batch_boolean(list(solids), OpType.Add)


def funnel(a, b):
    """The solid between two boxes: a hole with sloping sides."""
    return Manifold.batch_hull([a, b])


def thread_radius(u):
    """The radius of the tapped hole at a fraction u of one pitch along its axis: a 60-degree V
    between the two diameters, with a flat at the bottom and a narrower one at the top."""
    r1, r2 = THREAD_MINOR / 2, THREAD_MAJOR / 2
    flank = (r2 - r1) * math.tan(math.radians(30)) / THREAD_PITCH       # as a fraction of the pitch
    top = 0.11
    low = 1.0 - 2 * flank - top
    if low < 0.05:
        sys.exit("the thread's two diameters are too far apart for its pitch")
    u = u % 1.0
    if u < low:
        return r1
    if u < low + flank:
        return r1 + (r2 - r1) * (u - low) / flank
    if u < low + flank + top:
        return r2
    return r2 - (r2 - r1) * (u - low - flank - top) / flank


def tapped_hole(length, hand=1):
    """The space a 1/4"-20 screw needs, to be cut out of the boss: starts at z = 0 and runs up.
    A level slice through a thread is a circle whose radius goes once through the thread's
    profile on the way round, and the thread is that slice turned steadily as it rises."""
    n = 80
    pts = [[thread_radius(k / n) * math.cos(2 * math.pi * k / n), thread_radius(k / n) * math.sin(2 * math.pi * k / n)] for k in range(n)]
    turns = length / THREAD_PITCH
    return CrossSection([pts]).extrude(length, int(turns * 28) + 1, hand * 360.0 * turns)


def right_hand_thread(m):
    """Whether a tapped hole (in a right-handed frame) is a right-hand thread: its crest climbs
    anticlockwise seen from the +z end."""
    v = np.asarray(m.to_mesh().vert_properties, dtype=np.float64)[:, :3]
    r = np.hypot(v[:, 0], v[:, 1])
    crest = v[r > THREAD_MAJOR / 2 - 0.005]
    a = np.arctan2(crest[:, 1], crest[:, 0])
    turn = 2 * math.pi * crest[:, 2] / THREAD_PITCH
    return abs(np.exp(1j * (a - turn)).mean()) > abs(np.exp(1j * (a + turn)).mean())


def ridge(inner, base, height, z_mid, width, steps=6):
    """A rounded ridge standing `height` beyond the outline `inner` grown by `base`, as thin
    slices; solid from the outline outward (trim it to where it is wanted)."""
    dz = width / steps
    return together([prism(inner.offset(base + height * math.sin(math.pi * (k + 0.5) / steps), JoinType.Round, 2.0, SEG),
                           z_mid - width / 2 + k * dz, z_mid - width / 2 + (k + 1) * dz + 0.001) for k in range(steps)])


# ================================================================ where each thing on the board's edges is
def reach(ref):
    """A part's extent on the board: x1, x2, y1, y2, z1, z2, from the solids board_explorer draws it with."""
    p = PART[ref]
    th = math.radians(p["rot"])
    c, s = math.cos(th), math.sin(th)
    pts = []
    for sh in p["shapes"]:
        k = sh[0]
        if k in ("b", "r"):
            x1, y1, x2, y2, z0, h = sh[1:7]
            corners, zr = [(x1, y1), (x2, y1), (x1, y2), (x2, y2)], (z0, z0 + h)
        elif k == "c":
            x, y, z0, h, r = sh[1:6]
            r = max(r, sh[6])
            corners, zr = [(x - r, y - r), (x + r, y + r), (x - r, y + r), (x + r, y - r)], (z0, z0 + h)
        elif k in ("h", "g"):
            ax, a1, a2, o, z = sh[1:6]
            ry, rz = (sh[6], sh[6]) if k == "h" else (sh[6] / 2, sh[7] / 2)
            corners = ([(a1, o - ry), (a2, o + ry), (a1, o + ry), (a2, o - ry)] if ax == "x"
                       else [(o - ry, a1), (o + ry, a2), (o + ry, a1), (o - ry, a2)])
            zr = (z - rz, z + rz)
        elif k == "s":
            x, y, z, rx, ry, rz = sh[1:7]
            corners, zr = [(x - rx, y - ry), (x + rx, y + ry), (x - rx, y + ry), (x + rx, y - ry)], (z - rz, z + rz)
        else:
            continue
        pts += [(p["x"] + lx * c + ly * s, p["y"] - lx * s + ly * c, zr[0], zr[1]) for lx, ly in corners]
    return (min(q[0] for q in pts), max(q[0] for q in pts), min(q[1] for q in pts), max(q[1] for q in pts),
            min(q[2] for q in pts), max(q[3] for q in pts))


QT, LIMIT, CAM, MOTOR, IR, USB, SW = (reach(r) for r in ("J4", "J22", "J8", "J21", "U2", "J20", "SW1"))
LEDS = [reach(r) for r in ("D24", "D25", "D26")]
for name, e in (("QT socket", QT), ("limit jack", LIMIT), ("camera jack", CAM), ("motor socket", MOTOR), ("IR receiver", IR),
                ("USB-C socket", USB)):
    if e[0] > -HW + 1.0:
        sys.exit(f"the {name} is no longer on the left edge: the case's openings need thinking about again")
if SW[1] < HW or any(e[1] < HW - 0.5 for e in LEDS):
    sys.exit("the power button or an LED is no longer on the right edge")

X_IN_L, X_OUT_L = -IX, -OX                      # the left wall's inner and outer faces
X_BAY = -(IX + BAY_WALL)                        # the bay's floor, which is the outside of the thinned wall
THROUGH_L = (X_OUT_L - 1, X_IN_L + 0.4)         # an x range that passes right through the left wall
THROUGH_R = (IX - 0.4, OX + 1)


def left_notch(y1, y2, z2, z1=0.0):
    return box(THROUGH_L[0], y1, THROUGH_L[1], y2, z1 - EPS, z2)


# ---- the left edge, top to bottom
left_cuts = []          # from the tub
left_cuts_bezel = []    # from the bezel, where an opening reaches below the rim
openings = []           # (y1, y2, top) of each notch on this edge, for the Feather's window to know what is under it
left_cuts.append(left_notch(QT[2] - 0.3, QT[3] + 0.3, QT[5] + 0.35))                                   # the sensors' cable
openings.append((QT[2] - 0.3, QT[3] + 0.3, QT[5] + 0.35))
# The two jacks are not the same size (revision 2.2-S of the board): the limit jack is 3.5 mm, its
# hole's centre 2.5 mm above the board and its collar 5 mm across; the camera jack is 2.5 mm, its
# centre 2.0 mm up and its collar 4 mm across. Each one's own figures are used wherever a plug goes.
def jack_hole(ref):
    """How high a jack's centre line is above the board's top face, and its collar's radius."""
    return (2.0, 2.0) if PART[ref]["value"].startswith("2.5") else (2.5, 2.5)


JACK_HOLE = {id(LIMIT): jack_hole("J22"), id(CAM): jack_hole("J8")}
for jack in (LIMIT, CAM):                                                                               # a jack's collar
    jy, jz, jr = (jack[2] + jack[3]) / 2, JACK_HOLE[id(jack)][0], JACK_HOLE[id(jack)][1] + 0.25
    left_cuts.append(left_notch(jy - jr, jy + jr, jz) + rod_x(THROUGH_L[0], THROUGH_L[1], jy, jz, jr))
    left_cuts_bezel.append(rod_x(THROUGH_L[0], THROUGH_L[1], jy, jz, jr))          # the collar's lowest point is just below the rim
    openings.append((jy - jr, jy + jr, jz + jr))
my = (MOTOR[2] + MOTOR[3]) / 2                                                                          # the motor socket's shroud
left_cuts.append(left_notch(my - 6.2 - 0.35, my + 6.2 + 0.35, MOTOR[5] + 0.4))
openings.append((my - 6.55, my + 6.55, MOTOR[5] + 0.4))
left_cuts.append(left_notch(IR[2] + 0.1, IR[3] - 0.1, IR[5] + 0.4))                                    # the infrared receiver's two lenses
openings.append((IR[2] + 0.1, IR[3] - 0.1, IR[5] + 0.4))
uy, uz = (USB[2] + USB[3]) / 2, (USB[4] + USB[5]) / 2                                                   # USB-C power, with room for the plug's body
left_cuts.append(left_notch(uy - PLUG_USB[0] / 2, uy + PLUG_USB[0] / 2, uz + PLUG_USB[1] / 2))
openings.append((uy - PLUG_USB[0] / 2, uy + PLUG_USB[0] / 2, uz + PLUG_USB[1] / 2))
left_cuts_bezel.append(box(THROUGH_L[0], uy - PLUG_USB[0] / 2, THROUGH_L[1], uy + PLUG_USB[0] / 2, uz - PLUG_USB[1] / 2, EPS))
# The Feather's own USB socket, higher up: a window for the plug, and a shallow channel up the
# inside of the wall from the rim, because the socket's shell stands a little past the board's
# edge and has to get there.
fz = Z_FEATHER + FEATHER_T + 1.63
f_out = F["x"] - FEATHER_USB_OUT                 # the front of its shell
f_low = fz - PLUG_USB[1] / 2
# What is under that window matters. Between the window and the opening beneath it there has to be
# a solid beam of wall, the wall's full thickness (less the channel described below) and at least
# BEAM tall. A socket with a small plug (the QT socket) leaves room for it. A 3.5 mm jack does not:
# its plug's body and a USB-C plug's nearly touch, nothing but a thin loose bar could be left, and
# then the two are made one opening and it is the board's layout that needs changing.
BEAM = 2.5
half_shell = 4.47 + 0.4                          # half the width the Feather's USB shell needs on its way down
under = [top for y1, y2, top in openings if y2 > FEATHER_Y - PLUG_USB[0] / 2 and y1 < FEATHER_Y + PLUG_USB[0] / 2]
beam_low = (max(under) if under else 0.0) + 0.4  # where the beam starts: just above what is under it
beam_fits = f_low - beam_low >= BEAM
if not beam_fits:
    print(f"WARNING: no room for a wall between the Feather's USB window and the opening under it "
          f"({f_low - beam_low:.1f} mm): they are made one opening. Put a socket with a small plug there.")
    f_low = max(under) - EPS
elif under:
    # Under the beam the notch is as wide as the channel the shell comes down, so that no thin strip
    # of wall is left beside it (and there is room for tweezers on the small plug).
    left_cuts.append(left_notch(FEATHER_Y - half_shell, FEATHER_Y + half_shell, beam_low))
    openings.append((FEATHER_Y - half_shell, FEATHER_Y + half_shell, beam_low))
left_cuts.append(box(THROUGH_L[0], FEATHER_Y - PLUG_USB[0] / 2, THROUGH_L[1], FEATHER_Y + PLUG_USB[0] / 2,
                     f_low, fz + PLUG_USB[1] / 2))
if f_out < X_IN_L + 0.3:
    left_cuts.append(box(f_out - 0.35, FEATHER_Y - half_shell, X_IN_L + 0.4, FEATHER_Y + half_shell, -TONGUE_H - EPS, fz + 2.0))
# Where two notches come within 1.6 mm of each other the wall between them would be a loose tooth:
# take it out, to the height of the lower notch.
openings.sort()
for (a1, a2, atop), (b1, b2, btop) in zip(openings, openings[1:]):
    if -0.01 < b1 - a2 < 1.6:
        left_cuts.append(left_notch(a2 - 0.1, b1 + 0.1, min(atop, btop)))

# The bay runs past the outermost socket at each end by enough for its plug's body.
BAY_Y = (min([QT[2] - 2.5] + [(j[2] + j[3]) / 2 - 6.2 for j in (LIMIT, CAM)] + [IR[2] - 1.5, my - 8.0]),
         max([uy + PLUG_USB[0] / 2 + 1.5, QT[3] + 2.5, my + 8.0] + [(j[2] + j[3]) / 2 + 6.2 for j in (LIMIT, CAM)]))
bay = box(X_OUT_L - 1, BAY_Y[0], X_BAY, BAY_Y[1], BAY_Z[0], BAY_Z[1])
# Higher round the two jacks. Where the two raised parts come within 1.6 mm of each other they are
# made one: the strip between them would be a fin a fraction of a millimetre thick.
JACK_Y = sorted((j[2] + j[3]) / 2 for j in (LIMIT, CAM))
raised = []
for jy in JACK_Y:
    if raised and jy - 6.2 - raised[-1][1] < 1.6:
        raised[-1][1] = jy + 6.2
    else:
        raised.append([jy - 6.2, jy + 6.2])
for y1, y2 in raised:
    bay += box(X_OUT_L - 1, y1, X_BAY, y2, BAY_Z[0], BAY_JACK_TOP)
if beam_fits and under:
    # The bay stops where the beam starts, from the window's far side as far as the next big notch
    # (the pier between the infrared receiver and the motor socket stays whole too). Where the beam
    # stands over the infrared receiver its lower outer edge is cut back at 45 degrees, so that the
    # receiver still sees upward.
    # (It starts exactly at the window's edge. Starting a little outside it left a fin 0.4 mm thick
    # standing beside the window.)
    zone = (FEATHER_Y - PLUG_USB[0] / 2, max(FEATHER_Y + PLUG_USB[0] / 2 + 0.4, min(my - 6.55, FEATHER_Y + PLUG_USB[0] / 2 + 9)))
    bay -= box(-99, zone[0], 99, zone[1], beam_low, 99)
    if IR[3] > zone[0] and IR[2] < zone[1]:
        rise = X_BAY - X_OUT_L
        left_cuts.append(funnel(box(X_BAY - 0.01, IR[2] + 0.1, X_BAY, IR[3] - 0.1, beam_low - 0.01, beam_low),
                                box(X_OUT_L - 0.5, IR[2] + 0.1, X_OUT_L, IR[3] - 0.1, beam_low - 0.01, beam_low + rise)))
# A plug's body is round, and it needs its room all the way round the jack: under the rim, where the
# bay stops, and at the end of the beam, which otherwise stands in a 12 mm plug's way and stops it
# 2.5 mm short of seated. So the bay is rounded out about each jack to the plug's size, after
# everything else, and the beam's end is left with a rounded bite out of its outer part.
for j in (LIMIT, CAM):
    bay += rod_x(X_OUT_L - 1, X_BAY, (j[2] + j[3]) / 2, JACK_HOLE[id(j)][0], PLUG_JACK / 2 + 0.2)

# ---- the right edge
sy = (SW[2] + SW[3]) / 2
SW_BODY = (sy - 2.9, sy + 2.9, 5.86)            # the button's body: y1, y2, top
# The finger's dish: round, centred on the plunger, with 1.0 mm of wall left only across its floor
# (11 mm across). The plunger has to be pushed to 1.5 mm from the board's edge to change over, and
# the floor's outer face is 1.35 mm from it. Everywhere else the wall keeps its thickness.
DIMPLE_FLOOR, DIMPLE_R = 1.0, 5.5
x_floor = IX + DIMPLE_FLOOR
dish_out = DIMPLE_R + 0.7 * (OX - x_floor)                  # its radius at the wall's outer face
DIMPLE = (sy - dish_out, sy + dish_out)                     # the length of wall it takes up
dimple = Manifold.cylinder(OX + 0.5 - x_floor, DIMPLE_R, DIMPLE_R + 0.7 * (OX + 0.5 - x_floor), SEG).rotate([0, 90, 0]).translate([x_floor, sy, 2.9])
right_cuts = [box(THROUGH_R[0], SW_BODY[0] - 0.3, THROUGH_R[1], SW_BODY[1] + 0.3, -TONGUE_H - EPS, SW_BODY[2] + 0.35)]
for led in LEDS:                                # a light slot for each LED, widening outward
    ly = (led[2] + led[3]) / 2
    right_cuts.append(funnel(box(IX - 0.4, ly - 0.95, IX, ly + 0.95, -EPS, 1.3), box(OX, ly - 1.15, OX + 0.5, ly + 1.15, -EPS, 2.2)))

# ================================================================ the tripod mount's place
# As near the middle of the back as it can be without standing on the Feather: above the
# Feather's upper edge by the boss's radius.
# Whichever side of the Feather leaves it nearer the middle.
beside = (FEATHER_Y - 11.43 - BOSS_D / 2 - 1.0, FEATHER_Y + 11.43 + BOSS_D / 2 + 1.0)
TRIPOD = (TRIPOD_AT[0], round(min(beside, key=abs), 1))
Z_BOSS = Z_BACK_OUT - THREAD_L - THREAD_CAP      # the boss's inner end
if Z_BOSS < 7.5:
    sys.exit("the tripod boss would reach down to the parts on the board: shorten THREAD_L")


def along_x(outline, x1, x2):
    """A solid with the given outline in (y, z), running from x1 to x2."""
    pts = [list(q) for q in outline]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) < 0:
        pts.reverse()
    return CrossSection([pts]).extrude(x2 - x1).transform([[0, 0, 1, x1], [1, 0, 0, 0], [0, 1, 0, 0]])


def both_ends(m):
    """A solid drawn for the end wall at -y, and its twin at the other end."""
    return m + m.mirror([0, 1, 0])


# The catch's pieces, drawn for the end wall at -y. y_face is the inside of the springy panel.
y_wall, y_face = -IY, -OY + PANEL_T
# what is cut out of the tub's end wall to leave the panel: its inner part, from the rim to PANEL_H
# and then sloping back to full thickness, so that the panel's root is not a sharp corner
panel_cut = both_ends(along_x([(y_face, -1), (y_wall + 0.1, -1), (y_wall + 0.1, PANEL_H + (y_wall - y_face)), (y_face, PANEL_H)],
                              -PANEL_W / 2, PANEL_W / 2))
catch_rib = both_ends(along_x([(y_face - 0.01, CATCH_Z[0]), (y_face + CATCH, CATCH_Z[1]), (y_face - 0.01, CATCH_Z[2])],
                              -CATCH_LEN / 2, CATCH_LEN / 2))
y_lip = y_wall - LIP_T                               # the lip's outer face, LAP_GAP inside the panel
catch_lip = both_ends(along_x([(y_wall, -0.01), (y_wall, LIP_H), (y_lip + 0.6, LIP_H), (y_lip, LIP_H - 0.6), (y_lip, -0.01)],
                              -PANEL_W / 2 + 0.5, PANEL_W / 2 - 0.5))
catch_groove = both_ends(along_x([(y_lip - 0.01, CATCH_Z[0] - 0.2), (y_lip + CATCH - LAP_GAP + 0.1, CATCH_Z[1]), (y_lip - 0.01, CATCH_Z[2] + 0.2)],
                                 -CATCH_LEN / 2 - 0.5, CATCH_LEN / 2 + 0.5))
# The tapped hole is drawn in this (left-handed) frame so that it comes out right-handed.
TAPPED = tapped_hole(THREAD_L + 0.5)
if not right_hand_thread(TAPPED.mirror([0, 1, 0])):
    TAPPED = tapped_hole(THREAD_L + 0.5, hand=-1)
if not right_hand_thread(TAPPED.mirror([0, 1, 0])):
    sys.exit("could not make a right-hand thread")


# ================================================================ the back shell
def lap_runs(extra=0.0):
    """Where the tongue runs: along the right-hand wall, stopping short of the corners and of the
    dish round the power button. Not on the left (that is the bay) nor at the ends (the catches)."""
    e = extra
    runs = []
    for y1, y2 in ((DIMPLE[1] + 2.5, HH - 5), (-(HH - 5), DIMPLE[0] - 2.5)):      # the right-hand wall, either side of the dimple
        if y2 - y1 > 6:
            runs.append(box(HW - 2, y1 - e, OX + 1, y2 + e, -9, 9))
    return together(runs)


def back_shell():
    outside = rounded(-OX, -OY, OX, OY, R_OUT)
    inside = rounded(-IX, -IY, IX, IY, 0.6)
    shell = bevelled(outside, 0, Z_BACK_OUT, at_top=True) - prism(inside, -1, Z_BACK_IN)
    tongue = prism(inside.offset(TONGUE_T, JoinType.Round, 2.0, SEG) - inside, -TONGUE_H, 0.01)
    add = [shell, tongue ^ lap_runs()]
    # the four posts, each filled out to its corner, flat on the side that faces the screen's header pins
    for hx, hy in HOLES:
        sx, sy_ = math.copysign(1, hx), math.copysign(1, hy)
        post = rod_z(hx, hy, 0, Z_BACK_IN + EPS, POST_R) + box(hx, hy, sx * (IX + EPS), sy_ * (IY + EPS), 0, Z_BACK_IN + EPS) \
            + box(hx - sx * POST_R, hy, hx, sy_ * (IY + EPS), 0, Z_BACK_IN + EPS) + box(hx, hy - sy_ * POST_R, sx * (IX + EPS), hy, 0, Z_BACK_IN + EPS)
        add.append(post ^ box(hx - sx * 3.0, -OY, sx * OX, OY, -1, Z_BACK_OUT))
    # the tripod boss and its ribs: one to the top wall, one right across the back
    tx, ty = TRIPOD
    add.append(rod_z(tx, ty, Z_BOSS, Z_BACK_IN + EPS, BOSS_D / 2))
    add.append(rod_z(tx, ty, Z_BOSS - 0.01, Z_BOSS + 1.0, BOSS_D / 2 - 1.0, BOSS_D / 2).translate([0, 0, -1.0]))        # its inner end tapers
    end = (IY + EPS) if ty > FEATHER_Y else -(IY + EPS)          # the end wall on the side away from the Feather
    add.append(box(tx - RIB_T / 2, min(ty, end), tx + RIB_T / 2, max(ty, end), Z_BACK_IN - RIB_DEPTH, Z_BACK_IN + EPS))
    add.append(box(-IX - EPS, ty - RIB_T / 2, IX + EPS, ty + RIB_T / 2, Z_BACK_IN - RIB_DEPTH, Z_BACK_IN + EPS))
    tub = together(add) - panel_cut + catch_rib

    cut = list(left_cuts) + list(right_cuts) + [bay ^ box(-99, -99, 99, 99, 0 - EPS, 99), dimple]
    for hx, hy in HOLES:
        cut.append(rod_z(hx, hy, -EPS, SCREW_DEPTH, SCREW_PILOT / 2))
    cut.append(TAPPED.translate([TRIPOD[0], TRIPOD[1], Z_BACK_OUT - THREAD_L]))
    cut.append(rod_z(TRIPOD[0], TRIPOD[1], Z_BACK_OUT - 0.8, Z_BACK_OUT + 0.01, THREAD_MAJOR / 2 - 0.2, THREAD_MAJOR / 2 + 0.6))    # a lead-in for the screw
    cut.append(rod_z(TRIPOD[0], TRIPOD[1], Z_BOSS - 2.0, Z_BACK_OUT - THREAD_L + 0.5, 1.0))      # lets resin drain; a screw still stops on the rim
    for side in (-1, 1):                                                 # somewhere to get a fingernail under the bezel, beside each catch
        cut.append(box(24.5, side * (OY - 1.2), 31.5, side * (OY + 1), -EPS, 1.5))
    if BUTTON_HOLES:
        # the Feather's RESET and BOOT buttons, 17.9 and 25.7 mm from its USB end and 5.9 mm off its
        # centre line toward the long row of pins (scaled from its maker's pinout picture)
        for along in (17.9, 25.7):
            cut.append(rod_z(F["x"] + along, FEATHER_Y + 5.9, Z_BACK_IN - 1, Z_BACK_OUT + 1, 1.6))
    if VENTS:
        length, width, count = VENT
        for k in range(count):
            vy = 8.0 + k * (length + 3.0)
            cut.append(box(IX - 0.5, vy - length / 2, OX + 1, vy + length / 2, Z_BACK_IN - 1.0 - width, Z_BACK_IN - 1.0))
    return tub - together(cut)


# ================================================================ the bezel
def bezel():
    outside = rounded(-OX, -OY, OX, OY, R_OUT)
    inside = rounded(-IX, -IY, IX, IY, 0.6)
    body = bevelled(outside, Z_FRONT, 0, at_top=False) - prism(inside, Z_BEZEL_IN, 1)
    add = [body]
    z_head = Z_SCREEN_FACE - SCREW_HEAD[1]                      # the top of a screw's head
    z_boss = z_head - MAGNET_AIR
    if MAGNETS:
        skin = (z_boss - MAGNET[1] - MAGNET_FIT) - Z_FRONT      # what is left of the front plate under a magnet's pocket
        if skin < 1.2:
            sys.exit(f"a {MAGNET[1]:g} mm magnet leaves only {skin:.1f} mm of front plate under its pocket: "
                     f"use a thinner magnet or a thicker BEZEL_T")
    for hx, hy in HOLES if MAGNETS else ():
        add.append(rod_z(hx, hy, Z_BEZEL_IN - EPS, z_boss, MAGNET[0] / 2 + 1.4))
    part = together(add) + (catch_lip - catch_groove)

    cut = list(left_cuts_bezel) + [bay ^ box(-99, -99, 99, 99, -99, EPS), dimple]
    # the groove for the tub's tongue
    groove = prism(inside.offset(TONGUE_T + LAP_GAP, JoinType.Round, 2.0, SEG), -(TONGUE_H + 0.25), 1)
    mouth = funnel_ring(inside, TONGUE_T + LAP_GAP, 0.35)                                           # a bevel to start the tongue
    cut.append((groove + mouth) ^ lap_runs(0.4))
    # the window, opening out toward the front
    # (straight for the first 0.6 mm from the glass, so that its edge is not a knife edge)
    v = (VIEW[0] - 0.2, VIEW[1] - 0.2, VIEW[2] + 0.2, VIEW[3] + 0.2)
    land, grow = 0.6, (BEZEL_T - 0.6) * 0.9
    cut.append(box(v[0], v[1], v[2], v[3], Z_FRONT - 1, Z_BEZEL_IN + 1))
    cut.append(funnel(box(v[0], v[1], v[2], v[3], Z_BEZEL_IN - land - 0.01, Z_BEZEL_IN - land),
                      box(v[0] - grow, v[1] - grow, v[2] + grow, v[3] + grow, Z_FRONT - 0.5, Z_FRONT)))
    for hx, hy in HOLES if MAGNETS else ():
        cut.append(rod_z(hx, hy, z_boss - MAGNET[1] - MAGNET_FIT, z_boss + EPS, (MAGNET[0] + MAGNET_FIT) / 2))
    # Room for each screw's head, and for a magnet to be dropped into its pocket: the screen's holes
    # are only 2.5 mm from the board's end, nearer than a head's or a magnet's radius, so the walls
    # are scooped out round each one from the pocket's mouth to the rim (found by the fifth review).
    for hx, hy in HOLES:
        cut.append(rod_z(hx, hy, z_boss - EPS, 1, max(MAGNET[0] / 2 + 0.5, SCREW_HEAD[0] / 2 + 0.7)))
    return part - together(cut)


def funnel_ring(inner, base, size, steps=4):
    """A bevel round the mouth of the bezel's groove: the outline grown a little more at the rim."""
    dz = size / steps
    return together([prism(inner.offset(base + size * (k + 1) / steps, JoinType.Round, 2.0, SEG), -size + k * dz, -size + (k + 1) * dz + 0.001)
                     for k in range(steps)])


def spacer():
    od, hole, h = SPACER
    return rod_z(0, 0, 0, h, od / 2) - rod_z(0, 0, -1, h + 1, hole / 2)


# ================================================================ the board, the screen and the Feather, to check against and to show
def shape_solid(sh):
    k = sh[0]
    if k in ("b", "r"):
        x1, y1, x2, y2, z0, h = sh[1:7]
        return box(x1, y1, x2, y2, z0, z0 + max(h, 0.01))
    if k == "c":
        x, y, z0, h, r, rt = sh[1:7]
        return Manifold.cylinder(max(h, 0.01), r, rt, 24).translate([x, y, z0])
    if k in ("h", "g"):
        ax, a1, a2, o, z = sh[1:6]
        if k == "h":
            m = Manifold.cylinder(a2 - a1, sh[6], sh[6], 32).rotate([0, 90, 0])
        else:
            m = box(0, -sh[6] / 2, a2 - a1, sh[6] / 2, -sh[7] / 2, sh[7] / 2)
        m = m.translate([a1, o, z])
        return m if ax == "x" else m.translate([-a1, -o, 0]).rotate([0, 0, 90]).translate([o, a1, 0])
    if k == "s":
        x, y, z, rx, ry, rz = sh[1:7]
        return Manifold.sphere(1.0, 24).scale([rx, ry, rz]).translate([x, y, z])
    return None


def placed(shapes, px, py, rot):
    th = math.radians(rot)
    c, s = math.cos(th), math.sin(th)
    solids = [m for m in (shape_solid(sh) for sh in shapes) if m is not None]
    if not solids:
        return None
    return together(solids).transform([[c, s, 0, px], [-s, c, 0, py], [0, 0, 1, 0]])


def assembly():
    """The solids the case has to clear, in groups for showing."""
    carrier = box(-HW, -HH, HW, HH, -BOARD_T, 0)
    for hx, hy in HOLES:
        carrier -= rod_z(hx, hy, -BOARD_T - 1, 1, 1.6)
    parts = together([m for m in (placed(p["shapes"], p["x"], p["y"], p["rot"]) for p in D["parts"]) if m is not None])
    # the screen's board: as wide as this one only at its two ends, with cut corners (Adafruit's board file)
    quarter = [(25.4, 0), (25.4, 35.56), (31.24, 35.56), (31.24, 38.1), (28.7, 40.64), (0, 40.64)]
    outline = quarter + [(-x, y) for x, y in reversed(quarter)] + [(-x, -y) for x, y in quarter] + [(x, -y) for x, y in reversed(quarter)]
    screen_board = prism(CrossSection([[list(p) for p in outline]]), Z_SCREEN_FACE, Z_SCREEN_FACE + SCREEN_T)
    module = box(MODULE[0], MODULE[1], MODULE[2], MODULE[3], Z_GLASS, Z_SCREEN_FACE)
    picture = box(VIEW[0] + 0.5, VIEW[1] + 0.5, VIEW[2] - 0.5, VIEW[3] - 0.5, Z_GLASS - 0.02, Z_GLASS)
    screws = together([rod_z(hx, hy, Z_SCREEN_FACE - SCREW_HEAD[1], Z_SCREEN_FACE, SCREW_HEAD[0] / 2) for hx, hy in HOLES]
                      + [rod_z(hx, hy, Z_SCREEN_FACE, SCREW_DEPTH - 1.0, 1.45) for hx, hy in HOLES])
    rings = together([spacer().translate([hx, hy, -BOARD_T - GAP + 0.05]) for hx, hy in HOLES])
    feather = placed(F["shapes"], F["x"], F["y"], F["rot"])
    # the room the Feather may need, whatever is on it: its whole outline up to its tallest part
    feather_room = box(F["x"], FEATHER_Y - 11.43, F["x"] + 50.8, FEATHER_Y + 11.43, Z_FEATHER, Z_FEATHER + FEATHER_T + FEATHER_TALLEST)
    return {"carrier": carrier, "parts": parts, "screen_board": screen_board, "module": module, "picture": picture,
            "screws": screws, "rings": rings, "feather": feather, "feather_room": feather_room}


# ================================================================ checks
def overlap(a, b):
    return (a ^ b).volume()


def swept(m, toward_front=True, far=60.0):
    """A solid dragged straight out of the tub toward the front: what it passes through on the way in."""
    box_ = m.bounding_box()
    section = m.project()
    z1, z2 = (box_[2] - far, box_[5]) if toward_front else (box_[2], box_[5] + far)
    return prism(section, z1, z2)


def lowered_in(shapes, px, py, rot, far=60.0):
    """What the part of a thing that stands above the board's face passes through as the board is
    lowered into the tub: each of its solids, cut off at the board's face, dragged out toward the
    front. Each solid is convex, so the hull of it and its dragged copy is exactly that."""
    th = math.radians(rot)
    c, s = math.cos(th), math.sin(th)
    above = box(-200, -200, 200, 200, 0.0, 200)
    out = []
    for sh in shapes:
        m = shape_solid(sh)
        if m is None:
            continue
        m = m.transform([[c, s, 0, px], [-s, c, 0, py], [0, 0, 1, 0]]) ^ above
        if not m.is_empty():
            out.append(Manifold.batch_hull([m, m.translate([0, 0, -far])]))
    return together(out) if out else None


def check(tub, front, asm):
    problems = []
    solid = ("carrier", "parts", "screen_board", "module", "screws", "rings", "feather", "feather_room")
    for name in solid:
        for shell_name, shell in (("back shell", tub), ("bezel", front)):
            v = overlap(shell, asm[name])
            # a screw is meant to be in its post, and the bezel's tongue groove is meant to hold the tub's tongue
            if name == "screws" and shell_name == "back shell":
                continue
            if v > 0.05:
                problems.append(f"the {shell_name} cuts into the {name.replace('_', ' ')} by {v:.2f} mm3")
    # A plug with a body PLUG_JACK across, pushed fully home on each jack (its body stands on
    # the bay's floor), must meet neither shell.
    for name, j in (("limit", LIMIT), ("camera", CAM)):
        plug = rod_x(X_OUT_L - 15, X_BAY - 0.05, (j[2] + j[3]) / 2, JACK_HOLE[id(j)][0], PLUG_JACK / 2)
        v = overlap(tub, plug) + overlap(front, plug)
        if v > 0.05:
            problems.append(f"a {PLUG_JACK:g} mm plug body cannot seat on the {name} jack: it meets {v:.2f} mm3 of the case")
    # Going together: everything that stands on the board enters the tub from the front, part by part.
    for p in D["parts"]:
        path = lowered_in(p["shapes"], p["x"], p["y"], p["rot"])
        if path is None:
            continue                                # wholly behind the board's face: it never enters the tub
        v = overlap(tub, path)
        if v > 0.05:
            problems.append(f"{p['ref']} cannot be lowered into the back shell: it meets {v:.2f} mm3 of it on the way")
    v = overlap(tub, lowered_in(F["shapes"], F["x"], F["y"], F["rot"]))
    if v > 0.05:
        problems.append(f"the Feather cannot be lowered into the back shell: it meets {v:.2f} mm3 of it on the way")
    v = overlap(tub, swept(asm["carrier"]))
    if v > 0.05:
        problems.append(f"the board itself meets {v:.2f} mm3 of the back shell on the way in")
    # and the bezel comes down over the screen from the front
    for name in ("carrier", "screen_board", "module"):
        v = overlap(front, swept(asm[name], toward_front=False))
        if v > 0.05:
            problems.append(f"the bezel cannot be put on: it meets {v:.2f} mm3 of the {name.replace('_', ' ')}")
    v = overlap(tub, front)
    if v > 0.05:
        problems.append(f"the two shells overlap each other by {v:.2f} mm3")
    return problems


# ================================================================ writing files
def mesh_of(m):
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties, dtype=np.float64)[:, :3]
    t = np.asarray(mesh.tri_verts, dtype=np.int64)
    return v[t]                                     # triangles x 3 corners x 3


def write_stl(path, m):
    tris = mesh_of(m).astype(np.float32)
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    length = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.where(length > 0, n / np.maximum(length, 1e-12), 0).astype(np.float32)
    with open(path, "wb") as f:
        f.write(b"AutoFOV case".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        rec = np.zeros(len(tris), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
        rec["n"], rec["v"] = n, tris
        f.write(rec.tobytes())
    return len(tris)


def right_handed(m):
    return m.mirror([0, 1, 0])


def for_printing(m, face_down):
    """Turn a solid (already right-handed) so that the named face is on the printer's bed."""
    if face_down == "back":
        m = m.rotate([180, 0, 0])
    bb = m.bounding_box()
    return m.translate([-(bb[0] + bb[3]) / 2, -(bb[1] + bb[4]) / 2, -bb[2]])


def main():
    if os.environ.get("CASE_VARIANT_OUT"):
        # Asked only for this case's solids, for case_view.html's comparison: nothing is printed from it.
        with open(os.environ["CASE_VARIANT_OUT"], "w") as f:
            json.dump(view_data(back_shell(), bezel(), assembly()), f)
        return
    tub, front, ring = back_shell(), bezel(), spacer()
    asm = assembly()
    problems = check(tub, front, asm)

    print(f"case outside: {2 * OX:.1f} x {2 * OY:.1f} x {Z_BACK_OUT - Z_FRONT:.1f} mm "
          f"(back shell {Z_BACK_OUT:.1f} deep, bezel {-Z_FRONT:.1f})")
    print(f"window {VIEW[2] - VIEW[0] + 0.4:.1f} x {VIEW[3] - VIEW[1] + 0.4:.1f} mm at the glass; glass to bezel {GLASS_GAP} mm; "
          f"inside depth behind the board {Z_BACK_IN:.1f} mm (the Feather's tallest part taken as {FEATHER_TALLEST} mm)")
    print(f"tripod thread: 1/4\"-20, {THREAD_MINOR} / {THREAD_MAJOR} mm, {THREAD_L} mm deep and closed behind, in a {BOSS_D:.0f} mm boss; "
          f"on the centre line, {abs(TRIPOD[1]):.1f} mm from the middle of the back toward the "
          f"{'USB-C power' if TRIPOD[1] > 0 else 'QT'} socket's end, which is {'up' if (TRIPOD[1] > 0) == bool(D.get('screen_turned')) else 'down'} "
          f"as the instrument is used (the Feather is over the middle)")
    out = {}
    for name, solid, face in (("case_back", tub, "back"), ("case_bezel", front, "front"), ("case_spacer", ring, "front")):
        if solid.is_empty() or solid.status().name != "NoError":
            problems.append(f"{name} did not come out as a proper solid ({solid.status().name})")
        ready = for_printing(right_handed(solid), face)
        n = write_stl(os.path.join(HERE, name + ".stl"), ready)
        bb = ready.bounding_box()
        out[name] = (n, bb)
        print(f"  {name}.stl: {n} triangles, {bb[3] - bb[0]:.1f} x {bb[4] - bb[1]:.1f} x {bb[5] - bb[2]:.1f} mm, "
              f"{solid.volume() / 1000:.1f} cm3" + (" (print four)" if name == "case_spacer" else ""))
    # Pieces to try on the printer first: the boss with its thread, and one whole end of each shell,
    # the tub's at its full depth so that its panel springs as it will in the case.
    boss_piece = tub ^ rod_z(TRIPOD[0], TRIPOD[1], Z_BOSS - 2.5, Z_BACK_OUT + 1, BOSS_D / 2 + 1.5)
    strip = box(-OX - 1, HH - 9, OX + 1, OY + 1, -99, 99)
    tub_piece = tub ^ strip
    bezel_piece = front ^ strip
    laid = [for_printing(right_handed(boss_piece), "back").translate([0, 22, 0]),
            for_printing(right_handed(tub_piece), "back").translate([0, 0, 0]),
            for_printing(right_handed(bezel_piece), "front").translate([0, -16, 0])]
    n = write_stl(os.path.join(HERE, "case_test_pieces.stl"), together(laid))
    print(f"  case_test_pieces.stl: {n} triangles (the thread, and one end of each shell with its catch)")
    write_view(tub, front, asm)
    write_joint_picture(tub, front, asm)
    write_socket_picture(tub, front, asm)
    if problems:
        print("PROBLEMS:")
        for p in problems:
            print("  " + p)
        sys.exit(1)
    print("checked: neither shell touches the board, the screen, the Feather or a screw; every part on the board can be lowered "
          "into the back shell; the bezel goes on over the screen")


def section_x(m, x0):
    """The outline of a solid where the plane x = x0 cuts it, as loops of (y, z) points."""
    turned = m.transform([[0, 1, 0, 0], [0, 0, 1, 0], [1, 0, 0, -x0]])
    return [np.asarray(loop) for loop in turned.slice(0.0).to_polygons()]


def write_joint_picture(tub, front, asm):
    """case_joint.png: two cuts through the case near one end. One goes through a corner screw, to
    show how the board is held; the other through the middle of the end wall, to show how the
    bezel goes on. Skipped if matplotlib is not installed."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.path import Path
        from matplotlib.patches import PathPatch
    except ImportError:
        return
    hx, hy = max(HOLES)                                         # the corner at +x, +y
    fig, axes = plt.subplots(1, 2, figsize=(15, 6.3), dpi=105)
    z_head = Z_SCREEN_FACE - SCREW_HEAD[1]

    def draw(ax, x0, m, colour, z=1):
        verts, codes = [], []
        for loop in section_x(m, x0):
            verts += [(p[0], p[1]) for p in loop] + [(loop[0][0], loop[0][1])]
            codes += [Path.MOVETO] + [Path.LINETO] * (len(loop) - 1) + [Path.CLOSEPOLY]
        if verts:
            ax.add_patch(PathPatch(Path(verts, codes), facecolor=colour, edgecolor="#0d0f12", linewidth=0.6, zorder=z))

    def note(ax, text, at, to, ha="left"):
        ax.annotate(text, xy=at, xytext=to, fontsize=10.5, ha=ha, va="center", color="#111", zorder=9,
                    arrowprops=dict(arrowstyle="-", color="#111", linewidth=0.8, shrinkA=2, shrinkB=1))

    for ax, x0, title in ((axes[0], hx, "Through a corner screw: how the board is held"),
                          (axes[1], 0.0, "Through the middle of an end wall: the catch that holds the bezel on")):
        draw(ax, x0, tub, "#5f6f8f")
        draw(ax, x0, front, "#a9b5cb")
        draw(ax, x0, asm["carrier"], "#2f7d52", 2)
        draw(ax, x0, asm["parts"], "#55585f", 2)
        draw(ax, x0, asm["screen_board"], "#3a3d45", 2)
        draw(ax, x0, asm["module"], "#15171c", 2)
        draw(ax, x0, asm["rings"], "#d9d3bf", 3)
        draw(ax, x0, asm["screws"], "#c9cdd3", 4)
        ax.set_xlim(hy - 15.5, OY + 15.5)
        ax.set_ylim(Z_FRONT - 2.6, 9.7)
        ax.set_aspect("equal")
        ax.set_xticks([]); ax.set_yticks([])
        for side in ("top", "right", "left", "bottom"):
            ax.spines[side].set_visible(False)
        ax.set_title(title, fontsize=12, loc="left")
        ax.text(OY + 15.3, Z_FRONT - 1.3, "screen side", fontsize=9.5, color="#555", ha="right")
        ax.text(hy - 15.5, 9.0, "back of the case", fontsize=9.5, color="#555")
    left, right = hy - 15.2, OY + 1.5
    ax = axes[0]
    if MAGNETS:
        ax.add_patch(plt.Rectangle((hy - MAGNET[0] / 2, z_head - MAGNET_AIR - MAGNET[1]), MAGNET[0], MAGNET[1], facecolor="#b03a2e",
                                   edgecolor="#0d0f12", linewidth=0.6, zorder=5))
        note(ax, "magnet in the bezel, over\nthe screw's steel head", (hy - 1.5, z_head - MAGNET_AIR - MAGNET[1] / 2), (left, Z_FRONT - 1.5))
    note(ax, "back shell", (OY - 1.2, 8.5), (right, 8.5))
    note(ax, "post, part of\nthe back shell", (hy + 2.6, 5.5), (right, 5.0))
    note(ax, "bezel", (OY - 0.8, Z_FRONT + 4.5), (right, Z_FRONT + 4.5))
    note(ax, f"{SCREW} screw, put in from\nthe screen side", (hy, 3.4), (left, 6.0))
    note(ax, "the board", (hy - 6.0, -BOARD_T / 2), (left, 1.6))
    note(ax, "spacer ring", (hy - SPACER[0] / 2 + 0.3, -BOARD_T - GAP / 2), (left, -2.9))
    note(ax, "the screen's board", (hy - 2.6, Z_SCREEN_FACE + SCREEN_T / 2), (left, -5.4))
    ax = axes[1]
    note(ax, "back shell", (OY - 1.2, 8.5), (right, 8.5))
    note(ax, f"the end wall is a springy panel here,\n{PANEL_T} mm thick", (OY - PANEL_T / 2, 6.5), (right, 6.5))
    note(ax, f"triangular rib on the panel, {CATCH} mm proud", (OY - PANEL_T - CATCH * 0.5, CATCH_Z[1]), (right, 3.6))
    note(ax, "lip standing up from the bezel,\nwith a V groove for the rib", (IY + LIP_T * 0.45, 0.6), (right, 0.4))
    note(ax, "the display", (MODULE[3] - 0.6, Z_SCREEN_FACE - 2.0), (right, -7.3))
    note(ax, "bezel", (OY - 0.8, Z_FRONT + 2.6), (right, Z_FRONT + 2.6))
    note(ax, "the board", (hy - 9.0, -BOARD_T / 2), (left, 2.2))
    note(ax, "the screen's board", (hy - 9.0, Z_SCREEN_FACE + SCREEN_T / 2), (left, -3.0))
    note(ax, "the bezel stands just clear of the glass", (MODULE[3] - 4.0, Z_GLASS - GLASS_GAP / 2), (left, Z_FRONT - 1.5))
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "case_joint.png"))
    plt.close(fig)
    print("  case_joint.png")


def section_y(m, y0):
    """The outline of a solid where the plane y = y0 cuts it, as loops of (x, z) points."""
    turned = m.transform([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, y0]])
    return [np.asarray(loop) for loop in turned.slice(0.0).to_polygons()]


def write_socket_picture(tub, front, asm):
    """case_sockets.png: the socket side as it is seen from outside (a slice through the thin part
    of that wall), and a cut through the Feather's USB opening and the socket under it."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.path import Path
        from matplotlib.patches import PathPatch
    except ImportError:
        return
    fig, axes = plt.subplots(2, 1, figsize=(15, 9.5), dpi=100, gridspec_kw={"height_ratios": [1, 1.25]})

    def draw(ax, loops, colour, z=1):
        verts, codes = [], []
        for loop in loops:
            verts += [(p[0], p[1]) for p in loop] + [(loop[0][0], loop[0][1])]
            codes += [Path.MOVETO] + [Path.LINETO] * (len(loop) - 1) + [Path.CLOSEPOLY]
        if verts:
            ax.add_patch(PathPatch(Path(verts, codes), facecolor=colour, edgecolor="#0d0f12", linewidth=0.6, zorder=z))
    # 1. the wall as it is seen from outside: its shadow, in which only an opening that goes right
    #    through shows as a hole; laid out with the screen side at the bottom
    ax = axes[0]
    wall = box(-OX - 1, -99, -IX + 0.05, 99, -99, 99)

    def shadow(m):
        return [np.asarray(loop) for loop in (m ^ wall).transform([[0, 1, 0, 0], [0, 0, 1, 0], [1, 0, 0, 0]]).project().to_polygons()]
    draw(ax, shadow(tub), "#5f6f8f")
    draw(ax, shadow(front), "#a9b5cb")
    names = (("limit\nswitches", (LIMIT[2] + LIMIT[3]) / 2), ("camera", (CAM[2] + CAM[3]) / 2), ("sensors\n(QT)", (QT[2] + QT[3]) / 2),
             ("infrared", (IR[2] + IR[3]) / 2), ("motor", my), ("USB-C\npower", uy))
    for text, y in names:
        ax.text(y, -5.2, text, ha="center", va="top", fontsize=10)
    ax.text(FEATHER_Y, fz, "the Feather's\nown USB", ha="center", va="center", fontsize=9.5)
    ax.annotate("solid beam between the two openings", xy=(FEATHER_Y + 2.0, (beam_low + f_low) / 2), xytext=(FEATHER_Y + 11.0, Z_BACK_OUT + 2.2), fontsize=10,
                ha="left", va="center", color="#111", arrowprops=dict(arrowstyle="-", color="#eee", linewidth=0.9))
    ax.set_xlim(-OY - 1, OY + 1); ax.set_ylim(-9.5, Z_BACK_OUT + 4); ax.set_aspect("equal")
    ax.invert_xaxis()                                           # as seen from outside, in use: USB-C power to the left of this strip is the top
    ax.set_title("The socket side, seen from outside. In use this edge is on your left, with the left end of this picture uppermost.",
                 fontsize=11, loc="left")
    # 2. a cut through the Feather's USB opening
    ax = axes[1]
    for m, colour, z in ((tub, "#5f6f8f", 1), (front, "#a9b5cb", 1), (asm["carrier"], "#2f7d52", 2), (asm["parts"], "#55585f", 2),
                         (asm["feather"], "#3b3f47", 2), (asm["screen_board"], "#3a3d45", 2), (asm["module"], "#15171c", 2)):
        draw(ax, section_y(m, FEATHER_Y), colour, z)
    ax.set_xlim(-OX - 11, -OX + 17); ax.set_ylim(Z_FRONT - 1, Z_BACK_OUT + 1); ax.set_aspect("equal")

    def note(text, at, to):
        ax.annotate(text, xy=at, xytext=to, fontsize=10.5, ha="right", va="center",
                    arrowprops=dict(arrowstyle="-", color="#111", linewidth=0.8, shrinkA=2, shrinkB=1))
    left = -OX - 1.0
    note("opening for the Feather's USB plug", (-OX + 1.0, fz), (left, fz))
    note(f"solid beam, {f_low - beam_low:.1f} mm tall", (-OX + 1.6, (beam_low + f_low) / 2), (left, (beam_low + f_low) / 2))
    note("opening for the QT plug", (-OX + 2.2, 1.6), (left, 1.6))
    note("bezel", (-OX + 1.5, Z_FRONT + 4), (left, Z_FRONT + 4))
    note("back shell", (-OX + 1.5, Z_BACK_OUT - 1.5), (left, Z_BACK_OUT - 1.5))
    ax.text(-OX + 16.5, Z_FEATHER + 0.8, "the Feather", fontsize=10, ha="right", va="center", color="#ddd")
    ax.text(-OX + 16.5, -BOARD_T / 2, "the board", fontsize=10, ha="right", va="center", color="#eee")
    ax.set_title("A cut through the Feather's USB opening and the QT socket under it", fontsize=11, loc="left")
    for ax in axes:
        ax.set_xticks([]); ax.set_yticks([])
        for side in ("top", "right", "left", "bottom"):
            ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "case_sockets.png"))
    plt.close(fig)
    print("  case_sockets.png")


def view_data(tub, front, asm):
    """This case and what it is built round, as case_view.html wants them."""
    def pack(m, colour, name, group, finish=0):
        # each corner once, then three corner numbers a triangle, squeezed with gzip: a quarter of
        # the size of writing every triangle out in full
        mesh = right_handed(m).to_mesh()
        v = np.asarray(mesh.vert_properties, dtype=np.float32)[:, :3]
        t = np.asarray(mesh.tri_verts, dtype=np.uint32)
        blob = gzip.compress(np.ascontiguousarray(v).tobytes() + np.ascontiguousarray(t).tobytes(), 9, mtime=0)
        return {"name": name, "group": group, "colour": colour, "finish": finish, "nv": len(v), "nt": len(t),
                "data": base64.b64encode(blob).decode()}
    pieces = [pack(tub, 0x3b4252, "Back shell", "back"), pack(front, 0x4c566a, "Bezel", "bezel"),
              pack(asm["carrier"], 0x1f5a3a, "Board", "board"), pack(asm["parts"], 0x26262a, "Parts on the board", "board"),
              pack(asm["feather"], 0x15181d, "Feather", "board"),
              pack(asm["screen_board"], 0x101013, "Screen's board", "board"), pack(asm["module"], 0x0c0d10, "Display", "board", 1),
              pack(asm["picture"], 0x24324a, "Picture area", "board", 1),
              pack(asm["screws"], 0xb4b8bf, "Screws", "board", 2), pack(asm["rings"], 0xd9d3bf, "Spacer rings", "board")]
    return {"socket": SOCKET_H, "label": f"{'Low' if SOCKET_H < 6.5 else 'Normal'} sockets, {SOCKET_H:g} mm",
            "pieces": pieces, "size": [round(2 * OX, 2), round(2 * OY, 2), round(Z_BACK_OUT - Z_FRONT, 2)], "z": [Z_FRONT, Z_BACK_OUT]}


OTHER_SOCKET_H = 5.0 if SOCKET_H > 6.5 else 8.5     # the height to compare with: ordinary sockets are 8.5 mm, low ones 5


def write_view(tub, front, asm):
    this = view_data(tub, front, asm)
    # The same case on the other sockets, built by this script run again; only to look at.
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "other.json")
        env = dict(os.environ, CASE_SOCKET_H=str(OTHER_SOCKET_H), CASE_VARIANT_OUT=out)
        done = subprocess.run([sys.executable, os.path.abspath(__file__)], env=env, capture_output=True, text=True)
        if done.returncode != 0 or not os.path.exists(out):
            sys.exit("the case on the other sockets could not be built:\n" + done.stdout + done.stderr)
        other = json.load(open(out))
    for mine, theirs in zip(this["pieces"], other["pieces"]):
        if mine["data"] == theirs["data"]:              # the same solid either way: kept once
            theirs.clear()
            theirs["same"] = True
    info = {"variants": sorted([this, other], key=lambda v: v["socket"]), "built": SOCKET_H}
    page = open(os.path.join(HERE, "case_page.html")).read()
    three = open(os.path.join(HERE, "..", "carrier", "vendor", "three.min.js")).read()
    page = page.replace("/*__THREE_GZ__*/", base64.b64encode(gzip.compress(three.encode(), 9, mtime=0)).decode()).replace("/*__DATA__*/", json.dumps(info, separators=(",", ":")))
    with open(os.path.join(HERE, "case_view.html"), "w") as f:
        f.write(page)
    print(f"  case_view.html: {os.path.getsize(os.path.join(HERE, 'case_view.html')) // 1024} KB "
          f"(with the same case on {OTHER_SOCKET_H:g} mm sockets to compare: {other['size'][2]:.1f} mm deep against {this['size'][2]:.1f})")


if __name__ == "__main__":
    main()
