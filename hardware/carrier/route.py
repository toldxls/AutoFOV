"""Route the AutoFOV all-in-one board on four layers.

Run after make_board.py, with KiCad's own Python:

    python3 route.py            reads carrier.kicad_pcb (parts placed, no tracks),
                                writes it back with planes, tracks and vias

The four layers:
    front       parts and tracks
    inner 1     ground, one unbroken plane
    inner 2     3.3 V, one unbroken plane
    back        tracks, and ground copper poured into what is left

So ground and 3.3 V are never routed as tracks. A through-hole pin on either
net meets its plane by itself; a surface-mount pad gets a short track to a via.
Everything else is found by a maze router on a 0.1 mm grid over the front and
back layers, one connection at a time, shortest first.

Clearance is held at 0.2 mm everywhere, which is KiCad's default and well
inside what the board house makes. Signal tracks are 0.2 mm wide. Power and
motor tracks are 0.6 mm where there is room, 0.45 mm where there is a little
less, and neck down to 0.3 mm only where they must (between the pins of the
motor driver, for one). They are also kept off vias where possible: a via
costs a power net three times what it costs a signal.

This is an autorouter's result, not a hand layout: it connects everything and
keeps the clearances, and that is all it promises. KiCad's design-rule check
is the judge of whether it did; the converter and the motor driver still want
an engineer's eye on where their currents flow.
"""
import heapq
import json
import math
import os
import sys
import time
from array import array

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD_FILE = os.path.join(HERE, "carrier.kicad_pcb")
OX, OY = 150.0, 100.0
HALF_W, HALF_H = 31.24, 40.64

RES = 0.1                                   # grid pitch, mm
# The grid is centred on the board's centre, so that part positions given in
# tenths of a millimetre land exactly on grid points. That matters at the
# fine-pitch chips, where the free lane out of a pin is only 0.05 mm wide.
IX0, IY0 = int(HALF_W / RES), int(HALF_H / RES)
NX, NY = 2 * IX0 + 1, 2 * IY0 + 1
CLEAR = 0.2                                 # copper to copper, mm
SIG_W, NECK_W, MID_W, WIDE_W = 0.2, 0.3, 0.45, 0.6      # track widths
FAT_W = 1.0                                 # and the supply nets, wherever this much fits
VIA_D, VIA_DRILL = 0.6, 0.3
# The supply changes layer through a larger via: each of its vias carries the whole current by
# itself, and the fourth review counted six of them in series between the socket and the
# reservoir.
BIG_D, BIG_DRILL = 0.8, 0.4
EDGE = 0.5                                  # copper stays this far inside the board edge
HOLE_KEEP = 3.6                             # no copper within this of a corner hole's centre (screw head)
VIA_COST = 40                               # a via costs as much as 4 mm of track
VIA_BACK = 4                                # grid steps a via's centre keeps from the edge of another net's surface pad (0.4 mm)
BACK_COST = 1.15                            # the back is a little dearer, so the front is used first

# Nets that live on a plane, and the nets that carry current.
PLANES = {"GND": pcbnew.In1_Cu, "3V3": pcbnew.In2_Cu}
POWER = {"VBUS", "VBUS_F", "VM", "5V_SW", "VUSB", "SW", "OA1", "OA2", "OB1", "OB2", "BRA", "BRB", "TFT_VIN"}
# Ground pads that carry real current get two vias to the plane, not one.
TWO_VIAS = {("R30", "GND"), ("R31", "GND"), ("C35", "GND"), ("C23", "GND"), ("C26", "GND"), ("C27", "GND"),
            ("D22", "GND"), ("C24", "GND"), ("C37", "GND"), ("C38", "GND")}
# The nets that carry the whole supply current. They are widened to 1 mm
# wherever that fits (the independent review found them necked to 0.3 mm).
HEAVY = {"VBUS", "VBUS_F", "VM", "5V_SW", "VUSB"}
# (The motor's four wires were given the larger via too, and two of them could then no longer
# get out from under the driver chip in sixteen attempts; they keep the ordinary one.)
BIG_VIA = set(HEAVY)

# Parts whose pins are too close together for a via to be dropped beside any
# one of them without thought for its neighbours.
FINE_PITCH = {"U20", "U21", "U22", "J20"}
# Connections laid by rule before anything else, on the front, straight from
# pad to pad: (part, pad, part, pad, track width).
#   * The driver's logic-supply pin to its own capacitor, which then gets the
#     via to the 3.3 V plane. Left to the end, the pin is walled in.
#   * The driver's own 5 V capacitor: its ground end to the grounded pin
#     beside it and so to the ground pad, with no via in the way (datasheet,
#     section 21.3).
#   * The 5 V converter's input loop (TI's layout rules, its datasheet section
#     12.1): the supply pin to the small capacitor and on to the large one,
#     and the ground pin to the small capacitor's ground pad, which gets the
#     vias. This is the loop that carries the switching edges.
PRELINKS = (
    ("U22", "15", "C36", "1", SIG_W),
    ("U22", "8", "C32", "1", NECK_W),
    # The driver's two supply pins, each to its own small capacitor and that
    # to its own 10 uF, all on the front and short: left to itself the router
    # reached one pin through two vias and left both 10 uF parts further from
    # the pins, by track, than the reservoir can (the fourth review).
    ("C34", "1", "U22", "28", NECK_W),
    ("C33", "1", "U22", "22", NECK_W),
    ("C37", "1", "C34", "1", WIDE_W),
    ("C38", "1", "C33", "1", WIDE_W),
    ("C32", "2", "U22", "9", NECK_W),
    ("U21", "3", "C24", "1", NECK_W),
    ("C24", "1", "C23", "1", WIDE_W),
    ("U21", "4", "C24", "2", NECK_W),
    # The gate of the transistor that switches the motor on, with its
    # pull-down, its capacitor and the solder link: four pads in a column
    # beside the driver, walled in if they wait their turn.
    ("Q21", "1", "R35", "1", SIG_W),
    ("R35", "1", "C42", "1", SIG_W),
    ("C42", "1", "JP3", "2", SIG_W),
    # The soft-start transistor's gate to its resistor, before the wide
    # supply run from the fuse goes past both.
    ("Q20", "1", "R22", "2", SIG_W),
)
# Supply runs laid whole, as wide as will fit, straight after the little
# local nets and before anything else: (part, pad, part, pad). The motor
# supply goes from the soft-start transistor to the 100 uF can beside the
# driver first; left to grow pad by pad, it reached the can last, by way of
# a 0.3 mm track under the fuse and the back of the driver.
TRUNKS = [("Q20", "3", "C35", "1"), ("F1", "2", "Q20", "2")]
# A board laid out differently can name its own supply runs in hints.json,
# beside its make_board.py.
if os.path.exists(os.path.join(HERE, "hints.json")):
    TRUNKS = [tuple(t) for t in json.load(open(os.path.join(HERE, "hints.json"))).get("trunks", TRUNKS)]
# Chip pins that only sense a supply net. They are joined to it last, as
# stubs, so that the supply current is not routed through them (the review
# found the whole input current passing under the power-delivery chip).
LAST_PADS = {("U20", "1"), ("U20", "8")}

# Each inflation distance has its own pair of grids (front, back): a cell is
# free for a track of that kind if no other net's copper is within that
# distance of the cell's centre.
D_SIG = CLEAR + SIG_W / 2
D_NECK = CLEAR + NECK_W / 2
D_MID = CLEAR + MID_W / 2
D_WIDE = CLEAR + WIDE_W / 2               # also the distance a via's centre needs: its pad is as wide as a wide track
D_FAT = CLEAR + FAT_W / 2
D_BIG = CLEAR + BIG_D / 2                 # what a large via's centre needs
DISTS = (D_SIG, D_NECK, D_MID, D_WIDE, D_BIG, D_FAT)
D_FOR = {SIG_W: D_SIG, NECK_W: D_NECK, MID_W: D_MID, WIDE_W: D_WIDE, FAT_W: D_FAT}
F, B = 0, 1
LAYER = {F: pcbnew.F_Cu, B: pcbnew.B_Cu}

board = pcbnew.LoadBoard(BOARD_FILE)
if board.GetTracks():
    sys.exit("carrier.kicad_pcb already has tracks; run make_board.py first")
board.SetCopperLayerCount(4)
M = pcbnew.ToMM


def mm(v):
    return pcbnew.FromMM(float(v))


def cx(x):
    return min(NX - 1, max(0, int(round(x / RES)) + IX0))


def cy(y):
    return min(NY - 1, max(0, int(round(y / RES)) + IY0))


def wx(ix):
    return (ix - IX0) * RES


def wy(iy):
    return (iy - IY0) * RES


# net name <-> small integer, for the grids
net_id, net_name = {}, {}
for name in board.GetNetsByName().keys():
    name = str(name)
    if name:
        net_id[name] = len(net_id) + 1
        net_name[net_id[name]] = name
BLOCK = -1
NOBODY = 10000          # copper on no net (the screen's unused pins): in everybody's way

grids = {(d, l): array("h", bytes(2 * NX * NY)) for d in DISTS for l in (F, B)}
no_via = bytearray(NX * NY)         # cells inside a surface-mount pad: no via there
pad_near = [0] * (NX * NY)          # which net's surface pad a cell is close to (NOBODY: more than one net's)


def mark_rect(layer, x1, y1, x2, y2, owner):
    """Copper of net 'owner' covers this rectangle on this layer."""
    for d in DISTS:
        g = grids[(d, layer)]
        # cells whose centre is strictly nearer than d to the rectangle
        ix1 = max(0, int(math.floor((x1 - d) / RES + 1e-6)) + 1 + IX0)
        ix2 = min(NX - 1, int(math.ceil((x2 + d) / RES - 1e-6)) - 1 + IX0)
        iy1 = max(0, int(math.floor((y1 - d) / RES + 1e-6)) + 1 + IY0)
        iy2 = min(NY - 1, int(math.ceil((y2 + d) / RES - 1e-6)) - 1 + IY0)
        for iy in range(iy1, iy2 + 1):
            base = iy * NX
            for i in range(base + ix1, base + ix2 + 1):
                v = g[i]
                if v == 0:
                    g[i] = owner
                elif v != owner:
                    g[i] = BLOCK


def block_rect(x1, y1, x2, y2):
    for layer in (F, B):
        mark_rect(layer, x1, y1, x2, y2, NOBODY)


# ---------------------------------------------------------------- what is already on the board
pads = []           # dicts: ref, number, net, layers, bbox, centre
where = {}          # part -> (x, y) of its origin
for fp in board.GetFootprints():
    ref = fp.GetReference()
    where[ref] = (M(fp.GetPosition().x) - OX, M(fp.GetPosition().y) - OY)
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        x1, y1, x2, y2 = M(bb.GetLeft()) - OX, M(bb.GetTop()) - OY, M(bb.GetRight()) - OX, M(bb.GetBottom()) - OY
        through = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
        copper = p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu)
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            # a bare hole: keep copper 0.3 mm from its wall
            hx, hy = M(p.GetPosition().x) - OX, M(p.GetPosition().y) - OY
            r = max(M(p.GetDrillSize().x), M(p.GetDrillSize().y)) / 2 + 0.1
            if ref.startswith("H"):
                r = HOLE_KEEP - CLEAR
            block_rect(hx - r, hy - r, hx + r, hy + r)
            continue
        if not copper:
            continue                    # a solder-paste opening
        name = p.GetNetname()
        owner = net_id.get(name, NOBODY)
        layers = (F, B) if through else ((F,) if p.IsOnLayer(pcbnew.F_Cu) else (B,))
        for layer in layers:
            mark_rect(layer, x1, y1, x2, y2, owner)
        if not through:
            # No via inside a surface pad, nor with its centre under 0.3 mm
            # from one, even a pad of its own net: nearer than that and the
            # pad's opening in the solder mask reaches the via's hole.
            for iy in range(max(0, cy(y1) - 2), min(NY - 1, cy(y2) + 2) + 1):
                for ix in range(max(0, cx(x1) - 2), min(NX - 1, cx(x2) + 2) + 1):
                    no_via[iy * NX + ix] = 1
            # And no via within 0.4 mm of a surface pad of ANOTHER net: its
            # hole would be 0.25 mm or less from that pad's solder, close
            # enough to draw it away (the third review found 93 vias within
            # 0.1 mm of a foreign pad). A net's own pads are let off: the
            # fine-pitch parts cannot be reached otherwise.
            for iy in range(max(0, cy(y1) - VIA_BACK), min(NY - 1, cy(y2) + VIA_BACK) + 1):
                for ix in range(max(0, cx(x1) - VIA_BACK), min(NX - 1, cx(x2) + VIA_BACK) + 1):
                    j = iy * NX + ix
                    pad_near[j] = owner if pad_near[j] in (0, owner) else NOBODY
        pads.append({"ref": ref, "num": p.GetNumber(), "net": name, "layers": layers, "bbox": (x1, y1, x2, y2),
                     "c": (M(p.GetPosition().x) - OX, M(p.GetPosition().y) - OY), "through": through})

# No supply track runs through under the power-delivery chip, between its two
# rows of pins. Left free, that gap is the shortest way from the USB-C socket
# to the fuse, and the whole supply current went through it on a 0.3 mm track
# (found by the review). Kept out, the supply goes round the chip at full
# width and the chip's two supply pins hang off it as stubs. The chip's own
# small signals may still pass under it; shutting them out too left them no
# way round on a tighter layout.
KEPT_FROM_UNDER = {"VBUS", "VBUS_F", "VM"}
under_chip = bytearray(NX * NY)
for fp in board.GetFootprints():
    if fp.GetReference() == "U20":
        ux, uy = M(fp.GetPosition().x) - OX, M(fp.GetPosition().y) - OY
        inner = [abs(M(p.GetPosition().x) - OX - ux) - max(M(p.GetSize().x), M(p.GetSize().y)) / 2
                 for p in fp.Pads() if p.GetNumber() not in ("11", "")]
        half = min(v for v in inner if v > 0.5) - 0.2          # just inside the pins' inner ends
        for iy in range(cy(uy - 2.45), cy(uy + 2.45) + 1):
            for ix in range(cx(ux - half), cx(ux + half) + 1):
                under_chip[iy * NX + ix] = 1

# Nor does one run on the front under the USB-C socket's metal shell, from
# the board's edge to just short of its row of small pads: only solder mask
# would stand between 15 V, ahead of the fuse, and the grounded shell, which
# is where the router first put it (found by the third review). The socket's
# small signals may still pass there, as most boards let them.
small = [p for p in pads if p["ref"] == "J20" and not p["through"]]
legs = [p for p in pads if p["ref"] == "J20" and p["through"]]
if small and legs:
    row_x = min(p["bbox"][0] for p in small)
    for iy in range(cy(min(p["bbox"][1] for p in legs)), cy(max(p["bbox"][3] for p in legs)) + 1):
        for ix in range(0, cx(row_x - 0.3) + 1):
            under_chip[iy * NX + ix] = 1

# Nothing runs on the front under the 5 V converter chip, between its two rows of pins. The
# router once took the Feather's 5 V feed through there, a quarter of a millimetre from the
# chip's 15 V pin on one side and its switching pin on the other, where one solder bridge would
# have put either straight on to the Feather (found by the fourth review).
chip = [p for p in pads if p["ref"] == "U21"]
if chip:
    mid = sum(p["c"][0] for p in chip) / len(chip)
    mark_rect(F, mid - 0.05, min(p["bbox"][1] for p in chip), mid + 0.05, max(p["bbox"][3] for p in chip), NOBODY)

# Nor does anything run on the front between the two pads of the converter's feedback resistors
# or of its coil: the router took the Feather's 5 V feed between the pads of R27, a fifth of a
# millimetre from the feedback node (found by the fifth review).
# The same for the three resistors that stand in a line to protect it (the driver's fault line,
# the screen's reset, the charger's "agreed" line), and no via there either: the router put a via
# between the pads of R57, where a solder bridge would have shorted the resistor out and nothing
# would have shown it (found by the review of revision 2.1-S).
for ref in ("R57", "R58", "R59"):
    two = [p for p in pads if p["ref"] == ref]
    if len(two) == 2:
        x1, y1 = min(p["bbox"][0] for p in two), min(p["bbox"][1] for p in two)
        x2, y2 = max(p["bbox"][2] for p in two), max(p["bbox"][3] for p in two)
        for iy in range(max(0, cy(y1) - 2), min(NY - 1, cy(y2) + 2) + 1):
            for ix in range(max(0, cx(x1) - 2), min(NX - 1, cx(x2) + 2) + 1):
                no_via[iy * NX + ix] = 1
# The 2.5 mm camera jack (J8). Nothing runs on the front under the middle of its body, to within
# 0.3 mm of its side pads' inner ends, from the board's edge back to its tail pad: only the short
# rivet stubs of its own pads, which are laid by rule below. (A track may still run under the
# body's outer edge, in line with the side pads; the one that does is the ring's own.) A jack's contacts can have metal on the underside of the
# body, with only solder mask between it and whatever copper is beneath; on the jack first chosen
# the router had run the camera's common under the foot of another contact, where one scratch in
# the mask would have joined the two (found by the check of revision 2.2-S). The two pads at the
# mouth, which are one net, are joined on the back of the board instead.
cam = [p for p in pads if p["ref"] == "J8" and p["num"] and not p["through"]]
if cam:
    axis = where["J8"][1]                               # the jack lies along x
    side = [p for p in cam if abs(p["c"][1] - axis) > 0.1]
    tail = [p for p in cam if abs(p["c"][1] - axis) <= 0.1]
    if not side or any(abs(p["c"][1] - axis) < 2.0 for p in side):
        sys.exit("route.py: the camera jack is not lying along x with pads each side of its centre line; its keep-out rule needs looking at")
    reach = min(min(abs(p["bbox"][1] - axis), abs(p["bbox"][3] - axis)) for p in side) - 0.3     # to 0.3 mm short of the pads' inner ends
    x_back = min(p["bbox"][0] for p in tail) - 0.3 if tail else max(p["bbox"][2] for p in side) + 1.0
    mark_rect(F, min(p["bbox"][0] for p in side) - 2.5, axis - reach, x_back, axis + reach, NOBODY)
# The expander's spare lines are on pads meant to have wires soldered to them by hand. No other
# net's copper comes within a millimetre of one on the front: the router ran a motor-supply track
# 0.2 mm from the first, where a blob of solder would have put 15 V on a 5 V pin (the same review).
for p in pads:
    if p["ref"] in ("TP5", "TP6", "TP7", "TP8", "TP9"):
        x1, y1, x2, y2 = p["bbox"]
        mark_rect(F, x1 - 0.8, y1 - 0.8, x2 + 0.8, y2 + 0.8, net_id.get(p["net"], NOBODY))
for ref in ("R26", "R27", "L1", "R57", "R58", "R59"):
    two = [p for p in pads if p["ref"] == ref]
    if len(two) == 2:
        (ax1, ay1, ax2, ay2), (bx1, by1, bx2, by2) = two[0]["bbox"], two[1]["bbox"]
        if abs(two[0]["c"][0] - two[1]["c"][0]) > abs(two[0]["c"][1] - two[1]["c"][1]):      # side by side
            mid = (two[0]["c"][0] + two[1]["c"][0]) / 2
            mark_rect(F, mid - 0.05, min(ay1, by1), mid + 0.05, max(ay2, by2), NOBODY)
        else:
            mid = (two[0]["c"][1] + two[1]["c"][1]) / 2
            mark_rect(F, min(ax1, bx1), mid - 0.05, max(ax2, bx2), mid + 0.05, NOBODY)

# The supply does not pass between the Feather's socket pins, on either side of the board: a
# quarter of a millimetre is all there is between 15 V and a pin of the processor there. (It once
# did, to reach a resistor that has since been moved; this keeps it from happening again.)
between_pins = bytearray(NX * NY)
for ref in ("J10", "J11"):
    row = [p for p in pads if p["ref"] == ref]
    if row:
        for iy in range(cy(min(p["bbox"][1] for p in row)), cy(max(p["bbox"][3] for p in row)) + 1):
            for ix in range(cx(min(p["bbox"][0] for p in row)), cx(max(p["bbox"][2] for p in row)) + 1):
                between_pins[iy * NX + ix] = 1

# KiCad hands the parts over in no particular order. Sort them, so that the
# same placement always routes the same way.
pads.sort(key=lambda p: (p["ref"], p["num"], p["c"]))

# the board's edge, and the strip under the Feather's antenna (make_board.py's rule area)
block_rect(-HALF_W - 1, -HALF_H - 1, -HALF_W + EDGE - CLEAR, HALF_H + 1)
block_rect(HALF_W - EDGE + CLEAR, -HALF_H - 1, HALF_W + 1, HALF_H + 1)
block_rect(-HALF_W - 1, -HALF_H - 1, HALF_W + 1, -HALF_H + EDGE - CLEAR)
block_rect(-HALF_W - 1, HALF_H - EDGE + CLEAR, HALF_W + 1, HALF_H + 1)
# Slots cut into the board's edge (make_board.py writes them down): no copper
# in them or within the same distance of them as of any other edge.
if os.path.exists(os.path.join(HERE, "notches.json")):
    for x1, y1, x2, y2 in json.load(open(os.path.join(HERE, "notches.json"))):
        block_rect(x1 - EDGE + CLEAR, y1 - EDGE + CLEAR, x2 + EDGE - CLEAR, y2 + EDGE - CLEAR)
antenna = None
for z in board.Zones():
    if z.GetIsRuleArea():
        bb = z.GetBoundingBox()
        antenna = (M(bb.GetLeft()) - OX, M(bb.GetTop()) - OY, M(bb.GetRight()) - OX, M(bb.GetBottom()) - OY)
        block_rect(antenna[0] + CLEAR, antenna[1] + CLEAR, antenna[2] - CLEAR, antenna[3] - CLEAR)
        layers = z.GetLayerSet()
        layers.AddLayer(pcbnew.In1_Cu)
        layers.AddLayer(pcbnew.In2_Cu)
        z.SetLayerSet(layers)           # the planes stay out from under the antenna too


def core_cells(pad, layer):
    """Grid cells well inside a pad: where a track may start or end."""
    x1, y1, x2, y2 = pad["bbox"]
    sx, sy = (x2 - x1) * 0.25, (y2 - y1) * 0.25
    ix1, ix2 = cx(x1 + sx), cx(x2 - sx)
    iy1, iy2 = cy(y1 + sy), cy(y2 - sy)
    if ix1 > ix2:
        ix1 = ix2 = cx(pad["c"][0])
    if iy1 > iy2:
        iy1 = iy2 = cy(pad["c"][1])
    return [(layer, iy * NX + ix) for iy in range(iy1, iy2 + 1) for ix in range(ix1, ix2 + 1)]


# Everything above is the bare board. Each attempt at routing starts from a
# copy of it.
base_grids = {k: array("h", v) for k, v in grids.items()}
tracks = []         # (net, layer, x1, y1, x2, y2, width)
vias = []           # (net, x, y)
connected = {}      # net -> set of (layer, cell) known to be joined together
power_paths = []    # (net, path) for the nets that are widened at the end
clusters = {}       # net -> the separate pieces of it laid by rule, each a set of (layer, cell)


def laid_by_rule(name, cells):
    """Record a piece of a net laid by rule, merged with any piece it touches."""
    cells = set(cells)
    pieces = clusters.setdefault(name, [])
    for piece in [q for q in pieces if q & cells]:
        cells |= piece
        pieces.remove(piece)
    pieces.append(cells)
near_via = bytearray(NX * NY)       # cells too close to a via for another via


VIA_APART = 9       # grid steps between the centres of any two vias, whatever their nets (0.9 mm)


def add_via(name, ix, iy):
    x, y = wx(ix), wy(iy)
    vias.append((name, x, y))
    big = name in BIG_VIA
    r = (BIG_D if big else VIA_D) / 2
    for layer in (F, B):
        mark_rect(layer, x - r, y - r, x + r, y + r, net_id[name])
    # Two vias of the same net do not need clearance from each other, but
    # their drilled holes still need board between them. A large via keeps
    # the next one a step further off.
    apart = VIA_APART + (2 if big else 0)
    for jy in range(max(0, iy - apart + 1), min(NY - 1, iy + apart - 1) + 1):
        for jx in range(max(0, ix - apart + 1), min(NX - 1, ix + apart - 1) + 1):
            near_via[jy * NX + jx] = 1


def ok(g, i, me):
    v = g[i]
    return v == 0 or v == me


STEPS = ((1, 0, 10), (-1, 0, 10), (0, 1, 10), (0, -1, 10), (1, 1, 14), (1, -1, 14), (-1, 1, 14), (-1, -1, 14))


def search(name, sources, aim, d, box=None, layers=(F, B), allow_via=True, goal_fn=None, limit=400000, via_cost=VIA_COST):
    """Cheapest path for net 'name' from any source cell to a cell goal_fn
    accepts, over cells free at inflation distance d. aim is a cell to steer
    toward, or None. Returns the list of (layer, cell), or None."""
    me = net_id[name]
    gT = {l: grids[(d, l)] for l in (F, B)}
    gV = {l: grids[(D_BIG if name in BIG_VIA else D_WIDE, l)] for l in (F, B)}
    kept_out = under_chip if name in KEPT_FROM_UNDER else None
    kept_rows = between_pins if name in KEPT_FROM_UNDER else None
    if box is None:
        box = (0, 0, NX - 1, NY - 1)
    bx1, by1, bx2, by2 = box
    best, came, heap = {}, {}, []
    tx = ty = None
    if aim is not None:
        tx, ty = aim % NX, aim // NX
    for s in sources:
        if s[0] in layers and ok(gT[s[0]], s[1], me):
            best[s] = 0
            heapq.heappush(heap, (0, 0, s))
    done = 0
    while heap:
        _, cost, node = heapq.heappop(heap)
        if cost > best.get(node, 1 << 60):
            continue
        if goal_fn(node):
            path = [node]
            while node in came:
                node = came[node]
                path.append(node)
            return path[::-1]
        done += 1
        if done > limit:
            return None
        layer, i = node
        ix, iy = i % NX, i // NX
        g = gT[layer]
        scale = BACK_COST if layer == B else 1.0
        for dx, dy, step in STEPS:
            jx, jy = ix + dx, iy + dy
            if jx < bx1 or jx > bx2 or jy < by1 or jy > by2:
                continue
            j = jy * NX + jx
            if not ok(g, j, me):
                continue
            if kept_out is not None and layer == F and kept_out[j]:
                continue
            if kept_rows is not None and kept_rows[j]:
                continue
            if dx and dy and not (ok(g, iy * NX + jx, me) and ok(g, jy * NX + ix, me)):
                continue                # no cutting a corner past something
            nxt = (layer, j)
            c = cost + step * scale
            if c < best.get(nxt, 1 << 60):
                best[nxt] = c
                came[nxt] = node
                h = 0 if tx is None else 10 * max(abs(jx - tx), abs(jy - ty))
                heapq.heappush(heap, (c + h * 0.9, c, nxt))
        if (allow_via and len(layers) == 2 and not no_via[i] and not near_via[i] and pad_near[i] in (0, me)
                and ok(gV[F], i, me) and ok(gV[B], i, me)):
            other = (B if layer == F else F, i)
            # Not within reach of a via this same path has only just made: a path that hops to
            # the other side and straight back would put two holes almost on top of each other,
            # and near_via cannot see the first one until the path is laid.
            k, hopped = node, False
            for _ in range(VIA_APART + 6):
                prev = came.get(k)
                if prev is None:
                    break
                if prev[0] != k[0]:
                    hopped = max(abs(prev[1] % NX - ix), abs(prev[1] // NX - iy)) < VIA_APART + 2
                    break
                k = prev
            if not hopped and ok(gT[other[0]], i, me):
                c = cost + via_cost * 10
                if c < best.get(other, 1 << 60):
                    best[other] = c
                    came[other] = node
                    h = 0 if tx is None else 10 * max(abs(ix - tx), abs(iy - ty))
                    heapq.heappush(heap, (c + h * 0.9, c, other))
    return None


def emit(name, cells):
    """Tracks for a run of (layer, ix, iy, width) cells; consecutive steps in
    one direction, on one layer and at one width, become one track."""
    segs = []                            # [layer, width, direction, start, end]
    for a, b in zip(cells, cells[1:]):
        if a[0] != b[0]:
            continue
        w = min(a[3], b[3])
        step = (b[1] - a[1], b[2] - a[2])
        if segs and segs[-1][0] == a[0] and segs[-1][1] == w and segs[-1][2] == step and segs[-1][4] == (a[1], a[2]):
            segs[-1][4] = (b[1], b[2])
        else:
            segs.append([a[0], w, step, (a[1], a[2]), (b[1], b[2])])
    for layer, w, _, start, end in segs:
        tracks.append((name, layer, wx(start[0]), wy(start[1]), wx(end[0]), wy(end[1]), w))


def lay(name, path, width, later=False):
    """Mark a path as copper of the given width and add its vias. Its tracks
    are added now, or, for a power net that will be widened, later."""
    me = net_id[name]
    cells = [(layer, i % NX, i // NX, width) for layer, i in path]
    for a, b in zip(cells, cells[1:]):
        if a[0] != b[0]:
            add_via(name, a[1], a[2])
    for layer, ix, iy, w in cells:
        x, y = wx(ix), wy(iy)
        mark_rect(layer, x - w / 2, y - w / 2, x + w / 2, y + w / 2, me)
    if later:
        power_paths.append((name, path))
    else:
        emit(name, cells)
    connected.setdefault(name, set()).update(path)


by_net = {}
for p in pads:
    if p["net"] and p["net"] not in PLANES:
        by_net.setdefault(p["net"], []).append(p)


def span(name):
    xs = [p["c"][0] for p in by_net[name]]
    ys = [p["c"][1] for p in by_net[name]]
    return (max(xs) - min(xs)) + (max(ys) - min(ys))


def route_net(name, failed):
    members = by_net[name]
    if len(members) < 2:
        return
    power = name in POWER
    d = D_NECK if power else D_SIG
    # Start from the pad nearest the middle of the net, then keep joining the
    # nearest pad not yet joined, so the net grows as a tree.
    mx = sum(p["c"][0] for p in members) / len(members)
    my = sum(p["c"][1] for p in members) / len(members)
    last = lambda p: (p["ref"], p["num"]) in LAST_PADS
    todo = sorted(members, key=lambda p: (last(p), (p["c"][0] - mx) ** 2 + (p["c"][1] - my) ** 2))
    S = connected.setdefault(name, set())
    # Pieces of the net already laid by rule are where it starts from. If
    # there are several, they are separate, and are joined to each other first.
    pieces = clusters.get(name, [])
    if pieces:
        S = connected[name] = set(pieces[0])
        for piece in pieces[1:]:
            target = next(iter(S))
            path = search(name, sorted(piece), target[1], d, None, goal_fn=lambda n: n in S,
                          via_cost=VIA_COST * 3 if power else VIA_COST)
            if path is None:
                failed.append((name, "two pieces laid by rule"))
            else:
                lay(name, path, NECK_W if power else SIG_W, later=power)
            S.update(piece)
    joined = [p for p in todo if any(c in S for layer in p["layers"] for c in core_cells(p, layer))]
    if joined:
        todo = [p for p in todo if p not in joined]
    else:
        joined = [todo.pop(0)]
    for p in joined:
        for layer in p["layers"]:
            S.update(core_cells(p, layer))
    while todo:
        todo.sort(key=lambda p: (last(p), min((p["c"][0] - q["c"][0]) ** 2 + (p["c"][1] - q["c"][1]) ** 2 for q in joined)))
        pad = todo.pop(0)
        sources = [c for layer in pad["layers"] for c in core_cells(pad, layer)]
        near = min(joined, key=lambda q: (pad["c"][0] - q["c"][0]) ** 2 + (pad["c"][1] - q["c"][1]) ** 2)
        aim = cy(near["c"][1]) * NX + cx(near["c"][0])
        path = None
        for margin in (6.0, 15.0, None):
            box = None
            if margin is not None:
                x1, x2 = sorted((pad["c"][0], near["c"][0]))
                y1, y2 = sorted((pad["c"][1], near["c"][1]))
                box = (cx(x1 - margin), cy(y1 - margin), cx(x2 + margin), cy(y2 + margin))
            path = search(name, sources, aim, d, box, goal_fn=lambda n: n in S,
                          via_cost=VIA_COST * 3 if power else VIA_COST)
            if path:
                break
        if path is None:
            failed.append((name, f"{pad['ref']}.{pad['num']}"))
            continue
        lay(name, path, NECK_W if power else SIG_W, later=power)
        for layer in pad["layers"]:
            S.update(core_cells(pad, layer))
        joined.append(pad)


def lay_trunks(failed):
    for a_ref, a_num, b_ref, b_num in TRUNKS:
        a = next(p for p in pads if p["ref"] == a_ref and p["num"] == a_num)
        b = next(p for p in pads if p["ref"] == b_ref and p["num"] == b_num)
        name = a["net"]
        S = connected.setdefault(name, set())
        goal = set(core_cells(b, F))
        aim = cy(b["c"][1]) * NX + cx(b["c"][0])
        # The direct way at the narrowest width first, to know how long the
        # run need be. A wider way is taken only if it is not much longer: a
        # 1 mm track that goes right round the board to avoid squeezing
        # between two pins is worse than a short one that squeezes.
        path = search(name, core_cells(a, F), aim, D_NECK, None, goal_fn=lambda n: n in goal)
        if path is None:
            failed.append((name, f"{b_ref}.{b_num} (the supply run from {a_ref})"))
            continue
        width = NECK_W
        for wider in (FAT_W, WIDE_W):
            other = search(name, core_cells(a, F), aim, D_FOR[wider], None, goal_fn=lambda n: n in goal)
            if other and len(other) <= 1.4 * len(path) + 30:
                path, width = other, wider
                break
        # A run that only fits at the narrowest width (it has to pass between
        # two pins somewhere) is widened at the end with the other supply
        # tracks, wherever there is room.
        lay(name, path, width, later=(width == NECK_W))
        S.update(core_cells(a, F))
        S.update(goal)
        laid_by_rule(name, set(path) | set(core_cells(a, F)) | goal)


def plane_stubs(wanted, plane_fail):
    """Join every surface-mount ground and 3.3 V pad that 'wanted' accepts to
    its plane: a short track to a new via, or to copper that already gets
    there. Pads that carry real current get two vias."""
    for name in PLANES:
        me = net_id[name]
        S = connected.setdefault(name, set())
        for p in pads:
            if p["net"] == name and p["through"]:
                for layer in (F, B):
                    S.update(core_cells(p, layer))
        for vn, vx, vy in vias:
            if vn == name:
                S.add((F, cy(vy) * NX + cx(vx)))
                S.add((B, cy(vy) * NX + cx(vx)))
        gV = {l: grids[(D_WIDE, l)] for l in (F, B)}
        for p in pads:
            if p["net"] != name or p["through"] or not wanted(p):
                continue
            layer = p["layers"][0]
            cores = core_cells(p, layer)
            if any(c in S for c in cores):
                continue                        # already joined (the chips' ground pads and pins)
            if (p["ref"], p["num"]) in {(a, n) for a, n, _, _, _ in PRELINKS}:
                continue                        # joined to its neighbour, which has or gets the via
            want = 2 if (p["ref"], name) in TWO_VIAS else 1
            taken = []
            for _ in range(want):
                def here(node, taken=taken):
                    l, i = node
                    if node in S and not taken:
                        return True             # met copper that already reaches the plane
                    if no_via[i] or near_via[i] or pad_near[i] not in (0, me) or not (ok(gV[F], i, me) and ok(gV[B], i, me)):
                        return False
                    ix, iy = i % NX, i // NX
                    return all((ix - tx) ** 2 + (iy - ty) ** 2 >= 100 for tx, ty in taken)
                path = None
                for reach in (4, 9):
                    x1, y1, x2, y2 = p["bbox"]
                    box = (cx(x1 - reach), cy(y1 - reach), cx(x2 + reach), cy(y2 + reach))
                    path = search(name, cores, None, D_NECK, box, layers=(layer,), allow_via=False, goal_fn=here, limit=120000)
                    if path:
                        break
                if path is None:
                    plane_fail.append(f"{p['ref']}.{p['num']} ({name})")
                    break
                end = path[-1]
                if end not in S:
                    add_via(name, end[1] % NX, end[1] // NX)
                    taken.append((end[1] % NX, end[1] // NX))
                    S.add((F, end[1]))
                    S.add((B, end[1]))
                if len(path) > 1:
                    lay(name, path, NECK_W)
            S.update(cores)


def attempt(first_nets):
    """Route the whole board once. first_nets are routed before the rest."""
    global grids, tracks, vias, connected, power_paths, near_via
    grids = {k: array("h", v) for k, v in base_grids.items()}
    tracks, vias, connected, power_paths = [], [], {}, []
    clusters.clear()
    near_via = bytearray(NX * NY)
    failed, plane_fail = [], []

    # 1. Ground pads under the two chips that have one. Nine vias under the
    #    motor driver carry its heat to the ground plane and the back; two
    #    under the power-delivery chip. Each ground pin of the driver is tied
    #    straight inward to that pad, so none of them wanders across its
    #    neighbours' way out.
    grounded = connected.setdefault("GND", set())
    die = next(p for p in pads if p["ref"] == "U22" and p["num"] == "29")
    for dx in (-1.1, 0.0, 1.1):
        for dy in (-1.1, 0.0, 1.1):
            add_via("GND", cx(die["c"][0] + dx), cy(die["c"][1] + dy))
    tab = next(p for p in pads if p["ref"] == "U20" and p["num"] == "11")
    long_y = (tab["bbox"][3] - tab["bbox"][1]) > (tab["bbox"][2] - tab["bbox"][0])
    for off in (-0.9, 0.9):
        add_via("GND", cx(tab["c"][0] + (0 if long_y else off)), cy(tab["c"][1] + (off if long_y else 0)))
    for p in (die, tab):
        grounded.update(core_cells(p, F))
    # A rivet for each soldered pad of the two jacks: a short stub of
    # copper from the pad's inner end, in under the jack's body, with a via
    # at its end. The via carries no signal anywhere; its plated barrel pins
    # the pad's copper to the board, so that a plug levered sideways has more
    # to tear than the glue under a surface pad. The first version put two
    # vias in the pad itself, where they could have drunk the joint's solder.
    for p in pads:
        if p["ref"] in ("J8", "J22") and p["net"] and not p["through"]:
            x1, y1, x2, y2 = p["bbox"]
            inward = 1 if where[p["ref"]][1] > p["c"][1] else -1
            end_y = (y2 if inward > 0 else y1)                  # the pad's end nearest the jack's centre line
            # (0.6 mm on the camera jack: at 0.9 the pair at its mouth would stand 0.2 mm from a locating hole)
            vx, vy = p["c"][0], end_y + inward * (0.6 if p["ref"] == "J8" else 0.9)
            add_via(p["net"], cx(vx), cy(vy))
            steps = 12
            path = [(F, cy(p["c"][1] + (vy - p["c"][1]) * k / steps) * NX + cx(vx)) for k in range(steps + 1)]
            lay(p["net"], path, WIDE_W)
            if p["net"] not in PLANES:
                # a piece of its net like any other laid by rule: two pads of one net each
                # have a stub, and the two still have to be joined to each other
                laid_by_rule(p["net"], set(path) | set(core_cells(p, F)))
    for p in pads:
        if p["ref"] == "U22" and p["net"] == "GND" and p["num"] != "29":
            x, y = p["c"]
            x1, y1, x2, y2 = p["bbox"]
            if (x2 - x1) > (y2 - y1):          # a pin on the left or right side: go inward along x
                end = (x + math.copysign(1.0, die["c"][0] - x), y)
            else:
                end = (x, y + math.copysign(1.0, die["c"][1] - y))
            path = []
            steps = 10
            for k in range(steps + 1):
                px, py = x + (end[0] - x) * k / steps, y + (end[1] - y) * k / steps
                path.append((F, cy(py) * NX + cx(px)))
            lay("GND", path, SIG_W)
            grounded.update(core_cells(p, F))

    # 1b. The connections laid by rule (see PRELINKS).
    for a_ref, a_num, b_ref, b_num, width in PRELINKS:
        a = next(p for p in pads if p["ref"] == a_ref and p["num"] == a_num)
        b = next(p for p in pads if p["ref"] == b_ref and p["num"] == b_num)
        name = a["net"]
        S = connected.setdefault(name, set())
        goal = set(core_cells(b, F))
        b_was_joined = any(c in S for c in goal)
        aim = cy(b["c"][1]) * NX + cx(b["c"][0])
        path = None
        for width in dict.fromkeys((width, SIG_W)):        # as wide as asked, or failing that the narrowest
            path = search(name, core_cells(a, F), aim, D_FOR[width], None, layers=(F,), allow_via=False,
                          goal_fn=lambda n: n in goal, limit=60000)
            if path:
                break
        if path is None:
            plane_fail.append(f"{a_ref}.{a_num} to {b_ref}.{b_num}")
            continue
        lay(name, path, width)
        if name in PLANES and not b_was_joined:
            S.difference_update(path)           # joined to each other, not yet to the plane
        elif name not in PLANES:
            S.update(core_cells(a, F))
            S.update(goal)
            laid_by_rule(name, set(path) | set(core_cells(a, F)) | goal)

    # 1c. Ground and 3.3 V pads of everything but the fine-pitch parts: a
    #     short track to a via into the plane, placed while there is still
    #     room right beside each pad.
    plane_stubs(lambda p: p["ref"] not in FINE_PITCH, plane_fail)

    # 2. Every net that is not a plane. First the little local ones, a chip
    #    pin to the capacitor or resistor beside it: they have exactly one way
    #    to go, and a longer track laid first would wall them in. Then the
    #    nets that failed last time, then the power and motor nets, then the
    #    signals, shortest first within each.
    by_span = lambda n: (span(n), n)
    local = sorted((n for n in by_net if span(n) < 6.0), key=by_span)
    rest = sorted((n for n in by_net if n in POWER), key=by_span) + sorted((n for n in by_net if n not in POWER), key=by_span)
    order = list(local)
    order += [n for n in first_nets if n in by_net and n not in order]
    order += [n for n in rest if n not in order]
    trunks_laid = False
    for name in order:
        if not trunks_laid and name not in local:
            lay_trunks(failed)
            trunks_laid = True
        route_net(name, failed)

    # 3. The plane pins of the fine-pitch parts, left until now because a via
    #    can go in many places and a track between fine-pitch pins cannot.
    plane_stubs(lambda p: p["ref"] in FINE_PITCH, plane_fail)

    # 4. Widen the power and motor tracks: 0.6 mm wherever that now fits,
    #    0.45 mm where only that does, one net after another so that each sees
    #    the ones widened before it. The supply nets go first and take 1 mm
    #    where they can.
    power_paths.sort(key=lambda item: item[0] not in HEAVY)
    for name, path in power_paths:
        me = net_id[name]
        cells = []
        for layer, i in path:
            w = NECK_W
            if name in HEAVY and ok(grids[(D_FAT, layer)], i, me):
                w = FAT_W
            elif ok(grids[(D_WIDE, layer)], i, me):
                w = WIDE_W
            elif ok(grids[(D_MID, layer)], i, me):
                w = MID_W
            cells.append((layer, i % NX, i // NX, w))
        emit(name, cells)
        for layer, ix, iy, w in cells:
            if w != NECK_W:
                x, y = wx(ix), wy(iy)
                mark_rect(layer, x - w / 2, y - w / 2, x + w / 2, y + w / 2, me)
    return failed, plane_fail


# Up to sixteen attempts. A net that could not be finished is routed earlier next
# time, straight after the little local nets; the attempt that left the fewest
# connections unmade is the one that is kept.
t0 = time.time()
first, best = [], None
for round_no in range(1, 17):
    failed, plane_fail = attempt(first)
    score = len(failed) + len(plane_fail)
    print(f"attempt {round_no}: {len(failed)} connections and {len(plane_fail)} plane connections not made"
          + (f" ({', '.join(sorted({n for n, _ in failed}))})" if failed else ""), flush=True)
    if best is None or score < best[0]:
        best = (score, list(tracks), list(vias), list(failed), list(plane_fail))
    if score == 0:
        break
    stuck = []
    for n, _ in failed:
        if n not in stuck:
            stuck.append(n)
    new_first = stuck + [n for n in first if n not in stuck]
    if new_first == first:
        break
    first = new_first
_, tracks, vias, failed, plane_fail = best
print(f"routing took {time.time() - t0:.0f} s")

# ---------------------------------------------------------------- write it all into the board
nets = {str(k): v for k, v in board.GetNetsByName().items()}
for name, layer, x1, y1, x2, y2, w in tracks:
    t = pcbnew.PCB_TRACK(board)
    t.SetStart(pcbnew.VECTOR2I(mm(OX + x1), mm(OY + y1)))
    t.SetEnd(pcbnew.VECTOR2I(mm(OX + x2), mm(OY + y2)))
    t.SetWidth(mm(w))
    t.SetLayer(LAYER[layer])
    t.SetNet(nets[name])
    board.Add(t)
for name, x, y in vias:
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)))
    v.SetDrill(mm(BIG_DRILL if name in BIG_VIA else VIA_DRILL))
    v.SetWidth(pcbnew.F_Cu, mm(BIG_D if name in BIG_VIA else VIA_D))
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(nets[name])
    board.Add(v)


def pour(name, layer):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(nets[name])
    outline = z.Outline()
    outline.NewOutline()
    for x, y in ((-HALF_W, -HALF_H), (HALF_W, -HALF_H), (HALF_W, HALF_H), (-HALF_W, HALF_H)):
        outline.Append(mm(OX + x), mm(OY + y))
    z.SetMinThickness(mm(0.25))
    z.SetLocalClearance(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)      # through-hole pins join through spokes, so they can still be soldered
    z.SetThermalReliefGap(mm(0.3))
    z.SetThermalReliefSpokeWidth(mm(0.5))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    board.Add(z)


pour("GND", pcbnew.In1_Cu)
pour("3V3", pcbnew.In2_Cu)
pour("GND", pcbnew.B_Cu)
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
pcbnew.SaveBoard(BOARD_FILE, board)

# The rules KiCad checks the board against. Clearance between different nets
# is 0.2 mm by net class; the 0.15 mm floor is there for the pins of the
# fine-pitch chips, which are closer than 0.2 mm to each other by their makers'
# own land patterns.
net_class = {"bus_width": 12, "wire_width": 6, "diff_pair_gap": 0.25, "diff_pair_width": 0.2,
             "diff_pair_via_gap": 0.25, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
             "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
             "track_width": SIG_W, "via_diameter": VIA_D, "via_drill": VIA_DRILL}
project = {
    "board": {"design_settings": {"rules": {
        "min_clearance": 0.15, "min_track_width": 0.2, "min_via_diameter": 0.6,
        "min_through_hole_diameter": 0.3, "min_copper_edge_clearance": 0.4,
        "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25, "min_via_annular_width": 0.13,
        "min_text_height": 1.0, "min_text_thickness": 0.15}}},
    "net_settings": {"classes": [dict(net_class, name="Default", clearance=CLEAR, priority=2147483647)],
                     "meta": {"version": 4}},
    "meta": {"filename": "carrier.kicad_pro", "version": 3},
}
with open(os.path.join(HERE, "carrier.kicad_pro"), "w") as f:
    json.dump(project, f, indent=2)

length = sum(math.hypot(x2 - x1, y2 - y1) for _, _, x1, y1, x2, y2, _ in tracks)
by_width = {}
for name, _, x1, y1, x2, y2, w in tracks:
    if name in POWER:
        by_width[w] = by_width.get(w, 0) + math.hypot(x2 - x1, y2 - y1)
print(f"routed: {len(tracks)} track segments ({length:.0f} mm), {len(vias)} vias, {len(by_net)} nets plus the two planes")
print("power and motor tracks: " + ", ".join(f"{v:.0f} mm at {w} mm" for w, v in sorted(by_width.items(), reverse=True)))
if failed or plane_fail:
    print(f"NOT ROUTED: {len(failed)} connections, {len(plane_fail)} plane connections")
    for name, pad in failed:
        print(f"  {name}: could not reach {pad}")
    for item in plane_fail:
        print(f"  no way to the plane from {item}")
with open(os.path.join(HERE, "routes.json"), "w") as f:
    json.dump({"tracks": tracks, "vias": vias, "failed": failed, "plane_failed": plane_fail}, f)
