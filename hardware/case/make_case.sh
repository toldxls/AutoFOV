#!/usr/bin/env bash
# Make the case's printable files (case_back.stl, case_bezel.stl, case_spacer.stl) and
# case_view.html from the board in ../carrier-sideways. The first run sets up a small Python
# environment here (.venv) with the solid-modelling library it uses; that needs the network once.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
  ./.venv/bin/pip install --quiet manifold3d numpy matplotlib
fi
[ -f ../carrier-sideways/board.json ] || { echo "No ../carrier-sideways/board.json yet: run make_explorer.py in ../carrier-sideways first." >&2; exit 1; }
./.venv/bin/python make_case.py
