"""Generate the AutoFOV all-in-one board, revision 1.8 (carrier.kicad_pcb).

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
downwards. The bottom edge is the one the screen's SPI header row runs along,
and the Feather's USB socket is flush with it.

How the board is laid out:
  right half        the Feather on its two sockets, with the 5 V converter in
                    the space underneath it
  left edge         six connectors, top to bottom: spare QT, limit switches,
                    camera, motor, USB-C power, sensors
  beside them       each connector's own parts: the limit filters, the shutter
                    optocoupler, the motor driver, the power-delivery chip and
                    the input protection
  top strip         the three small through-hole headers (infrared receiver,
                    distance-sensor reset, hardware stop), the one place where
                    pins can go through without meeting anything on the
                    screen's back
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
# red LED swapped, the jacks riveted down with vias.
REV = "1.8"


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
    # The on/off push button: four gull-wing pads at its sides, two at the
    # back, and the plunger standing 4.3 mm out of the front.
    "XKB5858_side": lambda: jlc_footprint("C780036", "XKB5858_side", body=(-2.9, -9.47, 2.9, 0.63)),
    # The side-looking infrared receiver: four pads in a row under the back
    # of the body, the body 2.5 mm deep in front of them and the two lenses
    # 0.7 mm proud of that (Vishay's drawing, datasheet page 7).
    # A side-emitting LED: two pads under the back of the body, the body
    # 0.9 mm in front of them, shining out of that front face.
    "LED_side_1606": lambda: jlc_footprint("C965866", "LED_side_1606", body=(-0.85, -0.86, 0.85, 0.25)),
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
MOTOR_Y = 6.0
MOTOR_X = -HALF_W + 0.65 + 5.35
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
# The sockets are ordinary single-row through-hole strips, so their pins come
# through to the face the screen is on, 1.6 mm into the 2.5 mm between the
# boards. The Feather is as far right as it can go with the sockets
# still inside the board: there the whole long row clears everything on the
# screen's back, and only the short row stands over anything, namely the
# LCD's flat cable. That is checked, and reported, at the end of this file.
SHORT_X, LONG_X = 3.38, 23.70     # the Feather's two rows of pins
USB_EDGE = HALF_H
SHORT_PIN1, LONG_PIN1 = USB_EDGE - 16.51, USB_EDGE - 6.35      # BAT and RST, the pins nearest the USB end
J10 = place("J10", SHORT_X, SHORT_PIN1, 180)                   # pad 1 is BAT; the row runs up the board from it
J11 = place("J11", LONG_X, LONG_PIN1, 180)                     # pad 1 is RST
expect(J10, 1, SHORT_X, 24.13)
expect(J10, 12, SHORT_X, -3.81)
expect(J11, 1, LONG_X, 34.29)
expect(J11, 16, LONG_X, -3.81)
FEATHER_X = (SHORT_X + LONG_X) / 2
# The Feather's outline, for the picture: 22.86 mm wide; 50.8 mm long
# (Adafruit) or 52.3 mm (Unexpected Maker), the extra at the antenna end.
box(NOTES, FEATHER_X - 11.43, USB_EDGE - 50.8, FEATHER_X + 11.43, USB_EDGE)
line(NOTES, FEATHER_X - 11.43, USB_EDGE - 52.3, FEATHER_X + 11.43, USB_EDGE - 52.3)
text("Feather above (USB at this edge)", FEATHER_X, 5.0, 1.2, NOTES, rot=90)
# On the silkscreen itself: the Feather's four corners and the names of the
# pins at each end of each row, so that it cannot be put in turned round or
# one pin along without that showing.
for cx_, sx in ((FEATHER_X - 11.43, 1), (FEATHER_X + 11.43, -1)):
    line(pcbnew.F_SilkS, cx_, USB_EDGE - 50.8, cx_ + sx * 1.5, USB_EDGE - 50.8)
    line(pcbnew.F_SilkS, cx_, USB_EDGE - 50.8, cx_, USB_EDGE - 49.3)
    # at the USB end a flat tick only: an upright one would cross the screen row's pins
    line(pcbnew.F_SilkS, cx_, USB_EDGE - 0.5, cx_ + sx * 1.5, USB_EDGE - 0.5)
text("BAT", SHORT_X - 3.1, 24.13 - 0.6, 1.0)
text("SDA", SHORT_X - 3.1, -3.81 - 0.6, 1.0)
text("RST", LONG_X + 5.6, 34.29 - 0.6, 1.0)
text("TX", LONG_X - 2.9, -1.27 - 0.6, 1.0)
# The Feather's own on-board antenna is the one in use. No copper on any
# layer under it or for 6 mm beyond its end, for whatever good that does with
# the LCD's metal back 4 mm behind it. Nothing noisy is placed in the quarter
# of the board beyond it either.
ANT = (FEATHER_X - 11.43, USB_EDGE - 56.8, HALF_W, USB_EDGE - 45.6)
no_copper(*ANT)
box(NOTES, *ANT)
text("antenna: no copper", (ANT[0] + ANT[2]) / 2, (ANT[1] + ANT[3]) / 2 - 0.6, 1.0, NOTES)

# ---------------------------------------------------------------- the left edge: six connectors
# Each opens to the left.
# Their widths along the edge use most of the 69 mm between the two corner
# holes' washers, so the order is fixed by what fits: the USB-C socket's four shell pins are through-hole, and y = 19 is
# the one stretch of this edge where all four clear the parts on the screen's
# back.
QT_X = -27.9                # a JST SH's mouth 0.8 mm inside the edge
JACK_X = -HALF_W + 6.5      # a jack's body front at the edge and its 2 mm collar outside it, to go through a case wall
# The two jacks are 12.6 mm apart, so that two plug bodies fit side by side
# (found too close by the review).
QT_Y, LIMIT_Y, CAM_Y, USB_Y, IR_Y = -29.6, -20.6, -8.0, 19.05, 30.8
J4 = place("J4", QT_X, QT_Y, 270)                       # the sensors' QT socket
J22 = place("J22", JACK_X, LIMIT_Y)                     # limit switches
J8 = place("J8", JACK_X, CAM_Y)                         # camera shutter
J21 = place("J21", MOTOR_X, MOTOR_Y, 270)               # motor: coil A on the top two pads, coil B on the bottom two
J20 = place("J20", -HALF_W + 3.2, USB_Y, 270)           # USB-C power: the board's edge where its maker draws it, 0.5 mm behind its front face
expect(J4, 1, QT_X + 2.0, QT_Y - 1.5)                   # GND is the top contact in this view
# The infrared receiver, in the bottom corner of the same edge: lying on its
# side, its lenses 0.1 mm inside the edge and looking out to the left. It is
# as low as the corner screw's head allows, to be as far as it can be from
# the USB-C plug above it. Its supply filter is beside it.
IR_X = -HALF_W + 0.1 + 2.56
U2 = place("U2", IR_X, IR_Y, 90)
block_model(U2, "ir_receiver", [(-3.4, -1.86, 3.4, 0.64, 0, 3.0, BLACK),
                                (-2.75, -2.56, -0.65, -1.86, 0.5, 2.6, (0.25, 0.05, 0.05)),
                                (0.65, -2.56, 2.75, -1.86, 0.5, 2.6, (0.25, 0.05, 0.05))])
expect(U2, 2, IR_X, IR_Y - 0.64)                        # its supply pad; the output is the one below it
place("C44", -25.4, IR_Y - 1.4, 0)
place("R44", -25.4, IR_Y + 0.8, 0)
text("IR", -25.4, IR_Y + 2.9, 1.2, bold=True)
# What the picture shows for it: a box open at the mouth, with the four pins inside.
block_model(J21, "motor_socket", [(-6.2, -2.45, 6.2, -0.6, 0, 6.1, CREAM), (-6.2, -0.6, 6.2, 5.35, 0, 0.8, CREAM),
                                  (-6.2, -0.6, 6.2, 5.35, 5.3, 0.8, CREAM), (-6.2, -0.6, -5.4, 5.35, 0.8, 4.5, CREAM),
                                  (5.4, -0.6, 6.2, 5.35, 0.8, 4.5, CREAM)]
            + [(x - 0.32, -0.6, x + 0.32, 4.6, 2.7, 0.64, METAL) for x in (-3.75, -1.25, 1.25, 3.75)])
for jack in (J22, J8):
    block_model(jack, "jack_3.5mm", [(-8.5, -3.0, 3.6, 3.0, 0, 5.0, BLACK)])
expect(J21, 1, MOTOR_X + 3.8, MOTOR_Y - 3.75)
expect(J21, 4, MOTOR_X + 3.8, MOTOR_Y + 3.75)
expect(J20, "A5", -HALF_W + 3.2 + 4.04, USB_Y - 1.25)   # CC1
for fp, y in ((J22, LIMIT_Y), (J8, CAM_Y)):
    expect(fp, "T", JACK_X + 3.85, y - 3.25)            # the tip contact is the innermost of the three in a row
    # The jack's two locating pegs are 0.75 mm across. KiCad's footprint
    # gives them 1.6 mm holes, loose enough for the jack to sit crooked; the
    # board house's own footprint has 1.2 mm.
    for pad in fp.Pads():
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            pad.SetDrillSize(pcbnew.VECTOR2I(mm(1.2), mm(1.2)))
            pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(1.2), mm(1.2)))
text("QT", -23.6, -34.7, 1.2, bold=True)
text("LIMIT", -12.5, -23.3, 1.2, bold=True)
text("CAM", -14.3, -5.7, 1.2, bold=True)
text("MOTOR", -24.6, -2.9, 1.2, bold=True)
text("USB PD", -16.0, 27.9, 1.0)

# ---------------------------------------------------------------- everything else
# (reference, x, y, turned anticlockwise). Grouped by the connector each
# serves, in the order the connectors stand along the edge.
# The on/off push button in the top right-hand corner: its body's front on
# the edge and its plunger standing 4.3 mm outside it (2 mm less when it is
# pressed in, which is on).
SW_X, SW_Y = HALF_W - 5.2, -29.0
SW1 = place("SW1", SW_X, SW_Y, 270)
block_model(SW1, "push_switch", [(-2.9, -5.17, 2.9, 0.63, 0, 5.8, BLACK), (-1.8, -9.4, 1.8, -5.17, 1.1, 3.6, (0.92, 0.92, 0.9))])
expect(SW1, 2, SW_X + 0.1, SW_Y - 4.25)
text("POWER", SW_X - 7.2, SW_Y - 1.3, 1.2, bold=True)
text("in = on", SW_X - 7.2, SW_Y + 0.7, 1.0)

# Three side-emitting LEDs on the right-hand edge, their faces 0.1 mm inside
# it and shining out to the right: white (every shutter pulse), yellow and
# red (the firmware's), top to bottom. Each has its resistor beside it; Q24
# switches the white one.
LED_X = HALF_W - 0.1 - 0.86
for ref, res, y, colour in (("D24", "R46", -1.5, (0.95, 0.95, 0.9)), ("D25", "R47", 1.5, (0.95, 0.8, 0.1)),
                            ("D26", "R48", 4.5, (0.85, 0.1, 0.1))):
    led = place(ref, LED_X, y, 270)
    block_model(led, "led_" + ref, [(-0.85, -0.86, 0.85, 0.25, 0, 0.6, colour)])
    expect(led, 2, LED_X, y + 0.81)                      # anode below, cathode above; the lit face toward the edge
    place(res, 27.3, y, 0)
place("Q24", 27.5, 8.2, 0)
text("LEDS", 28.2, -1.5 - 3.1, 1.0, bold=True)

for ref, x, y, rot in (
    # limit switches: pull-up, series resistor and capacitor for each line
    ("R40", -13.6, -21.0, 0), ("R41", -10.2, -21.0, 0), ("C40", -6.8, -21.0, 0),
    ("R42", -13.6, -18.6, 0), ("R43", -10.2, -18.6, 0), ("C41", -6.8, -18.6, 0),
    # camera shutter: the optocoupler with its transistor side toward the jack,
    # the resistor that keeps a floating pin from firing it, and the solder
    # link that would join the focus ring to the shutter line
    ("U1", -9.6, -10.5, 180), ("R3", -2.8, -10.5, 90), ("R37", -0.6, -10.5, 90), ("JP2", -14.6, -14.9, 0),
    # motor driver. Down its left side and round the two corners the pins run:
    # OA2, supply, sense A, OA1, (unused), OB1, sense B, supply, OB2. The parts
    # to its left stand in that same order from top to bottom, and so do the
    # header's pins, so that no track on that side has to cross another:
    # OA2's lane, the upper supply capacitor, sense resistor A, the OA1 and
    # OB1 lanes, sense resistor B, the lower supply capacitor, OB2's lane.
    # Each of those parts has the pad that goes to the chip nearest the chip.
    ("U22", -10.5, 6.0, 0),
    ("C35", -6.8, -3.6, 0),                                      # the 100 uF can
    # Between the header's pads and the chip there is a strip 3.5 mm wide.
    # The two sense resistors stand upright in it, each with its sense end
    # level with its pin and a gap between them for the two middle motor
    # tracks. The two supply capacitors stand off the chip's top-left and
    # bottom-left corners, supply end toward the chip, and the ceramic
    # reservoir is above them.
    ("C37", -14.1, -2.0, 180),
    ("C33", -13.45, 1.2, 90), ("C36", -8.6, 0.9, 0),
    ("R30", -15.4, 3.1, 90), ("R31", -15.4, 8.9, 270),         # sense resistors
    ("C34", -13.45, 10.8, 270), ("C30", -10.2, 12.2, 0), ("C31", -7.0, 12.2, 0),
    ("C32", -6.3, 7.0, 90),                                      # the chip's own 5 V: ground end beside its ground pins
    ("R33", -5.3, 4.0, 0), ("R36", -4.9, 1.6, 0), ("TP1", -4.6, 10.2, 0),
    # the hardware stop: the transistor that switches the driver on, the
    # pull-up that keeps it off, and the gate's pull-down and capacitor
    ("Q21", -1.4, 6.0, 0), ("R32", -1.4, 9.0, 0), ("R35", -1.4, 2.9, 0), ("C42", -1.4, 1.3, 0),
    ("JP3", -0.3, -1.0, 0),                                      # the solder link that lets the motor run at all
    # the switch on the sensor sockets' power, with its gate parts
    # (in the open space at the top, clear of the QT socket: put right in front
    # of the socket they left its four wires no room to fan out)
    ("Q22", -3.0, -26.6, 0), ("R38", 0.6, -28.2, 0), ("R39", 0.6, -26.6, 0), ("C43", 0.6, -25.0, 0),
    ("C1", -3.0, -30.2, 0), ("R45", 4.2, -26.6, 0), ("Q23", -3.0, -22.9, 0),
    # the three parts that let the firmware switch the whole board off and on again
    ("R49", 4.2, -28.2, 0), ("C45", 4.6, -30.2, 0), ("Q25", 8.2, -27.4, 0),
    # the I2C pull-ups
    ("R51", 0.0, -6.0, 0), ("R52", 0.0, -7.6, 0),
    # static protection for the USB-C socket's small pins, and the two links to the power-delivery chip's I2C pins
    ("D27", -19.5, 24.6, 0), ("D28", -14.5, 24.6, 0), ("JP4", -10.6, 26.3, 0), ("JP5", -21.5, 27.7, 0),
    # the limit interlock: the selector, its capacitor, the diode into the enable gate, the pull-down on DIR
    ("U3", 8.0, 6.0, 0), ("D29", 8.0, 9.6, 0), ("C46", 11.8, 5.2, 0), ("R50", 11.8, 6.9, 0),
    # power in. The chip that talks to the charger is turned so that its
    # supply and data pins face the socket, 4 mm away; its CC pins are on the
    # far side and their two tracks go round. To its right, top to bottom: the
    # "charger agreed" LED, the resistor that sets 15 V, the fuse, then the
    # soft-start transistor and its parts.
    ("U20", -15.0, 19.0, 270), ("C20", -20.7, 14.6, 0),
    ("D21", -8.6, 14.3, 0), ("R21", -5.2, 14.3, 0), ("R20", -9.5, 16.5, 0),
    ("F1", -5.0, 17.4, 0),
    ("Q20", -6.0, 21.4, 0), ("R22", -2.8, 21.4, 90), ("R23", -2.8, 24.4, 90), ("C21", -9.8, 23.9, 0),
    ("D20", -5.9, 24.6, 0),
    # bottom left: test pads, the screen's supply link, and the surge clamp
    ("TP2", -17.5, 29.0, 0), ("TP3", -14.0, 29.0, 0), ("TP4", -10.5, 29.0, 0),
    ("JP1", -5.0, 28.8, 0), ("C2", -2.6, 33.4, 0), ("R4", -21.6, 34.6, 0),
    ("D22", -8.5, 33.9, 0),
    # under the Feather: the motor-supply divider and the stop link's resistor
    ("R24", 8.0, 13.0, 0), ("C22", 11.4, 13.0, 0), ("R25", 14.8, 13.0, 0), ("R34", 7.6, 16.4, 0),
    # The 5 V converter, laid out by TI's rules (its datasheet, section 12).
    # The two input capacitors stand hard against the chip's supply and
    # ground pins, the small one nearest, each with its supply end level with
    # the supply pin: that loop carries the switching edges. The two feedback
    # resistors sit right above the feedback pin, so the long track is the
    # quiet 5 V sense line and not the feedback node. The soft-start and
    # bootstrap capacitors are each beside their own pin. The coil stands
    # upright to the right with its switching end nearest the chip, and the
    # output capacitors are under its other end.
    ("U21", 11.0, 24.25, 0),
    ("C24", 8.6, 24.75, 270), ("C23", 6.6, 24.75, 270),
    ("R27", 10.6, 21.4, 180), ("R26", 13.6, 21.4, 180),
    ("C28", 13.9, 23.3, 0), ("C25", 13.6, 25.6, 270),
    ("L1", 18.0, 28.6, 270),
    ("C26", 17.2, 34.9, 180), ("C27", 12.4, 34.9, 0),
    ("D23", 7.2, 31.0, 270),                                     # to the Feather's USB pin: cathode toward it
):
    place(ref, x, y, rot)

# The driver's supply and motor pins are down its left side, top to bottom:
# VS, BRA, OA1, unused, OB1, BRB, VS.
# Its ground pad has nine vias in it, so it gets solder paste over about 60 %
# of its area, not all of it: a full print floats a chip this size.
placed["U22"].FindPadByNumber("29").SetLocalSolderPasteMarginRatio(-0.11)
expect(placed["U22"], 22, -13.0, 4.5)
expect(placed["U22"], 28, -13.0, 7.5)
expect(placed["U22"], 1, -12.0, 8.5)                     # OB2, first pin of the bottom row
expect(placed["U1"], 4, -14.36, -9.23)                   # the optocoupler's collector, toward the camera jack
expect(placed["U20"], 1, -18.0, 17.0)                    # the power-delivery chip's supply pin, top of the side facing the socket
expect(placed["U20"], 7, -12.0, 20.0)                    # and its CC1 pin, on the far side
expect(placed["U21"], 3, 11.0 - 0.74, 24.5)              # the converter's supply pin, level with its capacitors' supply ends
expect(placed["C24"], 1, 8.6, 24.75 - 0.775)
expect(placed["C23"], 1, 6.6, 24.75 - 1.475)
expect(placed["R27"], 1, 10.6 + 0.825, 21.4)             # the feedback resistor's feedback end, above the feedback pin

text("RUN", -0.3, -2.95, 1.0, bold=True)                # beside the motor's solder link
for label, ref in (("VM", "TP2"), ("5V", "TP3"), ("G", "TP4")):
    x, y = pad_xy(placed[ref], 1)
    text(label, x, y + 1.7, 1.0)
text("TFT VIN", -5.0, 26.6, 1.0)
text("3V", -8.2, 28.2, 1.0)
text("5V", -1.8, 28.2, 1.0)
text(f"AutoFOV all-in-one rev {REV}", 14.0, -22.5, 1.5, bold=True)
# The back, where the screen goes. Its outline, holes and two header rows are
# the same turned end for end, so the back says which way round it goes: the
# screen's own pin names beside the row that carries them, and the outline of
# its microSD socket, which must end up at this end. (From the review.)
text("SCREEN ON THIS FACE", 3.0, -28.6, 1.5, pcbnew.B_SilkS, bold=True, mirror=True)
SCREEN_PIN_NAMES = ("GND", "Vin", "3Vo", "CLK", "MISO", "MOSI", "CS", "D/C", "RST", "Lite",
                    "GND", "IRQ", "SDA", "SCL", "IM3", "IM2", "IM1", "IM0", "CCS", "CD")
for i, name in enumerate(SCREEN_PIN_NAMES):
    if i == 0:
        continue                        # the first pin's label would land on a socket pin; "Vin" beside it places the row
    text(name, 24.13 - 2.54 * i, 34.4, 1.0, pcbnew.B_SilkS, rot=90, mirror=True)
text("SCREEN'S SPI ROW", -6.0, 30.6, 1.0, pcbnew.B_SilkS, mirror=True)
text("SCREEN'S 8-BIT ROW", 12.0, -35.4, 1.0, pcbnew.B_SilkS, mirror=True)
box(pcbnew.B_SilkS, -28.8, -26.0, -7.9, -11.4)
text("SCREEN'S microSD", -18.3, -14.2, 1.0, pcbnew.B_SilkS, mirror=True)
text("SOCKET HERE", -18.3, -12.6, 1.0, pcbnew.B_SilkS, mirror=True)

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
OVER_THE_CABLE = "LCD flat cable"
problems, trim_flush = [], []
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
                if name == OVER_THE_CABLE and ref in ("J10", "J11"):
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
    print(f"over the screen's flat cable, tails to be snipped flush: {', '.join(trim_flush)}")
with open(os.path.join(HERE, "trim_flush.json"), "w") as f:
    json.dump({"trim": trim_flush, "not_clear": problems}, f)

# ---------------------------------------------------------------- finish
# The connectors on the left edge and the infrared receiver on the right sit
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
