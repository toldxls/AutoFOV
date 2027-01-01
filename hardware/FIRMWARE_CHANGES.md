# Firmware for the all-in-one board

Board revision 2.1-S (`hardware/carrier-sideways`). The firmware side was
written on 12/30/26 and has **never run on a real board**. It compiles, its
arithmetic is tested on a computer, and the dashboard screen has been looked at
on made-up data. Everything else in this file is to be proved on the bench, in
the order given under "Bringing a board up".

## How it works, in one paragraph

One firmware runs on both instruments. At start-up it works out which Feather
it is on and how that Feather is wired. On the hand-wired instrument nothing
changes: it watches the MJKZZ controller and talks to it by infrared, as
before. On the all-in-one board the AutoFOV *is* the controller: it steps the
motor, fires the camera, reads the two limit switches and listens to the
MJKZZ's remote. The screen, touch, distance sensor, accelerometer, dashboard
and OTA carry on as they are.

## Where the code is

| File | What is in it |
|---|---|
| `carrier_core.h` | The arithmetic, with no hardware in it: units, the speed ramp, where a stack's shots go, the stack's sequence, the settings and their limits. Tested by `bash tools/test_carrier_core.sh`. |
| `AutoFOV_V12_carrier.ino` | The hardware side: telling the board apart, the motor driver, the step interrupt, the shutter, the remote receiver, the charger chip, the checks, the LEDs, the device's RAIL screen, commands and `GET /rail`. |
| `AutoFOV_V12.ino` | Pins are now a table filled in at start-up (`g_pins`). The infrared and trigger-LED calls go through small functions that do the right thing on either wiring. |
| `data/index.html` | The RAIL panel, shown only on the all-in-one board. |
| `tools/flash_feathers3d.sh`, `tools/partitions_16MB.csv` | First flash of a FeatherS3[D] over USB, with a 16 MB flash layout. |

## Telling the board apart

What it decided is on the **About screen**, on the dashboard and on the
device: a Board line (Adafruit S3 Feather or FeatherS3[D]) and a Wiring line
(hand-wired or all-in-one board, with "set by hand" if it was forced). The
serial monitor prints the same at start-up as `[BOARD] ...`.

- **Which Feather:** by its memory. 16 MB flash and 8 MB PSRAM is the
  FeatherS3[D]; 4 or 8 MB flash and 2 MB PSRAM or none is the Adafruit
  ESP32-S3 Feather. Anything else is treated as the Adafruit one and flagged.
- **How it is wired:** a FeatherS3[D] is taken to be on the all-in-one board.
  An Adafruit Feather is taken to be hand-wired unless the board's charger
  chip or motor driver answers, and both of those need the charger plugged in.
  So an Adafruit Feather on the all-in-one board must be started with the
  charger in. To force it either way: the dashboard command
  `{"rail":"wiring:carrier"}`, `wiring:hand` or `wiring:auto`, then restart.
- The firmware is built for the Adafruit Feather. On a FeatherS3[D] the
  Adafruit start-up code drives GPIO 7 and 21 high until the firmware lets go
  of them, which it does first thing (about a third of a second after power
  comes on). GPIO 7 is the touch panel's line there; it only matters if a
  finger is on the screen in that moment, as it is when the board is woken
  from sleep by a touch.
- The FeatherS31[D] is a different chip and would need its own build. Not done.

## Pins

The board is wired by Feather header position, so the GPIO number depends on
the Feather. Checked against the FeatherS3[D]'s pinout card on 12/30/26.

| Position | Adafruit S3 | FeatherS3[D] | Hand-wired | All-in-one board |
|---|---|---|---|---|
| A0 | 18 | 17 | unused | **STEP** |
| A1 | 17 | 18 | unused | **DIR** (high = toward limit switch A) |
| A2 | 16 | 14 | backlight | backlight |
| A3 | 15 | 12 | trigger LED | **SHUTTER**: high fires the camera |
| A4 | 14 | 6 | camera trigger (input) | **LIMIT_A** (low = pressed) |
| A5 | 8 | 5 | unused | **VM_SENSE**: motor supply ÷ 11 |
| SCK / MO | 36 / 35 | 36 / 35 | screen SPI | screen SPI |
| MI | 37 | 37 | unused | **red LED** |
| RX / TX | 38 / 39 | 44 / 43 | unused | **motor driver's serial line** |
| D13 | 13 | 11 | unused | **DRV_EN**: high lets the motor run |
| D12 | 12 | 10 | infrared LED | **QT_OFF**: a short pulse restarts the sensors; held 3 s it power-cycles the board |
| D11 | 11 | 7 | touch interrupt | touch interrupt |
| D10 | 10 | 3 | screen D/C | screen D/C |
| D9 | 9 | 1 | screen select | **remote receiver** (input) |
| D6 | 6 | 38 | screen reset | **the motor driver's fault and stall line** (input; high = it has shut off) |
| D5 | 5 | 33 | unused | **LIMIT_B** (low = pressed) |
| SCL / SDA | 4 / 3 | 9 / 8 | I2C | I2C |
| 3rd pin of the long row | 3.3 V (not a pin) | 0 | – | **screen select** |

A Feather brings 21 usable pins to its headers and the board uses every one.
Since rev 2.1-S anything more goes on an **I/O expander** (a TCA9554 at I2C
address 0x20, `xp...` in the carrier tab): eight slow lines.

| Line | Use |
|---|---|
| 0 | the blue LED, high = on |
| 1 | the screen's reset: low resets it. The firmware leaves it an input, which leaves the screen to its own reset chip. Nothing drives it yet. |
| 2 | reads the charger's "agreed" line, low = agreed |
| 3 to 7 | spare, on the pads marked IO 3 4 5 6 7 |

Every line wakes as an input pulled weakly high. Only `loop()` talks to the
chip; a write that finds the bus busy is tried again on the next pass, so the
blue LED can lag by a moment. The chip is on the board's own 3.3 V, so a
sensor restart doesn't touch it and it keeps its lines through sleep.

The FeatherS3[D] also has a second QT socket of its own on two pins that are
not on its headers (GPIO 15 and 16, with 3.3 V it can switch by GPIO 39): a
separate I2C bus the board doesn't use. Nothing is written for it.

On the FeatherS3[D], GPIO 0 is also the BOOT button, so "hold BOOT at power-on
for the WiFi setup portal" is read once, first thing, before the pin becomes
the screen's select line.

## What the LEDs mean

| LED | Meaning |
|---|---|
| White | The camera's shutter contact. Wired to it; the firmware does nothing. |
| Blue (on the expander) | The motor is turning. It also winks once for a remote button that was understood and twice for one that was not, and stays on through the start-up checks. |
| Red, on steadily | A move was stopped by a limit switch or a driver fault. STOP clears it. |
| Red, blinking | Count the blinks: **1** motor supply too low, **2** motor driver (not answering, a fault, or its enable or direction line), **3** both limit switches read pressed, **4** the distance sensor or the touch panel isn't answering, **5** the remote receiver's line is stuck, **6** the Feather wasn't recognised. |
| The Feather's own LED | Green all well, amber a warning, red a fault. It is inside the case; it is for the bench. |

Blue was the open one. The thinking: the white LED already shows a stack is
alive, and red shows trouble, so blue covers the two things you otherwise
can't see from behind the camera: that the rail is moving, and that the
remote got through.

## The start-up checks

Run once at start-up, printed on the serial monitor as `[CHECK] ...`, shown on
the dashboard's RAIL panel, and kept up to date twice a second where that is
cheap.

Feather recognised · touch panel answering · distance sensor answering ·
accelerometer found · charger chip answering and what it negotiated · motor
supply voltage · motor driver answering and took its settings · driver enable
line (reads back off when told off; says so if the RUN link is open) ·
direction line reaches the driver (flipped and read back) · limit switches
(both pressed at once is a fault) · remote receiver's line at rest · driver
health (over-temperature, shorted winding, charge pump, or its fault line
up) · the I/O expander answering, and what the charger's line says.

The motor is refused, with the reason in plain words, when: the driver isn't
answering or didn't take its settings, the supply is under 8 V, the driver
reports a fault, both limits read pressed, or the limit in the direction of
travel is pressed.

## The rail, following the MJKZZ manual

- **Position, Start, End, Shots, Step, Depth** as on its MAIN menu. One
  picture is taken at Start and one at End with the rest spread evenly
  between. Changing Step changes Shots and the other way round.
- **Microstepping** full to 1/256 (the MJKZZ stops at 1/128). **Power** and
  **Idle** are RMS current in 50 mA notches: Power from 125 to 1350 mA (the
  board's ceiling, and about what the driver chip can hold without overheating; the MJKZZ counts peak current, so its 1.25 A is 880 mA here), Idle from 0 up to whatever Power is set to. **Pitch**, **steps per turn**, **backlash** (in 1/128
  steps, as the MJKZZ counts it; taken up on every change of direction).
- **Wait, Snap, Hold, T.Out** as on its TIME menu. For each picture: move,
  Wait, hold the shutter contact for Snap, stay still for Hold, move on.
  T.Out is the driver's own stand-still timer and tops out at 5.5 s.
- **Wait can come from the vibration monitor** ("Wait comes from" on the RAIL
  panel; off by default). The monitor already works out, from each stack, how
  long the rig takes to settle after a move and keeps a suggested wait. With
  this on, a stack uses that figure in place of the Wait setting, held between
  0.2 and 10 s and fixed when the stack starts. Until a stack has been
  measured it uses the Wait setting. If the wait in use is too short the
  monitor sees the rig still moving at the shutter and reports its longest
  time, so the next stack waits longer.
- **Wait can run until the rig is still** (the third choice of "Wait comes
  from"). A picture is taken once the Wait is over and the vibration has
  stayed under the "still" line for a quarter of a second. The quiet spell is
  counted through the Wait as well, so a rig that is already still is not held
  back. Otherwise the stack holds at that place and the panel says "waiting
  for vibration to settle", with the seconds; STOP works throughout. If it
  never settles, the picture is taken anyway after "Give up waiting after"
  (60 s to start with) and counted as taken while shaking, so that a stack
  left alone can't hang for ever.
- **The "still" line in use** is the setting (3 mg to start with), or a
  quarter over what the rig reads at rest if that is higher (`RestLevel`: the
  quietest five-second average of the last minute). The sensor has noise of
  its own, about 2 mg on this reading, and a line under it would never be met.
  The panel shows the rest level and the line in use.
- **A shaken picture can be taken again** ("Retake a shaken picture", off to
  start with). If the vibration went over the "shaken" mark while the shutter
  was open or during Hold, the same picture is taken again from the same
  place, twice at most; the bad one stays in the set for the stacker to drop.
  The mark is the "Shaken is over" line, or three times what an exposure in
  this stack usually reaches if that is more, so that a camera's own shutter,
  which shakes every exposure alike, doesn't count. The first picture of a
  stack is never retaken: there is nothing yet to call usual. The stack's
  closing note says how many were retaken, how many were taken while shaking
  and how long was spent waiting.
- **What both go by** is a quick reading the vibration task now publishes
  (`vibFastRms`, in the main tab): the RMS over the last tenth of a second of
  everything the accelerometer feels but gravity, the worst such tenth since
  the sensor was last read (every 30 ms). The monitor's other levels come from
  its spectrum, over more than a second, which is too slow to hold a shutter
  on. If the monitor is not running (no accelerometer, or it is idle) a stack
  runs on the numbers alone and says so.
- **Whether the reading is fresh is judged at every picture**, not once at
  START. Starting a stack wakes the accelerometer if it had gone idle. If the
  reading stops part-way the stack carries on as if all were still, and says
  so once.
- **Pictures that were held back, and retakes, are kept out of the suggested
  wait** the monitor works out from each stack: the moment before them says
  nothing about how long the rig takes to settle after a move.
- **The two lines start as guesses** (3 mg and 8 mg). The quick reading is not
  band-limited, so the sensor's own noise is in it: set both by watching
  "Vibration now" on the real rig. The logic (`rail::LiveWait` and the sequencer) is in
  `carrier_core.h` and tested there; none of it has run with a real sensor.
- **Only on this board.** On the hand-wired instrument the MJKZZ fires the
  camera and cannot be paused, so the monitor there still only watches.
- **Two settings it does not have:** top speed, and "turn the other way".
- **Not carried over:** the flash/light output (L.On, L.Dur) and the focus
  line, because the board has neither.
- The remote's ±1, ±10 and ±100 act on the selected menu item as the manual
  describes. On Pos they move the rail by 1 or 10 step sizes, or run until
  STOP or a limit switch (the MJKZZ's "100,000 steps"). On times they count
  in tens of milliseconds.
- **Position** is kept in 1/256 steps so it stays true when the microstepping
  is changed. It is counted from where the rail was at power-on, like the
  MJKZZ, until the rail has found home (below).
- **Defaults** (change them on the RAIL panel): 1/16 step, 880 mA run, 300 mA
  idle, 1000 µm pitch, 400 steps a turn, Wait 1500, Snap 300, Hold 500 ms,
  top speed 2 mm/s, go back to Start after a stack. 880 mA is "1.25 A if that
  figure on the MJKZZ is a peak". Raise it only if the rail skips steps.
- **On a weak charger the motor current is held down**, so the input fuse is
  not asked for more than it carries: all of the Power setting from 12 V up,
  no more than 600 mA at 9 V, and evenly between (950 mA at 10.5 V, say). The
  RAIL panel says when it is doing this.
- **"Stack done" comes from the stack itself.** The dashboard's notice, the
  phone push and the vibration report fire when the last picture's Hold is
  over and the rail is back at Start, however short the stack was. A stack
  that was stopped is reported as stopped, not done, unless every picture had
  already been taken and it was only on its way back. (Pictures taken one at a
  time still end the old way, after five seconds of quiet.)

## Home and the guard

As on the MJKZZ, position is 0 wherever the rail stood when the power came on.
Homing is on top of that and is only ever done when asked for (**Find home**
on the RAIL panel, two clicks; there is no button for it on the remote).

- **The home switch** is the limit switch at the end *away from the specimen*,
  chosen on the RAIL panel (A or B; kept in NVS `"rail"`/`home`). The run to
  it is then away from the specimen. If the wrong switch is chosen the run is
  toward the specimen: the firmware can't tell, and the panel says so.
- **The sequence** (`homeService()` in the carrier tab):
  1. Run toward the home switch at no more than 2 mm/s. The step interrupt
     stops at the switch, and the board cuts the driver there by itself. During
     this run the interrupt also watches the *other* switch, which nothing
     watches otherwise: if it closes, the rail is going the wrong way, and it
     stops with a message saying so.
  2. Turn the direction line round, which lets the driver back on, and wait
     150 ms.
  3. Creep back off the switch at 100 µm/s, for 2 mm at most, with the step
     interrupt watching it. Open on two pulses running, the first of them is 0.
  4. Leave the rail 200 µm out from the switch.
- **Steps 3 and 4 move toward the specimen**, by 2.2 mm at most, and are not
  held by the guard. If the home line reads pressed for good (a shorted cable),
  step 3 gives up after 2 mm and Find home is refused until the line has been
  seen open again, so it can't walk the rail in.
- **Start and End** stay as they are if the rail was already homed (they were
  counted from the same switch). If it was not, they were counted from
  wherever the rail stood at power-on and the motor let go at the switch on
  the way, so they have to be set again.
- **Homing again** says how far the switch's letting-go point was from the
  last time: that is how repeatable the switch is.
- **After that** no move ends nearer the switch than 100 µm (`homeStop`), so
  the rail doesn't run onto it again, and **Zero here** is refused: 0 is the
  switch.
- **The guard** is the nearest the rail may come to the specimen: jog there
  and press **Set guard here**. It is kept in NVS (`guard`, `guardOn`), counted
  from the home switch. A move that would pass it is cut short at it, and a
  stack whose Start or End is past it is refused. Choosing a different home
  switch clears it.
- **A guard that can't be kept is not ignored.** After a restart the rail has
  not been homed, so it doesn't know where the guard is. Until Find home has
  been run, nothing moves *toward the specimen* while a guard is saved; moves
  away from it are free. Clear the guard to go back to the MJKZZ's way.
- **Home is lost**, and has to be found again, after: a restart or sleep; a
  limit switch tripping; the driver shutting itself off, restarting or going
  silent; the motor supply dropping; "Turn the other way" being changed; a
  different home switch being chosen.
- **What it can't see:** steps the motor loses without the driver noticing.
  There is no stall detection yet, so a rail that has been forced or has
  slipped is not where the count says, and the guard has moved with it. Find
  home again after anything like that.
- The arithmetic and the direction rules (`rail::Travel`, `travelAllowed`,
  `travelInside`, `homeSeekSign`, `dirLineHigh`) are in `carrier_core.h` and
  tested there.

## The remote

NEC codes, read on the D9 position by a pin interrupt (no library). Known
since May 2026: START 0x0D, STOP 0x09, "UP" 0x47, "DOWN" 0x43, CAPTURE 0x08.
UP and DOWN are assumed to be the remote's +1 and −1; check that.

The other fifteen buttons are not set. Two ways to set them:

1. On the dashboard's RAIL panel, click a button's name under REMOTE, then
   press that button on the remote. It is saved on the device.
2. Type the codes into `irDefaultCodes()` at the top of
   `AutoFOV_V12_carrier.ino`. The RAIL panel shows the last code received.

Only the rail's own remote is obeyed: a code is acted on when it comes from
the remote's address (0, the MJKZZ's, until a button is taught, and then
whatever address that remote sends). The same code from a television's remote
gets two blue winks and nothing else. Teaching gives up after twenty seconds,
and STOP pressed while another button is being taught stops the rail and
calls the teaching off.

**The remote's menu comes up by itself.** When a button on the hand remote is
acted on, the device shows the rail's screen (the MJKZZ's three pages), but
only from the home screen, awake or asleep: any other screen is something
being done and is left where it is. The dashboard is told over the socket
(`{"railRemote":1}`) and shows the same menu: the page, its six rows, the
chosen row lit, and the state line. On a wide window it stands to the left of
the device's screen, as tall as that screen and as wide as the room allows; on
a narrow one or a phone it is a card at the bottom. Clicking a page or
a row on the card moves the remote's choice there. The card goes away 45 s
after the last button unless a stack is running, the rail is moving or home is
being found. A code from another remote, or one that isn't set to anything,
brings nothing up.

## The REMOTE panel and the RM4 mini

The dashboard has a REMOTE panel with the MJKZZ remote's twenty buttons, laid
out for a phone. What a press does depends on the instrument:

- **On the all-in-one board** it does the same as that button on the real
  remote. Nothing is sent by infrared.
- **On the hand-wired instrument** it sends that button's code to the MJKZZ
  controller. The code can go out through the instrument's own infrared LED,
  or through a Broadlink RM4 mini on the same WiFi; pick which on the panel
  ("Send with"). If the RM4 is chosen and doesn't take a code, the LED sends
  it instead, and an RM4 that has stopped answering is left alone for twenty
  seconds so that nothing waits on it. The third choice sends STOP by both
  (the LED first); every other code still goes out once, because the
  controller would take the same code from two senders as two presses.

Both use one table of codes (kept on the device), so a button taught once is
known to both. On the hand-wired instrument, teaching goes through the RM4's
own learning: tap TEACH, tap a button on the panel, then point the real remote
at the RM4 and press it. A code can also be typed in.

The RM4 has to be **unlocked** in the Broadlink app (the device, "...", Lock
device off), or it refuses to be signed in to. The panel says so when it finds
a locked one.

The code is in `AutoFOV_V12_rm4.ino` and `broadlink_core.h` (the packets, with
no hardware in it, checked byte for byte against python-broadlink by
`bash tools/test_broadlink_core.sh`). As of 12/30/26 it has not sent anything
through a real RM4.

## Restarting the sensors, power-cycling the board, and sleep

All three are on the RAIL panel's "Power and checks" card. Sleep is also on
the device's RAIL screen (top, two taps).

- **Restart the sensors.** Cuts the power to the distance sensor and the
  accelerometer for 85 ms and starts both again from cold. It takes about
  three quarters of a second and is refused while the rail is moving. It
  happens by itself when the distance sensor is still silent after three full
  re-initialisations, which is as far as the hand-wired instrument can go.
  The distance sensor is then treated as cold, as after a power-on.
- **Power-cycle the board.** Switches the board's 3.3 V off and on: the
  Feather, the screen, the touch panel, the sensors and the motor driver's
  logic all start from cold, about five seconds in all. The charger side
  stays up; only the power button does that. If the power never goes (this
  circuit has been simulated but not built), the firmware restarts the ordinary way two
  seconds later and the diagnostics screen shows "PWR-CYCLE FAILED".
- **Sleep.** Motor off, shutter open, distance sensor's laser off, screen and
  backlight off, WiFi off, then the chip's deep sleep. **Touch the screen** to
  wake it, or **press a button on the remote twice** (or hold one down for a
  moment). The dashboard cannot wake it. Waking is a start from the beginning
  and takes a few seconds. The press that wakes it is not acted on, so waking
  it with START does not start a stack.
  Anything infrared wakes the chip (sunlight on the receiver, a TV remote).
  When that happens it stays dark, listens for three seconds for the rail's
  own remote, and goes back to sleep if it doesn't hear it.
  Sleep saves the Feather's and the screen's share only: the 5 V converter
  and the motor driver stay powered from the charger.

## Bringing a board up

Do these in order. Keep the RUN link (JP3) **open** until step 6.

1. **Flash the FeatherS3[D] by itself**, before it goes on the board:
   `bash tools/build.sh`, put it in bootloader mode, then
   `bash tools/flash_feathers3d.sh`. The serial monitor should say
   `[BOARD] FeatherS3[D] (flash 16 MB, PSRAM 8 MB), on the all-in-one board`,
   then a list of checks, most of them failing because nothing is connected.
   That proves the detection and that this build boots on that Feather at all.
2. **On the board, charger plugged in, no motor.** The screen should come up
   the right way round. Every check should pass, "Driver enable line" with
   "off, as asked": the firmware can't tell that the RUN link is open until it
   asks the driver on, which it first does at a move (step 5, where that check
   should turn to a warning that says the link is open). If the picture is
   unstable, lower the SPI clock before suspecting the board. The blue LED
   should be lit through the checks and go out after them: it is driven
   through the I/O expander, so that also proves the expander. "Driver health"
   should say "no faults"; if it says the fault line is up while the driver's
   status shows nothing, look at the line itself (the D6 position, R57).
3. **Supply and charger:** the RAIL panel should show about 15 V and what the
   charger offered. Try a charger with no 15 V: it should step down to 12 or
   9 V by itself (what the charger chip does there is not in its datasheet).
4. **Remote:** press buttons; the blue LED winks and "Last received" shows the
   code. Teach the missing buttons.
5. **Limits and direction, link still open:** press each switch by hand and
   watch its lamp on the RAIL panel. Jog and scope STEP and DIR. Nothing
   moves. Check which switch DIR high is meant to run toward (A).
6. **Bridge the RUN link.** Jog one step each way with a finger near the
   power button. If forward runs away from switch A, set "Turn the other way".
   Then run onto each switch slowly and confirm the motor stops.
7. **A short stack**, watching the shot count and the vibration monitor's
   pulse marks, which now come from the firmware's own shutter pulse. "Stack
   done" should arrive as the rail gets back to Start.
8. **Restart the sensors** from the RAIL panel, with a scope on the sensors'
   3.3 V if you can: it should drop for about 85 ms and both sensors should
   come back (the note on the panel says so).
9. **Power-cycle the board**, scope on the board's 3.3 V: it should fall to
   nothing and come back within about a second, and the diagnostics screen
   should show POWERON for that start, not "PWR-CYCLE FAILED".
10. **Home.** Work out by hand which switch is at the end away from the
    specimen (press each and watch its lamp on the RAIL panel), set it, and
    take the lens or the specimen away for the first try. Press Find home
    (twice) with a finger near the power button. It should run to that switch,
    stop, creep back off it and say "Home found". If it runs the other way,
    STOP it: the wrong switch is set, or "Turn the other way" is wrong. Then
    press it four more times: each note says how far the switch let go from
    the time before, which is how repeatable the switch is. Then set a guard
    and try to jog past it, and restart and check that nothing will move
    toward the specimen until home has been found again.
11. **Sleep**, then wake it by touch, and again by the remote. Check that the
    motor stays off and the camera does not fire going in or coming out, and
    that the backlight stays dark while it listens after an infrared wake.

## Not done yet

- **Remembering the position, or Start and End, across a power-off.** After a
  restart the rail is at 0 again until it is homed, and Start and End are not
  kept. With homing they could be.
- **Homing by itself at start-up.** It is only ever asked for.

- **Stall detection.** The driver's fault and stall line is wired and read
  (rev 2.1-S): the motor stops within two step pulses of the driver shutting
  itself off for heat or a shorted winding. Telling a *stall* from it (the
  driver's StallGuard) needs a threshold tuned on the real rail at the speeds
  it is used at, and isn't set up; at stacking speeds it may not work at all.
- **Resetting the screen by itself.** The expander's line 1 can do it. Nothing
  uses it yet: the screen would have to be set up again afterwards, and that
  has no way of being tried without a board.
- **A second I2C bus** on the FeatherS3[D]'s own QT socket, for add-on sensors
  (a BME680, say) that should not share the bus the instrument depends on.

- **Sleeping by itself.** Sleep is only ever asked for. The screen's own dim
  and sleep timers still just turn the backlight off, with WiFi up.
- **Whether the Adafruit Feather on this board is worth supporting.** It is
  wired up in the pin table, but it back-feeds a computer through its USB
  socket (unplug the charger first) and needs the JP6 link re-made to ground.

The USB recovery page now has a second button for the FeatherS3[D], with the
16 MB layout. It is published by the next release; until then use
`tools/flash_feathers3d.sh`.

## Things to know while working on it

- Step pulses come from one timer interrupt on Core 1, and that interrupt is
  held up while the chip writes its flash. A late interrupt restarts the
  speed ramp from rest so the motor is not kicked back to speed, and the
  rail's own settings are only saved while it is still (SAVE pressed during a
  move is kept until it stops). Other flash writes
  (the trend checkpoint, calibration saves) can still land mid-move; the
  RAIL panel's JSON counts them as `heldUp`.
- Never use the driver's own motion generator (`VACTUAL`): the limit
  interlock works from the DIR pin and cannot see that kind of move.
- On the FeatherS3[D] the RX/TX positions are the chip's boot-log UART. The
  driver ignores the boot text. Never print on `Serial0`.
- The driver's PWM is moved off its 35 kHz default (inside the remote
  receiver's 38 kHz band) to about 23 kHz.
- `DRV_EN` goes high at the first move and stays high so the motor holds its
  place; it drops if the supply goes or the driver faults. With the RUN link
  open the firmware still steps (nothing moves), which is how it is meant to
  be tested first.
- When a limit switch trips, the board itself switches the driver off and the
  motor lets go, so the position is treated as lost: Start and End have to be
  set again before a stack will start.
- `QT_OFF` has two jobs on one line, told apart by time, so the firmware is
  strict about it: a sensor restart is 85 ms and is dropped by a timer of its
  own (nothing that holds `loop()` up can stretch it), never within two
  seconds of starting up, never twice within a second. Both I2C lines are held
  low while the sensors have no power.
- Asleep, a pin that is not held floats. The motor's enable line, STEP, DIR,
  the shutter, `QT_OFF`, the LEDs, the backlight and the screen's select line
  are all held at their safe levels through the sleep, and let go on waking
  only after each has been set to the same level again.
- A power cycle or sleep goes the way an ordinary restart does (the dashboard
  is told, the trend is saved) and takes the restart's place at the last step:
  `carrierBeforeRestart()`, called from the wifi tab.
- The charger chip keeps whatever voltage was last asked for until the cable
  is pulled, so 15 V is asked for again at every start. 20 V is never asked
  for: the surge clamp is a 20 V part.
- Leave the screen's microSD slot empty: its lines share the screen's.
- FeatherS3[D] extras: antenna switch on GPIO 41 (driven low for the on-board
  antenna), a battery fuel gauge at I2C 0x36 (ignored), LDO2 on GPIO 39
  (switched on for the Feather's own LED).
- Compare WiFi signal against the present instrument on the first board: the
  Feather sits 7.5 mm above a board with copper round three sides of its
  antenna end, with a tripod plate close behind.
