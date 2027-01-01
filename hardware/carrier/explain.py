"""What every part and every connection on the AutoFOV all-in-one board is
for, in plain words. make_explorer.py puts these into the interactive page
(board_explorer.html), one card per part and one per connection.

PARTS: reference -> (short name, what it is, what it does for the AutoFOV).
NETS:  net name  -> (short name, what the connection carries).
Both are checked against circuit.py when the page is made, so a part or a
connection added there without a note here stops the build.
"""

PARTS = {
    # ------------------------------------------------------------ the Feather and the screen
    "J10": ("Feather socket, 12-pin row",
            "A low strip of twelve sockets, 5 mm high and soldered by hand, that the Feather's shorter row of pins pushes into.",
            "Carries the Feather's 5 V input, the I2C wires to the sensors and touch panel, the screen's "
            "data/command line, the motor-enable and sensor-reset lines, one limit switch, the infrared receiver's output "
            "and the motor driver's fault line. Its pins come through to the back, over the screen's flat cable, and are snipped flush."),
    "J11": ("Feather socket, 16-pin row",
            "A low strip of sixteen sockets, 5 mm high and soldered by hand, for the Feather's longer row of pins.",
            "Carries 3.3 V and ground from the Feather, the step and direction lines to the motor driver, "
            "the driver's serial line, the shutter output, the screen's SPI clock, data and select, the backlight, "
            "the red LED, one limit switch and the motor-supply measurement. Three of its pins stand over "
            "small parts on the screen's back; every socket tail is snipped flush before the screen goes on."),
    "J1": ("Screen header, SPI row",
           "Twenty holes that the screen's own pin header is soldered into, from the back.",
           "This row carries everything the screen needs: power, the SPI wires that draw the picture, the "
           "backlight, and the touch panel's I2C wires and interrupt. Three of its pins are tied together "
           "here to put the screen in SPI mode."),
    "J2": ("Screen header, 8-bit row",
           "The screen's second row of twenty pins.",
           "Soldered only to hold the screen on squarely. Two of its pins are ground; the rest connect to "
           "nothing on this board."),
    "JP1": ("Screen supply link",
            "Three solder pads; the middle one is bridged to one side.",
            "Chooses what powers the screen: 3.3 V (as made) or the Feather's 5 V."),
    "JP6": ("Screen select link",
            "Three solder pads; the middle one is bridged to one side.",
            "Chooses what drives the screen's select pin. As made, a Feather pin does, which lets the "
            "firmware get the screen back in step after any reset. That pin only exists on the Unexpected "
            "Maker Feathers; for an Adafruit Feather the link is cut and bridged the other way, to ground."),
    "R55": ("Screen select pull-up", "A 100 k resistor to 3.3 V.",
            "Keeps the screen deselected whenever the Feather is not driving the line: in reset, asleep or "
            "being programmed. Stray pulses on the shared wires then cannot confuse it."),
    "C2": ("Screen supply capacitor", "A small ceramic capacitor.",
           "Steadies the screen's supply, beside the link that chooses it."),
    "R4": ("Card-slot hold-off resistor", "A 10 k resistor to 3.3 V.",
           "Keeps the screen's unused microSD slot switched off, so it never answers on the screen's SPI wires."),

    # ------------------------------------------------------------ sensors
    "J4": ("STEMMA QT socket (sensors)",
           "A small four-wire socket: ground, 3.3 V, and the two I2C wires.",
           "One cable from here runs to the distance sensor and on to the accelerometer. The AutoFOV reads "
           "working distance from the first and vibration from the second."),
    "Q22": ("Sensor power switch", "A small P-channel transistor in the socket's 3.3 V line.",
            "On by default. The Feather switches it off for a moment to power-cycle the sensors, which is "
            "how it resets a distance sensor that has stopped answering, with no extra reset wire."),
    "R38": ("Switch gate resistor", "A 100 k resistor into the power switch's gate.",
            "With C43 it delays the sensor power coming back on by about 10 ms and takes the edge off it, "
            "so the sensors' capacitors do not pull the 3.3 V rail down."),
    "R39": ("Switch pull-down", "A 1 k resistor to ground on the reset line.",
            "Keeps the sensors powered whenever the Feather is not driving the line: at power-up, in reset, "
            "or while being programmed. It is also what holds the line low while the board is switched off "
            "during a software reset."),
    "C43": ("Switch gate capacitor", "A small ceramic capacitor on the power switch's gate.",
            "The other half of the gentle switch-on, with R38."),
    "Q23": ("Sensor rail discharge", "A small N-channel transistor.",
            "While the sensors are switched off it pulls their supply to ground through R45. Without it "
            "they stay half-alive on current leaking in through the I2C pull-ups and may not reset."),
    "R45": ("Discharge resistor", "A 100 ohm resistor.",
            "Limits the current when Q23 empties the sensors' supply."),
    "C1": ("3.3 V reservoir", "A 10 uF ceramic capacitor.",
           "A local store of charge on the 3.3 V rail next to the sensor power switch."),

    # ------------------------------------------------------------ infrared remote
    "U2": ("Infrared receiver",
           "A 38 kHz remote-control receiver lying on its side, its two lenses looking out of the left edge.",
           "Picks up the MJKZZ remote's button presses, so the same remote that drove the old controller "
           "drives this board. With the screen facing forward this face of the board is the back, so the "
           "receiver looks out sideways instead."),
    "R44": ("Receiver supply resistor", "A 100 ohm resistor.",
            "With C44, filters the receiver's supply so noise from the rest of the board does not shorten "
            "the remote's range."),
    "C44": ("Receiver supply capacitor", "A small ceramic capacitor.", "The other half of that filter."),

    # ------------------------------------------------------------ edge LEDs
    "D24": ("White LED (shutter)", "A side-emitting white LED on the right edge.",
            "Flashes with every shutter pulse, so a running stack can be seen at a glance. It is wired to "
            "the shutter line itself, so it needs no firmware."),
    "R46": ("White LED resistor", "A 470 ohm resistor.", "Sets the white LED's current, about 4 mA from 5 V."),
    "Q24": ("White LED switch", "A small N-channel transistor.",
            "Turns the white LED on whenever the shutter line is high. It lets the LED run from 5 V, which "
            "a white LED needs, without loading the shutter line."),
    "D25": ("Blue LED (status)", "A side-emitting blue LED on the right edge, the same size as the other two.",
            "A status light for the firmware to use as it likes: WiFi connected, waiting, a limit reached."),
    "R47": ("Blue LED resistor", "A 470 ohm resistor.", "Sets the blue LED's current, about 4 mA from 5 V."),
    "Q26": ("Blue LED switch", "A small N-channel transistor.",
            "Turns the blue LED on when the expander's line goes high. A blue LED needs about 3 V, too close "
            "to 3.3 V to run from a pin, so it runs from 5 V through this."),
    "R54": ("Blue LED pull-down", "A 10 k resistor to ground.",
            "Keeps the blue LED dark until the firmware lights it. It is 10 k so that it wins against the weak "
            "pull-up the expander has on every line when it wakes."),
    "D26": ("Red LED (status)", "A side-emitting red LED on the right edge.",
            "A second status light for the firmware: a fault, a stop."),
    "R48": ("Red LED resistor", "A 330 ohm resistor.", "Sets the red LED's current, about 4 mA."),

    # ------------------------------------------------------------ power in
    "J20": ("USB-C power socket",
            "A USB-C socket for a power-delivery charger. Power only, no data to the Feather.",
            "Where the whole instrument is powered from. It replaces the old controller's 12 V brick."),
    "U20": ("Power-delivery chip",
            "A CH224A: it talks to the charger over the USB-C cable's CC wires.",
            "Asks the charger for 15 V, which is what the stepper motor runs on. It is also on the I2C bus, "
            "so the firmware can read what the charger offered and ask for a different voltage."),
    "C20": ("Charger-side capacitor", "A 1 uF ceramic capacitor.", "Steadies the incoming supply at the power-delivery chip."),
    "R20": ("Voltage-select resistor", "A 56 k resistor.", "Its value tells the power-delivery chip to ask for 15 V."),
    "D21": ("Charger-agreed LED", "A small red LED, facing up from the board.",
            "Lights when the charger has agreed to the requested voltage. It is fed from 3.3 V, so it only shows while the board is switched on."),
    "R21": ("Charger LED resistor", "A 1 k resistor.", "Sets that LED's current."),
    "F1": ("Resettable fuse", "A 1.5 A self-resetting fuse.",
           "Cuts the supply if something shorts, and recovers by itself once the fault is gone."),
    "Q20": ("Soft-start switch", "A P-channel power transistor in the supply line.",
            "Turns the supply on over a couple of milliseconds when the power button is pressed, so the big "
            "capacitors fill without a surge that could trip the charger. It is also the on/off switch for "
            "everything after the fuse."),
    "R22": ("Soft-start resistor", "A 22 k resistor.", "Holds the soft-start switch off until R23 pulls its gate down."),
    "R23": ("Soft-start resistor", "A 10 k resistor, to ground through the power button.",
            "Pulls the soft-start switch's gate down to turn it on, but only while the power button is pressed in."),
    "C21": ("Soft-start capacitor", "A 10 uF ceramic capacitor.",
            "Slows the soft-start switch down. It also keeps the board on for about a third of a second "
            "after the button is let out."),
    "D20": ("Gate protection diode", "A 10 V zener diode.",
            "Stops the soft-start switch's gate from seeing more than 10 V when the supply is 15 V."),
    "D22": ("Surge clamp", "A 20 V transient-suppressor diode across the motor supply.",
            "Absorbs voltage spikes, such as the kick when the motor is stopped suddenly or a cable is pulled."),
    "R24": ("Supply-measurement resistor", "A 100 k resistor.",
            "With R25, divides the motor supply by eleven so the Feather can measure it."),
    "R25": ("Supply-measurement resistor", "A 10 k resistor.",
            "The lower half of that divider. The firmware uses the reading to refuse to run the motor if "
            "the charger has not given enough voltage."),
    "C22": ("Supply-measurement capacitor", "A small ceramic capacitor.", "Smooths the measurement."),

    # ------------------------------------------------------------ 5 V converter
    "U21": ("5 V converter chip", "A TPS62933F switching regulator.",
            "Turns the 15 V motor supply into 5 V for the Feather, efficiently, so nothing gets hot."),
    "C23": ("Converter input capacitor", "A 10 uF ceramic capacitor.",
            "Supplies the sharp pulses of current the converter draws; placed hard against its pins."),
    "C24": ("Converter input capacitor", "A small ceramic capacitor.",
            "Handles the fastest edges of the converter's switching, right at its supply pin."),
    "C25": ("Bootstrap capacitor", "A small ceramic capacitor.", "Powers the converter's internal upper switch."),
    "L1": ("Converter coil", "A 4.7 uH power inductor.",
           "Stores energy between the converter's switching pulses and smooths them into steady 5 V."),
    "C26": ("Converter output capacitor", "A 22 uF ceramic capacitor.", "Smooths the 5 V output."),
    "C27": ("Converter output capacitor", "A 22 uF ceramic capacitor.", "Smooths the 5 V output."),
    "R26": ("Feedback resistor", "A 56 k resistor.", "With R27, sets the converter's output to about 5.3 V."),
    "R27": ("Feedback resistor", "A 10 k resistor.", "The lower half of the divider that sets the output voltage."),
    "C28": ("Converter soft-start capacitor", "A small ceramic capacitor.", "Makes the 5 V come up smoothly."),
    "D23": ("Feather feed diode", "A Schottky diode between the converter and the Feather.",
            "Passes the board's 5 V to the Feather's USB pin, and stops a computer plugged into the "
            "Feather's own USB socket from feeding the converter backwards."),

    # ------------------------------------------------------------ motor driver
    "U22": ("Stepper motor driver",
            "A TMC2209: it takes step and direction pulses and drives the motor's two coils, quietly.",
            "Moves the focus rail. Set to 16 microsteps by the firmware, each step pulse from the Feather moves "
            "the rail 0.156 micrometres. "
            "This chip replaces the whole MJKZZ controller box."),
    "C30": ("Charge-pump capacitor", "A 22 nF ceramic capacitor.", "Part of the driver's internal voltage booster."),
    "C31": ("Charge-pump capacitor", "A small ceramic capacitor.", "Stores the driver's boosted voltage."),
    "C32": ("Driver regulator capacitor", "A 4.7 uF ceramic capacitor.", "Steadies the driver chip's own internal 5 V supply."),
    "C33": ("Driver supply capacitor", "A small ceramic capacitor at the driver's upper supply pin.",
            "Supplies the fast current edges as the driver switches the motor coils."),
    "C34": ("Driver supply capacitor", "A small ceramic capacitor at the driver's lower supply pin.",
            "Supplies the fast current edges as the driver switches the motor coils."),
    "C35": ("Motor supply reservoir", "A 100 uF electrolytic capacitor, the tall can.",
            "The main store of charge for the motor. It also soaks up energy the motor sends back when it stops."),
    "C36": ("Driver logic capacitor", "A small ceramic capacitor.", "Steadies the 3.3 V that the driver's logic pins use."),
    "C37": ("Motor supply reservoir, ceramic", "A 10 uF ceramic capacitor close to the driver.",
            "A fast store of charge beside the driver, backing up the tall can further away."),
    "C38": ("Motor supply reservoir, ceramic", "A second 10 uF ceramic capacitor, joined straight to the driver's other supply pin.",
            "Shares the fast current pulses with C37, so less of the driver's ripple reaches the tall can."),
    "R30": ("Coil A current sensor", "A 0.15 ohm, 1 W power resistor.",
            "The driver measures coil A's current across it. Its value sets the most current the driver "
            "can ever push, 1.35 A, which is also about what the driver chip can hold without overheating; "
            "the firmware sets what the motor actually gets."),
    "R31": ("Coil B current sensor", "A 0.15 ohm, 1 W power resistor.", "The same for coil B."),
    "R32": ("Motor-off pull-up", "A 10 k resistor to 3.3 V on the driver's enable pin.",
            "Holds the motor off unless Q21 pulls the pin down. This is what makes 'off' the default."),
    "Q21": ("Motor-enable switch", "A small N-channel transistor.",
            "The only thing that can switch the motor driver on. It does so when the Feather drives the "
            "enable line high, and only if the RUN solder link is bridged."),
    "R34": ("Enable line resistor", "A 1 k resistor.", "Carries the Feather's motor-enable signal toward the RUN link."),
    "R35": ("Enable gate pull-down", "A 10 k resistor to ground.",
            "Keeps the motor off while the Feather is absent, in reset or being programmed."),
    "C42": ("Enable gate capacitor", "A small ceramic capacitor.",
            "Holds the motor off during the first moments of power-up, while the supplies are still rising."),
    "JP3": ("RUN solder link", "Two solder pads, open as the board arrives.",
            "Until they are bridged the motor cannot run whatever the firmware does. Leave them open while "
            "the motor code is being written and tested; bridge them once it is trusted."),
    "R36": ("Step line pull-down", "A 100 k resistor to ground.", "Stops the step line floating while the Feather is away."),
    "R33": ("Driver serial resistor", "A 1 k resistor.",
            "Lets the Feather's transmit and receive pins share the driver's single serial wire, which is "
            "how the firmware sets motor current and reads the driver's state."),
    "J21": ("Motor socket", "A shrouded four-pin socket (JST XH pattern) that takes the rail's motor cable from the side.",
            "Connects the stepper motor's two coils: A on the top two pins, B on the bottom two. It is the "
            "same kind of socket as on the MJKZZ controller, so the existing motor cable plugs straight in."),
    "SW1": ("Power button", "A push-push button in the top right corner: pressed in is on, out is off.",
            "Out, it switches the soft-start transistor off, which cuts everything after the fuse: the motor "
            "supply, the 5 V converter, the Feather, the screen and the sensors. It only switches that "
            "transistor's control pin, so it carries almost no current itself. Its flat plunger stands "
            "3.5 mm outside the board's edge when off and 2 mm when on."),
    "Q25": ("Software reset switch", "A small N-channel transistor on the Feather's enable pin.",
            "Lets the firmware restart everything on the 3.3 V side at once. The firmware holds the "
            "sensor-reset line high for three seconds, then drives it low. At that moment this transistor "
            "pulls the Feather's enable pin down; the Feather, the screen, the sensors and the driver's "
            "logic lose power, and up to a second or so later they all start again from cold."),
    "R49": ("Power-cycle timing resistor", "A 100 k resistor.",
            "With C45 it sets how long the sensor-reset line must be held to arm a full reset, long enough "
            "that an ordinary tenth-of-a-second sensor reset never does it, and how long the board then "
            "stays off."),
    "Q27": ("Reset drain switch", "A small N-channel transistor.",
            "During a software reset it puts 100 ohms across the 3.3 V rail, so that the rail really falls to "
            "nothing. Without it a trickle through the Feather and the power-delivery chip would hold the rail "
            "at a volt or two and some chips would not restart."),
    "R56": ("Reset drain resistor", "A 100 ohm resistor.", "Limits what the reset drain switch draws to 33 mA."),
    "C45": ("Power-cycle timing capacitor", "A 10 uF ceramic capacitor.",
            "Charges while the reset is being armed, then holds the board off for 0.2 to 1.3 seconds while "
            "it drains, and lets it restart."),

    "U3": ("Limit interlock selector", "A tiny logic chip: a two-way selector.",
           "Makes the limit switches stop the motor without any firmware. It picks out the switch that lies "
           "in the direction the motor is being driven. If that switch is pressed, the driver is switched "
           "off; the other direction stays free, so the rail can always be driven back off a switch."),
    "C46": ("Selector supply capacitor", "A small ceramic capacitor.", "Steadies the supply of the limit interlock's logic chip."),
    "D29": ("Interlock diode", "A small Schottky diode.",
            "When the interlock says stop, it pulls the motor-enable transistor's control pin down, overriding "
            "the Feather."),
    "R50": ("Direction line pull-down", "A 100 k resistor to ground.", "Stops the direction line floating while the Feather is away."),
    "R51": ("I2C clock pull-up", "A 10 k resistor to 3.3 V.",
            "Holds the I2C clock wire high between pulses, with the pull-ups the screen, the Feather and the "
            "sensor boards bring themselves."),
    "R52": ("I2C data pull-up", "A 10 k resistor to 3.3 V.", "The same, for the I2C data wire."),
    "U4": ("I/O expander", "A TCA9554: a small chip that adds eight slow input/output lines over the I2C bus.",
           "A Feather has 21 usable pins and this board uses every one. This chip is where anything more goes: "
           "it runs the blue LED, can reset the screen, and reads whether the charger has agreed. Its other "
           "five lines are spare, on pads, for whatever comes later."),
    "C47": ("Expander supply capacitor", "A small ceramic capacitor.", "Steadies the I/O expander's supply."),
    "R57": ("Driver fault line resistor", "A 1 k resistor.",
            "Carries the motor driver's fault and stall signal to the Feather, and limits the current if the "
            "Feather's pin is ever driven against it."),
    "R58": ("Screen reset resistor", "A 1 k resistor.",
            "Between the expander and the screen's reset pin, so the expander can pull it low to reset the "
            "screen without fighting the screen's own reset chip."),
    "R59": ("Charger-agreed sense resistor", "A 1 k resistor.",
            "Lets the expander read the charger's \"agreed\" line, and protects that line if the firmware "
            "ever drives it by mistake."),
    "TP5": ("Spare line 3", "A bare pad.", "The expander's line 3, unused: solder a wire here for something new."),
    "TP6": ("Spare line 4", "A bare pad.", "The expander's line 4, unused."),
    "TP7": ("Spare line 5", "A bare pad.", "The expander's line 5, unused."),
    "TP8": ("Spare line 6", "A bare pad.", "The expander's line 6, unused."),
    "TP9": ("Spare line 7", "A bare pad.", "The expander's line 7, unused."),
    "JP4": ("Power-delivery clock link", "Two solder pads, joined as the board arrives.",
            "Joins the power-delivery chip's I2C clock pin to the bus. Cut it if that chip disturbs the bus when no charger is plugged in."),
    "JP5": ("Power-delivery data link", "Two solder pads, joined as the board arrives.",
            "Joins the power-delivery chip's I2C data pin to the bus. Cut it if that chip disturbs the bus when no charger is plugged in."),
    "D27": ("USB-C static protection, CC pins", "A pair of 24 V protection diodes in one package.",
            "Takes the sting out of a static spark at the power socket before it reaches the power-delivery chip."),
    "D28": ("USB-C static protection, data pins", "A pair of 3.3 V protection diodes in one package.",
            "The same, for the socket's two data pins."),

    # ------------------------------------------------------------ camera
    "U1": ("Shutter optocoupler", "An optocoupler: an LED and a light-operated switch in one package.",
           "Fires the camera. The Feather lights the LED; the switch closes the camera's shutter contact. "
           "Only light crosses the gap, so the camera is never electrically connected to this board."),
    "R3": ("Optocoupler resistor", "A 1 k resistor.", "Sets the current through the optocoupler's LED."),
    "R37": ("Shutter line pull-down", "A 100 k resistor to ground.",
            "Stops a floating pin from firing the camera while the Feather is starting up."),
    "J8": ("Camera jack", "A 2.5 mm jack, the size of the MJKZZ's camera port, 3.2 mm tall. Each of its four wired solder pads has a "
           "short stub to a via beside it, as a rivet against a levered plug; the two pads at the back are switch contacts, "
           "soldered down and joined to nothing.",
           "The shutter cable to the camera plugs in here: tip is the shutter line, sleeve is the camera's common."),
    "JP2": ("Focus link", "Two solder pads, open as the board arrives.",
            "Bridging them joins the camera's focus line to the shutter line, for a camera that wants both "
            "closed together."),

    # ------------------------------------------------------------ limit switches
    "J22": ("Limit-switch jack", "A 3.5 mm jack, the size of the MJKZZ's limit port, its pads riveted down with vias like the camera jack's.",
            "The cable from the rail's two end switches plugs in here: one switch on the tip, the other on "
            "the ring, sleeve is common. Either one tripping tells the firmware to stop the motor."),
    "R40": ("Limit A pull-up", "A 10 k resistor to 3.3 V.", "Holds the line high until the switch closes it to ground."),
    "R41": ("Limit A filter resistor", "A 1 k resistor.",
            "With C40, filters out contact bounce and anything picked up along the cable, and protects the Feather's pin."),
    "C40": ("Limit A filter capacitor", "A small ceramic capacitor.", "The other half of that filter."),
    "R42": ("Limit B pull-up", "A 10 k resistor to 3.3 V.", "Holds the line high until the switch closes it to ground."),
    "R43": ("Limit B filter resistor", "A 1 k resistor.", "With C41, filters the second switch's line."),
    "C41": ("Limit B filter capacitor", "A small ceramic capacitor.", "The other half of that filter."),

    # ------------------------------------------------------------ test pads and holes
    "TP2": ("Test pad: motor supply", "A bare pad.", "For a meter: the motor supply, 15 V when the charger has agreed."),
    "TP3": ("Test pad: 5 V", "A bare pad.", "For a meter: the 5 V converter's output."),
    "TP4": ("Test pad: ground", "A bare pad.", "For a meter's black lead."),
    "H1": ("Mounting hole", "A 3.2 mm hole.", "Lines up with one of the screen board's four corner holes."),
    "H2": ("Mounting hole", "A 3.2 mm hole.", "Lines up with one of the screen board's four corner holes."),
    "H3": ("Mounting hole", "A 3.2 mm hole.", "Lines up with one of the screen board's four corner holes."),
    "H4": ("Mounting hole", "A 3.2 mm hole.", "Lines up with one of the screen board's four corner holes."),
}

NETS = {
    "GND": ("Ground", "The common return for everything. It is a whole inner layer of the board, so most pads "
                      "reach it through a short track and a via, not through a long track."),
    "3V3": ("3.3 V", "The Feather's own 3.3 V output, which runs the logic on this board, the screen and the sensors. "
                     "It is a whole inner layer too."),
    "VBUS": ("Supply from the charger", "Straight from the USB-C socket, before the fuse: 15 V once the charger has agreed, 5 V until then."),
    "VBUS_F": ("Supply after the fuse", "Between the fuse and the soft-start switch."),
    "VM": ("Motor supply", "The 15 V that runs the motor driver, and that the 5 V converter draws from."),
    "5V_SW": ("5 V from the converter", "The converter's output, about 5.3 V, before the diode to the Feather."),
    "VUSB": ("5 V into the Feather", "The Feather's USB power pin. Fed from this board through D23, or from a computer plugged into the Feather."),
    "SW": ("Converter switching node", "The converter chip's output pin to the coil, slamming between 0 and 15 V half a million times a second. Kept short."),
    "BST": ("Converter bootstrap", "Feeds the converter's upper switch through C25."),
    "FB": ("Converter feedback", "A fraction of the 5 V output, fed back so the converter can hold it steady."),
    "SS": ("Converter soft start", "Sets how smoothly the 5 V comes up."),
    "SS_GATE": ("Soft-start gate", "The control pin of the supply's soft-start switch."),
    "VM_SENSE": ("Motor supply measurement", "The motor supply divided by eleven, for the Feather to measure (pin A5)."),
    "CC1": ("USB-C configuration 1", "One of the two wires the power-delivery chip talks to the charger over."),
    "CC2": ("USB-C configuration 2", "The other of those two wires; which one is used depends on which way up the plug is."),
    "USB_DP": ("USB data +", "Goes only to the power-delivery chip, for older chargers that are asked through the data wires."),
    "USB_DM": ("USB data -", "Goes only to the power-delivery chip, for older chargers that are asked through the data wires."),
    "PD_CFG": ("Voltage select", "R20 on this pin tells the power-delivery chip which voltage to ask for."),
    "PD_GOOD_N": ("Charger agreed", "Pulled low by the power-delivery chip when the charger has agreed; lights D21."),
    "PD_LED_A": ("Charger LED feed", "Between D21 and its resistor."),
    "STEP": ("Step pulses", "One pulse from the Feather (pin A0) moves the motor one microstep."),
    "DIR": ("Direction", "High or low from the Feather (pin A1) sets which way the rail moves. It also tells the limit interlock which switch to watch."),
    "DRV_EN": ("Motor enable, from the Feather", "The Feather drives this high (pin D13) to allow the motor to run."),
    "STOP_A": ("Enable, Feather side of the RUN link", "The enable signal as far as the RUN solder link."),
    "STOP_B": ("Enable, driver side of the RUN link", "The gate of the motor-enable transistor. Low means the motor is off."),
    "DRV_ENN": ("Driver enable pin", "The driver's own enable input: low runs the motor, high (the default) switches it off."),
    "DRV_UART": ("Driver serial wire", "The driver's single serial wire, for settings and status."),
    "DRV_TX": ("Feather transmit to driver", "The Feather's transmit pin, joined to the serial wire through R33."),
    "DRV_5V": ("Driver's internal 5 V", "Made inside the driver chip for itself; C32 steadies it."),
    "CPO": ("Charge pump", "Part of the driver's internal voltage booster."),
    "CPI": ("Charge pump", "Part of the driver's internal voltage booster."),
    "VCP": ("Charge-pump output", "The driver's boosted voltage, which switches on its upper transistors."),
    "OA1": ("Motor coil A, end 1", "One end of the motor's first coil."),
    "OA2": ("Motor coil A, end 2", "The other end of the motor's first coil."),
    "OB1": ("Motor coil B, end 1", "One end of the motor's second coil."),
    "OB2": ("Motor coil B, end 2", "The other end of the motor's second coil."),
    "BRA": ("Coil A current sense", "Coil A's current returns to ground through R30, where the driver measures it."),
    "BRB": ("Coil B current sense", "Coil B's current returns to ground through R31, where the driver measures it."),
    "SHUTTER": ("Shutter pulse", "The Feather drives this high (pin A3) to fire the camera. It also flashes the white LED."),
    "SHUT_A": ("Optocoupler LED feed", "Between R3 and the optocoupler's LED."),
    "CAM_TIP": ("Camera shutter line", "The camera's shutter contact, on the jack's tip."),
    "CAM_RING": ("Camera focus line", "The camera's focus contact, on the jack's ring. Not connected unless JP2 is bridged."),
    "CAM_SLEEVE": ("Camera common", "The camera's own ground. Deliberately not joined to this board's ground."),
    "LIM_A_IN": ("Limit switch A, at the jack", "One end switch, straight from the cable."),
    "LIM_B_IN": ("Limit switch B, at the jack", "The other end switch, straight from the cable."),
    "LIMIT_A": ("Limit switch A, filtered", "To the Feather (pin A4). Low means the switch is pressed."),
    "LIMIT_B": ("Limit switch B, filtered", "To the Feather (pin D5). Low means the switch is pressed."),
    "IR_RX": ("Infrared remote signal", "The receiver's output to the Feather (pin D9, which can wake it from sleep): the remote's button codes."),
    "IR_VS": ("Infrared receiver supply", "3.3 V after the receiver's filter."),
    "FEATHER_EN": ("Feather enable", "The Feather's regulator-enable pin. Q25 pulls it low for up to a second or so when the firmware asks for a full reset."),
    "PWR_SW": ("Power button line", "From the soft-start resistor to ground through the power button. Open, the board is off."),
    "LIMIT_OK": ("Limit interlock output", "High while the switch ahead of the motor is clear; low, it switches the driver off."),
    "PD_SCL": ("Power-delivery chip I2C clock", "The power-delivery chip's own clock pin, joined to the bus by JP4."),
    "PD_SDA": ("Power-delivery chip I2C data", "The power-delivery chip's own data pin, joined to the bus by JP5."),
    "BLEED": ("Reset drain", "Between the reset drain switch and its resistor."),
    "PWR_CYCLE": ("Power-cycle timer", "Charges slowly while the sensor-reset line is held high. When the line then goes low, this is what keeps the board switched off until it has drained."),
    "SDA": ("I2C data", "Shared by the distance sensor, the accelerometer, the screen's touch panel, the I/O expander and the power-delivery chip."),
    "SCL": ("I2C clock", "Shared by the distance sensor, the accelerometer, the screen's touch panel, the I/O expander and the power-delivery chip."),
    "QT_OFF": ("Sensor reset", "The Feather drives this high (pin D12) to cut the sensors' power for a moment. Held high for three seconds and then driven low, it power-cycles the whole board."),
    "QT_GATE": ("Sensor power switch gate", "The control pin of the sensor power switch."),
    "QT_3V3": ("Sensor supply", "The switched 3.3 V that goes out on the QT cable."),
    "QT_DRAIN": ("Sensor supply discharge", "Between the discharge resistor and its transistor."),
    "SCK": ("Screen SPI clock", "Clocks picture data into the screen."),
    "MOSI": ("Screen SPI data", "The picture data itself, from the Feather to the screen."),
    "TFT_CS": ("Screen select", "Low while the Feather is talking to the screen. Going high between messages is what keeps the two in step."),
    "FEATHER_P3": ("Feather's third long-row pin", "A free pin on the Unexpected Maker Feathers (IO0 on the FeatherS3[D], IO61 on the FeatherS31[D]), used for the screen's select. On an Adafruit Feather this position is 3.3 V."),
    "TFT_DC": ("Screen data/command", "Tells the screen whether a byte is a command or picture data (pin D10)."),
    "TFT_LITE": ("Screen backlight", "The Feather dims the backlight with this (pin A2)."),
    "TFT_VIN": ("Screen supply", "Power to the screen, chosen by the JP1 link."),
    "TFT_3VO": ("Screen's own 3.3 V", "The screen board's regulator output, used here only to hold its three mode pins high for SPI."),
    "TOUCH_INT": ("Touch interrupt", "The touch panel pulls this low when the screen is touched (pin D11)."),
    "SD_CS": ("Card-slot select", "Held high by R4 so the unused microSD slot stays off."),
    "LED_BLU": ("Blue LED control", "High from the I/O expander (line 0) lights the blue LED."),
    "DRV_DIAG": ("Driver fault and stall", "High from the motor driver when it has stalled or shut itself off; read by the Feather on pin D6."),
    "DIAG_OUT": ("Driver fault output", "The motor driver's fault pin, before the resistor that protects it."),
    "TFT_RST": ("Screen reset", "Low resets the screen. Normally left alone: the screen has its own reset chip."),
    "XP_TFT_RST": ("Screen reset, at the expander", "The expander's line 1, before its resistor."),
    "XP_PD_GOOD": ("Charger agreed, at the expander", "The expander's line 2, reading the charger's \"agreed\" line through a resistor."),
    "XP3": ("Spare line 3", "An unused expander line, on a pad."),
    "XP4": ("Spare line 4", "An unused expander line, on a pad."),
    "XP5": ("Spare line 5", "An unused expander line, on a pad."),
    "XP6": ("Spare line 6", "An unused expander line, on a pad."),
    "XP7": ("Spare line 7", "An unused expander line, on a pad."),
    "LED_RED": ("Red LED control", "High from the Feather (the MI pin) lights the red LED."),
    "LEDW_A": ("White LED feed", "Between the white LED and its resistor."),
    "LEDW_K": ("White LED switch", "Between the white LED and the transistor that switches it."),
    "LEDB_A": ("Blue LED feed", "Between the blue LED and its resistor."),
    "LEDB_K": ("Blue LED switch", "Between the blue LED and the transistor that switches it."),
    "LEDR_A": ("Red LED feed", "Between the red LED and its resistor."),
}

# The two boards that plug onto this one, drawn as outlines.
NEIGHBOURS = {
    "feather": ("The Feather (plugs in here)",
                "The ESP32-S3 Feather: the computer that runs the AutoFOV firmware.",
                "It reads the sensors, draws the screen, serves the web dashboard over WiFi, listens to the "
                "remote, times the shutter and sends the motor its steps. It sits 7.5 mm above this board on "
                "the two socket strips."),
    "screen": ("The 2.8-inch touch screen (soldered on behind)",
               "Adafruit's 2.8-inch colour touch screen on its own small board.",
               "The instrument's front panel. Its two pin headers are soldered into this board from the back, "
               "leaving a 2.5 mm gap between the two boards."),
}
