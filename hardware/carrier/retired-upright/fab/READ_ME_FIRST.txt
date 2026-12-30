AutoFOV all-in-one board, revision 1.7: manufacturing files

This board has not been built yet. The files are complete and consistent with
each other. Two rounds of independent review (electrical; mechanical and
connectors) have been through the design: the first on revision 1.1, the second
on the sideways layout at revision 1.5. Their findings are taken in. What has
changed since the second round (the three edge LEDs, the reworked sensor power
switch, the jacks moved out past the edge, the JST XH motor socket, the on/off
switch and the software power-cycle) has been checked by KiCad's rules but not reviewed. Nothing has been
simulated.

What is here
  carrier_gerbers.zip   4 copper layers (front, inner 1 ground, inner 2 3.3 V, back),
                        solder mask, silkscreen, paste, outline and drill files
  bom.csv               parts list for JLCPCB assembly
  placement.csv         where each fitted part goes and how far it is turned
  drc_report.txt        KiCad's design-rule report for this exact board
  ../carrier_1to1.pdf   the board at full size, for a paper fit against the screen

The board house would fit 83 parts of 41 kinds.

Before ordering
  * Order as a 4-layer board, 1.6 mm, with the inner layers in the order above, and
    ask for 1 oz copper on the inner layers if it is offered: the motor driver
    sheds its heat into the inner ground layer.
  * Through-hole parts the board house would fit: the Feather's two socket strips
    (J10, J11). That is their through-hole service, which costs a little more
    than surface-mount alone.
  * Check every turned part in the order form's preview against its pin-1 mark.
  * NOT SETTLED: these pins stand over the connector that the screen's flat cable
    plugs into, which is taller than the cable and whose height is not known:
      J10 pad 5 at (3.38, 13.97) is within 0.8 mm of the screen's LCD cable's connector
      J10 pad 6 at (3.38, 11.43) is within 0.8 mm of the screen's LCD cable's connector
      J10 pad 7 at (3.38, 8.89) is within 0.8 mm of the screen's LCD cable's connector
      J10 pad 8 at (3.38, 6.35) is within 0.8 mm of the screen's LCD cable's connector
    Measure the real screen before soldering it on (step 1 below). If the connector
    stands more than about 1.5 mm proud, this layout needs taller header plastic
    between the boards, or the other layout.
  * The LED (D21) and the three diodes are matched to the board house's drawings
    by which end it names the cathode. The 100 uF capacitor (C35) is matched by
    pad number: its positive end is pad 1, the left-hand pad on this board, and
    the plus mark in the preview should be at that end.
  * The three side LEDs (D24, D25, D26) must face outward: in the preview their
    bodies hang toward the right-hand edge, pads behind them.
  * Ask for the process rails on the top and bottom edges, not the left: parts
    stand at and beyond the left edge.
  * Stock was looked up once from a catalogue mirror, not from the board house:
    the infrared receiver showed 788, the 100 uF capacitor 1,099.
  * Print carrier_1to1.pdf at 100 % and lay it on the back of the real screen:
    the two header rows and the four holes must line up.

Putting it together, in this order
  1. Measure the back of the real screen first. A socket pin's tail stands 1.6 mm
     (2.0 mm at worst) into the 2.5 mm between the boards. Lay a straightedge
     across the screen's back: the flat cable, and the long pale connector it
     plugs into, must not stand more than about 1.5 mm proud where a pin is.
  2. Snip flush the tails of these socket pins on the back: J10 pin 2, J10 pin 3, J10 pin 4, J10 pin 5, J10 pin 6, J10 pin 7, J10 pin 8.
     They are the ones that stand over the screen's flat cable. A strip of Kapton
     tape over the cable costs nothing.
  3. Solder the screen on last, on ordinary pin headers (2.5 mm of plastic between
     the boards). The back of this board says which way round: the screen's pin
     names are printed beside its SPI row, and the outline of its microSD socket
     shows which end that goes. Turned end for end it fits just as well and does
     not work.
  4. The screen's three SPI solder jumpers (IM1, IM2, IM3) do not need closing:
     this board holds those pins high through the header. Closing them does no harm.
  5. The Feather goes in with its USB socket at the board's bottom edge. The pin
     names printed at the ends of the rows (BAT and SDA on one, RST and TX on the
     other) must match the Feather's own.

Using it
  * The motor cannot run until the two solder pads marked RUN (JP3) are bridged.
    Leave them open while the motor firmware is being written and tested. After
    that the firmware alone decides, and the motor is off until it says otherwise.
  * The two jacks' collars stand 2 mm outside the left edge, to go through a case
    wall. The motor socket is a shrouded JST XH, its mouth 0.65 mm inside the edge:
    try the real motor cable's plug in it before trusting that it is the right family.
  * The slide switch on the right-hand edge is on/off: toward OFF it shuts the
    Feather down, and with it the screen, the sensors and the motor. The charger
    side stays live and draws a few tens of milliamps; unplug to cut power fully.
  * The firmware can do the same off-and-on by itself, to reset everything at once:
    it holds the sensor-reset line high for three seconds.
  * Three LEDs shine out of the right-hand edge, top to bottom: white (lights with
    every shutter pulse, by wire), yellow (the Feather's D6 position, high = on)
    and red (D9 position, high = on).
  * The screen's reset and select pins are not wired to the Feather: it resets
    itself, and its select is tied to ground. The firmware gives the display
    library neither pin.
  * Every connection is on the left edge. The infrared receiver (U2) is on it too
    and looks out sideways, so a case needs a window, light pipe or lens there.
    The plugs above it stand in its view toward the top of the board.
    It is a 38 kHz part; the firmware should move the motor driver's chopping
    frequency off 35 kHz so the motor cable does not deafen it.
  * The sensors on the QT socket are reset by switching the socket's power off
    (the Feather's D12 position, high = off; hold SDA and SCL low meanwhile and
    wait 50 ms). No reset wire is needed.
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
