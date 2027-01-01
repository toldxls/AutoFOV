"""Generate the AutoFOV all-in-one board, revision 2.3-S (carrier.kicad_pcb):
the Feather lies left to right, so that its own USB socket is on the left edge
with everything else. This is the board. An earlier layout with the Feather
upright was retired (../carrier/retired-upright). The circuit, the router and
the fab scripts are in ../carrier, linked here; this file is the placement.

This script places the parts: every part in its place with its nets on its
pads, and no tracks. route.py then adds the four layers, the planes, the
tracks and the vias. The board has not been built yet.

The board is described in code, as the AutoOPTICS carrier is: positions are
written out below and the circuit comes from circuit.py. Run it with KiCad's
own Python, or use ./draw.sh, which finds KiCad, checks that no two parts
overlap and makes the pictures ("./draw.sh route" also routes the board and
runs the full design-rule check).

The view is from the Feather's side of the board, which is the side the board
house fits parts to. The screen is behind the board, soldered to the other
face, and is seen from its back: this is the same view as Adafruit's board
file for the screen, so its coordinates carry straight over with only the y
axis turned (KiCad counts y downwards). The board is the screen board's size
and has its four mounting holes.

Coordinates are millimetres from the centre of the board, x to the right and y
downwards. The screen is turned half a turn from the way Adafruit's file draws
it: its SPI header row runs along the TOP edge here and its 8-bit row along the
bottom, so that the instrument is used with this board's bottom edge uppermost
and this view's left-hand edge on the user's left. The Feather lies left to
right across the upper middle, its USB socket just inside the left edge.

How the board is laid out:
  left edge         every connection, top to bottom: the limit-switch jack,
                    the camera jack, the sensors' QT socket, the infrared
                    receiver looking out sideways, the motor socket, and USB-C
                    power. The Feather's own USB socket is on this edge too,
                    7.5 mm up, over the QT socket: the one socket whose plug
                    is small enough to leave a case a solid wall between the
                    two openings (a 3.5 mm plug's body under a USB-C plug's
                    does not).
  beside them       each connector's own parts: the sensor power switch, the
                    limit filters and interlock, the shutter optocoupler, the
                    motor driver, the power-delivery chip and the input
                    protection
  middle            the Feather on its two socket strips across the upper
                    middle, and below it, in the open, the motor driver
  right edge        the power button in the top corner, then the three LEDs
                    shining out sideways, beside the strip under the Feather's
                    aerial, which is kept clear of copper
  bottom right      the soft start, the reservoir capacitor and the 5 V
                    converter
The board is 5.84 mm wider than the screen's board on each side, between the
screen's two end bars. A through-hole pin in those two strips meets nothing
behind the board, which is where the power button's pins are.
"""
import json
import math
import os
import sys

import pcbnew

import circuit

HERE = os.path.dirname(os.path.abspath(__file__))
# 1.0 first routed board; 1.1 stop header and the last part numbers; 1.2 the
# two reviews' fixes and through-hole Feather sockets; 1.3 solder link for the
# motor, sensor power switch; 1.4 flush surface-mount motor header and the
# side-looking infrared receiver; 1.5 everything on the left edge: one QT
# socket, the infrared receiver where the second was; 1.6 the second pair
# of reviews' fixes, jacks and motor header 2 mm out past the edge, slots for
# the motor plug, three LEDs on the right edge, no header for a second
# infrared receiver; 1.7 the motor socket is a shrouded JST XH (no slots in
# the edge any more), an on/off slide switch on the right edge; 1.8 a push
# button that cuts everything after the fuse, a hardware limit interlock,
# I2C pull-ups, the power-delivery chip on the I2C bus, static protection on
# the USB-C socket, 0.15 ohm sense resistors, the infrared receiver and the
# red LED swapped, the jacks riveted down with vias; 1.9 the third pair of
# reviews' fixes (software reset reworked, a real select line for the screen,
# gentler power-on, rivets moved off the solder pads), white, blue and red
# LEDs of one size, the through-hole power button; 2.0 the screen turned half
# a turn on the board, so that with the screen the right way up every socket is
# on the left as it is looked at: the Feather moved up 14.4 mm to clear the
# screen's back that way round, the motor driver moved down out from under it,
# the infrared receiver and the motor socket changed places, low Feather
# sockets fitted by hand, and the fourth pair of reviews' fixes; 2.1 an I/O
# expander (the blue LED, the screen's reset and the charger's "agreed" line
# on it, five spare lines on pads) and the motor driver's fault line on the
# Feather pin the blue LED had, with the fifth review's fixes; 2.2 the camera
# jack is a 2.5 mm one, as the MJKZZ's camera port is (it was 3.5 mm); 2.3 a
# 2.5 mm jack the board house will fit (it would not fit the first one chosen).
REV = "2.3-S"
hints = json.load(open(os.path.join(HERE, "hints.json")))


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

# Which KiCad library each footprint named in circuit.py comes from.
LIBRARY = {
    "PinSocket_1x12_P2.54mm_Vertical": "Connector_PinSocket_2.54mm",
    "PinSocket_1x16_P2.54mm_Vertical": "Connector_PinSocket_2.54mm",
    "PinHeader_1x02_P2.54mm_Vertical": "Connector_PinHeader_2.54mm",
    "PinHeader_1x03_P2.54mm_Vertical": "Connector_PinHeader_2.54mm",
    "PinHeader_1x20_P2.54mm_Vertical": "Connector_PinHeader_2.54mm",
    "JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal": "Connector_JST",
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": "Connector_USB",
    "Jack_3.5mm_KoreanHropartsElec_PJ-320D-4A_Horizontal": "Connector_Audio",
    "SMDIP-4_W9.53mm": "Package_DIP",
    "SOT-583-8": "Package_TO_SOT_SMD",
    "TSSOP-16_4.4x5mm_P0.65mm": "Package_SO",
    "SOT-23": "Package_TO_SOT_SMD", "SOT-23-6": "Package_TO_SOT_SMD", "D_SOD-323": "Diode_SMD",
    "SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm": "Jumper",
    "D_SOD-123": "Diode_SMD", "D_SMA": "Diode_SMD", "D_SMB": "Diode_SMD",
    "LED_0603_1608Metric": "LED_SMD",
    "Fuse_1812_4532Metric": "Fuse",
    "L_Sunlord_MWSA0603S": "Inductor_SMD",
    "CP_Elec_6.3x7.7": "Capacitor_SMD",
    "SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm": "Jumper",
    "SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm": "Jumper",
    "TestPoint_Pad_D1.5mm": "TestPoint",
    "R_0603_1608Metric": "Resistor_SMD", "R_1206_3216Metric": "Resistor_SMD",
    "C_0603_1608Metric": "Capacitor_SMD", "C_0805_2012Metric": "Capacitor_SMD", "C_1206_3216Metric": "Capacitor_SMD",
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


def essop10():
    """The CH224A's package, which KiCad's library lacks: ESSOP-10 with a
    ground pad. The land pattern is the board house's own for this part
    number: pads 1 to 5 along the lower row left to right, 6 to 10 along the
    upper row right to left, 0.6 x 1.5 mm on a 1.0 mm pitch with the rows
    6.0 mm apart, and a 3.3 x 2.1 mm ground pad (pad 11). WCH's drawing gives
    a 3.9 x 5.0 mm body and 6.0 mm across the lead tips."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID("", "ESSOP-10-1EP_3.9x4.9mm_P1.0mm"))
    fp.SetAttributes(pcbnew.FP_SMD)

    def pad(number, x, y, w, h):
        p = pcbnew.PAD(fp)
        p.SetNumber(str(number))
        p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_RECT)
        p.SetLayerSet(pcbnew.PAD.SMDMask())
        p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(w), mm(h)))
        p.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        fp.Add(p)

    for i in range(5):
        pad(1 + i, -2.0 + i, 3.0, 0.6, 1.5)
        pad(6 + i, 2.0 - i, -3.0, 0.6, 1.5)
    pad(11, 0, 0, 3.3, 2.1)

    def seg(layer, x1, y1, x2, y2, width):
        s = pcbnew.PCB_SHAPE(fp)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
        s.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
        s.SetLayer(layer)
        s.SetWidth(mm(width))
        fp.Add(s)

    def rect(layer, x1, y1, x2, y2, width):
        for a, b in (((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))):
            seg(layer, a[0], a[1], b[0], b[1], width)

    rect(pcbnew.F_Fab, -2.5, -1.95, 2.5, 1.95, 0.1)
    rect(pcbnew.F_CrtYd, -2.95, -4.0, 2.95, 4.0, 0.05)
    seg(pcbnew.F_SilkS, -2.6, -2.05, -2.6, 2.05, MIN_STROKE)        # the two ends of the body
    seg(pcbnew.F_SilkS, 2.6, -2.05, 2.6, 2.05, MIN_STROKE)
    seg(pcbnew.F_SilkS, -2.6, 2.05, -2.6, 3.7, MIN_STROKE)          # a tail beside pin 1
    return fp


def side_led():
    """A side-emitting LED of the XL-2106 family, to the maker's own land
    pattern (its datasheet's outline page): two pads 0.85 mm wide and 0.86 mm
    deep, 1.1 mm apart. The part sits on the front of them, its lens hanging
    0.45 mm out in front, and they run on 0.4 mm behind it, which is where
    the solder fillet forms; the board house's pattern, used at first, stops
    at the back of the part. Pad 1, the cathode, is on the left with the lens
    pointing away."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID("", "LED_side_2106"))
    fp.SetAttributes(pcbnew.FP_SMD)
    for number, x in (("1", -0.975), ("2", 0.975)):
        p = pcbnew.PAD(fp)
        p.SetNumber(number)
        p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_RECT)
        p.SetLayerSet(pcbnew.PAD.SMDMask())
        p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(0.85), mm(0.86)))
        p.SetPosition(pcbnew.VECTOR2I(mm(x), mm(0.05)))
        fp.Add(p)
    # a bar on the silkscreen beside pad 1, the cathode, to check the fitted part against
    bar = pcbnew.PCB_SHAPE(fp)
    bar.SetShape(pcbnew.SHAPE_T_SEGMENT)
    bar.SetStart(pcbnew.VECTOR2I(mm(-1.75), mm(-0.3)))
    bar.SetEnd(pcbnew.VECTOR2I(mm(-1.75), mm(0.45)))
    bar.SetLayer(pcbnew.F_SilkS)
    bar.SetWidth(mm(MIN_STROKE))
    fp.Add(bar)
    for layer, (x1, y1, x2, y2), width in ((pcbnew.F_Fab, (-1.05, -0.76, 1.05, 0.24), 0.1),
                                           (pcbnew.F_CrtYd, (-1.65, -1.01, 1.65, 0.73), 0.05)):
        for a, b in (((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))):
            g = pcbnew.PCB_SHAPE(fp)
            g.SetShape(pcbnew.SHAPE_T_SEGMENT)
            g.SetStart(pcbnew.VECTOR2I(mm(a[0]), mm(a[1])))
            g.SetEnd(pcbnew.VECTOR2I(mm(b[0]), mm(b[1])))
            g.SetLayer(layer)
            g.SetWidth(mm(width))
            fp.Add(g)
    return fp


def jlc_footprint(number, name, half_x=0.0, half_y=0.0, body=None):
    """A footprint drawn from the board house's own land pattern for a part
    number (jlc_library/<number>.json), pad for pad and with its pad numbers.
    half_x and half_y are half the part's body, for its outline; or body is
    its outline as (x1, y1, x2, y2) when it is not centred on the pads."""
    bx1, by1, bx2, by2 = body or (-half_x, -half_y, half_x, half_y)
    shapes = json.load(open(os.path.join(HERE, "jlc_library", number + ".json")))["result"]["packageDetail"]["dataStr"]
    ox, oy = float(shapes["head"]["x"]), float(shapes["head"]["y"])
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID("", name))
    fp.SetAttributes(pcbnew.FP_SMD)
    lo_x, lo_y, hi_x, hi_y = bx1, by1, bx2, by2
    for shape in shapes["shape"]:
        f = shape.split("~")
        if f[0] != "PAD":
            continue
        # the library's unit is 10 mil; positions are rounded to 0.01 mm
        x, y = round((float(f[2]) - ox) * 0.254, 2), round((float(f[3]) - oy) * 0.254, 2)
        w, h = float(f[4]) * 0.254, float(f[5]) * 0.254
        if len(f) > 11 and f[11] in ("90", "270"):
            w, h = h, w
        p = pcbnew.PAD(fp)
        p.SetNumber(f[8])
        p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_OVAL if f[1] == "OVAL" else pcbnew.PAD_SHAPE_RECT)
        p.SetLayerSet(pcbnew.PAD.SMDMask())
        p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(w), mm(h)))
        p.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        fp.Add(p)
        lo_x, lo_y, hi_x, hi_y = min(lo_x, x - w / 2), min(lo_y, y - h / 2), max(hi_x, x + w / 2), max(hi_y, y + h / 2)
    for shape in shapes["shape"]:
        f = shape.split("~")
        if f[0] != "HOLE":
            continue                                     # a locating hole: bare, unplated, no pad number
        x, y, dia = round((float(f[1]) - ox) * 0.254, 2), round((float(f[2]) - oy) * 0.254, 2), 2 * float(f[3]) * 0.254
        p = pcbnew.PAD(fp)
        p.SetNumber("")
        p.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
        p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
        p.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
        p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(dia), mm(dia)))
        p.SetDrillSize(pcbnew.VECTOR2I(mm(dia), mm(dia)))
        p.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        fp.Add(p)

    def seg(layer, x1, y1, x2, y2, width):
        g = pcbnew.PCB_SHAPE(fp)
        g.SetShape(pcbnew.SHAPE_T_SEGMENT)
        g.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
        g.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
        g.SetLayer(layer)
        g.SetWidth(mm(width))
        fp.Add(g)

    def rect(layer, x1, y1, x2, y2, width):
        for a, b in (((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))):
            seg(layer, a[0], a[1], b[0], b[1], width)

    rect(pcbnew.F_Fab, bx1, by1, bx2, by2, 0.1)
    lo_x, lo_y, hi_x, hi_y = lo_x - 0.25, lo_y - 0.25, hi_x + 0.25, hi_y + 0.25
    rect(pcbnew.F_CrtYd, lo_x, lo_y, hi_x, hi_y, 0.05)
    # corner marks outside the pads
    for cx_, sx in ((lo_x, 1), (hi_x, -1)):
        for cy_, sy in ((lo_y, 1), (hi_y, -1)):
            seg(pcbnew.F_SilkS, cx_, cy_, cx_ + sx * 0.5, cy_, MIN_STROKE)
            seg(pcbnew.F_SilkS, cx_, cy_, cx_, cy_ + sy * 0.5, MIN_STROKE)
    return fp


def jlc_header(number, name):
    """A through-hole connector drawn from the board house's own footprint
    for a part number: its round pads and holes, and its outline as they
    draw it."""
    shapes = json.load(open(os.path.join(HERE, "jlc_library", number + ".json")))["result"]["packageDetail"]["dataStr"]
    ox, oy = float(shapes["head"]["x"]), float(shapes["head"]["y"])
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID("", name))
    fp.SetAttributes(pcbnew.FP_THROUGH_HOLE)
    xs, ys = [], []
    for shape in shapes["shape"]:
        f = shape.split("~")
        if f[0] == "PAD":
            x, y = round((float(f[2]) - ox) * 0.254, 2), round((float(f[3]) - oy) * 0.254, 2)
            size, hole = float(f[4]) * 0.254, 2 * float(f[9]) * 0.254
            p = pcbnew.PAD(fp)
            p.SetNumber(f[8])
            p.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
            p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_RECT if f[8] == "1" else pcbnew.PAD_SHAPE_CIRCLE)
            p.SetLayerSet(pcbnew.PAD.PTHMask())
            p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(size), mm(size)))
            p.SetDrillSize(pcbnew.VECTOR2I(mm(hole), mm(hole)))
            p.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
            fp.Add(p)
            xs += [x - size / 2, x + size / 2]
            ys += [y - size / 2, y + size / 2]
        elif f[0] == "TRACK":
            pts = [float(v) for v in f[4].split()]
            xs += [(v - ox) * 0.254 for v in pts[0::2]]
            ys += [(v - oy) * 0.254 for v in pts[1::2]]
    x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
    for layer, grow, width in ((pcbnew.F_Fab, 0.0, 0.1), (pcbnew.F_CrtYd, 0.25, 0.05)):
        for a, b in (((x1, y1), (x2, y1)), ((x2, y1), (x2, y2)), ((x2, y2), (x1, y2)), ((x1, y2), (x1, y1))):
            g = pcbnew.PCB_SHAPE(fp)
            g.SetShape(pcbnew.SHAPE_T_SEGMENT)
            sx = lambda v: v - grow if v == x1 else v + grow
            sy = lambda v: v - grow if v == y1 else v + grow
            g.SetStart(pcbnew.VECTOR2I(mm(sx(a[0])), mm(sy(a[1]))))
            g.SetEnd(pcbnew.VECTOR2I(mm(sx(b[0])), mm(sy(b[1]))))
            g.SetLayer(layer)
            g.SetWidth(mm(width))
            fp.Add(g)
    return fp


CUSTOM = {
    # The motor socket, a shrouded JST XH pattern, surface-mount, side entry:
    # four pads in a row at the back, a hold-down tab each side at the mouth.
    "XH_4_side_SMD": lambda: jlc_footprint("C7429673", "XH_4_side_SMD", body=(-6.2, -2.45, 6.2, 5.35)),
    # The 2.5 mm camera jack (Korean Hroparts PJ-226-4A), as drawn with its
    # mouth at the top: a pad each side at the mouth, a third half way back on
    # the right, a tail pad at the back on the centre line, two locating holes
    # on it, the body 5 mm wide and 10 mm long, and a 4 mm collar 1.6 mm long
    # in front of that.
    "Jack_2.5mm_PJ-226": lambda: jlc_footprint("C145820", "Jack_2.5mm_PJ-226", body=(-2.5, -7.74, 2.5, 3.86)),
    # The on/off push button, through-hole: two pins each side, two at the
    # back, and a flat plunger 2.5 mm long out of the front.
    "XKB5858_E75": lambda: jlc_header("C780035", "XKB5858_E75"),
    # The side-looking infrared receiver: four pads in a row under the back
    # of the body, the body 2.5 mm deep in front of them and the two lenses
    # 0.7 mm proud of that (Vishay's drawing, datasheet page 7).
    "LED_side_2106": side_led,
    "Vishay_TSOP752_side_view": lambda: jlc_footprint("C511498", "Vishay_TSOP752_side_view", body=(-3.4, -2.56, 3.4, 0.64)),
    "ESSOP-10-1EP_3.9x4.9mm_P1.0mm": essop10,
    # The motor driver: lead pads 0.28 x 0.9 mm centred 2.50 mm out and a
    # 3.5 mm ground pad, as the board house draws it. As drawn, pins 22 to 28
    # run down the left side, 1 to 7 along the bottom, 8 to 14 up the right
    # and 15 to 21 back along the top.
    "TMC2209_QFN-28_5x5mm": lambda: jlc_footprint("C2150710", "TMC2209_QFN-28_5x5mm", 2.5, 2.5),
}
def block_model(fp, name, boxes):
    """Give a footprint a plain model made of boxes, so that the rendered
    picture shows it. Each box is (x1, y1, x2, y2, z1, z2, colour) in the
    footprint's own millimetres, y downward as footprints are drawn. These
    are stand-ins to show where a part is and how big; they are not the
    makers' models."""
    os.makedirs(os.path.join(HERE, "models"), exist_ok=True)
    out = ["#VRML V2.0 utf8"]
    for x1, y1, x2, y2, z1, z2, (r, g, b) in boxes:
        k = 1 / 2.54                                     # KiCad reads these files in tenths of an inch
        pts = [(x * k, -y * k, z * k) for z in (z1, z2) for y in (y1, y2) for x in (x1, x2)]
        faces = "0,2,3,1,-1, 4,5,7,6,-1, 0,1,5,4,-1, 2,6,7,3,-1, 0,4,6,2,-1, 1,3,7,5,-1"
        out.append("Shape { appearance Appearance { material Material { diffuseColor %.2f %.2f %.2f } } "
                   "geometry IndexedFaceSet { solid FALSE coord Coordinate { point [ %s ] } coordIndex [ %s ] } }"
                   % (r, g, b, ", ".join("%.4f %.4f %.4f" % p for p in pts), faces))
    with open(os.path.join(HERE, "models", name + ".wrl"), "w") as f:
        f.write("\n".join(out) + "\n")
    model = pcbnew.FP_3DMODEL()
    model.m_Filename = "${KIPRJMOD}/models/" + name + ".wrl"
    fp.Models().push_back(model)


CREAM, BLACK, METAL = (0.93, 0.90, 0.80), (0.10, 0.10, 0.10), (0.80, 0.72, 0.40)
placed = {}


def place(ref, x, y, rot=0):
    """Put the part circuit.py calls ref at (x, y), turned rot degrees anticlockwise."""
    want = circuit.PARTS[ref]
    name = want["footprint"]
    if name in CUSTOM:
        fp = CUSTOM[name]()
    else:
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
with open(os.path.join(HERE, "notches.json"), "w") as f:
    json.dump([], f)                      # no slots in the edge (there were two, for an earlier motor header)
# The motor socket: a shrouded JST XH, side entry. Its hold-down tabs are at
# its mouth and have to be on the board, so the mouth is 0.65 mm inside the
# edge. It is level with the driver, so that the two middle motor tracks run
# straight across to it.
MOTOR_Y = 13.0
MOTOR_X = -HALF_W + 0.65 + 5.35
# The screen board's four M3 holes, read from Adafruit's board file: in line
# with its two header rows, 28.575 mm either side of centre.
HOLE_X, ROW_Y = 28.575, 38.1
for ref, (x, y) in zip(("H1", "H2", "H3", "H4"), ((-HOLE_X, -ROW_Y), (HOLE_X, -ROW_Y), (-HOLE_X, ROW_Y), (HOLE_X, ROW_Y))):
    place(ref, x, y)

# ---------------------------------------------------------------- the screen's two header rows
# Twenty pins each on a 2.54 mm pitch. As Adafruit's file draws the screen (seen
# from its back), pad 1 of each row is at the right-hand end, the SPI row along
# the bottom and the 8-bit row along the top. Here the screen is turned half a
# turn (SCREEN_TURNED), which its holes and rows allow: the SPI row is along
# the top with its pad 1 at the LEFT, the 8-bit row along the bottom.
SCREEN_TURNED = bool(hints.get("screen_turned"))
PIN1_X = 24.13
T = -1 if SCREEN_TURNED else 1                  # the screen's own x and y, as this board sees them
J1 = place("J1", T * PIN1_X, T * ROW_Y, 90 if SCREEN_TURNED else 270)
J2 = place("J2", T * PIN1_X, -T * ROW_Y, 90 if SCREEN_TURNED else 270)
for fp, y in ((J1, T * ROW_Y), (J2, -T * ROW_Y)):
    expect(fp, 1, T * PIN1_X, y)
    expect(fp, 20, T * (PIN1_X - 19 * 2.54), y)

# ---------------------------------------------------------------- the Feather, on two sockets
# It lies across the board with its USB end at the left edge, 0.2 mm inside
# it, so that its own USB socket is on the same side as every other
# connection. Feather pins start 6.35 mm from the USB end (long row) and
# 16.51 mm (short row), and the rows are 20.32 mm apart. Seen from above with
# USB to the left, the 12-pin row is at the top and the 16-pin row below it.
#
# The sockets are single-row through-hole strips, so their pins come through
# to the face the screen is on, into the 2.5 mm between the boards, and have
# to miss everything tall on the screen's back: its microSD socket, the EYESPI
# connector, the two level-shifter chips, and the connector and window of its
# two flat cables. With the screen turned half a turn there are two heights at
# which both rows do (worked out from Adafruit's board file): the short row
# between y = -19.4 and -14.6 with the long row 20.32 mm below it, or the short
# row between 7.4 and 9.7. The first is used, in the middle of its range, which
# keeps the power input and the 5 V converter where they were. There the short
# row's twelve pins stand over the LCD's flat cable, and three of the long
# row's over the screen's regulator and a capacitor, which are 1.3 mm tall at
# most: every tail is snipped flush before the screen goes on. (The sockets are
# soldered by hand, so that is no extra trouble.)
#
# The Feather is 7.5 mm above this board on its low sockets. The QT socket,
# the infrared receiver, the camera jack and part of the limit jack are
# underneath it, and its USB plug goes in above the QT plug. The motor socket
# and the motor driver are clear of it.
FEATHER_L = -HALF_W + 0.2         # the Feather's USB end
SHORT_Y, LONG_Y = -17.00, 3.32    # the Feather's two rows of pins
SHORT_PIN1, LONG_PIN1 = FEATHER_L + 16.51, FEATHER_L + 6.35    # BAT and RST, the pins nearest the USB end
J10 = place("J10", SHORT_PIN1, SHORT_Y, 90)                    # pad 1 is BAT; the row runs to the right from it
J11 = place("J11", LONG_PIN1, LONG_Y, 90)                      # pad 1 is RST
expect(J10, 1, SHORT_PIN1, SHORT_Y)
expect(J10, 12, SHORT_PIN1 + 11 * 2.54, SHORT_Y)
expect(J11, 1, LONG_PIN1, LONG_Y)
expect(J11, 16, LONG_PIN1 + 15 * 2.54, LONG_Y)
FEATHER_Y = (SHORT_Y + LONG_Y) / 2
# The Feather's outline, for the picture: 22.86 mm wide; 50.8 mm long
# (Adafruit) or 52.3 mm (Unexpected Maker), the extra at the antenna end.
box(NOTES, FEATHER_L, FEATHER_Y - 11.43, FEATHER_L + 50.8, FEATHER_Y + 11.43)
line(NOTES, FEATHER_L + 52.3, FEATHER_Y - 11.43, FEATHER_L + 52.3, FEATHER_Y + 11.43)
text("Feather above (USB at the left edge)", FEATHER_L + 27.0, FEATHER_Y + 6.5, 1.2, NOTES)
# On the silkscreen itself: the Feather's two corners at its antenna end, and
# the names of the pins at each end of each row, so that it cannot be put in
# turned round or one pin along without that showing.
for cy_, sy in ((FEATHER_Y - 11.43, 1), (FEATHER_Y + 11.43, -1)):
    line(pcbnew.F_SilkS, FEATHER_L + 50.8, cy_, FEATHER_L + 49.3, cy_)
    line(pcbnew.F_SilkS, FEATHER_L + 50.8, cy_, FEATHER_L + 50.8, cy_ + sy * 1.5)
text("BAT", SHORT_PIN1 - 3.0, SHORT_Y, 1.0)
text("SDA", SHORT_PIN1 + 11 * 2.54 + 2.9, SHORT_Y - 2.6, 1.0)
text("RST", LONG_PIN1, LONG_Y - 2.3, 1.0)
text("TX", LONG_PIN1 + 14 * 2.54, LONG_Y + 2.2, 1.0)
# The Feather's own on-board antenna is the one in use. No copper on any
# layer under it or for 6 mm beyond its end. The last 5.5 mm to the board's
# right-hand edge keeps its copper: it is the only way round the Feather's
# two socket rows, and with it closed (it was, for one revision) too many
# connections had to squeeze between socket pins for the board to route.
ANT = (FEATHER_L + 45.6, FEATHER_Y - 11.43, FEATHER_L + 56.8, FEATHER_Y + 11.43)
no_copper(*ANT)
box(NOTES, *ANT)
text("antenna: no copper", (ANT[0] + ANT[2]) / 2, (ANT[1] + ANT[3]) / 2 - 0.6, 1.0, NOTES, rot=90)

# ---------------------------------------------------------------- the left edge: six connectors
# Each opens to the left.
# Top to bottom: limit switches, camera, QT, infrared receiver, motor, USB-C
# power. The QT socket and the receiver are under the Feather's USB end.
# The USB-C socket's four shell pins are through-hole but only 1 mm long, so
# they end inside the board; one of them is over a connector on the turned
# screen's back, which is why they are soldered from the front only.
QT_X = -27.9                # a JST SH's mouth 0.8 mm inside the edge
JACK_X = -HALF_W + 6.5      # the 3.5 mm jack's body front at the edge and its 2 mm collar outside it, to go through a case wall
# The 2.5 mm camera jack: its collar's end level with the 3.5 mm jack's, 1.85 mm
# outside the edge, so that one flat case wall suits both and neither plug is
# held off its jack. Its collar is 1.6 mm long, so the body's front face is
# 0.25 mm outside the edge too. (The collar is 4 mm across on a centre line
# 2 mm up: it comes down to the board's top face and no lower.)
CAM_X = -HALF_W - 1.85 + 7.74
# The two jacks are 12.6 mm apart, so that two plug bodies fit side by side
# (found too close by the review).
QT_Y, LIMIT_Y, CAM_Y, USB_Y, IR_Y = -7.0, -29.6, -17.0, 28.85, 0.8
J4 = place("J4", QT_X, QT_Y, 270)                       # the sensors' QT socket
J22 = place("J22", JACK_X, LIMIT_Y)                     # limit switches
J8 = place("J8", CAM_X, CAM_Y, 90)                      # camera shutter: its mouth to the left
J21 = place("J21", MOTOR_X, MOTOR_Y, 270)               # motor: coil A on the top two pads, coil B on the bottom two
J20 = place("J20", -HALF_W + 3.2, USB_Y, 270)           # USB-C power: the board's edge where its maker draws it, 0.5 mm behind its front face
expect(J4, 1, QT_X + 2.0, QT_Y - 1.5)                   # GND is the top contact in this view
# The infrared receiver: lying on its side, its lenses 0.1 mm inside the edge
# and looking out to the left. It is in the 5 mm between the edge and the
# first pin of the long socket row, under the Feather, halfway between the
# motor header and the USB-C socket: the bottom corner, where the upright
# layout has it, is taken here by the USB-C socket. Its supply filter is
# above it.
IR_X = -HALF_W + 0.1 + 2.56
U2 = place("U2", IR_X, IR_Y, 90)
block_model(U2, "ir_receiver", [(-3.4, -1.86, 3.4, 0.64, 0, 3.0, BLACK),
                                (-2.75, -2.56, -0.65, -1.86, 0.5, 2.6, (0.25, 0.05, 0.05)),
                                (0.65, -2.56, 2.75, -1.86, 0.5, 2.6, (0.25, 0.05, 0.05))])
expect(U2, 2, IR_X, IR_Y - 0.64)                        # its supply pad; the output is the one below it
place("C44", -22.4, -1.1, 0)
place("R44", -19.0, -1.1, 0)
text("IR", -25.7, -1.1, 1.2, bold=True)
# What the picture shows for it: a box open at the mouth, with the four pins inside.
block_model(J21, "motor_socket", [(-6.2, -2.45, 6.2, -0.6, 0, 6.1, CREAM), (-6.2, -0.6, 6.2, 5.35, 0, 0.8, CREAM),
                                  (-6.2, -0.6, 6.2, 5.35, 5.3, 6.1, CREAM), (-6.2, -0.6, -5.4, 5.35, 0.8, 5.3, CREAM),
                                  (5.4, -0.6, 6.2, 5.35, 0.8, 5.3, CREAM)]
            + [(x - 0.32, -0.6, x + 0.32, 4.6, 2.7, 3.34, METAL) for x in (-3.75, -1.25, 1.25, 3.75)])
block_model(J22, "jack_3.5mm", [(-8.5, -3.0, 3.6, 3.0, 0, 5.0, BLACK)])
block_model(J8, "jack_2.5mm", [(-2.5, -6.14, 2.5, 3.86, 0, 4.0, BLACK), (-2.0, -7.74, 2.0, -6.14, 0, 4.0, BLACK)])
expect(J21, 1, MOTOR_X + 3.8, MOTOR_Y - 3.75)
expect(J21, 4, MOTOR_X + 3.8, MOTOR_Y + 3.75)
expect(J20, "A5", -HALF_W + 3.2 + 4.04, USB_Y - 1.25)   # CC1
# The camera jack's contacts, by its maker's numbers: the sleeve (1) and the
# second ring (4) are the pair at the mouth, the first ring (3) is half way back
# on the sleeve's side, the tip (2) is the tail pad at the back.
expect(J8, 1, CAM_X - 4.44, CAM_Y - 3.25)
expect(J8, 4, CAM_X - 4.44, CAM_Y + 3.25)
expect(J8, 3, CAM_X - 1.74, CAM_Y - 3.25)
# The tail pad, as the board house draws it, comes within 0.2 mm of the rear
# locating hole. Its end nearest the hole is cut back 0.15 mm (the contact's
# tail lies on the far part of the pad; the maker's drawing starts the pad
# further back still).
tail = J8.FindPadByNumber("2")
size = tail.GetSize(pcbnew.F_Cu)
long_x = size.x > size.y
tail.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(size.x - mm(0.15) if long_x else size.x, size.y if long_x else size.y - mm(0.15)))
tail.SetPosition(pcbnew.VECTOR2I(tail.GetPosition().x + mm(0.075), tail.GetPosition().y))
expect(J8, 2, CAM_X + 4.44 + 0.075, CAM_Y)
bb = tail.GetBoundingBox()
if abs(pcbnew.ToMM(bb.GetWidth()) - 2.35) > 0.02 or abs(pcbnew.ToMM(bb.GetHeight()) - 1.5) > 0.02:
    sys.exit(f"J8's tail pad came out {pcbnew.ToMM(bb.GetWidth()):.2f} x {pcbnew.ToMM(bb.GetHeight()):.2f} mm, expected 2.35 x 1.50")
# Its two locating pegs are 0.8 mm across and its maker's drawing asks for 1.2 mm
# holes; the board house's footprint has 1.3 mm.
for pad in J8.Pads():
    if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
        pad.SetDrillSize(pcbnew.VECTOR2I(mm(1.2), mm(1.2)))
        pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(1.2), mm(1.2)))
for fp, y in ((J22, LIMIT_Y),):
    expect(fp, "T", JACK_X + 3.85, y - 3.25)            # the tip contact is the innermost of the three in a row
    # The jack's two locating pegs are 0.75 mm across. KiCad's footprint
    # gives them 1.6 mm holes, loose enough for the jack to sit crooked; the
    # maker's drawing asks for 1.0 mm for 0.75 mm pegs; 1.1 mm leaves room for the pegs' own
    # tolerance, so that the placing machine never has to force one (the fourth review).
    for pad in fp.Pads():
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            pad.SetDrillSize(pcbnew.VECTOR2I(mm(1.1), mm(1.1)))
            pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(1.1), mm(1.1)))
text("QT", -22.4, -4.6, 1.2, bold=True)
text("LIMIT", -14.6, -25.3, 1.2, bold=True)
text("CAM", -17.3, -12.9, 1.2, bold=True, rot=90)       # just behind its jack
text("MOTOR", -27.4, 22.1, 1.2, bold=True)
text("PD 15V", -21.44, 29.0, 1.0, rot=90)               # beside the socket, reading upward: the one spot clear of pads, parts and the screw head

# ---------------------------------------------------------------- everything else
# (reference, x, y, turned anticlockwise). Grouped by the connector each
# serves, in the order the connectors stand along the edge.
# The on/off push button in the top right-hand corner. It is through-hole;
# all six pins are in the strip where this board overhangs the screen board,
# so they meet nothing. Its body stands 1.0 mm outside the edge, which is as
# far as its front pins let it go, and its plunger 2.5 mm beyond that: 3.5 mm
# outside the edge when out, 2.0 mm when latched in, which is on.
SW_X, SW_Y = HALF_W - 2.8, -29.0
SW1 = place("SW1", SW_X, SW_Y, 270)
block_model(SW1, "push_switch", [(-2.9, -3.8, 2.9, 1.3, 0, 5.8, BLACK), (-1.8, -6.3, 1.8, -3.8, 1.4, 4.4, (0.92, 0.92, 0.9))])
expect(SW1, 2, SW_X - 0.5, SW_Y - 3.05)
expect(SW1, 1, SW_X + 1.5, SW_Y - 3.05)                 # the front pins, 1.3 mm inside the edge
text("POWER", SW_X - 7.6, SW_Y - 1.3, 1.2, bold=True)
text("in = on", SW_X - 7.6, SW_Y + 0.7, 1.0)

# Three side-emitting LEDs on the right-hand edge, all one size, their lenses
# 0.1 mm inside it and shining out to the right: white (every shutter pulse),
# blue and red (the firmware's), top to bottom. Each has its resistor beside
# it; Q24 switches the white one and Q26 the blue.
LED_X = HALF_W - 0.1 - 0.76
for ref, res, y, colour in (("D24", "R46", -15.5, (0.95, 0.95, 0.9)), ("D25", "R47", -12.0, (0.15, 0.35, 0.95)),
                            ("D26", "R48", -8.5, (0.85, 0.1, 0.1))):
    led = place(ref, LED_X, y, 270)
    block_model(led, "led_" + ref, [(-1.05, -0.76, 1.05, 0.24, 0, 0.55, colour)])
    expect(led, 2, LED_X - 0.05, y + 0.975)              # anode below, cathode above; the lit face toward the edge
    place(res, 27.3, y, 0)
place("Q24", 23.3, -21.2, 0)                            # above the strip kept clear for the aerial
place("Q26", 19.1, -21.2, 0)
place("R54", 15.4, -21.2, 0)
text("LEDS", 28.2, -15.5 - 3.1, 1.0, bold=True)

for ref, x, y, rot in (
    # limit switches: pull-up, series resistor and capacitor for each line
    ("R40", -13.6, -21.0, 0), ("R41", -10.2, -21.0, 0), ("C40", -6.8, -21.0, 0),
    ("R42", -3.4, -21.0, 0), ("R43", 0.0, -21.0, 0), ("C41", 3.4, -21.0, 0),
    # camera shutter: the optocoupler with its transistor side toward the jack,
    # the resistor that keeps a floating pin from firing it, and the solder
    # link that would join the focus ring to the shutter line
    ("U1", -9.6, -10.5, 180), ("R3", -2.8, -10.5, 90), ("R37", -0.6, -10.5, 90), ("JP2", -14.6, -5.6, 0),
    # motor driver. Down its left side and round the two corners the pins run:
    # OA2, supply, sense A, OA1, (unused), OB1, sense B, supply, OB2. The parts
    # to its left stand in that same order from top to bottom, and so do the
    # header's pins, so that no track on that side has to cross another:
    # OA2's lane, the upper supply capacitor, sense resistor A, the OA1 and
    # OB1 lanes, sense resistor B, the lower supply capacitor, OB2's lane.
    # Each of those parts has the pad that goes to the chip nearest the chip.
    ("U22", -10.5, 13, 0),                                      # level with the motor socket (MOTOR_Y)
    ("C35", 3.6, 23.3, 0),                                      # the 100 uF can
    # Between the header's pads and the chip there is a strip 3.5 mm wide.
    # The two sense resistors stand upright in it, each with its sense end
    # level with its pin and a gap between them for the two middle motor
    # tracks. The two supply capacitors stand off the chip's top-left and
    # bottom-left corners, supply end toward the chip, and the ceramic
    # reservoir is above them.
    ("C37", -15.0, 20.9, 180),
    ("C33", -13.45, 8.2, 90), ("C36", -8.6, 7.9, 0),
    ("R30", -15.4, 10.1, 90), ("R31", -15.4, 15.9, 270),         # sense resistors
    ("C34", -13.45, 17.8, 270), ("C30", -10.2, 19.2, 0), ("C31", -7.0, 19.2, 0),
    # The chip's own 5 V: ground end beside its ground pins. It stands 0.8 mm
    # lower than it did, so that the fault pin (the fourth up that side) has a
    # way out to the right above it.
    ("C32", -6.3, 14.8, 90),
    ("R33", -5.3, 11, 0), ("R36", -4.9, 8.6, 0),
    ("C38", -17.9, 9.4, 90),                                     # the second ceramic reservoir, by the upper supply pin
    # the hardware stop: the transistor that switches the driver on, the
    # pull-up that keeps it off, and the gate's pull-down and capacitor
    ("Q21", -1.4, 13, 0), ("R32", -1.4, 16, 0), ("R35", -1.4, 9.9, 0), ("C42", -1.4, 8.3, 0),
    ("JP3", 2.6, 8, 0),                                      # the solder link that lets the motor run at all
    # the switch on the sensor sockets' power, with its gate parts
    # (the switch and its gate parts beside the QT socket; the rest in the row along the top)
    ("Q22", -22.2, -8.6, 0), ("R38", -18.4, -9.9, 0), ("R39", -18.4, -7.9, 0), ("C43", -18.4, -5.9, 0),
    ("C1", -8.0, -27.6, 0), ("R45", -4.6, -27.6, 0), ("Q23", -1.0, -27.6, 0),
    # the three parts that let the firmware switch the whole board off and on again
    ("R49", 2.5, -27.6, 0), ("C45", 5.75, -27.6, 0), ("Q25", 9.5, -27.6, 0),
    ("Q27", 9.4, -23.9, 0), ("R56", 9.4, -21.1, 0),             # what drains the 3.3 V rail during that reset
    # the I2C pull-ups, above the two pins they serve
    ("R51", 10.87, -13.3, 90), ("R52", 13.41, -13.3, 90),
    # The I/O expander, in the open ground to the right of the motor-supply
    # divider and below the strip kept clear for the aerial, with its supply
    # capacitor at its supply pin (top right) and the two resistors on its
    # screen-reset and charger lines beside it. Its five spare lines are on a
    # row of pads beneath it, numbered on the board.
    ("U4", 19.0, 11.5, 0), ("C47", 25.0, 9.2, 0), ("R58", 25.0, 11.3, 0), ("R59", 25.0, 13.4, 0),
    ("TP5", 13.9, 17.3, 0), ("TP6", 16.4, 17.3, 0), ("TP7", 18.9, 17.3, 0), ("TP8", 21.4, 17.3, 0), ("TP9", 23.9, 17.3, 0),
    # the resistor in the driver's fault line, between the long socket row and the enable parts
    ("R57", -2.0, 6.2, 0),
    # static protection for the USB-C socket's small pins, and the two links to the power-delivery chip's I2C pins
    ("D27", -16.8, 24.0, 0), ("JP4", -21.0, 34.2, 0), ("JP5", -17.6, 34.2, 0), ("D28", -13.9, 34.2, 0),
    # the limit interlock: the selector, its capacitor, the diode into the enable gate, the pull-down on DIR
    ("U3", 4.5, 14, 0), ("D29", 2.6, 16.9, 0), ("C46", 8.3, 12.5, 0), ("R50", 8.3, 14.1, 0),
    # power in. The chip that talks to the charger is turned so that its
    # supply and data pins face the socket, 4 mm away; its CC pins are on the
    # far side and their two tracks go round. To its right, top to bottom: the
    # "charger agreed" LED, the resistor that sets 15 V, the fuse, then the
    # soft-start transistor and its parts.
    ("U20", -15.0, 28.8, 270), ("C20", -20.7, 24.4, 0),
    ("D21", -8.6, 24.1, 0), ("R21", -5.2, 24.1, 0), ("R20", -9.5, 26.3, 0),
    ("F1", -5.0, 27.2, 0),
    ("Q20", -6.0, 31.2, 0), ("R22", -2.8, 31.2, 90), ("R23", -2.8, 34.2, 90), ("C21", -9.7, 33.6, 90),
    ("D20", -5.9, 34.4, 0),
    # bottom left: test pads, the screen's supply link, and the surge clamp
    ("TP2", -0.7, 34.3, 0), ("TP3", 3.5, 34.3, 0), ("TP4", 7.7, 34.3, 0),
    ("JP1", -14.9, -31.4, 0), ("C2", -9.2, -31.4, 0), ("R4", 14.0, -31.4, 0),
    ("JP6", -9.0, -1.0, 0), ("R55", -9.0, -3.3, 0),                                     # where the screen's select line comes from
    ("D22", 3.6, 30.5, 0),
    # the motor-supply divider, and the stop link's resistor
    # (the divider is below the long row, so that 15 V does not have to cross it)
    ("R24", 11.6, 8.2, 0), ("C22", 11.6, 10.3, 0), ("R25", 11.6, 12.4, 0), ("R34", 2.6, 10.6, 0),
    # The 5 V converter, laid out by TI's rules (its datasheet, section 12).
    # The two input capacitors stand hard against the chip's supply and
    # ground pins, the small one nearest, each with its supply end level with
    # the supply pin: that loop carries the switching edges. The two feedback
    # resistors sit right above the feedback pin, so the long track is the
    # quiet 5 V sense line and not the feedback node. The soft-start and
    # bootstrap capacitors are each beside their own pin. The coil stands
    # upright to the right with its switching end nearest the chip, and the
    # output capacitors are under its other end.
    ("U21", 15.5, 24.25, 0),
    ("C24", 13.1, 24.75, 270), ("C23", 11.1, 24.75, 270),
    ("R27", 15.1, 21.4, 180), ("R26", 18.1, 21.4, 180),
    ("C28", 18.4, 23.3, 0), ("C25", 18.1, 25.6, 270),
    ("L1", 22.5, 28.6, 270),
    ("C26", 21.7, 34.9, 180), ("C27", 16.9, 34.9, 0),
    ("D23", 11.7, 31.0, 270),                                     # to the Feather's USB pin: cathode toward it
):
    place(ref, x, y, rot)

# The driver's supply and motor pins are down its left side, top to bottom:
# VS, BRA, OA1, unused, OB1, BRB, VS.
# Its ground pad has nine vias in it, so it gets solder paste over about 60 %
# of its area, not all of it: a full print floats a chip this size.
placed["U22"].FindPadByNumber("29").SetLocalSolderPasteMarginRatio(-0.11)
expect(placed["U22"], 22, -13.0, MOTOR_Y - 1.5)
expect(placed["U22"], 28, -13.0, MOTOR_Y + 1.5)
expect(placed["U22"], 1, -12.0, MOTOR_Y + 2.5)                     # OB2, first pin of the bottom row
expect(placed["U1"], 4, -14.36, -9.23)                   # the optocoupler's collector, toward the camera jack
expect(placed["U20"], 1, -18.0, 26.8)                    # the power-delivery chip's supply pin, top of the side facing the socket
expect(placed["U20"], 7, -12.0, 29.8)                    # and its CC1 pin, on the far side
expect(placed["U21"], 3, 15.5 - 0.74, 24.5)              # the converter's supply pin, level with its capacitors' supply ends
expect(placed["C24"], 1, 13.1, 24.75 - 0.775)
expect(placed["C23"], 1, 11.1, 24.75 - 1.475)
expect(placed["R27"], 1, 15.1 + 0.825, 21.4)             # the feedback resistor's feedback end, above the feedback pin

text("RUN", 5.9, 7.4, 1.0, bold=True)                # beside the motor's solder link
for label, ref in (("VM", "TP2"), ("5V", "TP3"), ("G", "TP4")):
    x, y = pad_xy(placed[ref], 1)
    text(label, x + 1.9, y - 0.6, 1.0)
for digit, ref in zip("34567", ("TP5", "TP6", "TP7", "TP8", "TP9")):   # the expander's spare lines
    x, y = pad_xy(placed[ref], 1)
    text(digit, x, y - 1.7, 1.0)
text("IO", 26.2, 17.3, 1.0, bold=True)
text("TFT VIN", -3.6, -31.4, 1.0)
text("3V", -16.5, -33.3, 1.0)
text("5V", -13.2, -33.3, 1.0)
# The title, on one line just under the header row at the top, which leaves the open
# ground in the middle of the board's upper half clear (the owner's wish; the case's tripod
# mount stands over that ground).
# The board's name runs up the right-hand edge, in the clear strip between the LEDs and the
# bottom corner hole (the owner asked for it there, 30 December 2026; it was under the top row).
text(f"AutoFOV all-in-one rev {REV}", 29.3, 14.0, 1.5, rot=90, bold=True)
# The back, where the screen goes. Its outline, holes and two header rows are
# the same turned end for end, so the back says which way round it goes: the
# screen's own pin names beside the row that carries them, and the outline of
# its microSD socket, which must end up at this end. (From the review.)
text("SCREEN ON THIS FACE", T * 3.0, T * -28.6, 1.5, pcbnew.B_SilkS, bold=True, mirror=True)
SCREEN_PIN_NAMES = ("GND", "Vin", "3Vo", "CLK", "MISO", "MOSI", "CS", "D/C", "RST", "Lite",
                    "GND", "IRQ", "SDA", "SCL", "IM3", "IM2", "IM1", "IM0", "CCS", "CD")
for i, name in enumerate(SCREEN_PIN_NAMES):
    text(name, T * (24.13 - 2.54 * i), T * 34.4, 1.0, pcbnew.B_SilkS, rot=90, mirror=True)
text("SCREEN'S SPI ROW", T * -6.0, T * 30.6, 1.0, pcbnew.B_SilkS, mirror=True)
text("SCREEN'S 8-BIT ROW", T * 12.0, T * -35.4, 1.0, pcbnew.B_SilkS, mirror=True)
box(pcbnew.B_SilkS, min(T * -28.8, T * -7.9), min(T * -26.0, T * -11.4), max(T * -28.8, T * -7.9), max(T * -26.0, T * -11.4))
text("SCREEN'S microSD", T * -18.3, T * -13.4 - 0.8, 1.0, pcbnew.B_SilkS, mirror=True)
text("SOCKET HERE", T * -18.3, T * -13.4 + 0.8, 1.0, pcbnew.B_SilkS, mirror=True)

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
    "LCD cable's connector": (-15.7, 15.7, -12.9, -7.8),
}
# A through-hole pin on this board stands proud of the face the screen is on.
# Each one has to clear every part on the screen's back by this much, measured
# from the edge of its pad.
PIN_TO_PART = 0.8
# The one exception. One of the Feather's rows cannot be anywhere that misses
# the LCD's flat cable, which is 30 mm wide across the middle of the screen's
# back. A socket pin's tail is 3.2 mm long (HCTL's drawing), so it stands
# 1.6 mm into the 2.5 mm between the boards, 2.0 mm at worst: not enough room
# to leave over the cable. These pins' tails are to be snipped flush before
# the screen goes on. The list of them goes in the build notes.
#
# The cable ends in a connector on the screen's back (the long pale part in
# Adafruit's picture), which is taller than the cable: perhaps 2 mm, it is
# not in their board file. A pin over that is not excused, snipped or not,
# until the real screen has been measured.
#
# The same goes for the low parts on the screen's back: a resistor or a small
# regulator, 1.3 mm tall at most, leaves over a millimetre under a tail that
# has been snipped flush. These are the tall things, which no socket pin may
# stand over whatever is done to its tail.
TALL = ("microSD socket", "EYESPI connector", "LCD cable's connector", "touch cable window", "U2", "U3")
problems, trim_flush, snipped_over = [], [], set()
if SCREEN_TURNED:                                       # half a turn: both of the screen's axes change sign
    SCREEN_BACK = {name: (-x2, -x1, -y2, -y1) for name, (x1, x2, y1, y2) in SCREEN_BACK.items()}
for name, (x1, x2, y1, y2) in SCREEN_BACK.items():
    box(NOTES, x1, -y2, x2, -y1, 0.1)                   # turned over into this board's y-down coordinates
for ref, fp in placed.items():
    if ref in ("J1", "J2") or ref.startswith("H"):      # the screen's own pins and holes
        continue
    if ref == "J20":                                    # the USB-C socket's shell legs are 1.0 mm long (its maker's
        continue                                        # drawing): they end inside this 1.6 mm board and reach nothing
    for pad in fp.Pads():
        if pad.GetAttribute() != pcbnew.PAD_ATTRIB_PTH:
            continue
        px, py = pcbnew.ToMM(pad.GetPosition().x) - OX, pcbnew.ToMM(pad.GetPosition().y) - OY
        reach = max(pcbnew.ToMM(pad.GetSize().x), pcbnew.ToMM(pad.GetSize().y)) / 2 + PIN_TO_PART
        for name, (x1, x2, y1, y2) in SCREEN_BACK.items():
            dx = max(x1 - px, 0, px - x2)
            dy = max(-y2 - py, 0, py + y1)
            if math.hypot(dx, dy) < reach:
                if name not in TALL and ref in ("J10", "J11"):
                    snipped_over.add(name)
                    if f"{ref} pin {pad.GetNumber()}" not in trim_flush:
                        trim_flush.append(f"{ref} pin {pad.GetNumber()}")
                else:
                    problems.append(f"{ref} pad {pad.GetNumber()} at ({px:.2f}, {py:.2f}) is within "
                                    f"{PIN_TO_PART} mm of the screen's {name}")
# While the board is a draft the list is printed and the pictures are still
# drawn, so the problem can be seen. Before anything is ordered it must be empty.
if problems:
    print(f"NOT CLEAR: {len(problems)} pins would sit over parts on the back of the screen:")
    for message in problems:
        print("  " + message)
if trim_flush:
    print(f"tails to be snipped flush ({len(trim_flush)} socket pins, over the screen's {', '.join(sorted(snipped_over))}): {', '.join(trim_flush)}")
with open(os.path.join(HERE, "trim_flush.json"), "w") as f:
    json.dump({"trim": trim_flush, "not_clear": problems}, f)

# ---------------------------------------------------------------- finish
# The connectors and the infrared receiver on the left edge, and the LEDs on the right, sit
# flush with the edge, so their printed outlines run up to it or past it.
# Each line is cut back to 0.4 mm inside the edge, and dropped if nothing of
# it is left.
SILK_IN = HALF_W - 0.4
for fp in board.GetFootprints():
    for item in list(fp.GraphicalItems()):
        if item.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and isinstance(item, pcbnew.PCB_SHAPE):
            if item.GetWidth() < mm(MIN_STROKE):
                item.SetWidth(mm(MIN_STROKE))
            if item.GetShape() != pcbnew.SHAPE_T_SEGMENT:
                continue
            a, b = item.GetStart(), item.GetEnd()
            ax, ay, bx, by = (pcbnew.ToMM(a.x) - OX, pcbnew.ToMM(a.y) - OY, pcbnew.ToMM(b.x) - OX, pcbnew.ToMM(b.y) - OY)
            for side in (-1, 1):                         # the left edge, then the right
                out_a, out_b = side * ax > SILK_IN, side * bx > SILK_IN
                if not (out_a or out_b):
                    continue
                if out_a and out_b or abs(ax - bx) < 1e-6:
                    fp.Remove(item)
                    break
                y_cut = ay + (by - ay) * (side * SILK_IN - ax) / (bx - ax)
                if out_a:
                    item.SetStart(P(side * SILK_IN, y_cut))
                    ax, ay = side * SILK_IN, y_cut
                else:
                    item.SetEnd(P(side * SILK_IN, y_cut))
                    bx, by = side * SILK_IN, y_cut
missing = sorted(set(circuit.PARTS) - set(placed))
if missing:
    sys.exit(f"in circuit.py but not placed: {missing}")
pcbnew.SaveBoard(os.path.join(HERE, "carrier.kicad_pcb"), board)
through = sum(1 for fp in placed.values() for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH)
verdict = (f"{len(problems)} of them NOT clear of the screen's back" if problems
           else f"{len(trim_flush)} over the screen's flat cable (tails to be snipped flush), "
                f"the rest at least {PIN_TO_PART} mm clear of everything on the screen's back")
print(f"all-in-one rev {REV}: {len(placed)} footprints placed, {len(nets)} nets, "
      f"{through} through-hole pads, {verdict}; no tracks yet")
