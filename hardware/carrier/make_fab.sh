#!/usr/bin/env bash
# Rebuild the all-in-one board from scratch and write its manufacturing files.
#
#   ./make_fab.sh
#
# It runs ./draw.sh route (place, route, design-rule check, pictures), which
# stops if anything is wrong, and then writes:
#
#   fab/carrier_gerbers.zip   Gerbers for the four copper layers, both solder
#                             masks, both silkscreens, the paste layer and the
#                             outline, with the two drill files
#   fab/bom.csv               the parts list, in JLCPCB's layout
#   fab/placement.csv         the placement list, each part's turn fitted
#                             against the board house's own footprint
#   fab/drc_report.txt        KiCad's design-rule report for this board
#   fab/READ_ME_FIRST.txt     what a person still has to do before ordering
#   carrier_1to1.pdf          the board at full size, for a paper fit check
#
# The board is a draft. These files exist so that it can be looked at, quoted
# and checked, not because it is ready to order: read fab/READ_ME_FIRST.txt.
#
# The board house's footprints are kept in jlc_library/. One that is missing
# is fetched (this is the only step that needs the network).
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
LOG="$(mktemp)"; trap 'rm -f "$LOG"' EXIT
run() { "$@" >"$LOG" 2>&1 || { cat "$LOG" >&2; echo "failed: $*" >&2; exit 1; }; }

# 1. Place, route and check.
./draw.sh route

# 2. The board house's footprint for every part number, if not already here.
mkdir -p jlc_library fab
for number in $("$PY" -c "
import circuit
print(' '.join(sorted({p['lcsc'] for p in circuit.PARTS.values() if p['lcsc'] and p['lcsc'] != circuit.TBD})))" 2>/dev/null); do
  if [ ! -s "jlc_library/$number.json" ]; then
    echo "fetching the board house's footprint for $number"
    curl -sS -m 30 -A "curl" -o "jlc_library/$number.json" \
      "https://easyeda.com/api/products/$number/components?version=6.4.19.5" || { echo "could not fetch $number" >&2; exit 1; }
    sleep 1
  fi
done

# 3. The design-rule report, kept with the files it describes.
rm -rf fab/gerbers
rm -f fab/carrier_gerbers.zip fab/bom.csv fab/placement.csv fab/drc_report.txt fab/READ_ME_FIRST.txt
"$CLI" pcb drc --severity-all --all-track-errors --output fab/drc_report.txt carrier.kicad_pcb >"$LOG" 2>&1 \
  || { cat "$LOG" >&2; echo "the design-rule check could not run" >&2; exit 1; }

# 4. Parts list and placement list.
if ! "$PY" make_fab.py >"$LOG" 2>&1; then
  grep -v "stdpbase\|wxApp" "$LOG" >&2 || true
  echo "make_fab.py failed; the lists were not written" >&2
  exit 1
fi
grep -v "stdpbase\|wxApp" "$LOG" || true

# 5. Gerbers and drill files.
mkdir -p fab/gerbers
run "$CLI" pcb export gerbers --layers "F.Cu,In1.Cu,In2.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,F.Paste,Edge.Cuts" \
  --subtract-soldermask --output fab/gerbers/ carrier.kicad_pcb
run "$CLI" pcb export drill --format excellon --excellon-units mm --excellon-separate-th \
  --output fab/gerbers/ carrier.kicad_pcb
(cd fab && zip -q -r -X carrier_gerbers.zip gerbers && rm -rf gerbers)

# 6. The board at full size, for laying on the back of the real screen.
run "$CLI" pcb export pdf --mode-single --layers "F.SilkS,F.Fab,Edge.Cuts,F.Cu" --black-and-white \
  --output carrier_1to1.pdf carrier.kicad_pcb
[ -s carrier_1to1.pdf ] || { echo "the full-size drawing was not written" >&2; exit 1; }

# 7. A compressed copy of the routed board, for the repository (the board file itself is over
#    the 1 MB limit on what may be pushed, and routing does not come out the same twice).
gzip -9 -c carrier.kicad_pcb > carrier.kicad_pcb.gz

echo "fab/ now holds:"; ls -1 fab
