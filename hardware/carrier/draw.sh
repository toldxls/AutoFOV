#!/usr/bin/env bash
# Regenerate the all-in-one board and draw it.
#
#   ./draw.sh          place the parts, check that none overlap, draw the pictures
#   ./draw.sh route    the same, then route the board on four layers (a few
#                      minutes), run KiCad's full design-rule check and stop
#                      if it finds anything, and draw the routed board
#
# Pictures:
#   carrier_plan.png    the Feather side: copper, lettering, and (not
#                       manufactured) the Feather's outline and the parts on
#                       the screen's back
#   carrier_back.png    the back copper, seen through the board from the
#                       Feather side (routed boards only)
#   carrier_render.png  the board as it would be made
#
# This is still the draft stage: no manufacturing files are written.
#
# Needs KiCad 9 or later, looked for in ~/Applications and /Applications.
# To use another copy, set KICAD_CLI and KICAD_PYTHON.
set -euo pipefail
cd "$(dirname "$0")"
ROUTE="${1:-}"
# This script and its neighbours are shared; a board is a folder with its own
# make_board.py that links to them. Run from the shared folder, there is no
# board to build.
[ -f make_board.py ] || { echo "No board is laid out in this folder: it holds the shared circuit and tools. Build the board in ../carrier-sideways." >&2; exit 1; }

CLI="${KICAD_CLI:-}"; PY="${KICAD_PYTHON:-}"
if [ -z "$CLI" ]; then
  for K in "$HOME/Applications/KiCad/KiCad.app/Contents" "/Applications/KiCad/KiCad.app/Contents"; do
    if [ -x "$K/MacOS/kicad-cli" ]; then
      CLI="$K/MacOS/kicad-cli"
      [ -n "$PY" ] || PY="$(ls "$K"/Frameworks/Python.framework/Versions/*/bin/python3 | head -1)"
      break
    fi
  done
fi
[ -n "$CLI" ] && [ -x "$CLI" ] || { echo "KiCad not found (looked in ~/Applications and /Applications)" >&2; exit 1; }
[ -n "$PY" ] || { echo "No Python with KiCad's pcbnew module found; set KICAD_PYTHON" >&2; exit 1; }

LOG="$(mktemp)"; REPORT="$(mktemp)"; trap 'rm -f "$LOG" "$REPORT" carrier_plan.pdf carrier_back.pdf' EXIT
quiet() { grep -v "stdpbase\|wxApp" "$LOG" || true; }
run() { "$@" >"$LOG" 2>&1 || { cat "$LOG" >&2; echo "failed: $*" >&2; exit 1; }; }

# 1. Place the parts. A routed board from an earlier run is replaced.
if ! "$PY" make_board.py >"$LOG" 2>&1; then quiet >&2; echo "make_board.py failed" >&2; exit 1; fi
quiet

# What KiCad's design-rule check may report without it being a fault of this
# board. The four corner holes are in line with the screen's header rows on
# the screen board itself, so those four overlaps are the screen's own.
# Lettering near the edge or over a pad is not counted either. Before the
# board is routed, every connection is of course still to be made.
# Where a thin track runs into a 1 mm supply track, the last short piece of it
# can lie wholly inside the wide one. KiCad calls that a dangling end. It is
# spare copper inside copper of the same net, so it is counted and reported
# but is not a fault, provided KiCad finds every connection made.
# The back of the board is filled with ground as a second, lesser ground: every
# through-hole ground pin is on the solid ground layer inside the board as
# well. Where tracks on the back leave such a pin only one spoke into that
# fill, KiCad says so; it is counted and reported, not a fault.
# The two 3.5 mm jacks' pads each have two vias in them that lead nowhere:
# they are there to fill with solder and rivet the pad to the board. KiCad
# calls a via that joins nothing on its far side dangling. On those jacks'
# nets that is what was meant; on any other net it is a fault.
check() {   # $1 = "placed" or "routed"
  "$CLI" pcb drc --severity-all --all-track-errors --output "$REPORT" carrier.kicad_pcb >"$LOG" 2>&1 \
    || { cat "$LOG" >&2; echo "the design-rule check could not run" >&2; exit 1; }
  "$PY" - "$REPORT" "$1" <<'CHECK'
import re, sys
stage = sys.argv[2]
found, stubs, thin, rivets = [], 0, 0, 0
RIVETED = ("[CAM_TIP]", "[CAM_RING]", "[CAM_SLEEVE]", "[LIM_A_IN]", "[LIM_B_IN]")
for block in re.split(r"\n(?=\[)", open(sys.argv[1]).read()):
    kind = re.match(r"\[(\w+)\]", block)
    if not kind:
        continue
    kind = kind.group(1)
    if kind.startswith("silk") or (stage == "placed" and kind == "unconnected_items"):
        continue
    refs = sorted(set(re.findall(r"\b([A-Z]+\d+)\b", " ".join(block.splitlines()[1:]))))
    if kind == "courtyards_overlap" and all(r in ("J1", "J2") or r.startswith("H") for r in refs):
        continue
    if kind == "track_dangling":
        stubs += 1
        continue
    if kind == "via_dangling" and any(n in block for n in RIVETED):
        rivets += 1
        continue
    if kind == "starved_thermal" and "layer B.Cu" in block and "[GND]" in block:
        thin += 1
        continue
    where = re.search(r"@\(([\d.]+) mm, ([\d.]+) mm\)", block)
    at = f" at ({float(where.group(1)) - 150:.1f}, {float(where.group(2)) - 100:.1f})" if where else ""
    found.append(f"  {kind}: {', '.join(refs)}{at}")
if stubs and any("unconnected_items" in f for f in found):
    found.append(f"  track_dangling: {stubs} (with connections unmade, these count)")
if found:
    print(f"design-rule check, board {stage}: {len(found)} fault(s)", file=sys.stderr)
    print("\n".join(sorted(found)), file=sys.stderr)
    sys.exit(1)
print("design-rule check, board " + stage + ": nothing found"
      + (" (overlaps and edge clearances; connections not yet made)" if stage == "placed" else
         " (every connection made, no clearance or short-circuit faults)")
      + (f"; {stubs} short track end(s) lying inside a wider track of the same net" if stubs else "")
      + (f"; {thin} ground pin(s) joined to the back's ground fill by one spoke only" if thin else "")
      + (f"; {rivets} rivet vias beside the jacks' pads" if rivets else ""))
CHECK
}
check placed

# 2. Route it, if asked.
if [ "$ROUTE" = "route" ]; then
  if ! "$PY" route.py >"$LOG" 2>&1; then quiet >&2; echo "route.py failed" >&2; exit 1; fi
  quiet
  if grep -q "NOT ROUTED" "$LOG"; then echo "the router left connections unmade; nothing more was drawn" >&2; exit 1; fi
  check routed
fi

# 3. Pictures. A drawing comes out on a whole A4 sheet (297 x 210 mm) with the
# board's centre at (150, 100); keep the board and 4 mm round it.
SCALE=20   # pixels per millimetre
plan() {   # $1 = layers, $2 = output name
  run "$CLI" pcb export pdf --mode-single --layers "$1" --output "$2.pdf" carrier.kicad_pcb
  run sips -s format png -z $((210 * SCALE)) $((297 * SCALE)) "$2.pdf" --out "$2.png"
  run sips -c $((893 * SCALE / 10)) $((705 * SCALE / 10)) \
    --cropOffset $(( (1000 - 446) * SCALE / 10 )) $(( (1500 - 352) * SCALE / 10 )) "$2.png"
}
plan "F.Cu,F.SilkS,F.Fab,Dwgs.User,Edge.Cuts" carrier_plan
MADE="carrier_plan.png"
if [ "$ROUTE" = "route" ]; then plan "B.Cu,Edge.Cuts" carrier_back; MADE="$MADE, carrier_back.png"; fi
run "$CLI" pcb render --side top --width 1300 --height 1600 --background opaque --quality basic \
  --output carrier_render.png carrier.kicad_pcb
echo "drawn: $MADE, carrier_render.png"
