"""The circuit of the AutoFOV all-in-one board, revision 2.1, as data.

This board replaces the MJKZZ StackRail controller as well as the hand wiring.
It carries the screen and a Feather, takes power from a USB-C power-delivery
charger, drives the focus rail's stepper motor, fires the camera, reads the
rail's two limit switches and the MJKZZ infrared remote, and feeds the
distance sensor and the accelerometer over a STEMMA QT cable.

STATUS: a draft. The circuit is written down and each chip's pins are checked
against its maker's datasheet (named beside it), and two independent reviews
(electrical; mechanical and connectors) have been through it and their
findings taken in. make_board.py places the
parts and route.py routes them on four layers; the routed board passes KiCad's
design-rule check. The soft start, the sensors' power switch and the software
reset were simulated on 12/31/26 across the spread of their transistors
(sim/simulate.py; all three hold). Nothing has been built, and the routing is
an autorouter's except where route.py lays a connection by rule first.
The earlier plain carrier is kept in plain-carrier-draft/.

The board is a sandwich. The 2.8-inch screen (Adafruit 2090) is soldered to
one face on its header rows; everything else is on the other face. It takes
any of three Feathers, so every net is tied to a header POSITION, not to a
GPIO number:

    position   Adafruit ESP32-S3   UM FeatherS3[D]   UM FeatherS31[D]   used for
    A0         18                  17                8                  STEP
    A1         17                  18                9                  DIR
    A2         16                  14                46                 screen backlight
    A3         15                  12                47                 camera shutter
    A4         14                  6                 48                 limit switch A
    A5         8                   5                 49                 motor supply voltage (analogue)
    SCK/MO     36/35               36/35             2/4                screen SPI
    MI         37                  37                5                  red LED
    RX/TX      38/39               44/43             59/58              driver serial line
    D13        13                  11                25                 driver enable
    D12        12                  10                24                 sensors' power off (and the whole-board reset)
    D11        11                  7                 23                 touch interrupt
    D10        10                  3                 22                 screen D/C
    D9         9                   1                 21                 infrared receiver
    D6         6                   38                20                 the motor driver's fault and stall line
    3rd pin    (3.3 V)             0                 61                 screen CS (Unexpected Maker boards only)
    D5         5                   33                19                 limit switch B
    SCL/SDA    4/3                 9/8               6/7                I2C

Every header position that carries a GPIO on all three boards is now used.
Anything more goes on the I/O expander (U4), eight slow lines on the I2C bus:
the blue LED, the screen's reset, the charger's "agreed" line, and five spares
on pads (revision 2.1). The FeatherS3[D] also has a second QT socket of its
own, on two pins that are not on its headers (GPIO 15 and 16) and a 3.3 V it
can switch: a separate I2C bus this board leaves free.
Two positions are left unconnected on purpose because the boards disagree
about them: the third pin of the long row (3.3 V on the Adafruit board, a
boot-strapping GPIO on both Unexpected Maker boards) and the last pin of the
long row (a debug output on the Adafruit board, a switched 3.3 V output on the
others). The current Adafruit board fits the sockets but has too little flash
for the motion firmware; the board is meant for the FeatherS3[D].

A part is one of:
    two(value, footprint, lcsc, net_a, net_b)   two pads that may be either way round
    part(value, footprint, lcsc, {pad: net})    every pad named; None means the pad connects to nothing
    unfitted(footprint, {pad: net})             copper only: you solder the part, or nothing goes there
"""

# The board house's part number for a part that has not been chosen yet.
# Nothing can be ordered while any part still carries it.
TBD = "TBD"


def two(value, footprint, lcsc, net_a, net_b):
    return {"value": value, "footprint": footprint, "lcsc": lcsc, "either_way": True, "pads": {"1": net_a, "2": net_b}}


def part(value, footprint, lcsc, pads):
    return {"value": value, "footprint": footprint, "lcsc": lcsc, "either_way": False,
            "pads": {str(k): v for k, v in pads.items()}}


def unfitted(footprint, pads=None):
    return {"value": None, "footprint": footprint, "lcsc": None, "either_way": False,
            "pads": {str(k): v for k, v in (pads or {}).items()}}


R0603, C0603, C0805, C1206 = "R_0603_1608Metric", "C_0603_1608Metric", "C_0805_2012Metric", "C_1206_3216Metric"
SOT23 = "SOT-23"
QT = "JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal"
TESTPAD = "TestPoint_Pad_D1.5mm"
JACK = "Jack_3.5mm_KoreanHropartsElec_PJ-320D-4A_Horizontal"
JACK_25 = "Jack_2.5mm_PJ-226"          # drawn from the board house's own land pattern, in make_board.py

# Board-house (LCSC / JLCPCB) part numbers. Each was looked up in JLCPCB's own
# parts library on 2026-12-29 and the name it returned is beside it; stock was
# not checked. The first three lines are carried over from the AutoOPTICS
# rev G board.
N = {
    "1k": "C21190", "10k": "C25804", "22k": "C31850", "100k": "C25803",
    "100nF": "C14663",              # 50 V, so it serves across the motor supply too
    "10nF": "C57112", "10uF": "C237493",
    "10uF 50V": "C13585",           # Samsung CL31A106KBHNNNE, 1206
    "22uF 25V": "C12891",           # Samsung CL31A226KAHNNNE, 1206
    "56k": "C23206",                # Uniroyal 0603WAF5602T5E
    "22nF 50V": "C21122",           # Samsung CL10B223KB8NNNC
    "1uF 50V": "C15849",            # Samsung CL10A105KB8NNNC
    "4.7uF": "C19666",              # Samsung CL10A475KO8NNNC, 16 V
    "0R15": "C2683383",             # Ever Ohms RLH12FTCR150, 1206 current-sense resistor, 1 %, 1 W
    "TCA9554": "C477924",           # TI TCA9554PWR, TSSOP-16: eight I/O lines on I2C
    "4.7k": "C23162",
    "BAT54": "C21107",              # onsemi BAT54HT1G, SOD-323 Schottky: 1 cathode, 2 anode
    "74LVC1G157": "C42437002",      # TECH PUBLIC TP74LVC1G157S6, SOT-23-6, a two-way selector: 1 I1, 2 GND, 3 I0, 4 Y, 5 VCC, 6 S
    "TVS 24V x2": "C2687131",       # PESD2CAN, SOT-23: two 24 V lines (1, 2) to ground (3)
    "TVS 3.3V x2": "C2923380",      # PESD3V3L2BT, SOT-23: two 3.3 V lines (1, 2) to ground (3)
    "push switch": "C780035",       # XKB5858-Z-E-75: latching push switch, side-actuated, through-hole, 30 V 0.1 A
    "2N7002": "C414015",            # 2N7002K, SOT-23: 1 gate, 2 source, 3 drain
    "SMBJ20A": "C364296",
    "100uF 35V": "C5243822",        # NJCON 1010350607TR, 6.3 mm can
    "red LED": "C2286",             # Kento KT-0603R
    # Side-emitting LEDs, one family and one size (XINGLIGHT XL-2106, 2.1 x 1.0 mm): 1 cathode, 2 anode.
    # The smaller XL-1606 was used first; its red is one the board house will only fit on its dearer service.
    "side LED white": "C965873", "side LED blue": "C965872", "side LED red": "C965867",   # XL-2106 UWC, UBC, SURC
    "330R": "C23138", "470R": "C23179",
    "QT": "C160404",                # JST SM04B-SRSS-TB(LF)(SN)
    "jack": "C95562",               # Korean Hroparts PJ-320D-4A, 3.5 mm, four contacts
    "camera jack": "C145820",       # Korean Hroparts PJ-226-4A, 2.5 mm, four contacts, 4 mm tall
    # The Feather's two socket strips, ordinary 8.5 mm ones, which the board house fits: HCTL
    # PM254-1-12-Z-8.5 and PM254-1-16-Z-8.5. They are used when SOCKET_H is 8.5; low 5 mm strips
    # have no part number here and are fitted by hand (see SOCKET_H).
    "socket 12": "C2897375", "socket 16": "C2897379",
    "motor header": "C7429673",     # ZX-XH2.54-4PWT: a JST XH pattern shrouded header, 4-way, surface-mount, side entry
    "IR receiver": "C511498",       # Vishay TSOP75238TR, 38 kHz, the side-view taping
    "100R": "C22775",
    "AO3401A": "C15127",            # P-channel MOSFET, SOT-23: 1 gate, 2 source, 3 drain; fully on at 2.5 V
}


def r(value, a, b):
    return two(value, R0603, N[value], a, b)


def c(value, a, b):
    return two(value, C0603, N[value], a, b)


def tp(netname):
    return unfitted(TESTPAD, {1: netname})


# The Feather's two header rows in socket-pad order, pad 1 first. Read from
# Adafruit's own board file for the Feather ESP32-S3; both Unexpected Maker
# pinout cards show the same physical order.
# How high the Feather's socket strips stand: 5.0 (low ones, fitted by hand) or 8.5 (ordinary
# ones, which the board house fits). Low ones bring the Feather 3.5 mm nearer the board and make
# the case that much thinner (29.2 mm deep against 32.7: case_view.html shows both); the owner
# asked for them on 30 December 2026. On 1 January 2027 he tried the order with ordinary ones
# fitted ("just use normal headers"), then went back to low ones the same day: he buys them and
# cuts their tails short before soldering them in.
# The board house stocks 5 mm strips only up to ten positions, and by their maker's drawing each
# is half a millimetre longer than its pins' spacing, so two cannot stand end to end in one row;
# so low strips are bought and soldered by hand (Adafruit's "short Feather headers" are the 12
# and 16 position pair). With a low socket the Feather's own pins, 6 mm long as sold, have to be
# cut to about 4 mm or it rides high. The Feather's underside is then 7.5 mm up (11 mm on
# ordinary sockets, with its pins as sold). Setting this to 8.5 puts the board house's strips on
# the parts list; the copper is the same either way.
SOCKET_H = 5.0
SOCKETS_FITTED = SOCKET_H > 6.5                  # by the board house; low ones are not
FEATHER_SHORT = ("BAT", "EN", "USB", "D13", "D12", "D11", "D10", "D9", "D6", "D5", "SCL", "SDA")
FEATHER_LONG = ("RST", "3V", "pin3", "GND", "A0", "A1", "A2", "A3", "A4", "A5", "SCK", "MO", "MI", "RX", "TX", "pin16")
FEATHER_USES = {
    "3V": "3V3", "GND": "GND", "USB": "VUSB",
    "EN": "FEATHER_EN",     # the Feather's regulator enable: pulled low by Q25 for the software reset
    "SCK": "SCK", "MO": "MOSI", "SCL": "SCL", "SDA": "SDA",
    "D10": "TFT_DC", "A2": "TFT_LITE", "D11": "TOUCH_INT",
    # The screen's select line. On the Unexpected Maker boards the third pin
    # of the long row is a free input/output (GPIO0 on the FeatherS3[D]); it
    # is also the pin that chooses the boot mode at reset, which is safe here
    # because the screen's select is only an input and does not pull on it.
    # On the Adafruit board the same position is 3.3 V, so that board cannot
    # drive it: see the link JP6.
    "pin3": "FEATHER_P3",
    # The red status LED on the right-hand edge. (The blue one is on the
    # expander, U4, since revision 2.1; its pin went to the driver's fault line.)
    "MI": "LED_RED",
    # The motor driver's fault and stall output, on a real pin so that it can
    # interrupt the firmware the moment it rises. Through 1 k (R57): the
    # driver's pin is a push-pull output, and if this board is ever taken for
    # the hand-wired instrument the firmware drives this position as the
    # screen's reset.
    "D6": "DRV_DIAG",
    # The infrared receiver's output. It is on D9 and not on MI, which the
    # red LED has, because D9 is a pin that can wake the chip from deep sleep
    # on both Feathers (GPIO9 and GPIO1) and MI (GPIO37) is not: with this the
    # remote can wake a sleeping instrument.
    "D9": "IR_RX",
    # the motor driver
    "A0": "STEP", "A1": "DIR", "D13": "DRV_EN",        # high to run; it reaches the driver only through the solder link JP3
    # Its one-wire serial line. The TX position reaches it through 1 k and the
    # RX position directly (TMC2209 datasheet, section 4.3). On the
    # FeatherS3[D] these two are the pins the chip prints its start-up
    # messages on; the driver ignores anything that is not a valid message.
    "TX": "DRV_TX", "RX": "DRV_UART",
    "A3": "SHUTTER",        # high lights the optocoupler that closes the camera's shutter line
    "A4": "LIMIT_A", "D5": "LIMIT_B",       # low when that switch is closed
    "A5": "VM_SENSE",       # the motor supply divided by 11, on an input that can measure with WiFi on
    "D12": "QT_OFF",        # high switches the sensor sockets' power off: the sensors' reset, see Q22
}

# The screen's SPI-side header row (JP2 on Adafruit's rev D board file), pad 1
# first: GND, Vin, 3.3 V out, CLK, MISO, MOSI, CS, D/C, RST, Lite, GND, IRQ,
# SDA, SCL, IM3, IM2, IM1, IM0, card CS, card detect. Its MISO is left
# unconnected: the Feather position it used now reads the infrared receiver.
#
# The screen leaves the factory in 8-bit mode. It is in SPI mode when IM1, IM2
# and IM3 are high, which on the screen means closing three solder jumpers
# that end up sealed between the two boards. Each IM pin has only a 10 k
# pull-down on the screen, so this board ties those three to the screen's own
# 3.3 V output on the next-but-one pin and the jumpers stop mattering. IM0
# stays low. (Found by the independent review.)
#
# Its reset pin was not wired before revision 2.1: the screen board has its own
# reset chip (IC4, an APX803, with a 10 k pull-up, in Adafruit's board file),
# and Adafruit's notes call the pin optional. It now goes to the expander
# (U4) through 1 k (R58), so that the firmware can reset the screen alone;
# left as an input, which is how the expander wakes, the line is the screen's
# own and nothing has changed. Its select pin IS driven, through the link
# JP6. For one revision it was tied to ground to save a Feather pin; the
# third review showed why that will not do: the screen counts bits from the
# moment its select goes low, so if the firmware is ever reset part-way
# through a byte, the screen is out of step from then on and nothing but
# switching its power off can put it right.
SCREEN_SPI_ROW = ("GND", "TFT_VIN", "TFT_3VO", "SCK", None, "MOSI", "TFT_CS", "TFT_DC", "TFT_RST", "TFT_LITE",
                  "GND", "TOUCH_INT", "SDA", "SCL", "TFT_3VO", "TFT_3VO", "TFT_3VO", None, "SD_CS", None)
# Its 8-bit-side row (JP1) is soldered only to hold the screen. Pads 1 and 12
# are ground on the screen, so they join the ground plane here; the rest land
# on bare pads. (Pad 2 is the screen's Vin again. It is left bare: joining it
# meant a supply track right across the corner kept clear for the antenna.)
SCREEN_PARALLEL_ROW = ("GND",) + (None,) * 10 + ("GND",) + (None,) * 8

PARTS = {
    # ---------------------------------------------------------------- the Feather, on two socket strips
    # Single-row through-hole socket strips, one hole per Feather pin (how
    # high, and who fits them: see SOCKET_H). Their pins come through to the face
    # the screen is on. Some pins of one row stand over the screen's flat
    # cable (which, and how many, depends on the layout: make_board.py lists
    # them). A tail is about 3.2 mm long, so it stands 1.6 mm into the 2.5 mm
    # between the boards, 2.0 mm at worst; those pins' tails are to be
    # snipped flush before the screen goes on, and all the tails may as well
    # be. (A two-row surface-mount strip
    # was tried and dropped: it worked, but it let the Feather go in a row off.)
    "J10": part(f"Socket 1x12, {SOCKET_H:g} mm high", "PinSocket_1x12_P2.54mm_Vertical", N["socket 12"] if SOCKETS_FITTED else None,
                {i + 1: FEATHER_USES.get(name) for i, name in enumerate(FEATHER_SHORT)}),
    "J11": part(f"Socket 1x16, {SOCKET_H:g} mm high", "PinSocket_1x16_P2.54mm_Vertical", N["socket 16"] if SOCKETS_FITTED else None,
                {i + 1: FEATHER_USES.get(name) for i, name in enumerate(FEATHER_LONG)}),

    # ---------------------------------------------------------------- the screen, soldered on its two header rows
    "J1": unfitted("PinHeader_1x20_P2.54mm_Vertical", {i + 1: n for i, n in enumerate(SCREEN_SPI_ROW)}),
    "J2": unfitted("PinHeader_1x20_P2.54mm_Vertical", {i + 1: n for i, n in enumerate(SCREEN_PARALLEL_ROW)}),
    # The screen's supply: 3.3 V as it leaves the factory, or the 5 V rail if
    # the link is cut and re-bridged. On 5 V the backlight is brighter, but
    # the screen then pulls the touch controller's I2C lines up to 5 V through
    # 10 k, which the ESP32's pins are not rated for.
    # Where the screen's select line comes from. As made, pads 1 and 2 are
    # joined: the Feather's third long-row pin drives it, which is right for
    # the Unexpected Maker boards. For an Adafruit Feather, whose third pin is
    # 3.3 V, cut that and bridge 2 to 3 instead: the screen is then selected
    # for good, with the weakness described above.
    "JP6": unfitted("SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm", {1: "FEATHER_P3", 2: "TFT_CS", 3: "GND"}),
    # Keeps the screen deselected whenever the Feather's pin is not driving
    # it: in reset, asleep, or being programmed. The screen itself has only a
    # logic chip's input on this line (its board file), so nothing on it pulls
    # the Feather's boot-mode pin low. Verified on both Unexpected Maker
    # pinout cards: the third pin is IO0 on the FeatherS3[D], IO61 on the
    # FeatherS31[D], and each is that chip's boot-mode pin.
    "R55": r("100k", "3V3", "TFT_CS"),
    "JP1": unfitted("SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm", {1: "3V3", 2: "TFT_VIN", 3: "VUSB"}),
    "C2": c("100nF", "TFT_VIN", "GND"),
    "R4": r("10k", "SD_CS", "3V3"),          # holds the screen's card socket deselected; no Feather pin is spared for it

    # ---------------------------------------------------------------- sensors and the remote
    # STEMMA QT, pin order from Adafruit's Feather board file: 1 GND, 2 3.3 V,
    # 3 SDA, 4 SCL. The distance sensor and the accelerometer are
    # daisy-chained, so the one socket feeds both. (There was a second, as a
    # spare. It was on the same wires and the same switched supply, so it
    # offered nothing a daisy chain does not, and its place on the edge went
    # to the infrared receiver.) The two mounting tabs (MP) are grounded.
    #
    # A QT cable has four wires (ground, 3.3 V, data, clock) and no fifth for
    # the distance sensor's reset pin. So the reset is done with the cable
    # itself: Q22 switches the 3.3 V that the socket carries. It is on by
    # default (R39 holds the line low); the firmware drives QT_OFF high to
    # cut the power, and everything on the cable, the distance sensor and the
    # accelerometer, starts again from cold. That is a harder reset than the
    # sensor's own reset pin gives, and it needs no extra wire.
    #
    # Three things the second review found and this arrangement answers:
    #   * Switched off, the sensor boards were still fed a trickle through the
    #     pull-up resistors on the two data wires, enough to hold them near
    #     1.5 V and perhaps not reset them. Q23 now pulls the switched supply
    #     to ground through R45 while it is off.
    #   * Switch-on must not be a slam, or the sensors' capacitors pull the
    #     3.3 V rail down as they refill. R38 and C43 delay it by a few
    #     milliseconds and round it off: the rail comes up in a millisecond or two, with a
    #     few tenths of an amp of inrush (the third review's estimate).
    #   * The gate now reaches the full 3.3 V when off.
    # While the power is off the firmware should also hold SDA and SCL low,
    # and wait 80 to 100 ms before switching back on (the switch itself takes 10 to 25 ms to let go).
    # AO3401A and 2N7002, SOT-23: 1 gate, 2 source, 3 drain.
    "J4": part("JST SH 4-pin", QT, N["QT"], {1: "GND", 2: "QT_3V3", 3: "SDA", 4: "SCL", "MP": "GND"}),
    "Q22": part("AO3401A", SOT23, N["AO3401A"], {1: "QT_GATE", 2: "3V3", 3: "QT_3V3"}),
    "R38": r("100k", "QT_OFF", "QT_GATE"),
    "R39": r("1k", "QT_OFF", "GND"),                 # 1 k, not more: see the software reset (Q25)
    "C43": c("100nF", "QT_GATE", "3V3"),
    "Q23": part("2N7002", SOT23, N["2N7002"], {1: "QT_OFF", 2: "GND", 3: "QT_DRAIN"}),
    "R45": r("100R", "QT_3V3", "QT_DRAIN"),
    "C1": two("10uF", C0805, N["10uF"], "3V3", "GND"),
    # Pull-ups for the I2C bus, on this board. Everything else on the bus
    # brings its own: about 10 k each from the screen (twice), the Feather
    # and each sensor board, and 7 to 15 k inside the power-delivery chip.
    # With 10 k here the bus is pulled up by about 1.4 k all told, which
    # leaves room in the 3 mA a device may sink for two more boards on the
    # cable. (4.7 k here, as first fitted, left none: the fourth review.)
    # For a day of revision 2.1 they were left off, to make room for a third
    # board. The review put them back: with no charger plugged in, the
    # power-delivery chip's own pull-ups hang on a dead rail and load the bus,
    # and with the sensor cable out as well these two are a good part of what
    # holds the lines up. A further sensor can go on the FeatherS3[D]'s own
    # second QT socket, which is a separate bus.
    "R51": r("10k", "SCL", "3V3"),
    "R52": r("10k", "SDA", "3V3"),
    # The I/O expander: eight more lines, slow ones, on the I2C bus. A
    # Feather has 21 usable pins and this board used every one; this chip is
    # where anything else goes. TI TCA9554, TSSOP-16 (its datasheet SCPS233E,
    # section 5): 1 A0, 2 A1, 3 A2, 4 to 7 P0 to P3, 8 GND, 9 to 12 P4 to P7,
    # 13 INT, 14 SCL, 15 SDA, 16 VCC. Address 0x20 with A0 to A2 low, clear of
    # the power-delivery chip (0x22 or 0x23), the distance sensor (0x29), the
    # FeatherS3[D]'s battery gauge (0x36), the touch panel (0x38), the
    # accelerometer (0x6A) and a BME680 (0x76 or 0x77).
    # Every line wakes as an input with 100 k up to 3.3 V inside the chip
    # (section 8.3.1), so each use below is one that is safe pulled weakly
    # high until the firmware takes it over:
    #   P0  the blue LED: high lights it, through Q26. R54 is 10 k, not 100 k,
    #       so that the chip's own pull-up leaves Q26's gate at 0.3 V.
    #   P1  the screen's reset, through R58: driven low to reset it, otherwise
    #       left an input.
    #   P2  the charger's "agreed" line, read: low once the charger has agreed.
    #       It is the same line that lights D21. Through 1 k (R59), so that a
    #       firmware slip that drives this line high cannot fight the charger
    #       chip's pin pulling it low.
    #   P3 to P7  spare, each on a pad (TP5 to TP9).
    # Its interrupt output has no Feather pin to go to and is left open; the
    # firmware reads the chip when it wants to know.
    # It is on the board's own 3.3 V, not the sensors' switched supply, so a
    # sensor restart does not touch it; the whole-board power cycle resets it
    # with everything else.
    "U4": part("TCA9554", "TSSOP-16_4.4x5mm_P0.65mm", N["TCA9554"],
               {1: "GND", 2: "GND", 3: "GND", 4: "LED_BLU", 5: "XP_TFT_RST", 6: "XP_PD_GOOD", 7: "XP3", 8: "GND",
                9: "XP4", 10: "XP5", 11: "XP6", 12: "XP7", 13: None, 14: "SCL", 15: "SDA", 16: "3V3"}),
    "C47": c("100nF", "3V3", "GND"),
    "R58": r("1k", "XP_TFT_RST", "TFT_RST"),
    "R59": r("1k", "XP_PD_GOOD", "PD_GOOD_N"),
    "TP5": tp("XP3"), "TP6": tp("XP4"), "TP7": tp("XP5"), "TP8": tp("XP6"), "TP9": tp("XP7"),
    # The infrared receiver: a side-looking one on the left-hand edge (where
    # on it depends on the layout), its two lenses level with the edge and
    # looking out sideways. With the screen facing forward this face of the board is the
    # back of the instrument, so a receiver standing up from it would see
    # nothing; on the edge it can be given a window, or a light pipe or
    # collecting lens. It is on the left because every other connection is,
    # which keeps a case's openings to one side. The price is that the plugs
    # beside it stand in its view.
    # Vishay TSOP75238TR, 38 kHz (its datasheet, document 82494, in
    # reference/): pins 1 and 4 ground, 2 supply, 3 output; "TR" is the reel
    # that feeds it lying on its side. R44 and C44 are the supply filter the
    # datasheet recommends. The motor driver's default chopping frequency
    # (35 kHz) is inside this receiver's band and the motor cable is close
    # by, so the firmware should move it (PWM_FREQ to 23 or 59 kHz).
    # (There was also a header for a second receiver on a lead; with this one
    # looking out of the edge it had no use.)
    "U2": part("TSOP75238TR", "Vishay_TSOP752_side_view", N["IR receiver"],
               {1: "GND", 2: "IR_VS", 3: "IR_RX", 4: "GND"}),
    "R44": r("100R", "3V3", "IR_VS"),
    "C44": c("100nF", "IR_VS", "GND"),

    # ---------------------------------------------------------------- three LEDs on the right-hand edge
    # Side-emitting, all one size, shining out of the right-hand edge, to be
    # seen with the instrument in its case.
    #   white - lights with every shutter pulse, by wire: Q24 switches it from
    #           the same line that fires the camera, so it needs no firmware
    #           and no Feather pin, and it shows a pulse even if the firmware
    #           that ought to report it has stopped.
    #   blue  - LED_BLU high lights it, through Q26. The firmware's to use,
    #           by way of the expander (U4, line P0) since revision 2.1.
    #   red   - LED_RED high lights it, straight from the pin. The firmware's.
    # White and blue need about 3 V, too close to 3.3 V to run from a pin, so
    # each runs from the 5 V that feeds the Feather, through a transistor,
    # at about 4 mA. Red needs 2 V and runs from its pin at about 4 mA.
    # Which end of these LEDs is the cathode: the maker's sheet shows it one
    # way in its outline drawing and the other way in its tape drawing. The
    # board follows the board house's library and the tape drawing, which
    # agree (pad 1 cathode, on the left with the lens pointing away). If that
    # is wrong the LEDs do not light, and nothing is harmed.
    "D24": part("white LED, side", "LED_side_2106", N["side LED white"], {1: "LEDW_K", 2: "LEDW_A"}),
    "R46": r("470R", "VUSB", "LEDW_A"),
    "Q24": part("2N7002", SOT23, N["2N7002"], {1: "SHUTTER", 2: "GND", 3: "LEDW_K"}),
    "D25": part("blue LED, side", "LED_side_2106", N["side LED blue"], {1: "LEDB_K", 2: "LEDB_A"}),
    "R47": r("470R", "VUSB", "LEDB_A"),
    "Q26": part("2N7002", SOT23, N["2N7002"], {1: "LED_BLU", 2: "GND", 3: "LEDB_K"}),
    "R54": r("10k", "LED_BLU", "GND"),               # so it stays dark until the firmware lights it (10 k: see U4)
    "D26": part("red LED, side", "LED_side_2106", N["side LED red"], {1: "GND", 2: "LEDR_A"}),
    "R48": r("330R", "LED_RED", "LEDR_A"),

    # ---------------------------------------------------------------- power in: USB-C power delivery
    # HRO TYPE-C-31-M-12, pad names as in KiCad's footprint (the A and B rows
    # of the USB-C standard: 1 and 12 ground, 4 and 9 VBUS, 5 CC, 6 D+, 7 D-,
    # 8 SBU; SH is the shell and the unnamed pads are two locating holes). It
    # carries power only; the Feather's own socket is still the one for
    # flashing and serial.
    "J20": part("USB-C socket", "USB_C_Receptacle_HRO_TYPE-C-31-M-12", "C165948",
                {"A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "SH": "GND",
                 "A4": "VBUS", "A9": "VBUS", "B4": "VBUS", "B9": "VBUS",
                 "A5": "CC1", "B5": "CC2", "A6": "USB_DP", "A7": "USB_DM",
                 # The second D+ and D- pads sit interleaved with the first pair and are left
                 # off. Power delivery runs on the CC pins and is not affected. The data pair
                 # only lets the chip ask an old non-PD fast charger for more than 5 V, and
                 # that now works with the plug one way up only.
                 "B6": None, "B7": None,
                 "A8": None, "B8": None, "": None}),
    # WCH CH224A, ESSOP-10 with a ground pad (WCH CH224 datasheet V2.1, tables
    # 3-1 and 4-1, figure 6.1.1): 1 VHV, 2 CFG2/SCL, 3 CFG3/SDA, 4 DP, 5 DM,
    # 6 CC2, 7 CC1, 8 VBUS (joined to VHV), 9 CFG1, 10 PG, and the ground pad
    # underneath, which the datasheet calls pin 0 and the board house's
    # library pad 11.
    # It asks the charger for the voltage set by one resistor from CFG1 to
    # ground (table 5-1: 6.8 k for 9 V, 24 k for 12 V, 56 k for 15 V, 120 k
    # for 20 V) and does not switch the power itself. 15 V is asked for, not
    # the 12 V the MJKZZ ran on: 12 V is an optional level that many chargers
    # lack, and the motor driver regulates current whatever the voltage. Not
    # 20 V: the surge clamp below has to stay under the driver's 32 V limit.
    # CFG2 and CFG3 are its I2C pins; they join the board's bus through the
    # links JP4 and JP5 (below). KiCad has no footprint for this package, so
    # make_board.py draws one: the board house's own land pattern for this
    # part number (ten 0.6 x 1.5 mm pads on a 1.0 mm pitch, rows 6.0 mm apart,
    # ground pad 3.3 x 2.1 mm), which agrees with the drawing in section 9.1
    # (body 3.9 x 5.0 mm, 6.0 mm across the leads, 1.0 mm pitch).
    "U20": part("CH224A", "ESSOP-10-1EP_3.9x4.9mm_P1.0mm", "C42459160",
                {1: "VBUS", 2: "PD_SCL", 3: "PD_SDA", 4: "USB_DP", 5: "USB_DM", 6: "CC2", 7: "CC1", 8: "VBUS",
                 9: "PD_CFG", 10: "PD_GOOD_N", 11: "GND"}),
    # Pins 2 and 3 are this chip's own I2C port (datasheet, section 5.2.3: it
    # is switched on whenever the voltage is set by a single resistor, as it
    # is here; address 0x22 or 0x23). Through it the firmware can read which
    # protocol the charger answered (register 0x09), the current on offer
    # (0x50) and the charger's whole list of voltages (0x60 to 0x8F), and can
    # ask for a different voltage (0x0A: 0 = 5 V, 1 = 9 V, 2 = 12 V, 3 = 15 V,
    # 4 = 20 V). The pins stand 6.5 V. They join the board's I2C bus through
    # two solder links that are bridged as made, JP4 and JP5: what these pins
    # do to the bus while the chip has no power (the Feather on a computer's
    # USB, no charger) is not in the datasheet, and if they drag it down the
    # links can be cut.
    "JP4": unfitted("SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm", {1: "SCL", 2: "PD_SCL"}),
    "JP5": unfitted("SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm", {1: "SDA", 2: "PD_SDA"}),
    # Static protection on the socket's four small pins. The two CC pins are
    # rated 32 V on the chip (section 8.1.1), so a slip that touches one to
    # the 15 V pin beside it is already survivable; these are for static.
    # The CC pair has 24 V parts so that such a slip does not make them
    # conduct; the data pair, rated 3.8 V, has 3.3 V parts.
    "D27": part("PESD2CAN", SOT23, N["TVS 24V x2"], {1: "CC1", 2: "CC2", 3: "GND"}),
    "D28": part("PESD3V3L2BT", SOT23, N["TVS 3.3V x2"], {1: "USB_DP", 2: "USB_DM", 3: "GND"}),
    "C20": c("1uF 50V", "VBUS", "GND"),              # the datasheet's 1 uF on VHV, rated for the bus voltage
    "R20": r("56k", "PD_CFG", "GND"),                # asks for 15 V
    # PG is an open drain that pulls low once the charger has agreed. It
    # lights an LED from 3.3 V, and the firmware reads it on the expander (U4,
    # line P2) beside measuring the motor supply itself (VM_SENSE). KiCad's
    # LED footprint: pad 1 cathode, pad 2 anode.
    "D21": part("red LED", "LED_0603_1608Metric", N["red LED"], {1: "PD_GOOD_N", 2: "PD_LED_A"}),
    "R21": r("1k", "3V3", "PD_LED_A"),
    # Resettable fuse, 1.5 A hold, rated 24 V (Bourns MF-MSMF150/24X).
    "F1": two("PTC 1.5A", "Fuse_1812_4532Metric", "C78695", "VBUS", "VBUS_F"),
    # Soft start. A charger expects little capacitance to appear on the cable
    # when it is plugged in, and this board has over 100 uF. A P-channel
    # MOSFET between the fuse and everything else turns on gently.
    # C21 across its gate and source, against R22 and R23, is what makes it
    # gentle. The values are the third review's: with the power button the
    # usual way to switch on is at the full 15 V, not from a fresh plug-in at
    # 5 V, and with the first values (100 k, 10 k, 1 uF) that was 3 to 6 A for
    # half a millisecond, at the edge of what this transistor and a charger
    # will stand. With 22 k, 10 k and 10 uF the same model gives 0.7 to 1.7 A
    # over about 2 ms, and the board goes off about a third of a second after
    # the button is let out. Not yet measured: put a scope on it.
    # AO3407A, SOT-23 (AOS datasheet): 1 gate, 2 source,
    # 3 drain. The zener (1 cathode, 2 anode) keeps the gate within 10 V of
    # the source when the bus is at 15 V; at 5 V the divider gives it 3.4 V.
    "Q20": part("AO3407A", SOT23, "C15155", {1: "SS_GATE", 2: "VBUS_F", 3: "VM"}),
    "R22": r("22k", "VBUS_F", "SS_GATE"),
    "R23": r("10k", "SS_GATE", "PWR_SW"),            # to ground through the power button
    "C21": two("10uF 50V", C1206, N["10uF 50V"], "VBUS_F", "SS_GATE"),
    "D20": part("BZT52C10", "D_SOD-123", "C155227", {1: "VBUS_F", 2: "SS_GATE"}),
    # Surge clamp, SMBJ20A: stands off 20 V, so it also sits quiet if a
    # charger ever gives 20 V (the firmware could ask for it by mistake); everything else
    # on the motor supply is rated 24 V or more. 1 cathode, 2 anode.
    "D22": part("SMBJ20A", "D_SMB", N["SMBJ20A"], {1: "VM", 2: "GND"}),
    # The motor supply, divided by 11 for the Feather to measure: 15 V reads
    # 1.36 V, a plain 5 V source reads 0.45 V.
    "R24": r("100k", "VM", "VM_SENSE"),
    "R25": r("10k", "VM_SENSE", "GND"),
    "C22": c("100nF", "VM_SENSE", "GND"),

    # ---------------------------------------------------------------- 5 V for the Feather
    # TPS62933F, SOT-583 (TI SLUSEA4D, table 7-1): 1 RT, 2 EN, 3 VIN, 4 GND,
    # 5 SW, 6 BST, 7 SS, 8 FB. RT open is 500 kHz and EN open is enabled.
    # TI's table 10-2 gives 6.8 uH for 5 V at 500 kHz; the 4.7 uH part already
    # laid out on the AutoOPTICS board gives 48 % ripple at 15 V in, inside
    # the 20 to 60 % TI allows. 56 k over 10 k sets 5.28 V (the reference is
    # 0.8 V), which the diode below brings to about 4.9 V at the Feather.
    "U21": part("TPS62933F", "SOT-583-8", "C5219272",
                {1: None, 2: None, 3: "VM", 4: "GND", 5: "SW", 6: "BST", 7: "SS", 8: "FB"}),
    "C23": two("10uF 50V", C1206, N["10uF 50V"], "VM", "GND"),
    "C24": c("100nF", "VM", "GND"),
    "C25": c("100nF", "BST", "SW"),
    "L1": two("4.7uH", "L_Sunlord_MWSA0603S", "C408447", "SW", "5V_SW"),
    "C26": two("22uF 25V", C1206, N["22uF 25V"], "5V_SW", "GND"),
    "C27": two("22uF 25V", C1206, N["22uF 25V"], "5V_SW", "GND"),
    "R26": r("56k", "5V_SW", "FB"),
    "R27": r("10k", "FB", "GND"),
    "C28": c("10nF", "SS", "GND"),
    # SS14 Schottky, SMA: 1 cathode, 2 anode. It stops a computer plugged
    # into the Feather's own USB socket from feeding this board's converter.
    # It does NOT stop the reverse on every Feather. The Unexpected Maker
    # boards have their own diode between their USB socket and this pin, so
    # they are safe. The Adafruit board joins the two directly, so there this
    # board's 5 V would back-feed the computer: with that Feather, unplug the
    # charger before plugging its USB into a computer.
    "D23": part("SS14", "D_SMA", "C2480", {1: "VUSB", 2: "5V_SW"}),

    # ---------------------------------------------------------------- the motor driver
    # TMC2209-LA, QFN-28 5 x 5 mm (Trinamic datasheet rev. 1.03, section 2.2):
    # 1 OB2, 2 ENN, 3 GND, 4 CPO, 5 CPI, 6 VCP, 7 SPREAD, 8 5VOUT, 9 MS1_AD0,
    # 10 MS2_AD1, 11 DIAG, 12 INDEX, 13 CLK, 14 PDN_UART, 15 VCC_IO, 16 STEP,
    # 17 VREF, 18 GND, 19 DIR, 20 STDBY, 21 OA2, 22 VS, 23 BRA, 24 OA1,
    # 25 unused, 26 OB1, 27 BRB, 28 VS, and the die pad (29), which is ground.
    # The footprint is the board house's own land pattern for this part
    # number, drawn by make_board.py: lead pads 0.28 x 0.9 mm centred 2.50 mm
    # out and a 3.5 mm ground pad. The chip's ground slug is 3.7 mm, larger
    # than on its relatives, and KiCad's generic QFN-28 pads reach 0.1 mm
    # further in, to within 0.05 mm of it (datasheet, section 22.1).
    # Strapping, each from the same section: CLK to ground for the internal
    # clock; MS1 and MS2 low for serial address 0; SPREAD and STDBY low;
    # VREF open (full scale, section 9); pin 25 to ground; INDEX unused.
    # DIAG (pin 11) goes to the Feather through R57: high on a stall or a
    # driver fault, cleared by taking the enable line off (section 2.2).
    "U22": part("TMC2209-LA", "TMC2209_QFN-28_5x5mm", "C2150710",
                {1: "OB2", 2: "DRV_ENN", 3: "GND", 4: "CPO", 5: "CPI", 6: "VCP", 7: "GND", 8: "DRV_5V",
                 9: "GND", 10: "GND", 11: "DIAG_OUT", 12: None, 13: "GND", 14: "DRV_UART", 15: "3V3",
                 16: "STEP", 17: None, 18: "GND", 19: "DIR", 20: "GND", 21: "OA2", 22: "VM", 23: "BRA",
                 24: "OA1", 25: "GND", 26: "OB1", 27: "BRB", 28: "VM", 29: "GND"}),
    "C30": c("22nF 50V", "CPO", "CPI"),              # charge pump, 22 nF 50 V
    "C31": c("100nF", "VCP", "VM"),                  # charge pump reservoir, to the motor supply
    "C32": c("4.7uF", "DRV_5V", "GND"),              # the chip's own 5 V regulator, 2.2 to 4.7 uF
    "C33": c("100nF", "VM", "GND"),                  # one at each supply pin
    "C34": c("100nF", "VM", "GND"),
    "C35": part("100uF 35V", "CP_Elec_6.3x7.7", N["100uF 35V"], {1: "VM", 2: "GND"}),      # 1 is positive; at least 100 uF
    "C36": c("100nF", "3V3", "GND"),
    # Sense resistors, 0.15 ohm each: 1.35 A RMS (1.9 A peak) at full scale,
    # the datasheet's formula and table (section 8). That is the ceiling; the
    # firmware sets the running and holding currents below it. It is put
    # there because that is what the chip can hold: its datasheet (section
    # 20.1) gives 1.4 A RMS a coil as the figure for continuous running, and
    # its headline 2 A only "with duty cycle limit, e.g. 1 s on, 1 s standby".
    # The MJKZZ this replaces names 1.875 A as its maximum, which, counted as
    # a peak, the way drivers of its kind count, is the same 1.9 A.
    # For a day of revision 2.1 these were 0.10 ohm (1.92 A RMS), because the
    # owner found 1.35 A too low a ceiling beside the 1.25 A he runs. The
    # review showed the comparison was of an RMS figure with a peak one (his
    # 1.25 A is 0.88 A RMS), that the chip would overheat held above 1.4 A,
    # and that a larger full scale makes every current step coarser. More
    # current than this needs a larger driver, not a smaller resistor.
    # The resistors are 1 W parts in the same size: the worst case is 0.55 W
    # in one of them, with the motor held at full scale on a full step.
    # Full scale is also what the driver falls back to after a reset, until
    # the firmware sets its current again; the driver is held off through a
    # reset, so that matters only if its logic supply dips while it runs.
    "R30": two("0R15", "R_1206_3216Metric", N["0R15"], "BRA", "GND"),
    "R31": two("0R15", "R_1206_3216Metric", N["0R15"], "BRB", "GND"),
    # Switching the motor on. The driver's enable pin (ENN, low to run) is
    # held high, which is off, by R32. Only Q21 can pull it low, and Q21 does
    # so only when the firmware drives DRV_EN HIGH. So the motor is off by
    # default, and stays off until the firmware decides to run it: after its
    # own checks (limit switches, motor supply, whatever else comes before a
    # stack) and not before. It is off while the Feather is absent, in reset,
    # being flashed or crashed (R35 holds the gate low), and during power-up
    # (C42 holds the gate low, so there is no moment of "enabled" as the rails
    # rise). An on-board LED on the Feather's pin, as the Adafruit board has,
    # only pulls the same safe way, and lights when the motor is enabled.
    #
    # JP3 is a pair of solder pads in that one line, open as the board
    # arrives. Until they are bridged the motor cannot run whatever the
    # firmware does, which is the state to write and test the motor code in:
    # the firmware can log what it would have done, with nothing moving.
    # (With the pads open the driver's own enable pin stays off whatever the
    # firmware drives, so reading it back over the serial line only confirms
    # that; the second review corrected an earlier note here.) Bridge the
    # pads once, when the motor code is trusted. After that the firmware can
    # read the enable pin back and see what it set.
    # (The first version put a two-pin header in the enable line itself for a
    # stop switch; the independent review showed it was not safe against a
    # shorted lead, a loaded pin or power-up, and a button is not wanted.)
    "R32": r("10k", "DRV_ENN", "3V3"),
    "Q21": part("2N7002", SOT23, N["2N7002"], {1: "STOP_B", 2: "GND", 3: "DRV_ENN"}),
    "R34": r("1k", "DRV_EN", "STOP_A"),
    "R35": r("10k", "STOP_B", "GND"),                # firm enough that the interlock diode's leakage cannot lift the gate
    "C42": c("100nF", "STOP_B", "GND"),
    "JP3": unfitted("SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm", {1: "STOP_A", 2: "STOP_B"}),
    # The limit switches' own grip on the motor, with no firmware in it. U3
    # picks out the switch that lies in the direction the motor is being
    # driven: LIMIT_A while DIR is high, LIMIT_B while it is low. If that
    # switch is pressed (its line low), D29 pulls the enable transistor's gate
    # down and the driver lets go of the motor, whatever the firmware is
    # doing, hung or not. Turn DIR round and the other switch is the one that
    # counts, so the firmware can always drive back off a pressed switch, and
    # can find the ends of the rail by running onto them.
    # This holds only if DIR high really does drive toward switch A. That is
    # set once, on the bench, with the RUN link still open: by the driver's
    # direction bit, or by which way round the motor or limit plug is wired.
    # With normally-open switches, as fitted, a limit cable that has come
    # unplugged looks like no switch pressed, here as in the firmware.
    # 74LVC1G157: Y is I1 while S is high, I0 while it is low. BAT54, not an
    # ordinary diode, so that the gate is pulled to 0.3 V, well under the
    # transistor's 1 V threshold.
    "U3": part("74LVC1G157", "SOT-23-6", N["74LVC1G157"],
               {1: "LIMIT_A", 2: "GND", 3: "LIMIT_B", 4: "LIMIT_OK", 5: "3V3", 6: "DIR"}),
    "C46": c("100nF", "3V3", "GND"),
    "D29": part("BAT54", "D_SOD-323", N["BAT54"], {1: "LIMIT_OK", 2: "STOP_B"}),
    "R50": r("100k", "DIR", "GND"),                  # so the selector's input does not float while the Feather is away
    "R36": r("100k", "STEP", "GND"),                 # so the step line does not float while the Feather is away
    # A ceramic reservoir right at the driver: the 100 uF can is further off.
    "C37": two("10uF 50V", C1206, N["10uF 50V"], "VM", "GND"),
    "R33": r("1k", "DRV_TX", "DRV_UART"),
    # The driver's fault and stall output, pin 11, to the Feather's D6
    # position through 1 k. (It once had only a test pad, which went because
    # its track kept the chip's own 5 V capacitor from being wired the short
    # way; the owner asked for the line itself in revision 2.1.)
    "R57": r("1k", "DIAG_OUT", "DRV_DIAG"),
    "C38": two("10uF 50V", C1206, N["10uF 50V"], "VM", "GND"),     # a second ceramic reservoir, joined by rule to the other supply pin
    # The motor, as on the MJKZZ's motor port (its manual: "four pins with
    # 2.54mm (0.1 inch) apart. The pin arrangement is A+, A-, B+, and B-."), so
    # the cable that plugs into the MJKZZ today plugs in here.
    #
    # The socket is the shrouded kind the plug goes right into: the JST XH
    # pattern, which is what the ordinary stepper-motor cable ends in (XH
    # four-way at the controller, a six-way plug at the motor). The owner
    # confirmed the MJKZZ's is a full housing; an earlier reading of the
    # manual's photograph took it for an open friction-lock header (Molex KK
    # 254 / KF2510), which was wrong, and the slots that header's plug needed
    # in the board's edge went with it.
    #
    # It is the side-entry, surface-mount version, so the plug goes in from
    # the left in the plane of the board and nothing comes through to the
    # screen's side. Its two hold-down tabs (pads 5 and 6) are at its mouth,
    # so the mouth cannot stand outside the board's edge: it is 0.65 mm
    # inside it.
    #
    # Pins 1 and 2 are coil A and pins 3 and 4 coil B, as on the MJKZZ. Which
    # end is pin 1 does not matter: the coils are on 1-2 and 3-4 either way
    # round, so the other way only reverses the motor, which the firmware
    # can undo. Within coil A the driver's two outputs are in the order that
    # lets their tracks reach the socket without crossing.
    "J21": part("JST XH socket 1x4, side entry", "XH_4_side_SMD", N["motor header"],
                {1: "OA2", 2: "OA1", 3: "OB1", 4: "OB2", 5: None, 6: None}),

    # ---------------------------------------------------------------- on/off
    # A push-push button on the right-hand edge: in is on, out is off. It
    # stands in the line that turns the soft-start transistor on (R23 to
    # ground), so out, that transistor is off and everything after the fuse
    # is dead: the motor supply, the 5 V converter, the Feather, the screen,
    # the sensors. Only the power-delivery chip, on the charger side of the
    # fuse, stays alive. Because it only switches that transistor's gate, the
    # button carries microamps, whatever the board draws; it is rated 30 V and
    # sees the charger's 15 V (20 V at worst) when out. Pressing it in turns
    # the board on through the same gentle soft start as plugging in.
    # Left off the board, the board cannot be switched on.
    # XKB5858-Z-E-75, the owner's choice: through-hole, with a short flat
    # plunger 3.6 x 3.0 mm. Its drawing's contact diagram: pressed in and
    # latched, pin 2 joins pin 4; 5 is the same contact as 2, and 6 as 4.
    # Pins 1 and 3, joined when it is out, are not used.
    "SW1": part("push switch", "XKB5858_E75", N["push switch"],
                {1: None, 2: "PWR_SW", 3: None, 4: "GND", 5: "PWR_SW", 6: "GND"}),
    # A reset of everything from software: a way for the firmware to switch
    # the Feather's 3.3 V off and on again, which restarts the Feather, the
    # screen, the sensors and the driver's logic together. It needs no pin of
    # its own: it is armed and fired with the sensor-reset line, QT_OFF.
    #   * To arm it the firmware holds QT_OFF high for three seconds. R49
    #     charges C45. Q25 stays off meanwhile, because its source is on
    #     QT_OFF itself, which is as high as its gate or higher.
    #   * To fire it the firmware drives QT_OFF low. Now Q25's gate, on the
    #     charged C45, is 3 V above its source: it turns on hard and pulls the
    #     Feather's EN pin down, to QT_OFF. The 3.3 V goes, and the Feather
    #     with it; R39 goes on holding QT_OFF low. Q25 stays on until C45 has
    #     drained through R49, 0.2 to 1.3 s later, and then everything starts
    #     from cold.
    # A sensor reset is a tenth of a second at most, which charges C45 to
    # under half a volt, well short of turning Q25 on, provided the line is
    # driven low again afterwards and not left to float.
    # This is the third review's circuit. The first version had Q25's source
    # on ground; it would have cut the power for a few milliseconds only,
    # because the power going off is itself what stopped C45 charging.
    # Simulated on 12/31/26 (sim/simulate.py), not built: try it on the bench.
    # It rests on the Feather's enable pin being pulled up weakly. The
    # FeatherS3[D] has 100 k there (R10 on its schematic) and the simulation
    # still works at 30 k; at 10 k, with a 2N7002 at the top of its threshold
    # range, the enable current through R39 lifts Q25's source far enough to
    # turn it off again and the power never goes.
    "Q25": part("2N7002", SOT23, N["2N7002"], {1: "PWR_CYCLE", 2: "QT_OFF", 3: "FEATHER_EN"}),
    "R49": r("100k", "QT_OFF", "PWR_CYCLE"),
    "C45": two("10uF", C0805, N["10uF"], "PWR_CYCLE", "GND"),
    # Switching the regulator off is not enough to bring the 3.3 V down on the
    # Unexpected Maker Feathers (the fourth review, from their schematics):
    # their regulator does not discharge its output, and a trickle reaches the
    # dead rail through the Feather's own USB-detect divider and through the
    # power-delivery chip's pull-ups, enough to hold it at a volt or two. That
    # would leave the driver's logic and the Feather's memory half-powered and
    # not reset. Q27 puts 100 ohms across the rail for as long as C45 is
    # charged, which takes it to about 0.2 V. It draws 33 mA for the last two
    # seconds of arming and nothing otherwise: a sensor reset never charges
    # C45 far enough to turn it on.
    "Q27": part("2N7002", SOT23, N["2N7002"], {1: "PWR_CYCLE", 2: "GND", 3: "BLEED"}),
    "R56": r("100R", "3V3", "BLEED"),

    # ---------------------------------------------------------------- camera shutter
    # An optocoupler closes the camera's shutter line, tip to sleeve, as the
    # MJKZZ does. The camera side touches nothing else on the board.
    # Everlight EL817S1(C)(TU)-F, PC817 pinout: 1 anode, 2 cathode, 3 emitter,
    # 4 collector.
    "U1": part("EL817S1", "SMDIP-4_W9.53mm", "C2912100", {1: "SHUT_A", 2: "GND", 3: "CAM_SLEEVE", 4: "CAM_TIP"}),
    "R3": r("1k", "SHUTTER", "SHUT_A"),
    "R37": r("100k", "SHUTTER", "GND"),              # so a floating pin cannot fire the camera
    # A 2.5 mm jack, as the MJKZZ's camera port is, so the camera lead in use
    # plugs straight in (revision 2.2-S; it was a 3.5 mm one before). Tip is
    # the shutter line, sleeve is the camera's common. The ring is the focus
    # line. It is left open, as asked; JP2 is a solder link that joins it to
    # the tip, for a camera that wants focus closed along with the shutter.
    # Korean Hroparts PJ-226-4A (revision 2.3-S), the 3.5 mm limit jack's
    # maker and numbered the same way (drawing of 2013/11/11, in reference/):
    # 1 sleeve, 2 tip, 3 first ring, 4 second ring. Pads 1 and 4 are the pair
    # at the mouth, 3 is half way back on pad 1's side, 2 is the tail at the
    # back. On a three-contact plug the second ring lands on the sleeve, so 4
    # is joined to 1: whichever of that pair is which, the sleeve is on both.
    # Two unnamed locating holes. (Revision 2.2-S had SHOU HAN's PJ-242 here,
    # C431536. The board house lists that one as difficult to assemble and
    # would not fit it: its collar reaches below the board's top face.)
    "J8": part("2.5 mm jack", JACK_25, N["camera jack"],
               {2: "CAM_TIP", 3: "CAM_RING", 1: "CAM_SLEEVE", 4: "CAM_SLEEVE", "": None}),
    "JP2": unfitted("SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm", {1: "CAM_TIP", 2: "CAM_RING"}),

    # ---------------------------------------------------------------- limit switches
    # A 3.5 mm stereo jack wired as the MJKZZ's limit port: sleeve common,
    # tip and ring one switch each, so the existing cable plugs in. The
    # switches are normally open; a closed one pulls its line low. 10 k up to
    # 3.3 V, then 1 k and 100 nF toward the Feather against noise on a long
    # lead. Korean Hroparts PJ-320D-4A, in KiCad's footprint for that part:
    # T tip, R1 and R2 the two rings, S sleeve, and two unnamed locating
    # holes. The board house's own footprint for C95562 has its four pads in
    # the same places to within 0.1 mm, and the review read the same four
    # contacts off the maker's drawing (pin 1 sleeve, 2 tip, 3 ring 1, 4 ring
    # 2). On a three-contact plug the second ring lands on the sleeve, so R2
    # is grounded with S. The two locating holes are made 1.1 mm in
    # make_board.py (the maker asks for 1.0), not KiCad's 1.6 mm.
    "J22": part("3.5 mm jack", JACK, N["jack"],
                {"T": "LIM_A_IN", "R1": "LIM_B_IN", "R2": "GND", "S": "GND", "": None}),
    "R40": r("10k", "LIM_A_IN", "3V3"),
    "R41": r("1k", "LIM_A_IN", "LIMIT_A"),
    "C40": c("100nF", "LIMIT_A", "GND"),
    "R42": r("10k", "LIM_B_IN", "3V3"),
    "R43": r("1k", "LIM_B_IN", "LIMIT_B"),
    "C41": c("100nF", "LIMIT_B", "GND"),

    # ---------------------------------------------------------------- test pads and holes
    "TP2": tp("VM"), "TP3": tp("5V_SW"), "TP4": tp("GND"),
    "H1": unfitted("MountingHole_3.2mm_M3", {"": None}), "H2": unfitted("MountingHole_3.2mm_M3", {"": None}),
    "H3": unfitted("MountingHole_3.2mm_M3", {"": None}), "H4": unfitted("MountingHole_3.2mm_M3", {"": None}),
}

# The one place where two nets are joined by copper: the screen-supply link.
NET_TIES = {"JP1": {"3V3", "TFT_VIN"}, "JP4": {"SCL", "PD_SCL"}, "JP5": {"SDA", "PD_SDA"}}
MIN_SILK_HEIGHT = 1.0
MIN_SILK_STROKE = 0.15

# What is still open before this can be ordered.
OPEN = (
    "J21, the motor socket: a trial of the real cable's plug in a JST XH socket (the owner says the MJKZZ's is a "
    "full housing; XH is the usual one on stepper cables, but it has not been tried)",
    "the limit interlock's sense: DIR high must drive toward switch A; set on the bench with the RUN link open",
    "the software reset (Q25) and the soft start's new values: simulated (sim/simulate.py), not built: scope both",
    "which end of the side LEDs is the cathode: the maker's sheet contradicts itself; test a loose one or ask the board house",
    "what the power-delivery chip's I2C pins do to the bus with no charger plugged in; JP4 and JP5 can be cut",
    "the camera socket: the user's unit is 3.5 mm although the MJKZZ manual says 2.5 mm; try the plug",
    "the limit cable: which of tip and ring is which end of the rail (the firmware can swap them)",
    "the remote's own codes: the firmware already sends the MJKZZ NEC codes, a 38 kHz protocol, which is what the "
    "receiver (U2) is tuned to; the remote's buttons still have to be read and listed",
    "how far the LCD's flat cable and its connector stand up from the back of the real screen: nothing under a "
    "socket pin may stand more than about 1.5 mm proud",
    "what the CH224A does on a charger with no 15 V on offer (not in its datasheet): the firmware must read VM_SENSE "
    "and refuse to run the motor below about 8 V",
    "on the FeatherS31[D] only: whether its A4 and A5 pins can be used singly (the card shows them as one ADC pair)",
    "that the three side LEDs face outward in the board house's preview (their bodies must hang toward the edge)",
)

# What the firmware has to do that the old AutoFOV firmware did not.
# The full list, with the reasons, is ../FIRMWARE_CHANGES.md.
FIRMWARE = (
    "give the display library the select pin (the Feather's third long-row pin, GPIO0 on the FeatherS3[D]) and no reset pin",
    "drive DRV_EN high to run the motor, and only after its own checks; read GSTAT.reset and set the driver up again "
    "after any driver reset",
    "driver set-up: GCONF.pdn_disable = 1 (the serial line is in use), GCONF.mstep_reg_select = 1 and CHOPCONF.MRES for "
    "the microstep (the MS pins are tied low, which alone would mean 1/8), clear GCONF.I_scale_analog, PWM_FREQ off 35 kHz",
    "the blue LED, the screen's reset (low to reset, otherwise leave it an input) and the charger's 'agreed' line "
    "are on the I/O expander at I2C 0x20, lines 0, 1 and 2; lines 3 to 7 are spare pads",
    "the driver's fault and stall line is on the D6 position: high means stop, and taking the enable line off clears it",
    "the sense resistors are 0.15 ohm: full scale is 1.35 A RMS (1.9 A peak), which is also all the driver can hold",
    "set the driver's direction bit so that DIR high drives toward limit switch A (the hardware interlock assumes it); "
    "never move with the driver's internal step generator (VACTUAL), which the interlock cannot see",
    "to reset the sensors: QT_OFF high, SDA and SCL low, 80 to 100 ms (never more, not more than once a second, and not in the first second after a software reset), "
    "then DRIVE QT_OFF low, do not float it, and start the I2C bus again",
    "to restart everything on 3.3 V: hold QT_OFF high for 3 s, then drive it low; power goes at once and returns by "
    "itself 0.2 to 1.3 s later",
    "refuse the motor below about 8 V on VM_SENSE; read the power-delivery chip (I2C 0x22 or 0x23) for what the "
    "charger offered, and ask it for 12 V or 9 V if there is no 15 V",
    "never print on Serial0 on a FeatherS3[D]: those pins are the driver's serial line",
)
