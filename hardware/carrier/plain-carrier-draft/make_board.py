"""Generate the AutoFOV carrier board, revision A (carrier.kicad_pcb).

DRAFT: placement only. Every part is in its place with its nets on its pads,
so KiCad shows the connections still to be made, but no track has been drawn
yet. Nothing here can be ordered.

The board is described in code, as the AutoOPTICS carrier is: positions are
written out below and the circuit comes from circuit.py. Run it with KiCad's
own Python, or use ./draw.sh, which finds KiCad and also makes the pictures.

The view is from the Feather's side of the board, which is the side the board
house fits parts to. The screen is behind the board, soldered to the other
face, and is seen from its back: this is the same view as Adafruit's board
file for the screen, so its coordinates carry straight over with only the y
axis turned (KiCad counts y downwards). The board is the screen board's size
and has its four mounting holes.

Coordinates are millimetres from the centre of the board, x to the right and y
downwards. The bottom edge is the one the screen's SPI header row runs along,
and the Feather's USB socket is flush with it.
"""
import math
import os
import sys

import pcbnew

import circuit

HERE = os.path.dirname(os.path.abspath(__file__))
REV = "A"


def find_footprints():
    candidates = [os.environ.get("KICAD_FOOTPRINTS", ""),
                  os.path.expanduser("~/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"),
                  "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints",
                  "/usr/share/kicad/footprints"]
    for path in candidates:
        if path and os.path.isdir(os.path.join(path, "Resistor_SMD.pretty")):
            return path
    sys.exit("KiCad footprint library not found; set KICAD_FOOTPRINTS to the folder holding the .pretty libraries")


FPLIB = find_footprints()
OX, OY = 150.0, 100.0         # where the board's centre sits on the KiCad sheet
HALF_W, HALF_H = 31.24, 40.64  # the screen board is 62.48 x 81.28 mm

F, B = pcbnew.F_Cu, pcbnew.B_Cu
NOTES = pcbnew.Dwgs_User      # drawings that are not manufactured: the screen's parts, the Feather's outline
MIN_TEXT = 1.0                # smallest silkscreen letter height, mm
MIN_STROKE = 0.15             # thinnest silkscreen line

# Which library each footprint named in circuit.py comes from.
LIBRARY = {
    "PinSocket_1x12_P2.54mm_Vertical_SMD_Pin1Left": "Connector_PinSocket_2.54mm",
    "PinSocket_1x16_P2.54mm_Vertical_SMD_Pin1Left": "Connector_PinSocket_2.54mm",
    "PinHeader_1x02_P2.54mm_Vertical": "Connector_PinHeader_2.54mm",
    "PinHeader_1x03_P2.54mm_Vertical": "Connector_PinHeader_2.54mm",
    "PinHeader_1x06_P2.54mm_Vertical": "Connector_PinHeader_2.54mm",
    "PinHeader_1x20_P2.54mm_Vertical": "Connector_PinHeader_2.54mm",
    "JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal": "Connector_JST",
    "SMDIP-4_W9.53mm": "Package_DIP",
    "LED_D5.0mm": "LED_THT",
    "SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm": "Jumper",
    "R_0603_1608Metric": "Resistor_SMD",
    "C_0603_1608Metric": "Capacitor_SMD",
    "C_0805_2012Metric": "Capacitor_SMD",
    "MountingHole_3.2mm_M3": "MountingHole",
}


def mm(v):
    return pcbnew.FromMM(float(v))


def P(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


board = pcbnew.BOARD()
nets = {}
rules = board.GetDesignSettings()
rules.m_MinClearance = mm(0.15)
rules.m_TrackMinWidth = mm(0.2)
rules.m_ViasMinSize = mm(0.6)
rules.m_MinThroughDrill = mm(0.3)
rules.m_CopperEdgeClearance = mm(0.4)


def net(name):
    if name not in nets:
        item = pcbnew.NETINFO_ITEM(board, name)
        board.Add(item)
        nets[name] = item
    return nets[name]


placed = {}


def place(ref, x, y, rot=0):
    """Put the part circuit.py calls ref at (x, y), turned rot degrees anticlockwise."""
    want = circuit.PARTS[ref]
    name = want["footprint"]
    fp = pcbnew.FootprintLoad(os.path.join(FPLIB, LIBRARY[name] + ".pretty"), name)
    if fp is None:
        sys.exit(f"footprint not found: {name}")
    fp.SetReference(ref)
    fp.SetValue(want["value"] or "")
    fp.SetPosition(P(x, y))
    fp.SetOrientationDegrees(rot)
    fp.Reference().SetVisible(False)      # labels are written by hand below
    fp.Value().SetVisible(False)
    if want["lcsc"] is None:              # not fitted by the board house
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_EXCLUDE_FROM_BOM)
    board.Add(fp)
    on_footprint = {p.GetNumber() for p in fp.Pads()}
    if on_footprint != set(want["pads"]):
        sys.exit(f"{ref}: the footprint has pads {sorted(on_footprint)}, circuit.py lists {sorted(want['pads'])}")
    for pad in fp.Pads():
        netname = want["pads"][pad.GetNumber()]
        if netname:
            pad.SetNet(net(netname))
    placed[ref] = fp
    return fp


def pad_xy(fp, number):
    pos = fp.FindPadByNumber(str(number)).GetPosition()
    return pcbnew.ToMM(pos.x) - OX, pcbnew.ToMM(pos.y) - OY


def expect(fp, number, x, y):
    """Stop if a pad did not land where the layout assumes it is."""
    hits = [p for p in fp.Pads() if p.GetNumber() == str(number)]
    got = [(pcbnew.ToMM(p.GetPosition().x) - OX, pcbnew.ToMM(p.GetPosition().y) - OY) for p in hits]
    if not any(abs(g[0] - x) < 0.03 and abs(g[1] - y) < 0.03 for g in got):
        sys.exit(f"{fp.GetReference()} pad {number} is at {got}, expected ({x:.3f}, {y:.3f})")


def line(layer, x1, y1, x2, y2, width=MIN_STROKE):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(P(x1, y1))
    s.SetEnd(P(x2, y2))
    s.SetLayer(layer)
    s.SetWidth(mm(width))
    board.Add(s)


def box(layer, x1, y1, x2, y2, width=MIN_STROKE):
    for a, b in (((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))):
        line(layer, a[0], a[1], b[0], b[1], width)


def text(s, x, y, size=MIN_TEXT, layer=pcbnew.F_SilkS, rot=0, bold=False, mirror=False):
    if layer in (pcbnew.F_SilkS, pcbnew.B_SilkS) and size < MIN_TEXT:
        sys.exit(f'silkscreen text "{s}" is {size} mm high; the smallest allowed is {MIN_TEXT}')
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(P(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(max(MIN_STROKE, size * (0.2 if bold else 0.15))))
    t.SetTextAngleDegrees(rot)
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
    t.SetMirrored(mirror)
    board.Add(t)


def no_copper(x1, y1, x2, y2):
    """A rectangle with no tracks, vias or pour on either side."""
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    layers = pcbnew.LSET()
    layers.AddLayer(F)
    layers.AddLayer(B)
    z.SetLayerSet(layers)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    outline = z.Outline()
    outline.NewOutline()
    for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
        outline.Append(mm(OX + x), mm(OY + y))
    board.Add(z)


# ---------------------------------------------------------------- outline and holes
box(pcbnew.Edge_Cuts, -HALF_W, -HALF_H, HALF_W, HALF_H, 0.1)
# The screen board's four M3 holes, read from Adafruit's board file: in line
# with its two header rows, 28.575 mm either side of centre.
HOLE_X, ROW_Y = 28.575, 38.1
for ref, (x, y) in zip(("H1", "H2", "H3", "H4"), ((-HOLE_X, -ROW_Y), (HOLE_X, -ROW_Y), (-HOLE_X, ROW_Y), (HOLE_X, ROW_Y))):
    place(ref, x, y)

# ---------------------------------------------------------------- the screen's two header rows
# Twenty pins each on a 2.54 mm pitch, pad 1 at the right-hand end in this
# view (x = +24.13) and pad 20 at the left. The SPI row is along the bottom
# edge, the 8-bit row along the top.
PIN1_X = 24.13
J1 = place("J1", PIN1_X, ROW_Y, 270)
J2 = place("J2", PIN1_X, -ROW_Y, 270)
for fp, y in ((J1, ROW_Y), (J2, -ROW_Y)):
    expect(fp, 1, PIN1_X, y)
    expect(fp, 20, PIN1_X - 19 * 2.54, y)

# ---------------------------------------------------------------- the Feather, on two sockets
# It stands upright on the right-hand half with its USB end at the bottom
# edge. Feather pins start 6.35 mm from the USB end (long row) and 16.51 mm
# (short row), and the rows are 20.32 mm apart. Seen from above with USB
# downwards, the 12-pin row is on the left and the 16-pin row on the right.
#
# The sockets are surface-mount. With pin headers soldered straight through,
# the two boards are about 2.5 mm apart, and the LCD's flat cable lies across
# the screen's back exactly where these columns are; a through-hole socket's
# pins would stand 1.4 mm into that gap. A surface-mount socket leaves the
# other face of this board bare. Its pads alternate either side of the row,
# 1.65 mm out; the contacts themselves are on the centre line.
SHORT_X, LONG_X = 3.00, 23.32
USB_EDGE = HALF_H
SHORT_PIN1, LONG_PIN1 = USB_EDGE - 16.51, USB_EDGE - 6.35      # BAT and RST, the pins nearest the USB end
J10 = place("J10", SHORT_X, SHORT_PIN1 - 5.5 * 2.54, 180)      # a 12-way strip is centred 5.5 pitches from pin 1
J11 = place("J11", LONG_X, LONG_PIN1 - 7.5 * 2.54, 180)        # a 16-way strip, 7.5 pitches
expect(J10, 1, SHORT_X + 1.65, 24.13)
expect(J10, 12, SHORT_X - 1.65, -3.81)
expect(J11, 1, LONG_X + 1.65, 34.29)
expect(J11, 16, LONG_X - 1.65, -3.81)
FEATHER_X = (SHORT_X + LONG_X) / 2
# The Feather's outline, for the picture: 22.86 mm wide; 50.8 mm long
# (Adafruit) or 52.3 mm (Unexpected Maker), the extra at the antenna end.
box(NOTES, FEATHER_X - 11.43, USB_EDGE - 50.8, FEATHER_X + 11.43, USB_EDGE)
line(NOTES, FEATHER_X - 11.43, USB_EDGE - 52.3, FEATHER_X + 11.43, USB_EDGE - 52.3)
text("Feather (USB at this edge)", FEATHER_X, 14.0, 1.2, NOTES, rot=90)
# No copper on either side under the Feather's antenna, for whatever good it
# does with the LCD's metal back 4 mm behind it.
ANT = (FEATHER_X - 11.43, USB_EDGE - 52.8, HALF_W, USB_EDGE - 45.6)
no_copper(*ANT)
box(NOTES, *ANT)
text("antenna: no copper", (ANT[0] + ANT[2]) / 2, (ANT[1] + ANT[3]) / 2 - 0.6, 1.0, NOTES)

# ---------------------------------------------------------------- STEMMA QT sockets, left edge
# Each opens to the left, its mouth about 0.4 mm inside the board edge.
QT_X = -27.9
for ref, y, label in (("J3", -8.0, "SENSORS"), ("J4", 2.0, "SPARE")):
    fp = place(ref, QT_X, y, 270)
    expect(fp, 1, QT_X + 2.0, y - 1.5)                  # GND is the top contact in this view
    expect(fp, 4, QT_X + 2.0, y + 1.5)
    text(label, QT_X + 9.6, y - 0.6, 1.2, bold=True)
place("C1", -24.0, -3.0)
# TOF reset and interrupt: XSHUT, INT, GND from the top. Through-hole, so it
# stays left of the LCD's flat cable.
J6 = place("J6", -21.0, 15.24)
expect(J6, 3, -21.0, 20.32)
text("TOF", -21.0, 12.6, 1.0)
for i, label in enumerate(("X", "I", "G")):
    text(label, -18.6, 14.66 + 2.54 * i, 1.0)

# ---------------------------------------------------------------- shutter sense
# J8, the 2.5 mm jack, will sit on the left edge here once a part is chosen.
JACK = (-HALF_W, 24.3, -19.8, 31.7)
box(NOTES, *JACK)
text("2.5 mm jack", (JACK[0] + JACK[2]) / 2, 26.6, 1.0, NOTES)
text("(part to choose)", (JACK[0] + JACK[2]) / 2, 28.6, 1.0, NOTES)
J9 = place("J9", -26.5, 17.78)                          # the same two nets on a header: tip, ground
text("SHUT", -26.5, 15.1, 1.0)
text("T", -28.9, 17.2, 1.0)
text("G", -28.9, 19.74, 1.0)
place("U1", -10.5, 27.5)
place("R3", -15.3, 23.4)

# ---------------------------------------------------------------- the screen's supply link and the small parts by its header
place("JP1", -12.5, 33.7)
text("TFT VIN", -12.5, 31.2, 1.0)
text("3V", -15.6, 33.1, 1.0)
text("5V", -9.4, 33.1, 1.0)
place("R4", -21.6, 34.9)
place("C2", 20.3, 34.9, 90)

# ---------------------------------------------------------------- LEDs and spare pins, top edge
J12 = place("J12", 7.0, -33.5, 90)                      # the IR LED's lead: anode on the left, cathode on the right
expect(J12, 2, 9.54, -33.5)
D2 = place("D2", 17.0, -33.5)
place("R1", 8.3, -28.9)
place("R2", 18.3, -28.9)
text("IR", 8.3, -27.4, 1.2, bold=True)          # below the resistors: the LED bodies cover anything nearer
text("TRIG", 18.3, -27.4, 1.2, bold=True)
text("+", 7.0, -36.1, 1.2)                               # the IR lead's anode
ax, ay = pad_xy(D2, 2)                                   # the trigger LED's anode is its right-hand pad
text("+", ax + 2.2, ay - 0.6, 1.2)
J7 = place("J7", -22.0, -33.5, 90)
expect(J7, 6, -22.0 + 5 * 2.54, -33.5)
for i, label in enumerate(("3V", "G", "A0", "13", "RX", "TX")):
    text(label, -22.0 + 2.54 * i, -31.4, 1.0)

# ---------------------------------------------------------------- labels
text(f"AutoFOV carrier rev {REV}", -14.0, -24.0, 1.5, bold=True)
text("DRAFT - placement only", -14.0, -21.4, 1.0)
text("USB", FEATHER_X, 39.0 - 3.4, 1.2, bold=True)
text("SCREEN ON THIS FACE", 0, 0, 1.5, pcbnew.B_SilkS, bold=True, mirror=True)

# ---------------------------------------------------------------- the screen's back, and a check against it
# Every part on the back of the screen board (Adafruit 2090 rev D), as a box
# in that board's own coordinates: x left to right as seen from its back, y
# upwards. The boxes take in each part's pads and outline, so they are a
# little generous. Fiducials and bare test pads are left out: they are flat.
SCREEN_BACK = {
    "microSD socket": (-28.8, -7.9, 11.4, 26.0), "EYESPI connector": (19.1, 24.8, 11.5, 25.3),
    "U2": (9.0, 15.6, 14.7, 21.6), "U3": (-3.2, 3.4, 15.1, 22.0), "R12": (5.5, 7.0, 20.8, 23.7),
    "R7": (5.1, 8.1, 26.7, 28.2), "C1": (-16.6, -13.4, 9.4, 10.9), "IC4": (3.4, 6.8, 7.5, 10.7),
    "R6": (6.9, 8.3, 7.7, 10.6), "C3": (17.2, 20.4, 2.9, 4.4), "U1 regulator": (17.9, 21.2, -1.6, 2.2),
    "C5": (19.4, 20.9, -5.1, -2.0), "C4": (-6.1, -4.6, -3.9, -0.7), "R1-R4": (-14.4, -6.9, -3.8, -0.8),
    "R5": (-18.5, -15.5, -0.5, 1.0), "Q4": (-18.4, -15.1, -4.8, -1.6),
    "SJ1": (-24.0, -20.7, -11.9, -9.9), "SJ2": (-24.0, -20.7, -8.1, -6.1),
    "SJ3": (-24.0, -20.7, -4.2, -2.2), "SJ4": (-24.0, -20.7, -0.1, 1.9),
    "R8": (-23.2, -21.8, -28.9, -26.0), "R9": (-20.8, -19.3, -29.5, -26.6),
    "R10": (-15.6, -14.1, -29.5, -26.6), "R11": (-18.3, -16.8, -29.5, -26.6),
    "R15": (-6.4, -3.5, -27.7, -26.2), "R16": (-10.4, -7.4, -27.7, -26.2),
    "Q2": (-10.6, -7.2, -31.3, -28.1), "Q3": (-6.6, -3.3, -31.3, -28.1),
    "R13": (-10.2, -7.3, -33.1, -31.7), "R14": (-6.4, -3.5, -33.1, -31.7),
    # The screen board has an L-shaped cut-out (from its outline in the same
    # file). The LCD's flat cable comes up through the slot and lies across
    # the back as far as its solder pads; the window beside the slot exposes
    # the touch panel's cable. Neither is a soldered part, so the first draft
    # of this list missed them, and a pin over either is the worst kind.
    "LCD flat cable": (-15.0, 15.0, -21.1, -7.2), "touch cable window": (5.97, 21.97, -34.54, -21.08),
}
# A through-hole pin on this board stands proud of the face the screen is on.
# Each one has to clear every part on the screen's back by this much, measured
# from the edge of its pad.
PIN_TO_PART = 0.8
problems = []
for name, (x1, x2, y1, y2) in SCREEN_BACK.items():
    box(NOTES, x1, -y2, x2, -y1, 0.1)                   # turned over into this board's y-down coordinates
for ref, fp in placed.items():
    if ref in ("J1", "J2") or ref.startswith("H"):      # the screen's own pins and holes
        continue
    for pad in fp.Pads():
        if pad.GetAttribute() != pcbnew.PAD_ATTRIB_PTH:
            continue
        px, py = pcbnew.ToMM(pad.GetPosition().x) - OX, pcbnew.ToMM(pad.GetPosition().y) - OY
        reach = max(pcbnew.ToMM(pad.GetSize().x), pcbnew.ToMM(pad.GetSize().y)) / 2 + PIN_TO_PART
        for name, (x1, x2, y1, y2) in SCREEN_BACK.items():
            dx = max(x1 - px, 0, px - x2)
            dy = max(-y2 - py, 0, py + y1)
            if math.hypot(dx, dy) < reach:
                problems.append(f"{ref} pad {pad.GetNumber()} at ({px:.2f}, {py:.2f}) is within "
                                f"{PIN_TO_PART} mm of the screen's {name}")
# While the board is a draft the list is printed and the pictures are still
# drawn, so the problem can be seen. Before anything is ordered it must be empty.
if problems:
    print(f"NOT CLEAR: {len(problems)} pins would sit over parts on the back of the screen:")
    for message in problems:
        print("  " + message)

# ---------------------------------------------------------------- finish
for fp in board.GetFootprints():
    for item in fp.GraphicalItems():
        if item.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and isinstance(item, pcbnew.PCB_SHAPE):
            if item.GetWidth() < mm(MIN_STROKE):
                item.SetWidth(mm(MIN_STROKE))
missing = sorted(set(circuit.PARTS) - set(placed))
if missing:
    sys.exit(f"in circuit.py but not placed: {missing}")
pcbnew.SaveBoard(os.path.join(HERE, "carrier.kicad_pcb"), board)
through = sum(1 for fp in placed.values() for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH)
verdict = (f"{len(problems)} of them NOT clear of the screen's back" if problems
           else f"all at least {PIN_TO_PART} mm clear of the screen's back")
print(f"carrier rev {REV} (draft): {len(placed)} footprints placed, {len(nets)} nets, "
      f"{through} through-hole pads, {verdict}; no tracks yet")
