"""The circuit of the AutoFOV carrier board, revision A, as data.

This file says what the board is meant to be: every part with its value, its
footprint, the board house's part number, and the net on every one of its
pads. make_board.py draws the board from its own description, and the two are
meant to be compared pad by pad before anything is ordered (the same scheme as
the AutoOPTICS carrier this is modelled on).

The board is a sandwich. The 2.8-inch screen (Adafruit 2090) is soldered to
one face on its two header rows; the Feather, the connectors and the small
parts are on the other face. It takes any of three Feathers, so every net is
tied to a header POSITION, not to a GPIO number:

    position   Adafruit ESP32-S3   UM FeatherS3[D]   UM FeatherS31[D]
    A0         18                  17                8
    A1         17                  18                9
    A2         16                  14                46
    A3         15                  12                47
    A4         14                  6                 48
    A5         8                   5                 49
    SCK/MO/MI  36/35/37            36/35/37          2/4/5
    RX/TX      38/39               44/43             59/58
    D13        13                  11                25
    D12        12                  10                24
    D11        11                  7                 23
    D10        10                  3                 22
    D9         9                   1                 21
    D6         6                   38                20
    D5         5                   33                19
    SCL/SDA    4/3                 9/8               6/7

Two positions are left unconnected on purpose because the three boards
disagree about them: the third pin of the long row (3.3 V on the Adafruit
board, a boot-strapping GPIO on both Unexpected Maker boards) and the last pin
of the long row (a debug output on the Adafruit board, a switched 3.3 V output
on the others).

A part is one of:
    two(value, footprint, lcsc, net_a, net_b)   two pads that may be either way round
    part(value, footprint, lcsc, {pad: net})    every pad named; None means the pad connects to nothing
    unfitted(footprint, {pad: net})             copper only: you solder the part, or nothing goes there
"""

# The board house's part number for a part whose number has not been looked up
# yet. Nothing can be ordered while any part still carries it.
TBD = "TBD"


def two(value, footprint, lcsc, net_a, net_b):
    return {"value": value, "footprint": footprint, "lcsc": lcsc, "either_way": True, "pads": {"1": net_a, "2": net_b}}


def part(value, footprint, lcsc, pads):
    return {"value": value, "footprint": footprint, "lcsc": lcsc, "either_way": False,
            "pads": {str(k): v for k, v in pads.items()}}


def unfitted(footprint, pads=None):
    return {"value": None, "footprint": footprint, "lcsc": None, "either_way": False,
            "pads": {str(k): v for k, v in (pads or {}).items()}}


R0603, C0603, C0805 = "R_0603_1608Metric", "C_0603_1608Metric", "C_0805_2012Metric"
QT = "JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal"

# Part numbers carried over from the AutoOPTICS carrier, where they were
# checked against JLCPCB's catalogue in December 2026.
N = {"100R": "C22775", "1k": "C21190", "10k": "C25804", "100nF": "C14663", "10uF": "C237493"}

# The Feather's two header rows in socket-pad order, pad 1 first. Read from
# Adafruit's own board file for the Feather ESP32-S3; both Unexpected Maker
# pinout cards show the same physical order.
FEATHER_SHORT = ("BAT", "EN", "USB", "D13", "D12", "D11", "D10", "D9", "D6", "D5", "SCL", "SDA")
FEATHER_LONG = ("RST", "3V", "pin3", "GND", "A0", "A1", "A2", "A3", "A4", "A5", "SCK", "MO", "MI", "RX", "TX", "pin16")
FEATHER_USES = {
    "3V": "3V3", "GND": "GND", "USB": "VUSB",
    "SCK": "SCK", "MO": "MOSI", "MI": "MISO", "SCL": "SCL", "SDA": "SDA",
    # the screen, on the header positions the hand-wired unit uses today
    "D9": "TFT_CS", "D10": "TFT_DC", "D6": "TFT_RST", "A2": "TFT_LITE", "D11": "TOUCH_INT",
    # shutter sense, trigger LED and IR LED, also where they are today
    "A4": "CAM_TRIG", "A3": "TRIG_LED", "D12": "IR_OUT",
    # new on this board
    "A5": "TOF_XSHUT",      # the distance sensor's reset line, not wired today
    "A1": "TOF_INT",        # its interrupt output, for later
    "D5": "SD_CS",          # the microSD socket on the back of the screen
    "A0": "SPARE_A0", "D13": "SPARE_D13", "RX": "SPARE_RX", "TX": "SPARE_TX",
}

# The screen's SPI-side header row (JP2 on Adafruit's rev D board file), pad 1
# first: GND, Vin, 3.3 V out, CLK, MISO, MOSI, CS, D/C, RST, Lite, GND, IRQ,
# SDA, SCL, IM3, IM2, IM1, IM0, card CS, card detect.
SCREEN_SPI_ROW = ("GND", "TFT_VIN", None, "SCK", "MISO", "MOSI", "TFT_CS", "TFT_DC", "TFT_RST", "TFT_LITE",
                  "GND", "TOUCH_INT", "SDA", "SCL", None, None, None, None, "SD_CS", None)
# Its 8-bit-side row (JP1) is soldered only to hold the screen. Pads 1 and 12
# are ground and pad 2 is Vin on the screen, so those three are joined to the
# same nets here; the rest land on bare pads.
SCREEN_PARALLEL_ROW = ("GND", "TFT_VIN") + (None,) * 9 + ("GND",) + (None,) * 8

PARTS = {
    # ---------------------------------------------------------------- the Feather, on two sockets
    # Surface-mount sockets, so that nothing stands proud of the face the
    # screen is soldered to: the screen's flat cable lies right behind them.
    "J10": part("SMD socket 1x12", "PinSocket_1x12_P2.54mm_Vertical_SMD_Pin1Left", TBD,
                {i + 1: FEATHER_USES.get(name) for i, name in enumerate(FEATHER_SHORT)}),
    "J11": part("SMD socket 1x16", "PinSocket_1x16_P2.54mm_Vertical_SMD_Pin1Left", TBD,
                {i + 1: FEATHER_USES.get(name) for i, name in enumerate(FEATHER_LONG)}),

    # ---------------------------------------------------------------- the screen, soldered on its two header rows
    "J1": unfitted("PinHeader_1x20_P2.54mm_Vertical", {i + 1: n for i, n in enumerate(SCREEN_SPI_ROW)}),
    "J2": unfitted("PinHeader_1x20_P2.54mm_Vertical", {i + 1: n for i, n in enumerate(SCREEN_PARALLEL_ROW)}),
    # The screen's supply: 3.3 V as it leaves the factory, or USB 5 V if the
    # link is cut and re-bridged. On 5 V the backlight is brighter, but the
    # screen then pulls the touch controller's I2C lines up to 5 V through
    # 10 k, which the ESP32's pins are not rated for.
    "JP1": unfitted("SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm", {1: "3V3", 2: "TFT_VIN", 3: "VUSB"}),
    "C2": two("100nF", C0603, N["100nF"], "TFT_VIN", "GND"),
    "R4": two("10k", R0603, N["10k"], "SD_CS", "3V3"),       # keeps the card deselected until firmware uses it

    # ---------------------------------------------------------------- STEMMA QT sockets (JST SH, 4-pin)
    # Pin order from Adafruit's Feather board file: 1 GND, 2 3.3 V, 3 SDA, 4 SCL.
    # The two mounting tabs (MP) are soldered but connect to nothing.
    # The TOF sensor and the accelerometer are daisy-chained, so one socket
    # feeds both. The second is a spare.
    "J3": part("JST SH 4-pin", QT, TBD, {1: "GND", 2: "3V3", 3: "SDA", 4: "SCL", "MP": None}),   # sensors
    "J4": part("JST SH 4-pin", QT, TBD, {1: "GND", 2: "3V3", 3: "SDA", 4: "SCL", "MP": None}),   # spare
    "C1": two("10uF", C0805, N["10uF"], "3V3", "GND"),
    # The distance sensor's two extra lines, for a short lead to its XSHUT and GPIO pads.
    "J6": unfitted("PinHeader_1x03_P2.54mm_Vertical", {1: "TOF_XSHUT", 2: "TOF_INT", 3: "GND"}),

    # ---------------------------------------------------------------- shutter sense
    # As wired today: AutoFOV's own 3.3 V feeds the optocoupler's LED through a
    # resistor, and the controller's shutter contact closes that circuit to
    # ground. The optocoupler's transistor pulls the A4 position low.
    # PC817-family pinout: 1 anode, 2 cathode, 3 emitter, 4 collector.
    "U1": part("PC817 (SMD)", "SMDIP-4_W9.53mm", TBD, {1: "OPTO_A", 2: "SHUT_TIP", 3: "GND", 4: "CAM_TRIG"}),
    "R3": two("1k", R0603, N["1k"], "3V3", "OPTO_A"),
    # J8, the 2.5 mm jack (tip SHUT_TIP, sleeve GND), is not in this list yet:
    # KiCad has no 2.5 mm jack footprint, so one has to be drawn from the
    # datasheet of whichever part the board house stocks. Until then J9, a
    # two-pin header carrying the same two nets, stands in for it.
    "J9": unfitted("PinHeader_1x02_P2.54mm_Vertical", {1: "SHUT_TIP", 2: "GND"}),

    # ---------------------------------------------------------------- IR transmit and the trigger LED
    # The IR LED lives off the board on a lead, like the sensors: J12 is its
    # two pins, anode then cathode, driven as it is today (pin, 100 ohms, LED,
    # ground). The pads are on the usual 2.54 mm pitch, so an LED soldered
    # straight in fits too.
    "J12": unfitted("PinHeader_1x02_P2.54mm_Vertical", {1: "IR_A", 2: "GND"}),
    "R1": two("100R", R0603, N["100R"], "IR_OUT", "IR_A"),
    # KiCad's LED footprint: pad 1 cathode, pad 2 anode.
    "D2": unfitted("LED_D5.0mm", {1: "TRIG_K", 2: "3V3"}),            # trigger indicator, lit when A3 is low
    "R2": two("100R", R0603, N["100R"], "TRIG_K", "TRIG_LED"),

    # ---------------------------------------------------------------- spare pins and holes
    "J7": unfitted("PinHeader_1x06_P2.54mm_Vertical",
                   {1: "3V3", 2: "GND", 3: "SPARE_A0", 4: "SPARE_D13", 5: "SPARE_RX", 6: "SPARE_TX"}),
    "H1": unfitted("MountingHole_3.2mm_M3", {"": None}), "H2": unfitted("MountingHole_3.2mm_M3", {"": None}),
    "H3": unfitted("MountingHole_3.2mm_M3", {"": None}), "H4": unfitted("MountingHole_3.2mm_M3", {"": None}),
}

# The one place where two nets are joined by copper: the screen-supply link.
NET_TIES = {"JP1": {"3V3", "TFT_VIN"}}
MIN_SILK_HEIGHT = 1.0
MIN_SILK_STROKE = 0.15
