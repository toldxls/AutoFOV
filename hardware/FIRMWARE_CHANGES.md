# Firmware changes for the all-in-one board

Written against board revision 2.0-S (`hardware/carrier-sideways`; the circuit
and tools are in `hardware/carrier`) and firmware v12.7.77. Nothing here has
been written or tested yet. It is the list to work from.

## What changes, in one paragraph

Today the AutoFOV watches and advises: it tells the MJKZZ controller what to
do by infrared, and works out that a stack is running by watching the
camera's shutter line. On the new board the AutoFOV *is* the controller. The
firmware steps the motor itself, fires the camera itself, reads the two limit
switches, and listens to the MJKZZ remote instead of imitating it. Everything
else (the screen, touch, the distance sensor, the accelerometer, the web
dashboard, OTA) carries on as it is.

## Pins

The board is wired by Feather header position, so the GPIO number depends on
the Feather. The FeatherS3[D] is the one this is meant for.

| Position | Adafruit S3 | FeatherS3[D] | Today | On the new board |
|---|---|---|---|---|
| A0 | 18 | 17 | unused | **STEP** to the motor driver |
| A1 | 17 | 18 | unused | **DIR** to the motor driver |
| A2 | 16 | 14 | backlight (`LITE_PIN`) | backlight, unchanged |
| A3 | 15 | 12 | `TRIGGER_LED_PIN` | **SHUTTER**: high fires the camera through the optocoupler |
| A4 | 14 | 6 | `CAMERA_TRIGGER_PIN` (input) | **LIMIT_A** (input, low = pressed) |
| A5 | 8 | 5 | unused | **VM_SENSE**: motor supply ÷ 11, analogue |
| SCK / MO | 36 / 35 | 36 / 35 | screen SPI | screen SPI, unchanged |
| MI | 37 | 37 | unused | **red LED**, high = on |
| RX / TX | 38 / 39 | 44 / 43 | unused | **motor driver serial line** (TX through 1 k) |
| D13 | 13 | 11 | unused | **DRV_EN**: high lets the motor run |
| D12 | 12 | 10 | `IR_LED_PIN` (the blaster) | **QT_OFF**: high cuts the sensors' power; held 3 s then driven low, restarts the board |
| D11 | 11 | 7 | touch interrupt | touch interrupt, unchanged |
| D10 | 10 | 3 | `TFT_DC` | `TFT_DC`, unchanged |
| D9 | 9 | 1 | `TFT_CS` | **IR receiver** output (input, idle high; can wake from deep sleep) |
| D6 | 6 | 38 | `TFT_RST` | **blue LED**, high = on |
| D5 | 5 | 33 | unused | **LIMIT_B** (input, low = pressed) |
| SCL / SDA | 4 / 3 | 9 / 8 | I2C | I2C, unchanged |
| 3rd pin of the long row | 3.3 V (not a pin) | 0 | – | **screen select** (`TFT_CS`). Also the chip's boot-mode pin, which is fine: the screen only listens on it |
| EN | – | – | – | pulled low by the board for the software reset; nothing to drive |

The GPIO numbers are from the vendors' pinout cards as read during the design;
check them against the card again when the pin header file is written.

## The changes, by area

### 1. Board and build
- New target: FeatherS3[D], 16 MB flash, 8 MB PSRAM. From my notes, not yet
  tried: FQBN `esp32:esp32:um_feathers3` with the same PSRAM / LoopCore /
  EventsCore / USBMode options, and a new 16 MB `partitions.csv` with larger
  OTA slots (the app is at about 84 % of its 1.86 MB slot today).
- The first flash is over USB. Calibration moves across with the existing
  `GET /calib` export and import.
- The gh-pages update channel serves one binary. A second board needs its own
  manifest, or the Adafruit build is retired.
- On the FeatherS3[D] the RX/TX positions are the chip's own boot-log UART.
  The driver ignores the boot text, but the firmware must never print on
  `Serial0`.

### 2. Screen
- If the picture is unstable on the first board, lower the SPI clock before
  suspecting the board: the firmware asks for 70 MHz today, and the clock and
  data now run about 60 mm to the screen's row.
- Start SPI with no MISO pin: `SPI.begin(SCK, -1, MOSI, -1)`. The MI position
  is now the red LED; left to its defaults the SPI driver claims that pin and
  the LED cannot be driven. Nothing is read back from the screen.
- Construct the display with a select pin and no reset pin:
  `Adafruit_ILI9341(TFT_CS, TFT_DC, -1)`, with `TFT_CS` on the third pin of
  the long row (GPIO 0 on the FeatherS3[D], 61 on the FeatherS31[D]). The
  screen has its own reset chip, and the library sends a software reset when
  it has no reset pin.
- The select line matters more than it looks. The screen counts bits from
  the moment select goes low, so raising it between messages is what puts the
  two back in step after the firmware is reset part-way through a byte. A
  100 k pull-up on the board keeps it high while the pin is not driven.
- GPIO 0 is the boot-mode pin. Don't hold it low through a reset; as a select
  line it idles high, so this takes no special care. GPIO 3 (the screen's
  D/C line on the FeatherS3[D]) is a boot-option pin too; with the chip as
  shipped its level at reset does not matter.
- An Adafruit Feather has no pin there (the position is 3.3 V). On that board
  the JP6 link is re-made to ground and the display is constructed with
  `-1` for select.
- `TFT_RST` (6) becomes the blue LED; the old `TFT_CS` (9) becomes the IR
  receiver's input.
- Which way up: nothing changes. The screen is turned half a turn on the new
  board, so that with the picture the right way up (`tft.setRotation(0)`, and
  the touch mapping in `loop()`, both as today) every socket is on your left.
  That rests on one thing read from Adafruit's board file and not seen: that
  at rotation 0 the top of the picture is at the end of the screen AWAY from
  its flat cable, the 8-bit header end. Check it on the present instrument
  before the board is ordered.
- Leave the screen's microSD slot empty. Its data and clock share the
  screen's wires and an uninitialised card can answer on them.

### 3. Infrared: receive instead of send
- Remove the blaster: `IRsend irLed(IR_LED_PIN)`, `irSendStart()`,
  `irSendStop()` and its burst in `loop()`, the `sendNEC` calls, and the
  intervalometer's `IR_MJKZZ_CAPTURE` send.
- Add a receiver on the D9 pin and decode NEC. The codes are already in the
  firmware: START 0x0D, STOP 0x09, UP 0x47, DOWN 0x43, CAPTURE 0x08. The
  remote's other buttons still have to be read and listed.
- `build_opt.h` enables only NEC sending (`-DSEND_NEC=true`); it needs NEC
  decoding instead.
- The IR screen's five buttons act on the motor and shutter directly.

### 4. Motor control (new)
- Talk to the TMC2209 over its serial line and drive it with step and
  direction pulses.
- 16 microsteps keeps `BASE_STEP_UM = 0.1562` as one microstep (1 mm screw,
  400 steps per turn). The driver does not start at 16: its two microstep
  pins are tied low, which by themselves mean 1/8 (0.3125 µm a step). Set
  `GCONF.mstep_reg_select = 1` and then `CHOPCONF.MRES` for 16 or 32.
- Set `GCONF.pdn_disable = 1` first of all. The serial line shares a pin with
  the driver's power-down input, and the driver only listens properly with
  that function turned off.
- At start-up and after any driver reset (`GSTAT.reset`): set run and hold
  current (full scale is 1.35 A RMS, 1.9 A peak, with the 0.15 Ω sense
  resistors; the MJKZZ offers 0.125 to 1.5 A, so a current setting on the
  screen can cover the same range), clear
  `GCONF.I_scale_analog` (the VREF pin is open), and move `PWM_FREQ` off its
  35 kHz default, which is inside the IR receiver's band.
- The rail runs at 1.25 A on the MJKZZ today. Its manual does not say whether
  that is the peak of the current wave or its RMS value. On this driver the
  run-current setting (`IRUN`, 0 to 31) is a fraction of the 1.35 A RMS full
  scale: if 1.25 A is a peak figure it is about 0.88 A RMS, `IRUN` 20; if it
  is RMS, `IRUN` 28 or 29. Start at 20 and raise it only if the rail skips
  steps. Set a lower holding current (`IHOLD`), as the MJKZZ's idle setting
  does.
- Generate steps from a hardware timer or RMT, not from `loop()`. Always step
  with the STEP and DIR pins. The driver can also generate its own motion
  (`VACTUAL`); never use it, because the limit interlock works from the DIR
  pin and cannot see that kind of move.
- On a FeatherS3[D], GPIO 18 (DIR) gives a brief pulse at power-up. The
  driver is off then, so nothing moves; don't count on DIR's level before the
  firmware has set it.
- Heat: at 1.25 A RMS the driver gives off about 2 W, inside a closed case
  with the screen close behind (it is no longer under the Feather). That's
  fine for move, settle, shoot with a low hold current, but turn on the
  driver's over-temperature warning and stop on it.
- On a 9 V charger the same motor power needs more current than the input
  fuse will carry for long (about 1 A warm). Scale the run current down with
  the supply voltage.
- `DRV_EN` high runs the motor. Raise it only after the checks pass: neither
  limit pressed in the direction of travel, motor supply at least 8 V, driver
  answering. Lower it on stop, on a limit, and on any fault.
- The RUN solder link (JP3) is open on a new board, so nothing moves until it
  is bridged. Write and test with it open.
- A static high on `DRV_EN` survives a hung firmware as long as the pin stays
  latched. The 15 s loop watchdog resets the chip, which drops it.

### 5. Running a stack (new)
- The firmware runs the sequence itself: move, wait for vibration to settle,
  fire, repeat.
- This replaces the camera-trigger watcher: the optocoupler input on A4,
  `MIN_ACTIVE_DURATION`, `SILENCE_DURATION`, and working out "stack done"
  from silence. The firmware now knows exactly when a stack starts and ends.
  The `stackDone` WebSocket event and the ntfy push stay, fired directly.
- The vibration monitor takes its pulse timestamp from the firmware's own
  shutter pulse instead of the A4 watcher. `vibSuggestedWait` can now be the
  actual settle delay, which it could only suggest before.

### 6. Shutter
- `SHUTTER` high for the pulse length closes the camera's shutter contact.
- The white edge LED follows this line by wire, so the code that drives
  `TRIGGER_LED_PIN` separately can go.

### 7. Limit switches
- Two inputs, low when pressed, each with a pull-up and a filter on the
  board: about 0.1 ms on press, 1 ms on release.
- The board now stops the motor by itself: while `DIR` is high it watches
  `LIMIT_A`, while low `LIMIT_B`, and if that switch is pressed it switches
  the driver off whatever the firmware is doing. The other direction stays
  free, so the firmware can drive back off a switch, and can home by running
  onto one.
- That only protects if `DIR` high really drives toward switch A. Set the
  driver's direction bit (`GCONF.shaft`) so that it does, and prove it on the
  bench with the RUN link open before bridging the link.
- The firmware still reads both inputs and stops stepping itself; the
  hardware is the backstop. When the driver is switched off at a limit the
  motor lets go, and when it is switched on again it can settle up to two
  full steps either way. Treat the position as lost and re-reference from
  the switch.

### 8. Motor supply and the charger
- Read `VM_SENSE` and multiply by 11. Refuse the motor below about 8 V and
  say why on the screen and dashboard.
- The power-delivery chip (CH224A) is now on the I2C bus at 0x22 or 0x23.
  Register 0x09 says which protocol the charger answered, 0x50 the current on
  offer (in 50 mA steps, valid for PD only), 0x60 to 0x8F the charger's whole
  list. Register 0x0A asks for a voltage: 0 = 5 V, 1 = 9 V, 2 = 12 V,
  3 = 15 V, 4 = 20 V. So the firmware can show what the charger is, and fall
  back to 12 V or 9 V when there is no 15 V instead of sitting at 5 V.
- Never ask for 20 V: the surge clamp is a 20 V part.
- If the bus misbehaves with the charger unplugged, the two solder links to
  this chip (JP4, JP5) get cut and this goes away.

### 9. Sensor reset
- `QT_OFF` high cuts the sensors' power. While it is off, hold SDA and SCL
  low; wait 80 to 100 ms; then drive `QT_OFF` low again (drive it, don't let
  the pin float), release SCL and then SDA, restart I2C and re-initialise
  both the distance sensor and the accelerometer.
- The switch takes 10 to 25 ms to turn off, so a 50 ms pulse leaves the
  sensors truly off for only half of it. Never more than 100 ms, and not more
  often than once a second. The same line arms the whole-board reset in section 12.
- This is the heavy option beside the existing `softReset()`. A power cycle
  is a cold start for the distance sensor, so it should arm the same
  cold-start handling a power-on does (`tofColdStartMs`).
- The touch controller shares the bus and cannot be read during the pulse.
- No sensor-reset pulse in the first second after a software reset: the
  timing capacitor is still part-charged then, and a pulse could tip the
  board into resetting again.

### 10. Status LEDs
- Blue (D6) and red (MI): high = on. What each means is still to decide.
- The white LED needs nothing: it is wired to the shutter line.
- D9 is the IR receiver's output. Never set it as an output.

### 11. Remote commands over WiFi
- Motion commands follow the existing rule: the handler only enqueues, and
  `wifiLoop()` dispatches on Core 1. Step timing must not depend on that path.

### 12. Software reset of everything on 3.3 V
The firmware can switch the Feather's own 3.3 V off and on again, so that the
Feather, the screen, the touch panel, the sensors and the motor driver's logic
all start from cold together. (The power button goes further and cuts the
15 V side too; the firmware cannot do that.)
- How: hold `QT_OFF` high for 3 s (with SDA and SCL low, as for a sensor
  reset), then drive it low. Holding it high only arms the reset; the power
  goes at the moment the line goes low, and comes back by itself 0.2 to
  1.3 s later.
- An ordinary sensor reset is far too short to arm it, as long as it follows
  the limits in section 9.
- Before asking for it: stop the motor, checkpoint the trend ring
  (`tofTrendCheckpoint()`), and record a reason code for the diagnostics ring,
  as before any deliberate restart. The reset reason on the next boot should
  be power-on, so everything that treats power-on as a cold start will do so.
- This circuit was reworked twice after reviews: the first version would only
  have blinked the power for a few milliseconds, and the second would have
  left the 3.3 V at a volt or two on this Feather, whose regulator does not
  drain its output. The board now puts a load across the rail during the
  reset. All of it is worked out on paper and not built. On the first board,
  check with a scope that 3.3 V falls to nothing, that the screen, the sensors
  and the motor driver really restart, and what reset reason the chip reports;
  until then don't write code that depends on the reason being power-on.
- If the firmware hangs or the watchdog fires while `QT_OFF` is high, the
  pin floats, the line drops, and the reset fires by itself. That is harmless.
- The power-delivery chip stays powered through it (and through the power
  button being out). Whatever voltage the firmware last asked it for stays
  asked for until the cable is pulled, so ask for 15 V again at every start.
- The charger side (the 15 V, the 5 V converter) stays up through it. Only
  the power button or unplugging resets that.

### 13. Sleep
Separate from the reset above: a low-power standby the firmware can enter and
leave.
- Going down: motor off (`DRV_EN` low), backlight off, the screen's
  controller put to sleep, WiFi off, then deep sleep. Pins that must hold
  their level through sleep (`DRV_EN`, the backlight) need the RTC hold set.
  `QT_OFF` cannot be used to keep the sensors off through sleep: held high
  it arms the whole-board reset, which fires as soon as the line drops.
- The 5 V converter and the motor driver keep drawing from the charger while
  the Feather sleeps. Sleep saves the Feather's and the screen's share only.
- Waking: a touch on the screen. The touch interrupt (D11) can wake the chip
  from deep sleep on both Feathers.
- Also the remote: the IR receiver is on D9, which can wake the chip from
  deep sleep on both S3 Feathers. (On the FeatherS31[D] neither D9 nor D11
  looks like a wake-capable pin on its pinout card.) Any IR activity wakes it; the firmware then
  decides whether the code was a real "on".
- Not while asleep: the dashboard. With WiFi off there is nothing to talk to.

### 14. The FeatherS3[D]'s own extras
- Its antenna switch is on GPIO 41: low selects the on-board antenna, high the
  u.FL socket. Drive it low at start-up.
- It has a battery fuel gauge (MAX17048, address 0x36) on the same I2C bus as
  the sensors. Nothing need be done with it; don't be surprised by it in a bus
  scan.
- Compare WiFi signal against the present instrument on the first board: the
  Feather now sits 7.5 mm above a board with copper round three sides of its
  antenna end, and a tripod plate will be close behind it.

## Still to decide
- What blue and red mean.
- Which remote buttons do what beyond the five known codes.
- Whether WiFi may start motion at all, or only stop it.
- Whether the Adafruit Feather build carries on. On that Feather the board
  back-feeds a computer through the Feather's USB socket (unplug the charger
  first), and its flash is too small for the motion code.
