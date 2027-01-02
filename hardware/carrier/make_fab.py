"""Write the parts list and the placement list for the routed board.

Run by make_fab.sh, with KiCad's own Python, after the board has been placed,
routed and checked:

    python3 make_fab.py        reads carrier.kicad_pcb, circuit.py and
                               jlc_library/, writes fab/bom.csv,
                               fab/placement.csv and fab/READ_ME_FIRST.txt

Both lists are in the layout JLCPCB's assembly service takes.

The placement list has to say where each part's centre is and how far it is
turned, and both only mean something relative to how the part lies in the
board house's own drawing of it. So for every part number on the board this
script lays the board house's footprint (jlc_library/<number>.json, fetched
from the library their placement uses) over this board's pads, tries it at 0,
90, 180 and 270 degrees, and keeps the turn at which each numbered pad lands
on its own pad. The same fit gives the point their drawing calls its centre.
A part whose pads do not land within 0.35 mm is reported and stops the run.
"""
import csv
import json
import math
import os
import sys

import pcbnew

import circuit

HERE = os.path.dirname(os.path.abspath(__file__))
LIBRARY = os.path.join(HERE, "jlc_library")
FAB = os.path.join(HERE, "fab")
OX, OY = 150.0, 100.0
FIT = 0.35                      # a pad may be this far from where the board house's drawing puts it, mm
# Parts allowed a wider fit than FIT, each for a stated reason. None at present.
WIDER_FIT = {}
# The two libraries do not number a diode's ends the same way. KiCad's diode
# and LED footprints call the cathode pad 1. The board house's red LED calls
# its anode pin 1. Matched by number it would be fitted backwards, so any
# part whose pins the board house NAMES as anode and cathode is matched by
# those names: cathode to our pad 1, anode to our pad 2.
CATHODE, ANODE = {"K", "C", "CAT", "CATHODE", "-"}, {"A", "AN", "ANODE", "+"}
UNIT = 0.254                    # the library's unit is 10 mil

board = pcbnew.LoadBoard(os.path.join(HERE, "carrier.kicad_pcb"))
if not any(t.GetClass() == "PCB_TRACK" for t in board.GetTracks()):
    sys.exit("carrier.kicad_pcb has no tracks; route it first (./draw.sh route)")
M = pcbnew.ToMM
placed = {fp.GetReference(): fp for fp in board.GetFootprints()}


def turn(x, y, degrees):
    """A point turned anticlockwise as drawn (y runs downwards)."""
    a = math.radians(degrees)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def our_pads(fp):
    """This board's copper pads of one part, in the footprint's own frame
    (as if it stood unturned at the origin): [(number, x, y)]."""
    px, py, theta = M(fp.GetPosition().x), M(fp.GetPosition().y), fp.GetOrientationDegrees()
    out = []
    for p in fp.Pads():
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH or not (p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu)):
            continue
        x, y = turn(M(p.GetPosition().x) - px, M(p.GetPosition().y) - py, -theta)
        out.append((p.GetNumber(), x, y))
    return out


def their_pads(number):
    """The board house's pads for a part number, about its own origin."""
    path = os.path.join(LIBRARY, number + ".json")
    if not os.path.exists(path):
        return None
    data = json.load(open(path)).get("result")
    if not data:
        return None
    names = {}                      # the board house's pin number -> the name its symbol gives that pin
    for s in data["dataStr"]["shape"]:
        if s.startswith("P~"):
            parts = s.split("^^")
            if len(parts) > 3:
                names[parts[0].split("~")[3]] = parts[3].split("~")[4].upper()
    rename = {}
    if len(names) == 2 and set(names.values()) <= (CATHODE | ANODE) and len(set(names.values())) == 2:
        rename = {n: ("1" if name in CATHODE else "2") for n, name in names.items()}
    shapes = data["packageDetail"]["dataStr"]
    ox, oy = float(shapes["head"]["x"]), float(shapes["head"]["y"])
    out = []
    for s in shapes["shape"]:
        f = s.split("~")
        if f[0] == "PAD":
            out.append((rename.get(f[8], f[8]), (float(f[2]) - ox) * UNIT, (float(f[3]) - oy) * UNIT))
    return out


def middle(points):
    xs, ys = [p[1] for p in points], [p[2] for p in points]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def fit(ours, theirs):
    """The quarter-turn of the board house's footprint that puts its pads on
    ours, how far out the worst pad is, and where its origin lands in our
    footprint's frame. Pads are matched by number where the two drawings use
    the same numbers, and by position where they do not (connectors)."""
    our_numbers, their_numbers = {p[0] for p in ours}, {p[0] for p in theirs}
    by_number = len(our_numbers & their_numbers) >= max(2, len(our_numbers) // 2)
    results = []
    for degrees in (0, 90, 180, 270):
        turned = [(n,) + turn(x, y, degrees) for n, x, y in theirs]
        (ax, ay), (bx, by) = middle(ours), middle(turned)
        dx, dy = ax - bx, ay - by
        moved = [(n, x + dx, y + dy) for n, x, y in turned]
        worst = 0.0
        if by_number:
            for n in our_numbers & their_numbers:
                worst = max(worst, min(math.hypot(x1 - x2, y1 - y2)
                                       for m1, x1, y1 in ours if m1 == n for m2, x2, y2 in moved if m2 == n))
        else:
            for _, x1, y1 in ours:
                worst = max(worst, min(math.hypot(x1 - x2, y1 - y2) for _, x2, y2 in moved))
            for _, x2, y2 in moved:
                worst = max(worst, min(math.hypot(x1 - x2, y1 - y2) for _, x1, y1 in ours))
        results.append((worst, degrees, (dx, dy)))
    results.sort()
    return results[0], results[1], by_number


def ref_order(ref):
    letters = ref.rstrip("0123456789")
    return letters, int(ref[len(letters):])


fitted = {r: p for r, p in circuit.PARTS.items() if p["lcsc"] and p["lcsc"] != circuit.TBD}
no_number = sorted((r for r, p in circuit.PARTS.items() if p["lcsc"] == circuit.TBD), key=ref_order)
by_hand = sorted((r for r, p in circuit.PARTS.items() if p["lcsc"] is None and not r.startswith(("H", "TP", "JP"))),
                 key=ref_order)

# ---------------------------------------------------------------- how each part number lies in the board house's library
lie = {}            # part number -> (turn, origin offset in our footprint's frame)
problems, notes = [], []
print("part number   turn   worst pad   matched by   parts")
for number in sorted({p["lcsc"] for p in fitted.values()}):
    refs = sorted((r for r, p in fitted.items() if p["lcsc"] == number), key=ref_order)
    theirs = their_pads(number)
    if theirs is None:
        problems.append(f"{number} ({', '.join(refs)}): no footprint in jlc_library/")
        continue
    (worst, degrees, offset), (second, _, _), by_number = fit(our_pads(placed[refs[0]]), theirs)
    lie[number] = (degrees, offset)
    print(f"{number:12} {degrees:5d}   {worst:6.2f} mm   {'number' if by_number else 'position':10}   {', '.join(refs)}")
    if worst > WIDER_FIT.get(number, FIT):
        problems.append(f"{number} ({', '.join(refs)}): its pads are {worst:.2f} mm from the board house's at the best turn")
    elif second - worst < 0.05:
        notes.append(f"{', '.join(refs)} ({number}): the board house's footprint fits equally well at two turns, "
                     f"so its direction has to be confirmed in the order form's preview")
if problems:
    sys.exit("the placement list was not written:\n  " + "\n  ".join(problems))

# ---------------------------------------------------------------- the two lists
os.makedirs(FAB, exist_ok=True)
groups = {}
for ref, p in fitted.items():
    groups.setdefault((p["value"], p["footprint"], p["lcsc"]), []).append(ref)
with open(os.path.join(FAB, "bom.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
    for (value, footprint, number), refs in sorted(groups.items(), key=lambda item: ref_order(sorted(item[1], key=ref_order)[0])):
        w.writerow([value, ",".join(sorted(refs, key=ref_order)), footprint, number])
with open(os.path.join(FAB, "placement.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for ref in sorted(fitted, key=ref_order):
        fp = placed[ref]
        degrees, (dx, dy) = lie[fitted[ref]["lcsc"]]
        theta = fp.GetOrientationDegrees()
        ex, ey = turn(dx, dy, theta)                     # the board house's centre, on the board
        x, y = M(fp.GetPosition().x) + ex, M(fp.GetPosition().y) + ey
        w.writerow([ref, f"{x:.3f}mm", f"{-y:.3f}mm", "Top", f"{(theta + degrees) % 360:.0f}"])

# ---------------------------------------------------------------- what the order still needs a person for
# A board laid out differently says so in hints.json, beside its make_board.py.
hints = json.load(open(os.path.join(HERE, "hints.json"))) if os.path.exists(os.path.join(HERE, "hints.json")) else {}
kinds = len(groups)
lines = [
    f"AutoFOV all-in-one board, revision {hints.get('rev', '1.9')}: manufacturing files",
    "",
    "This board has not been built yet. The files are complete and consistent with",
    "each other. Four rounds of independent review (electrical; mechanical and",
    "connectors) have been through the design, the last on revision 1.9-S, and",
    "neither of that pair found anything that would stop it working. Their",
    "findings are taken in. What changed in answer to them has been checked by",
    "KiCad's rules but not reviewed again. Two circuits were at that point worked",
    "out on paper only: the software reset, and the gentler switch-on for the power",
    "button (both since simulated: see revision 2.1-S below). Nothing has been built.",
    "",
    "Revision 2.0-S then turned the screen half a turn on the board, so that with",
    "the picture the right way up every socket is on the user's left, and moved the",
    "Feather, the motor driver, the motor socket and the infrared receiver to suit.",
    "The circuit is the same; the layout of the upper two thirds of the board is",
    "new, and so is all the routing.",
    "",
    "Revision 2.1-S (31 December 2026) added headroom, at the owner's asking: an I/O",
    "expander chip (U4, eight slow lines on the I2C bus) that takes over the blue LED,",
    "can reset the screen and reads the charger's 'agreed' line, with five spare",
    "lines on numbered pads; the motor driver's fault and stall line, on the Feather",
    "pin the blue LED had. The soft start, the sensors' power switch and the software",
    "reset were simulated across the spread of their transistors",
    "(../../carrier/sim/simulate.py) and all three hold; they still want a scope on",
    "the first board. The board was routed again, and a fifth independent review went",
    "through this revision. It found no wiring error. It also turned back two changes",
    "this revision first made: smaller sense resistors, for more motor current (the",
    "driver chip cannot hold more than the 1.35 A it already had), and leaving the",
    "I2C pull-ups off (they are needed when no charger is plugged in).",
    "",
    "Revision 2.2-S (1 January 2027) made the camera jack (J8) a 2.5 mm one, which is",
    "what the MJKZZ's camera port is, so the camera lead in use plugs straight in.",
    "It was a 3.5 mm jack before. The limit-switch jack (J22) is still 3.5 mm, as the",
    "MJKZZ's is. The full-size drawing (carrier_1to1.pdf) became a US Letter page with",
    "a 50 mm and a 2 inch check line: the A4 page it was printed small on Letter paper.",
    "",
    "Revision 2.3-S (the same day) changed which 2.5 mm jack. The first one chosen,",
    "SHOU HAN's PJ-242 (C431536), the board house lists as difficult to assemble and",
    "set to a quantity of nought on the order form. This one is Korean Hroparts'",
    "PJ-226-4A (C145820), from the maker of the limit jack, which the board house",
    "fits without remark. It is wired from its maker's drawing: the tail pad at the",
    "back is the tip (the shutter line), the pad half way along is the ring (the",
    "focus line, open unless JP2 is bridged), and the pair at the mouth are both on",
    "the camera's common, so the sleeve is right whichever of that pair it is. If the",
    "tip and the ring turned out to be the other way round, bridging JP2 would put",
    "it right. An independent check of the wiring against the maker's drawing, the",
    "board house's footprint and photographs of the part agreed with it, and was",
    "least sure of one thing: that the plug's ring lands on the half-way pad (3) and",
    "not on a mouth pad. So when the boards arrive, before connecting a camera and",
    "before JP2 is ever bridged, put a meter on a plug pushed into the jack: tip to",
    "the tail pad, ring to the half-way pad, sleeve to both mouth pads, and the ring",
    "NOT joined to the mouth pads. (If the ring did reach a mouth pad, a bridged JP2",
    "would hold the shutter closed.)",
    "",
    "What is here",
    "  carrier_gerbers.zip   4 copper layers (front, inner 1 ground, inner 2 3.3 V, back),",
    "                        solder mask, silkscreen, paste, outline and drill files",
    "  bom.csv               parts list for JLCPCB assembly",
    "  placement.csv         where each fitted part goes and how far it is turned",
    "  drc_report.txt        KiCad's design-rule report for this exact board",
    "  ../carrier_1to1.pdf   the board at full size, for a paper fit against the screen",
    "",
    f"The board house would fit {len(fitted)} parts of {kinds} kinds.",
    "",
    "Before ordering",
]
if no_number:
    lines += [f"  * {len(no_number)} parts have no part number yet and are NOT in the lists: " + ", ".join(no_number) + "."]
trim_notes = json.load(open(os.path.join(HERE, "trim_flush.json")))
trim, not_clear = trim_notes["trim"], trim_notes["not_clear"]
lines += ["  * Order as a 4-layer board, 1.6 mm, with the inner layers in the order above, and",
          "    ask for 1 oz copper on the inner layers if it is offered: the motor driver",
          "    sheds its heat into the inner ground layer. If choosing it switches the",
          "    assembly from Economic to Standard, leave it at the standard copper.",
          ] + ([
          "  * Three parts are through-hole and fitted by the board house: the power button",
          "    (SW1) and the Feather's two socket strips (J10, J11; ordinary ones, 8.5 mm",
          "    high). That is their through-hole service, which costs a little more than",
          "    surface-mount alone. Their pins' tails stand out of the back of the board as",
          "    it arrives, and the sockets' have to be snipped flush (see below).",
          ] if circuit.SOCKETS_FITTED else [
          "  * The one through-hole part the board house would fit is the power button",
          "    (SW1). That is their through-hole service, which costs a little more than",
          "    surface-mount alone.",
          "  * The Feather's two socket strips (J10, J11) are NOT fitted: they are low ones,",
          "    5 mm high, bought separately and soldered by hand (Adafruit's 'short Feather",
          "    headers', a 12 and a 16 position strip, are the pair). The board house stocks",
          "    5 mm strips only up to ten positions, and two will not stand end to end.",
          ]) + [
          "  * Order it GREEN. On a four-layer board the Economic assembly service is offered",
          "    in green only, 1.6 mm thick, with HASL or ENIG, for 2 to 50 boards and the",
          "    standard layer stack-up (the board house's own table, 1 January 2027). Any",
          "    other colour switches the form to Standard without saying why: white did.",
          "  * Every part was chosen from those the board house allows on its Economic",
          "    assembly service, which needs no rails on the board's edges. Economic is the",
          "    only way this board can be assembled as it is: Standard wants rails and a",
          "    board at least 70 mm wide, and at 62.5 mm the rails would have to go on the",
          "    left and right edges, where the jacks, the power button and the LEDs stand",
          "    at or past the edge. Any option that switches the form to Standard is one",
          "    to leave out.",
          "  * Put this in the order's remark, because the board house publishes no rule",
          "    about it: 'Single boards, no rails. J8 and J22 overhang the left edge by",
          "    1.85 mm; SW1 overhangs the right edge by 1.0 mm, its plunger by 3.5 mm.",
          "    D24, D25, D26: cathode mark toward the upper pad, lens toward the board",
          "    edge.' If they offer to add tooling holes, let them choose the places.",
          "  * Choose 'plugged' vias if it can be had on Economic. About thirty vias stand",
          "    a quarter of a millimetre from a pad of their own net, close enough that",
          "    a plain tented via may be left open beside the solder.",
          "  * Check every turned part in the order form's preview against its pin-1 mark."]
lines += ["  * " + n[0].upper() + n[1:] + "." for n in notes]
if not_clear:
    lines += ["  * NOT SETTLED: these pins stand over the connector that the screen's flat cable",
              "    plugs into, which is taller than the cable and whose height is not known:"]
    lines += ["      " + n for n in not_clear]
    lines += ["    Measure the real screen before soldering it on (step 1 below). If the connector",
              "    stands more than about 1.5 mm proud, this layout needs taller header plastic",
              "    between the boards, or a different layout."]
lines += ["  * The LED (D21), the three side LEDs and the diodes are matched to the board house's drawings",
          "    by which end it names the cathode. The 100 uF capacitor (C35) is matched by",
          "    pad number: its positive end is pad 1, the left-hand pad on this board, and",
          "    the plus mark in the preview should be at that end.",
          "  * The three side LEDs (D24, D25, D26) must face outward: in the preview their",
          "    bodies hang toward the right-hand edge, pads behind them, and each one's",
          "    cathode mark is at its upper end. Their maker's datasheet shows the cathode",
          "    at one end in its outline drawing and at the other in its tape drawing; this",
          "    board follows the tape drawing and the board house's own library, which agree.",
          "    The fourth review read the maker's tape drawing closely and puts it at about",
          "    nine in ten that the board is right. If they do turn out reversed they stay",
          "    dark and nothing is harmed; each can be unsoldered, turned over on to its",
          "    other face and put back, which swaps its ends and leaves the lens facing out.",
          "  * When the boards arrive, look at the USB-C power socket (J20): its four shell",
          "    legs are shorter than the board is thick and get no solder paste, so they",
          "    may be unsoldered. Solder them by hand from the FRONT only, and leave the",
          "    back flat there: one of them is over a connector on the screen's back. They",
          "    are what takes the strain of the cable.",
          "  * Stock on 1 January 2027, from the board house's catalogue: the infrared",
          "    receiver 751, the 100 uF capacitor 1,099, the power button 2,175. Everything",
          "    else was in the thousands or more, but for the 2.5 mm camera jack (C145820):",
          "    1,865. The board house's own page for every part on the list was read: each",
          "    is one the Economic service can fit, and none is marked difficult to assemble",
          "    or held for review. (Its catalogue search does not show that mark; the page does.)",
          "    Do not accept a TCA9554A in the expander's place: that one answers at",
          "    the touch panel's I2C address.",
          "  * Print carrier_1to1.pdf at 100 % ('Actual size', not 'Fit to page') and measure",
          "    the check line under the board with a ruler: it must be 50 mm. A print",
          "    dialog left to itself shrinks the page. Then lay it on the back of the real screen:",
          "    the two header rows and the four holes must line up.",
          "",
          "Putting it together, in this order",
          "  1. Measure the back of the real screen first. A socket pin's tail stands 1.6 mm",
          "     (2.0 mm at worst) into the 2.5 mm between the boards. Lay a straightedge",
          "     across the screen's back: the flat cable, and the long pale connector it",
          "     plugs into, must not stand more than about 1.5 mm proud where a pin is.",
          ] + ([
          "  2. The two socket strips (J10, 12 positions; J11, 16) arrive soldered in, with",
          "     their tails standing out of the back. Snip EVERY tail flush on the back with",
          "     flush cutters, and run a fingertip over them afterwards: nothing should catch.",
          "     These must be flush, because they stand over",
          f"     the screen's flat cable or over low parts on its back: {', '.join(trim)}.",
          "     Put a strip of Kapton tape over the screen's",
          "     flat cable AND over the small capacitor and regulator beside it (C3 and U1",
          "     on the screen's back): socket pin 3 of the long row, which is the Feather's",
          "     boot pin, stands right over that capacitor.",
          "     The Feather's own pins go in as sold (6 mm). Seated, its underside is 11 mm",
          "     above this board; the tallest thing beneath it is the camera jack, 4 mm.",
          ] if circuit.SOCKETS_FITTED else [
          "  2. Solder the two low socket strips (J10, 12 positions; J11, 16) on the parts",
          "     side, square to the board: tack one pin, check, then the rest. Then snip",
          "     EVERY tail flush on the back. These must be flush, because they stand over",
          f"     the screen's flat cable or over low parts on its back: {', '.join(trim)}.",
          "     Better still, cut all the tails to about 1.5 mm before soldering, so that",
          "     nothing stands proud at all. Put a strip of Kapton tape over the screen's",
          "     flat cable AND over the small capacitor and regulator beside it (C3 and U1",
          "     on the screen's back): socket pin 3 of the long row, which is the Feather's",
          "     boot pin, stands right over that capacitor.",
          "     Cut the Feather's own pins to about 4 mm below its header plastic (they are",
          "     6 mm as sold), or it will not seat fully in sockets this low. Seated, its",
          "     underside is 7.5 mm above this board; the tallest thing beneath it is the",
          "     camera jack, 4 mm.",
          ]) + [
          "     Before ordering, look at the screen you have: at the firmware's present",
          "     rotation the TOP of the picture should be at the end away from the display's",
          "     flat cable (the end with the 8-bit header row). The whole point of this",
          "     layout, sockets on the left with the picture upright, rests on that.",
          "  3. Solder the screen on last, on ordinary pin headers (2.5 mm of plastic between",
          "     the boards), with the pins' SHORT ends through the screen and their long ends",
          "     through this board; trim the long ends afterwards if you like (they stand",
          "     4.4 mm proud, and the case allows for that). The other way up, the long ends",
          "     stand beside the glass and foul the case's bezel.",
          "     Which way round the screen goes: its SPI row (the row with CLK, MOSI, CS",
          "     printed by it) goes in the row of holes at the TOP of this board, nearest",
          "     the title, and its microSD socket ends up where the back of this board",
          "     draws it. That is half a turn from where earlier revisions had it. The back",
          "     of this board has the screen's pin names printed beside that row. Turned end",
          "     for end the screen fits just as well and does not work.",
          "  4. The screen's three SPI solder jumpers (IM1, IM2, IM3) do not need closing:",
          "     this board holds those pins high through the header. Closing them does no harm.",
          f"  5. The Feather goes in with its USB socket at the board's {hints.get('usb_edge', 'bottom')} edge. The pin",
          "     names printed at the ends of the rows (BAT and SDA on one, RST and TX on the",
          "     other) must match the Feather's own.",
          "",
          "Using it",
          "  * The motor cannot run until the two solder pads marked RUN (JP3) are bridged.",
          "    Leave them open while the motor firmware is being written and tested. After",
          "    that the firmware alone decides, and the motor is off until it says otherwise.",
          "  * The two jacks' collars stand 1.85 mm outside the left edge, to go through a case",
          "    wall. The upper one (LIMIT) is 3.5 mm, the lower one (CAM) 2.5 mm: the same",
          "    sizes as the MJKZZ's two ports, so its leads plug in and cannot be swapped.",
          "    The camera jack's pads nearest the edge begin 0.7 mm from it. The motor socket is a shrouded JST XH, its mouth 0.65 mm inside the edge:",
          "    try the real motor cable's plug in it before trusting that it is the right family.",
          "  * The push button in the top right-hand corner is on/off: in is on. Out, it",
          "    cuts everything after the fuse; only the power-delivery chip stays alive.",
          "    Without the button fitted the board cannot be switched on. Its body stands",
          "    1 mm outside the right-hand edge and its flat plunger 3.5 mm outside when",
          "    off, 2 mm when on, and it has to be pushed to 1.5 mm to change over: a case",
          "    wall thicker than that needs a hollow for the finger (../case has one).",
          "    Check with a meter on the first board that pins 2 and 4 join when it is in.",
          "    The board stays on for about a third of a second after the button is let",
          "    out. Avoid switching off while the motor is drawing full current.",
          "  * The firmware can restart everything on the 3.3 V side by itself (the Feather,",
          "    the screen, the sensors, the driver's logic): it holds the sensor-reset line",
          "    high for three seconds and then drives it low. Simulated, not built: on",
          "    the first board, put a scope on 3.3 V and see that it really falls to nothing.",
          "  * The limit switches stop the motor in hardware. Whichever switch lies in the",
          "    direction of travel, pressed, switches the driver off, whatever the firmware",
          "    is doing; the other direction stays free, to drive back off it. This is only",
          "    right if DIR high drives toward switch A: check that on the bench, with the RUN",
          "    link still open, before trusting it.",
          "  * The most the driver can give the motor is 1.35 A (1.9 A peak); the firmware",
          "    sets what it actually gets.",
          "  * The driver's fault and stall line is on the Feather's D6 position: high",
          "    means it has stalled or shut itself off.",
          "  * The I/O expander (U4) answers at I2C address 0x20. Line 0 is the blue LED",
          "    (high = on), line 1 the screen's reset (low = reset; otherwise leave it an",
          "    input), line 2 reads the charger's 'agreed' line (low = agreed). Lines 3 to",
          "    7 are spare, on the pads marked IO 3 4 5 6 7.",
          "  * JP4 and JP5 join the power-delivery chip to the I2C bus, so the firmware can",
          "    read what the charger offered. If the bus misbehaves with no charger plugged",
          "    in, cut them.",
          "  * Three LEDs shine out of the right-hand edge, top to bottom: white (lights with",
          "    every shutter pulse, by wire), blue (the expander's line 0, high = on)",
          "    and red (MI position, high = on).",
          "  * The screen's select pin is driven from the third pin of the Feather's long",
          "    row, through the solder link JP6. That is a real pin on the Unexpected Maker",
          "    Feathers only. For an Adafruit Feather, cut JP6 between pads 1 and 2 and",
          "    bridge 2 to 3, which ties the select to ground. The screen resets itself;",
          "    the expander's line 1 can also reset it.",
          "  * Leave the screen's microSD slot empty; once the boards are joined it cannot",
          "    be reached anyway.",
          "  * Every connection is on the left edge. The infrared receiver (U2) is on it too",
          "    and looks out sideways, so a case needs a window, light pipe or lens there.",
          "    " + hints.get("ir_view", "The plugs above it stand in its view toward the top of the board."),
          "    It is a 38 kHz part; the firmware should move the motor driver's chopping",
          "    frequency off 35 kHz so the motor cable does not deafen it.",
          "  * The sensors on the QT socket are reset by switching the socket's power off",
          "    (the Feather's D12 position, high = off; hold SDA and SCL low meanwhile and",
          "    wait 80 to 100 ms). No reset wire is needed.",
          "  * With an Adafruit Feather, unplug the charger from this board before plugging the",
          "    Feather's own USB socket into a computer. That Feather joins its USB socket",
          "    straight to the pin this board feeds 5 V into, so the board would push 5 V back",
          "    up the cable. The Unexpected Maker boards have a diode there and are not affected.",
          "  * The board asks the charger for 15 V. On a charger that cannot give 15 V the",
          "    motor supply may be 5 V or 9 V; the firmware has to read the motor supply and",
          "    refuse to run the motor below about 8 V.",
          "  * The camera jack's ring (the focus line) is not connected. Closing the solder",
          "    link JP2 beside the jack joins it to the shutter line, for a camera that wants",
          "    both closed together.",
          ""]
with open(os.path.join(FAB, "READ_ME_FIRST.txt"), "w") as f:
    f.write("\n".join(lines))

print(f"parts list: {kinds} lines, {len(fitted)} parts; placement list: {len(fitted)} parts")
if no_number:
    print(f"not in the lists (no part number): {', '.join(no_number)}")
print(f"left for hand soldering: {', '.join(by_hand)}")
for n in notes:
    print("note: " + n)
