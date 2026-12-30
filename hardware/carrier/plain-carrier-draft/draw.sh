#!/usr/bin/env bash
# Regenerate the carrier board from make_board.py and draw it:
#   carrier_plan.png    a flat drawing of the Feather side, with the parts on
#                       the screen's back and the Feather's outline laid over it
#   carrier_render.png  a picture of the board as it would be made
#
# This is the draft stage: it makes pictures, not manufacturing files. The
# design-rule check and the files for the board house come once the tracks
# are drawn.
#
# Needs KiCad 9 or later, looked for in ~/Applications and /Applications.
# To use another copy, set KICAD_CLI and KICAD_PYTHON.
set -euo pipefail
cd "$(dirname "$0")"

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

LOG="$(mktemp)"; trap 'rm -f "$LOG" carrier_plan.pdf' EXIT
if ! "$PY" make_board.py >"$LOG" 2>&1; then
  grep -v "stdpbase\|wxApp" "$LOG" >&2 || true
  echo "make_board.py failed" >&2
  exit 1
fi
grep -v "stdpbase\|wxApp" "$LOG" || true

run() { "$@" >"$LOG" 2>&1 || { cat "$LOG" >&2; echo "failed: $*" >&2; exit 1; }; }
run "$CLI" pcb export pdf --mode-single --layers "F.Cu,F.SilkS,F.Fab,Dwgs.User,Edge.Cuts" \
  --output carrier_plan.pdf carrier.kicad_pcb
# The drawing comes out on a whole A4 sheet (297 x 210 mm) with the board's
# centre at (150, 100). Keep the board and 4 mm round it: 70.5 x 89.3 mm.
SCALE=20   # pixels per millimetre
run sips -s format png -z $((210 * SCALE)) $((297 * SCALE)) carrier_plan.pdf --out carrier_plan.png
run sips -c $((893 * SCALE / 10)) $((705 * SCALE / 10)) \
  --cropOffset $(( (1000 - 446) * SCALE / 10 )) $(( (1500 - 352) * SCALE / 10 )) carrier_plan.png
run "$CLI" pcb render --side top --width 1300 --height 1600 --background opaque --quality basic \
  --output carrier_render.png carrier.kicad_pcb
[ -s carrier_plan.png ] && [ -s carrier_render.png ] || { echo "a picture was not written" >&2; exit 1; }
echo "drawn: carrier_plan.png, carrier_render.png"
