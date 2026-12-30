"""Make board_explorer.html: the board as a model that can be turned round in
a web browser, with a card for every part (what it is, what it does for the
AutoFOV) and for every connection, and the connection's tracks and pins lit
up to follow it.

Everything in the page is read from carrier.kicad_pcb at the moment this is
run, so it shows the board as it would be made. The words come from
explain.py. The page is one file with nothing to download: the drawing
library (three.js, MIT licence) is copied into it from vendor/.

Run with KiCad's Python:
    <kicad python> make_explorer.py
"""
import base64
import gzip
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

import pcbnew

import circuit
import explain
import part_shapes

HERE = os.path.dirname(os.path.abspath(__file__))
SHARED = os.path.dirname(os.path.realpath(__file__))            # where vendor/ is, when this file is a link
board = pcbnew.LoadBoard(os.path.join(HERE, "carrier.kicad_pcb"))
M = pcbnew.ToMM
edge = board.GetBoardEdgesBoundingBox()
OX, OY = M(edge.Centre().x), M(edge.Centre().y)
THICK = 1.6


def xy(p):
    return round(M(p.x) - OX, 3), round(M(p.y) - OY, 3)


# ---------------------------------------------------------------- every part and connection must have its words
missing = sorted(set(circuit.PARTS) - set(explain.PARTS))
nets_used = sorted({net for p in circuit.PARTS.values() for net in p["pads"].values() if net})
missing_nets = sorted(set(nets_used) - set(explain.NETS))
if missing or missing_nets:
    sys.exit(f"explain.py has no note for parts {missing} or connections {missing_nets}")

# ---------------------------------------------------------------- the outline, as one loop of corners
segments = []
for d in board.GetDrawings():
    if d.GetLayer() == pcbnew.Edge_Cuts and isinstance(d, pcbnew.PCB_SHAPE):
        segments.append((xy(d.GetStart()), xy(d.GetEnd())))
loop = [segments[0][0], segments[0][1]]
rest = segments[1:]
while rest:
    for seg in rest:
        if seg[0] == loop[-1]:
            loop.append(seg[1])
        elif seg[1] == loop[-1]:
            loop.append(seg[0])
        else:
            continue
        rest.remove(seg)
        break
    else:
        sys.exit("the board outline is not one closed loop")
outline = loop[:-1]

# ---------------------------------------------------------------- parts
parts, holes = [], []
for fp in board.GetFootprints():
    ref = fp.GetReference()
    x, y = xy(fp.GetPosition())
    pads = []
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        px, py = xy(p.GetPosition())
        kind = {pcbnew.PAD_ATTRIB_PTH: "th", pcbnew.PAD_ATTRIB_NPTH: "hole"}.get(p.GetAttribute(), "smd")
        if kind == "smd" and not p.IsOnLayer(pcbnew.F_Cu):
            continue                                   # a paste-only opening
        pads.append({"n": p.GetNumber(), "net": p.GetNetname(), "x": px, "y": py,
                     "w": round(M(bb.GetWidth()), 3), "h": round(M(bb.GetHeight()), 3), "k": kind,
                     "d": round(M(p.GetDrillSize().x), 2)})
    if ref.startswith("H"):
        holes.append([x, y, 1.6])
    # What stands on the board for this part: a list of solids in the part's own frame (see
    # part_shapes.py), which the page turns by the part's angle.
    turn = fp.GetOrientationDegrees()
    th = math.radians(turn)
    own = [(p["n"], round((p["x"] - x) * math.cos(th) - (p["y"] - y) * math.sin(th), 3),
            round((p["x"] - x) * math.sin(th) + (p["y"] - y) * math.cos(th), 3)) for p in pads]
    shapes = part_shapes.shapes_for(ref, circuit.PARTS[ref]["footprint"], circuit.PARTS[ref]["value"] or "", own)
    shapes = [[round(v, 3) if isinstance(v, float) else v for v in sh] for sh in shapes]
    name, what, does = explain.PARTS[ref]
    parts.append({"ref": ref, "value": circuit.PARTS[ref]["value"] or "", "x": x, "y": y, "pads": pads,
                  "rot": turn, "shapes": shapes, "top": part_shapes.top_of(shapes),
                  "name": name, "what": what, "does": does,
                  "fitted": circuit.PARTS[ref]["lcsc"] is not None, "lcsc": circuit.PARTS[ref]["lcsc"] or ""})
parts.sort(key=lambda p: (p["ref"].rstrip("0123456789"), int("".join(ch for ch in p["ref"] if ch.isdigit()) or 0)))

# ---------------------------------------------------------------- copper
tracks, vias = [], []
for t in board.GetTracks():
    if t.GetClass() == "PCB_VIA":
        vx, vy = xy(t.GetPosition())
        vias.append([t.GetNetname(), vx, vy])
    elif t.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu):
        (x1, y1), (x2, y2) = xy(t.GetStart()), xy(t.GetEnd())
        tracks.append([t.GetNetname(), 0 if t.GetLayer() == pcbnew.F_Cu else 1, x1, y1, x2, y2, round(M(t.GetWidth()), 2)])

nets = {}
for name in nets_used:
    label, note = explain.NETS[name]
    mine = [t for t in tracks if t[0] == name]
    nets[name] = {"label": label, "note": note, "plane": name in ("GND", "3V3"),
                  "mm": round(sum(math.hypot(t[4] - t[2], t[5] - t[3]) for t in mine), 1),
                  "front": any(t[1] == 0 for t in mine), "back": any(t[1] == 1 for t in mine),
                  "vias": sum(1 for v in vias if v[0] == name)}

# ---------------------------------------------------------------- the Feather and the screen, as outlines
by_ref = {p["ref"]: p for p in parts}


def pad_at(ref, number):
    return next(p for p in by_ref[ref]["pads"] if p["n"] == str(number))


a, b, s1 = pad_at("J11", 1), pad_at("J11", 16), pad_at("J10", 1)
ux, uy = (b["x"] - a["x"]) / 38.1, (b["y"] - a["y"]) / 38.1          # along the Feather, away from its USB end
wx_, wy_ = s1["x"] - a["x"] - ux * 10.16, s1["y"] - a["y"] - uy * 10.16
wn = math.hypot(wx_, wy_)
wx_, wy_ = wx_ / wn, wy_ / wn                                         # across it, from the long row to the short


# The Feather, in its own frame: x along it from the middle of its USB end, y across it (the
# long row of pins at +10.16), z up from this board. It is drawn from Unexpected Maker's
# pinout picture of the FeatherS3[D] (reference/), so the parts on it are roughly where they are.
from part_shapes import bx, rb, cyl, shell, PLASTIC, GLOSS, TIN, GOLD, CERAMIC, TINC, GOLDC, STEELC, HOUSING
FZ = circuit.SOCKET_H + 2.5                                 # its underside: the sockets, and its own header plastic (2.5)
feather = [rb(0, -11.43, 50.8, 11.43, FZ, 1.6, 0x16181d, PLASTIC, 2.5)]
for row_y, first, count in ((10.16, 6.35, 16), (-10.16, 16.51, 12)):
    feather.append(bx(first - 1.27, row_y - 1.27, first + (count - 1) * 2.54 + 1.27, row_y + 1.27, circuit.SOCKET_H, 2.5, HOUSING))
    for k in range(count):
        px = first + k * 2.54
        feather.append(bx(px - 0.32, row_y - 0.32, px + 0.32, row_y + 0.32, 1.2, FZ + 1.6 + 0.5 - 1.2, GOLDC, GOLD))
        feather.append(cyl(px, row_y, FZ + 1.6, 0.5, 0.75, TINC, TIN, 0.4))
top = FZ + 1.6
feather += [shell("x", -1.1, 6.2, 0, top + 1.63, 8.94, 3.26, 0.3, STEELC, TIN),                  # its USB-C socket
            bx(0.2, -3.35, 5.4, 3.35, top + 1.28, 0.7, 0x101012),
            bx(7.0, -10.6, 14.4, -3.6, top, 4.6, 0xe4e0d2),                                      # the battery socket
            bx(7.0, -9.6, 8.2, -4.6, top + 1.0, 2.6, 0x202024),
            bx(34.9, -3.5, 41.9, 3.5, top, 0.85, 0x1c1c1f, GLOSS),                               # the ESP32-S3
            bx(18.6, -2.0, 23.2, 3.0, top, 1.0, 0x1c1c1f, GLOSS), bx(27.0, -2.0, 31.6, 3.0, top, 1.0, 0x1c1c1f, GLOSS),
            bx(18.8, -7.4, 23.2, -2.9, top, 2.9, 0x26262a), bx(27.8, -7.4, 32.2, -2.9, top, 2.9, 0x26262a),   # two QT sockets
            bx(47.3, -9.9, 50.5, -8.3, top, 1.1, 0xe6e6e2, CERAMIC),                             # the aerial
            cyl(48.6, 5.3, top, 1.3, 1.0, GOLDC, GOLD), bx(47.3, 4.0, 49.9, 6.6, top, 0.35, 0xd8d8d2, CERAMIC)]
for along in (17.9, 25.7):                                                                      # the reset and boot buttons
    feather += [bx(along - 1.7, 4.5, along + 1.7, 7.3, top, 1.4, STEELC, TIN), cyl(along, 5.9, top + 1.4, 0.5, 0.8, 0x101012, PLASTIC)]
feather_at = (a["x"] - ux * 6.35 + wx_ * 10.16, a["y"] - uy * 6.35 + wy_ * 10.16)                # the middle of its USB end
feather_turn = math.degrees(math.atan2(-uy, ux))
if abs(-uy * wx_ + ux * wy_ + 1) > 0.01:                    # the short row must be on the -y side of that frame
    sys.exit("the Feather's two rows are not where make_explorer.py expects them")

# The screen, behind the board: its own board (as wide as this one only at its two ends), the
# display on the far side of that (50.0 x 69.2 x 4.0 mm by its maker's drawing, a hair off centre),
# and the glass with the picture area, which is nearer the end away from the display's flat cable.
# Turned half a turn on the board, if the layout says so.
HINTS = json.load(open(os.path.join(HERE, "hints.json"))) if os.path.exists(os.path.join(HERE, "hints.json")) else {}
TURN = -1 if HINTS.get("screen_turned") else 1
half_w, half_h = M(edge.GetWidth()) / 2, M(edge.GetHeight()) / 2
gap = 2.5
sz = -THICK - gap - 1.6
screen = [bx(-half_w, -half_h, half_w, -half_h + 5.08, sz, 1.6, 0x101013),
          bx(-half_w, half_h - 5.08, half_w, half_h, sz, 1.6, 0x101013),
          bx(-25.4, -half_h, 25.4, half_h, sz, 1.6, 0x101013),
          bx(-25.0, TURN * -34.44, 25.0, TURN * 34.76, sz - 3.1, 3.1, 0x2c2f35),                 # the display's tray
          bx(-25.0, TURN * -34.44, 25.0, TURN * 34.76, sz - 3.1 - 1.1, 1.1, 0x0c0d10, GLOSS),    # the touch glass
          bx(-21.6, TURN * -31.44, 21.6, TURN * 26.16, sz - 4.22, 0.02, 0x1a2333, GLOSS)]        # the picture area


def rounded(shapes):
    return [[round(v, 3) if isinstance(v, float) else v for v in sh] for sh in shapes]


neighbours = {
    "feather": {"x": round(feather_at[0], 3), "y": round(feather_at[1], 3), "rot": round(feather_turn, 2), "slabs": 1,
                "shapes": rounded(feather), "name": explain.NEIGHBOURS["feather"][0],
                "what": explain.NEIGHBOURS["feather"][1], "does": explain.NEIGHBOURS["feather"][2]},
    "screen": {"x": 0, "y": 0, "rot": 0, "slabs": 3, "shapes": rounded(screen), "name": explain.NEIGHBOURS["screen"][0],
               "what": explain.NEIGHBOURS["screen"][1], "does": explain.NEIGHBOURS["screen"][2]},
}

# ---------------------------------------------------------------- the lettering printed on the board
# KiCad draws each side's silkscreen as a picture cropped to the board, and the page lays it on
# the board's face. Without kicad-cli the page is made without it.
def silkscreen(layer):
    app = sys.executable.split("/Contents/")[0]
    cli = os.path.join(app, "Contents", "MacOS", "kicad-cli") if app.endswith(".app") else shutil.which("kicad-cli")
    if not cli or not os.path.exists(cli):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "silk.svg")
        done = subprocess.run([cli, "pcb", "export", "svg", "--layers", layer, "--exclude-drawing-sheet", "--page-size-mode", "2",
                               "--black-and-white", "--mode-single", "-o", out, os.path.join(HERE, "carrier.kicad_pcb")],
                              capture_output=True, text=True)
        if done.returncode or not os.path.exists(out):
            return None
        svg = open(out).read()
    size = re.search(r'width="([\d.]+)mm" height="([\d.]+)mm"', svg)
    if not size:
        return None
    w, h = float(size.group(1)), float(size.group(2))
    svg = svg[svg.index("<svg"):].replace(size.group(0), f'width="{round(w * 24)}" height="{round(h * 24)}"', 1)
    return {"w": w, "h": h, "svg": re.sub(r">\s+<", "><", svg)}


silk = {"front": silkscreen("F.SilkS"), "back": silkscreen("B.SilkS")}

texts = [str(d.GetText()) for d in board.GetDrawings() if isinstance(d, pcbnew.PCB_TEXT)]
title = next((t for t in texts if "all-in-one" in t), "AutoFOV all-in-one")
if "rev" not in title:                       # the revision may be on a line of its own
    title += " " + next((t for t in texts if t.startswith("rev ")), "")
data = {"title": title, "outline": outline, "holes": holes, "thick": THICK, "parts": parts, "tracks": tracks,
        "vias": vias, "nets": nets, "neighbours": neighbours, "silk": silk,
        "socket_h": circuit.SOCKET_H, "screen_turned": bool(HINTS.get("screen_turned")),
        "feather_pins": {"J10": list(circuit.FEATHER_SHORT), "J11": list(circuit.FEATHER_LONG)},
        "screen_pins": ["GND", "Vin", "3Vo", "CLK", "MISO", "MOSI", "CS", "D/C", "RST", "Lite", "GND", "IRQ", "SDA",
                        "SCL", "IM3", "IM2", "IM1", "IM0", "card CS", "card detect"]}

# The same description of the board, without the lettering, for anything else that is built
# round it (the case, in ../case).
with open(os.path.join(HERE, "board.json"), "w") as f:
    json.dump({k: v for k, v in data.items() if k != "silk"}, f, separators=(",", ":"))

page = open(os.path.join(SHARED, "explorer_page.html")).read()
three = open(os.path.join(SHARED, "vendor", "three.min.js")).read()
page = page.replace("/*__THREE_GZ__*/", base64.b64encode(gzip.compress(three.encode(), 9, mtime=0)).decode()).replace("/*__DATA__*/", json.dumps(data, separators=(",", ":")))
out = os.path.join(HERE, "board_explorer.html")
with open(out, "w") as f:
    f.write(page)
print(f"board_explorer.html: {len(parts)} parts, {len(nets)} connections, {len(tracks)} pieces of track, "
      f"{len(vias)} vias; {os.path.getsize(out) // 1024} KB")
