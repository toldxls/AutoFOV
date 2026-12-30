The AutoFOV all-in-one board: the circuit and the tools

This folder holds what does not depend on how the board is laid out:

  circuit.py          the circuit, as data: every part, its pads, its part number
  route.py            the autorouter
  draw.sh             place, check, draw (and route, with "route")
  make_fab.sh, .py    the manufacturing files
  make_explorer.py    the interactive page (board_explorer.html)
  part_shapes.py      what each part looks like on that page
  explain.py          what every part and connection is for, in plain words
  explorer_page.html  the page those words and the board are put into
  jlc_library/        the board house's footprint for each part number
  reference/          datasheets and the vendors' board files
  vendor/             the drawing library the interactive page uses

The board itself is built in ../carrier-sideways, which links to all of the
above and adds its own make_board.py (the placement) and hints.json. Run
./make_fab.sh there, not here.

  retired-upright/      the first layout, retired; see the note inside it
  plain-carrier-draft/  the earlier plain carrier, before it became a
                        replacement for the MJKZZ controller

The firmware changes the board needs are listed in ../FIRMWARE_CHANGES.md.
