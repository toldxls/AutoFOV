The upright layout, retired on 30 December 2026

This was the first layout of the all-in-one board: the Feather standing
upright on the right-hand half with its USB socket at the bottom edge. It was
retired in favour of the sideways layout in ../../carrier-sideways, for three
reasons:

  * With everything added by revision 1.8 it no longer routes: sixteen
    attempts, two connections still unmade.
  * Four of the Feather's socket pins stand over the connector that the
    screen's flat cable plugs into, which is taller than the cable. The
    sideways layout has no pins there.
  * The Feather's own USB socket faces the bottom edge. On the sideways
    layout it is on the left edge with every other connection.

What is here is as it was left, and is NOT fit to order:

  make_board.py     the placement, at revision 1.8 (places, does not route)
  carrier.kicad_pcb the board from the last, failed, routing attempt
  fab/              manufacturing files from revision 1.7, older than the
                    circuit and missing everything added since
  the pictures and board_explorer.html are from revision 1.7 too

To look at it again, copy make_board.py back up one folder and run ./draw.sh
there. The circuit (../circuit.py) has moved on and will move on further, so
expect it to need work.
