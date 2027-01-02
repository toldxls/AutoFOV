The AutoFOV case

Two printed shells and four spacer rings for the all-in-one board with its
2.8-inch screen and Feather. ./make_case.sh draws them from the board itself
(../carrier-sideways/board.json), so if a socket moves on the board the opening
moves with it. Nothing here has been printed yet.

  case_back.stl     the back shell, lying back-down as it prints
  case_bezel.stl    the bezel, lying face-down as it prints
  case_spacer.stl   a spacer ring: print four
  case_test_pieces.stl   the tripod thread, and one whole end of each shell with
                    its catch: print this first, try your tripod screw in the
                    thread and snap the two ends together, before printing the case
  case_view.html    all of it on the board, to turn round, pull apart and cut open
  case_joint.png    two cuts through the case: how the board is held, and how
                    the bezel goes on
  case_sockets.png  the socket side as it is seen from outside, and a cut
                    through the Feather's USB opening
  make_case.py      the design, with every dimension and the reason for it at the top
  case_page.html    the page case_view.html is made from

Outside it is 71.2 x 90.0 x 29.2 mm, with the Feather on low (5 mm) sockets. It
is as thin as these electronics allow: of the 29.2 mm, 24.3 is the stack itself
(display 4.0, its board 1.6, the gap 2.5, this board 1.6, the Feather's
underside 7.5 up, the Feather 1.6, and 5.5 allowed for the tallest thing on
it), and the rest is a 1.8 mm front plate, a 2 mm back and about a millimetre
of air. The 5.5 is a guess: measure the Feather's tallest part when it comes,
put it in FEATHER_TALLEST, and the case shrinks to suit. It is drawn for a resin printer: the side
walls are 4 mm, the back 2 mm with ribs and the front plate 1.8 mm, and the joint between
the two shells is two 2 mm thicknesses side by side, so there is no thin lip to
snap off. The files lie back-down and face-down; orient and support them as you
usually do.

How it differs from the old case
  The old case screwed the screen to the top and clipped the tub on behind, so
  two small clips carried everything, including whatever the tripod screw was
  holding. Here the electronics are screwed to the BACK shell, which also has
  the tripod thread, so the load goes tripod -> thread -> back shell -> four
  screws -> boards. The bezel carries nothing.

  The bezel snaps on the way the old lid did, with the catch made bigger and
  moved to the two ends. Along the middle 20 mm of each end of the back shell's
  rim there is a triangular rib on the inside, 0.8 mm proud and 2.2 mm tall. A
  lip 2.25 mm thick stands up from the bezel just inside that wall, with a V
  groove in it for the rib (1.5 mm of lip is left behind the groove). To let
  the rib pass, the end wall is a panel 1.6 mm thick and 44 mm wide there, from
  the rim nearly to the back: that is the spring, and it is the old case's wall
  thickness. Down the button side a tongue and groove keep the bezel square.
  (The socket side has no room for either.) Four magnets in the bezel, each
  over the steel head of one of the four screws, help pull it home; they are
  optional.

  The tripod thread is printed in the back, 1/4"-20, with the two diameters
  measured from the old case's file (5.03 and 6.56 mm), so it should fit your
  tripod as that one did. It is 7 mm deep, closed behind so that a long screw
  cannot reach the Feather, in a boss 22 mm across with a rib to the end wall
  and one right across the back. The old one sat in a boss 7.6 mm square, with
  about half a millimetre of material round the thread.

What else you need
  4  M2.5 x 12 pan-head screws in ordinary steel. Not stainless: the magnets
     hold on to their heads. (M2.5 because the screen's corner holes are 3.0 mm,
     which an M3 only just enters; SCREW = "M3" in make_case.py if you prefer.)
  4  magnets, 6 mm across and 2 mm thick, and glue for them. (Not thicker:
     since the case was slimmed the front plate is 1.8 mm, and a 3 mm magnet
     would leave 0.7 mm of it under each pocket. make_case.py refuses. For a
     harder hold use a stronger grade of the same size.)

Putting it together
  1. Glue a magnet into each of the four pockets inside the bezel.
  2. The screws cut their own thread in the four posts. In resin, run an M2.5
     tap through first, or the post may crack.
  3. Put each screw through the screen's corner hole, a spacer ring, and the
     board, BEFORE lowering the boards in: the rings are loose until then, and
     the four screw ends find the four posts.
  4. With the Feather plugged in, lower the whole thing into the back shell,
     sockets into their notches, and tighten the four screws from the screen
     side.
  5. Press the bezel on until both ends click. To take it off, a fingernail
     goes in the notch in the back shell's rim beside either catch.

Which way up
  The screen is turned half a turn on the board (board revision 2.0-S), so that
  with the picture the right way up every socket is on your LEFT: USB-C power
  top left, then the motor socket, the infrared receiver, the sensors' QT
  socket with the Feather's own USB behind it, and the camera and limit jacks
  bottom left. The power button is bottom
  right and the three LEDs above it. The tripod thread is in the upper half of
  the back.

What is assumed and should be checked before or after the first print
  * The display is 4.0 mm thick (its maker's drawing, +/- 0.2). The bezel stands
    0.35 mm off the glass. If it touches or gapes, change GLASS_GAP.
  * The tallest thing on the Feather is taken as 5.5 mm (its battery socket).
    Measure the real one: FEATHER_TALLEST sets how deep the back shell is, and
    every millimetre it comes down is a millimetre off the case.
  * The Feather is taken to sit 7.5 mm above the board: low 5 mm sockets (the board
    says how high; ordinary 8.5 mm ones would make it 11 mm and the case 3.5 mm
    deeper, and case_view.html shows both) and the 2.5 mm of its own header
    plastic, with its pins cut short enough to seat.
  * How far the Feather's USB socket stands past the end of its board is taken
    as up to 1.6 mm (FEATHER_USB_OUT), from its maker's picture. Measure it: the
    beam under its opening is that much thinner than the wall.
  * A USB-C plug's moulded body up to 12.4 x 6.5 mm fits both USB openings with
    0.4 mm to spare all round.
  * A plug's body up to 12 mm across seats on either jack (the limit jack is
    3.5 mm, the camera jack 2.5 mm).
  * How hard the catch is to close and open depends on the resin. By rough
    sums it takes two or three kilograms of push, about twice the old case's.
    The test pieces include one whole end of each shell so that it can be
    tried: too stiff, lower CATCH (0.8) or PANEL_T (1.6); too easy, raise
    CATCH.
  * How well four magnets hold on to four screw heads has not been tried.
  * The thread's diameters are the old case's. If the test piece is tight or
    loose on your tripod, change THREAD_MINOR and THREAD_MAJOR together. It is
    7 mm deep: a tripod screw that stands more than that will bottom. (It
    cannot be deeper in a case this thin: the board's tall capacitor is under it.)
  * The tripod thread is 16.6 mm above the middle of the back, as the instrument
    is used, because the Feather sits over the middle.
  * Two holes in the back are over the Feather's RESET and BOOT buttons, for a
    pencil point. Their places are scaled from its maker's picture, so they may
    be a millimetre out (BUTTON_HOLES).
  * There are three slots in the button side of the back shell (VENTS) because
    the motor driver gives off about 2 W. Set VENTS = False for a closed case.
  * The three LEDs shine through open slots and the infrared receiver looks out
    through an open notch. A strip of clear tape inside closes them if wanted.
  * The QT plug and the motor plug come out by their wires or with tweezers;
    there is no room on that edge for finger-holds.
  * Resin will sit in the four screw holes and the thread until it is washed
    out; the thread has a small drain hole through to the inside.
