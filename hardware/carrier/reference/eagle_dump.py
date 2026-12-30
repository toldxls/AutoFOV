"""Dump connector-ish elements of an Eagle .brd: position, package, and the signal on every pad."""
import sys, math
import xml.etree.ElementTree as ET

path, want = sys.argv[1], sys.argv[2:]
root = ET.parse(path).getroot()
board = root.find("./drawing/board")
packages = {}
for lib in board.findall("./libraries/library"):
    for pk in lib.findall("./packages/package"):
        pads = {}
        for p in list(pk.findall("pad")) + list(pk.findall("smd")):
            pads[p.get("name")] = (float(p.get("x")), float(p.get("y")), p.tag, p.get("drill"), p.get("dx"), p.get("dy"))
        holes = [(float(h.get("x")), float(h.get("y")), float(h.get("drill"))) for h in pk.findall("hole")]
        packages[(lib.get("name"), pk.get("name"))] = (pads, holes)
sig = {}
for s in board.findall("./signals/signal"):
    for c in s.findall("contactref"):
        sig[(c.get("element"), c.get("pad"))] = s.get("name")

def xform(el, x, y):
    rot = el.get("rot") or "R0"
    mirror = rot.startswith("M")
    ang = float(rot.lstrip("MSR") or 0)
    if mirror:
        x = -x
    a = math.radians(ang)
    return (float(el.get("x")) + x * math.cos(a) - y * math.sin(a), float(el.get("y")) + x * math.sin(a) + y * math.cos(a))

# board outline extents from layer 20 wires
xs, ys = [], []
for w in board.findall("./plain/wire"):
    if w.get("layer") == "20":
        xs += [float(w.get("x1")), float(w.get("x2"))]; ys += [float(w.get("y1")), float(w.get("y2"))]
if xs:
    print(f"outline: x {min(xs):.2f}..{max(xs):.2f}  y {min(ys):.2f}..{max(ys):.2f}  -> {max(xs)-min(xs):.2f} x {max(ys)-min(ys):.2f} mm")
for h in board.findall("./plain/hole"):
    print(f"board hole: ({float(h.get('x')):.2f}, {float(h.get('y')):.2f}) drill {h.get('drill')}")
for el in board.findall("./elements/element"):
    name, pk = el.get("name"), (el.get("library"), el.get("package"))
    pads, holes = packages.get(pk, ({}, []))
    show = (not want and len(pads) >= 6) or any(name == w or w.lower() in el.get("package").lower() for w in want)
    for hx, hy, hd in holes:
        if len(pads) == 0:
            X, Y = xform(el, hx, hy)
            print(f"mount hole {name} [{el.get('package')}]: ({X:.2f}, {Y:.2f}) drill {hd}")
    if not show:
        continue
    print(f"\n{name}  package={el.get('package')}  value={el.get('value')}  at ({el.get('x')}, {el.get('y')}) rot={el.get('rot') or 'R0'}")
    def key(n):
        try: return (0, int(n))
        except ValueError: return (1, n)
    for pn in sorted(pads, key=key):
        x, y, kind, drill, dx, dy = pads[pn]
        X, Y = xform(el, x, y)
        extra = f"drill {drill}" if kind == "pad" else f"smd {dx}x{dy}"
        print(f"  pad {pn:>4}  ({X:7.2f}, {Y:7.2f})  {extra:16}  {sig.get((name, pn), '-')}")
