AutoFOV all-in-one board, revision 2.3-S: manufacturing files

This board has not been built yet. The files are complete and consistent with
each other. Four rounds of independent review (electrical; mechanical and
connectors) have been through the design, the last on revision 1.9-S, and
neither of that pair found anything that would stop it working. Their
findings are taken in. What changed in answer to them has been checked by
KiCad's rules but not reviewed again. Two circuits were at that point worked
out on paper only: the software reset, and the gentler switch-on for the power
button (both since simulated: see revision 2.1-S below). Nothing has been built.

Revision 2.0-S then turned the screen half a turn on the board, so that with
the picture the right way up every socket is on the user's left, and moved the
Feather, the motor driver, the motor socket and the infrared receiver to suit.
The circuit is the same; the layout of the upper two thirds of the board is
new, and so is all the routing.

Revision 2.1-S (31 December 2026) added headroom, at the owner's asking: an I/O
expander chip (U4, eight slow lines on the I2C bus) that takes over the blue LED,
can reset the screen and reads the charger's 'agreed' line, with five spare
lines on numbered pads; the motor driver's fault and stall line, on the Feather
pin the blue LED had. The soft start, the sensors' power switch and the software
reset were simulated across the spread of their transistors
(../../carrier/sim/simulate.py) and all three hold; they still want a scope on
the first board. The board was routed again, and a fifth independent review went
through this revision. It found no wiring error. It also turned back two changes
this revision first made: smaller sense resistors, for more motor current (the
driver chip cannot hold more than the 1.35 A it already had), and leaving the
I2C pull-ups off (they are needed when no charger is plugged in).

Revision 2.2-S (1 January 2027) made the camera jack (J8) a 2.5 mm one, which is
what the MJKZZ's camera port is, so the camera lead in use plugs straight in.
It was a 3.5 mm jack before. The limit-switch jack (J22) is still 3.5 mm, as the
MJKZZ's is. The full-size drawing (carrier_1to1.pdf) became a US Letter page with
a 50 mm and a 2 inch check line: the A4 page it was printed small on Letter paper.

Revision 2.3-S (the same day) changed which 2.5 mm jack. The first one chosen,
SHOU HAN's PJ-242 (C431536), the board house lists as difficult to assemble and
set to a quantity of nought on the order form. This one is Korean Hroparts'
PJ-226-4A (C145820), from the maker of the limit jack, which the board house
fits without remark. It is wired from its maker's drawing: the tail pad at the
back is the tip (the shutter line), the pad half way along is the ring (the
focus line, open unless JP2 is bridged), and the pair at the mouth are both on
the camera's common, so the sleeve is right whichever of that pair it is. If the
tip and the ring turned out to be the other way round, bridging JP2 would put
it right. An independent check of the wiring against the maker's drawing, the
board house's footprint and photographs of the part agreed with it, and was
least sure of one thing: that the plug's ring lands on the half-way pad (3) and
not on a mouth pad. So when the boards arrive, before connecting a camera and
before JP2 is ever bridged, put a meter on a plug pushed into the jack: tip to
the tail pad, ring to the half-way pad, sleeve to both mouth pads, and the ring
NOT joined to the mouth pads. (If the ring did reach a mouth pad, a bridged JP2
would hold the shutter closed.)

What is here
  carrier_gerbers.zip   4 copper layers (front, inner 1 ground, inner 2 3.3 V, back),
                        solder mask, silkscreen, paste, outline and drill files
  bom.csv               parts list for JLCPCB assembly
  placement.csv         where each fitted part goes and how far it is turned
  drc_report.txt        KiCad's design-rule report for this exact board
  ../carrier_1to1.pdf   the board at full size, for a paper fit against the screen

The board house would fit 100 parts of 46 kinds.

Before ordering
  * Order as a 4-layer board, 1.6 mm, with the inner layers in the order above, and
    ask for 1 oz copper on the inner layers if it is offered: the motor driver
    sheds its heat into the inner ground layer. If choosing it switches the
    assembly from Economic to Standard, leave it at the standard copper.
  * The one through-hole part the board house would fit is the power button
    (SW1). That is their through-hole service, which costs a little more than
    surface-mount alone.
  * The Feather's two socket strips (J10, J11) are NOT fitted: they are low ones,
    5 mm high, bought separately and soldered by hand (Adafruit's 'short Feather
    headers', a 12 and a 16 position strip, are the pair). The board house stocks
    5 mm strips only up to ten positions, and two will not stand end to end.
  * Order it GREEN. On a four-layer board the Economic assembly service is offered
    in green only, 1.6 mm thick, with HASL or ENIG, for 2 to 50 boards and the
    standard layer stack-up (the board house's own table, 1 January 2027). Any
    other colour switches the form to Standard without saying why: white did.
  * Every part was chosen from those the board house allows on its Economic
    assembly service, which needs no rails on the board's edges. Economic is the
    only way this board can be assembled as it is: Standard wants rails and a
    board at least 70 mm wide, and at 62.5 mm the rails would have to go on the
    left and right edges, where the jacks, the power button and the LEDs stand
    at or past the edge. Any option that switches the form to Standard is one
    to leave out.
  * Put this in the order's remark, because the board house publishes no rule
    about it: 'Single boards, no rails. J8 and J22 overhang the left edge by
    1.85 mm; SW1 overhangs the right edge by 1.0 mm, its plunger by 3.5 mm.
    D24, D25, D26: cathode mark toward the upper pad, lens toward the board
    edge.' If they offer to add tooling holes, let them choose the places.
  * Choose 'plugged' vias if it can be had on Economic. About thirty vias stand
    a quarter of a millimetre from a pad of their own net, close enough that
    a plain tented via may be left open beside the solder.
  * Check every turned part in the order form's preview against its pin-1 mark.
  * The LED (D21), the three side LEDs and the diodes are matched to the board house's drawings
    by which end it names the cathode. The 100 uF capacitor (C35) is matched by
    pad number: its positive end is pad 1, the left-hand pad on this board, and
    the plus mark in the preview should be at that end.
  * The three side LEDs (D24, D25, D26) must face outward: in the preview their
    bodies hang toward the right-hand edge, pads behind them, and each one's
    cathode mark is at its upper end. Their maker's datasheet shows the cathode
    at one end in its outline drawing and at the other in its tape drawing; this
    board follows the tape drawing and the board house's own library, which agree.
    The fourth review read the maker's tape drawing closely and puts it at about
    nine in ten that the board is right. If they do turn out reversed they stay
    dark and nothing is harmed; each can be unsoldered, turned over on to its
    other face and put back, which swaps its ends and leaves the lens facing out.
  * When the boards arrive, look at the USB-C power socket (J20): its four shell
    legs are shorter than the board is thick and get no solder paste, so they
    may be unsoldered. Solder them by hand from the FRONT only, and leave the
    back flat there: one of them is over a connector on the screen's back. They
    are what takes the strain of the cable.
  * Stock on 1 January 2027, from the board house's catalogue: the infrared
    receiver 751, the 100 uF capacitor 1,099, the power button 2,175. Everything
    else was in the thousands or more, but for the 2.5 mm camera jack (C145820):
    1,865. The board house's own page for every part on the list was read: each
    is one the Economic service can fit, and none is marked difficult to assemble
    or held for review. (Its catalogue search does not show that mark; the page does.)
    Do not accept a TCA9554A in the expander's place: that one answers at
    the touch panel's I2C address.
  * Print carrier_1to1.pdf at 100 % ('Actual size', not 'Fit to page') and measure
    the check line under the board with a ruler: it must be 50 mm. A print
    dialog left to itself shrinks the page. Then lay it on the back of the real screen:
    the two header rows and the four holes must line up.

Putting it together, in this order
  1. Measure the back of the real screen first. A socket pin's tail stands 1.6 mm
     (2.0 mm at worst) into the 2.5 mm between the boards. Lay a straightedge
     across the screen's back: the flat cable, and the long pale connector it
     plugs into, must not stand more than about 1.5 mm proud where a pin is.
  2. Solder the two low socket strips (J10, 12 positions; J11, 16) on the parts
     side, square to the board: tack one pin, check, then the rest. Then snip
     EVERY tail flush on the back. These must be flush, because they stand over
     the screen's flat cable or over low parts on its back: J10 pin 1, J10 pin 2, J10 pin 3, J10 pin 4, J10 pin 5, J10 pin 6, J10 pin 7, J10 pin 8, J10 pin 9, J10 pin 10, J10 pin 11, J10 pin 12, J11 pin 2, J11 pin 3, J11 pin 4.
     Better still, cut all the tails to about 1.5 mm before soldering, so that
     nothing stands proud at all. Put a strip of Kapton tape over the screen's
     flat cable AND over the small capacitor and regulator beside it (C3 and U1
     on the screen's back): socket pin 3 of the long row, which is the Feather's
     boot pin, stands right over that capacitor.
     Cut the Feather's own pins to about 4 mm below its header plastic (they are
     6 mm as sold), or it will not seat fully in sockets this low. Seated, its
     underside is 7.5 mm above this board; the tallest thing beneath it is the
     camera jack, 4 mm.
     Before ordering, look at the screen you have: at the firmware's present
     rotation the TOP of the picture should be at the end away from the display's
     flat cable (the end with the 8-bit header row). The whole point of this
     layout, sockets on the left with the picture upright, rests on that.
  3. Solder the screen on last, on ordinary pin headers (2.5 mm of plastic between
     the boards), with the pins' SHORT ends through the screen and their long ends
     through this board; trim the long ends afterwards if you like (they stand
     4.4 mm proud, and the case allows for that). The other way up, the long ends
     stand beside the glass and foul the case's bezel.
     Which way round the screen goes: its SPI row (the row with CLK, MOSI, CS
     printed by it) goes in the row of holes at the TOP of this board, nearest
     the title, and its microSD socket ends up where the back of this board
     draws it. That is half a turn from where earlier revisions had it. The back
     of this board has the screen's pin names printed beside that row. Turned end
     for end the screen fits just as well and does not work.
  4. The screen's three SPI solder jumpers (IM1, IM2, IM3) do not need closing:
     this board holds those pins high through the header. Closing them does no harm.
  5. The Feather goes in with its USB socket at the board's left edge. The pin
     names printed at the ends of the rows (BAT and SDA on one, RST and TX on the
     other) must match the Feather's own.

Using it
  * The motor cannot run until the two solder pads marked RUN (JP3) are bridged.
    Leave them open while the motor firmware is being written and tested. After
    that the firmware alone decides, and the motor is off until it says otherwise.
  * The two jacks' collars stand 1.85 mm outside the left edge, to go through a case
    wall. The upper one (LIMIT) is 3.5 mm, the lower one (CAM) 2.5 mm: the same
    sizes as the MJKZZ's two ports, so its leads plug in and cannot be swapped.
    The camera jack's pads nearest the edge begin 0.7 mm from it. The motor socket is a shrouded JST XH, its mouth 0.65 mm inside the edge:
    try the real motor cable's plug in it before trusting that it is the right family.
  * The push button in the top right-hand corner is on/off: in is on. Out, it
    cuts everything after the fuse; only the power-delivery chip stays alive.
    Without the button fitted the board cannot be switched on. Its body stands
    1 mm outside the right-hand edge and its flat plunger 3.5 mm outside when
    off, 2 mm when on, and it has to be pushed to 1.5 mm to change over: a case
    wall thicker than that needs a hollow for the finger (../case has one).
    Check with a meter on the first board that pins 2 and 4 join when it is in.
    The board stays on for about a third of a second after the button is let
    out. Avoid switching off while the motor is drawing full current.
  * The firmware can restart everything on the 3.3 V side by itself (the Feather,
    the screen, the sensors, the driver's logic): it holds the sensor-reset line
    high for three seconds and then drives it low. Simulated, not built: on
    the first board, put a scope on 3.3 V and see that it really falls to nothing.
  * The limit switches stop the motor in hardware. Whichever switch lies in the
    direction of travel, pressed, switches the driver off, whatever the firmware
    is doing; the other direction stays free, to drive back off it. This is only
    right if DIR high drives toward switch A: check that on the bench, with the RUN
    link still open, before trusting it.
  * The most the driver can give the motor is 1.35 A (1.9 A peak); the firmware
    sets what it actually gets.
  * The driver's fault and stall line is on the Feather's D6 position: high
    means it has stalled or shut itself off.
  * The I/O expander (U4) answers at I2C address 0x20. Line 0 is the blue LED
    (high = on), line 1 the screen's reset (low = reset; otherwise leave it an
    input), line 2 reads the charger's 'agreed' line (low = agreed). Lines 3 to
    7 are spare, on the pads marked IO 3 4 5 6 7.
  * JP4 and JP5 join the power-delivery chip to the I2C bus, so the firmware can
    read what the charger offered. If the bus misbehaves with no charger plugged
    in, cut them.
  * Three LEDs shine out of the right-hand edge, top to bottom: white (lights with
    every shutter pulse, by wire), blue (the expander's line 0, high = on)
    and red (MI position, high = on).
  * The screen's select pin is driven from the third pin of the Feather's long
    row, through the solder link JP6. That is a real pin on the Unexpected Maker
    Feathers only. For an Adafruit Feather, cut JP6 between pads 1 and 2 and
    bridge 2 to 3, which ties the select to ground. The screen resets itself;
    the expander's line 1 can also reset it.
  * Leave the screen's microSD slot empty; once the boards are joined it cannot
    be reached anyway.
  * Every connection is on the left edge. The infrared receiver (U2) is on it too
    and looks out sideways, so a case needs a window, light pipe or lens there.
    It sits between the QT plug and the motor plug, beside the Feather's USB end.
    It is a 38 kHz part; the firmware should move the motor driver's chopping
    frequency off 35 kHz so the motor cable does not deafen it.
  * The sensors on the QT socket are reset by switching the socket's power off
    (the Feather's D12 position, high = off; hold SDA and SCL low meanwhile and
    wait 80 to 100 ms). No reset wire is needed.
  * With an Adafruit Feather, unplug the charger from this board before plugging the
    Feather's own USB socket into a computer. That Feather joins its USB socket
    straight to the pin this board feeds 5 V into, so the board would push 5 V back
    up the cable. The Unexpected Maker boards have a diode there and are not affected.
  * The board asks the charger for 15 V. On a charger that cannot give 15 V the
    motor supply may be 5 V or 9 V; the firmware has to read the motor supply and
    refuse to run the motor below about 8 V.
  * The camera jack's ring (the focus line) is not connected. Closing the solder
    link JP2 beside the jack joins it to the shutter line, for a camera that wants
    both closed together.
