// AutoFOV_V12_carrier.ino — the all-in-one board (hardware/carrier-sideways).
//
// On the hand-wired instrument the AutoFOV watches the MJKZZ controller and
// talks to it by infrared. On the all-in-one board it IS the controller: this
// tab steps the rail's motor, fires the camera, reads the two limit switches
// and listens to the MJKZZ's remote. What the settings mean follows the MJKZZ
// StackRail IR manual (its MAIN, PARAM and TIME menus).
//
// The same firmware runs on both. boardDetect() works out at start-up which
// Feather it is on and how it is wired, and fills in g_pins; on the hand-wired
// instrument nothing else in this tab runs.
//
// Arithmetic with no hardware in it (the speed ramp, where a stack's shots go,
// the stack's sequence) is in carrier_core.h and is tested on a computer.
//
// Who runs what:
//   loop() on Core 1     carrierLoop(): the remote, the stack's sequence, the
//                        driver's health, the LEDs, the screen, and every
//                        command from the dashboard (through wifiLoop()).
//   the step interrupt   one timer interrupt on Core 1 makes every step pulse
//                        and stops dead at a limit switch.
//   the AsyncTCP task    only carrierJson(), which reads a copy made for it.
//
// NOTHING HERE HAS RUN ON A REAL BOARD YET. Bring-up order is in
// hardware/FIRMWARE_CHANGES.md; keep the RUN link (JP3) open until the
// direction and limit checks there have been done.

// ───────────────────────────────────────────────── the remote's buttons ─────
// The MJKZZ remote sends NEC codes to address 0. Each line is the command byte
// one button sends. Five were captured in May 2026; the rest are 0xFFFF until
// they are read. Two ways to fill them in:
//   1. On the dashboard's RAIL screen, tap a button's name under REMOTE and
//      press that button on the remote. It is saved on the device.
//   2. Type the byte here (the RAIL screen shows the last code it received).
static void irDefaultCodes(uint16_t* t) {
  for (int i = 0; i < rail::ACT_COUNT; i++) t[i] = rail::IR_NO_CODE;
  t[rail::ACT_START]      = 0x0D;
  t[rail::ACT_STOP]       = 0x09;
  t[rail::ACT_PLUS_1]     = 0x47;   // the button the firmware has called UP
  t[rail::ACT_MINUS_1]    = 0x43;   // and DOWN
  t[rail::ACT_SHOOT]      = 0x08;
  t[rail::ACT_MINUS_100]  = rail::IR_NO_CODE;
  t[rail::ACT_PLUS_100]   = rail::IR_NO_CODE;
  t[rail::ACT_MINUS_10]   = rail::IR_NO_CODE;
  t[rail::ACT_PLUS_10]    = rail::IR_NO_CODE;
  t[rail::ACT_MENU_UP]    = rail::IR_NO_CODE;
  t[rail::ACT_MENU_DOWN]  = rail::IR_NO_CODE;
  t[rail::ACT_GO_START]   = rail::IR_NO_CODE;
  t[rail::ACT_GO_END]     = rail::IR_NO_CODE;
  t[rail::ACT_PAGE_MAIN]  = rail::IR_NO_CODE;
  t[rail::ACT_PAGE_PARAM] = rail::IR_NO_CODE;
  t[rail::ACT_PAGE_TIME]  = rail::IR_NO_CODE;
  t[rail::ACT_FOCUS]      = rail::IR_NO_CODE;
  t[rail::ACT_COPY_POS]   = rail::IR_NO_CODE;
  t[rail::ACT_RECALL]     = rail::IR_NO_CODE;
  t[rail::ACT_SAVE]       = rail::IR_NO_CODE;
}

// ───────────────────────────────────────────────────── what the board is ────
// GPIO numbers by Feather header position, from each maker's pinout card.
struct FeatherMap { int8_t a0, a1, a2, a3, a4, a5, sck, mo, mi, rx, tx, d13, d12, d11, d10, d9, d6, d5, scl, sda, third; };
static const FeatherMap MAP_ADAFRUIT_S3 = { 18, 17, 16, 15, 14,  8, 36, 35, 37, 38, 39, 13, 12, 11, 10,  9,  6,  5,  4,  3, -1 };
static const FeatherMap MAP_UM_S3D      = { 17, 18, 14, 12,  6,  5, 36, 35, 37, 44, 43, 11, 10,  7,  3,  1, 38, 33,  9,  8,  0 };
// "third" is the third pin of the long row: 3.3 V on the Adafruit Feather (not a
// pin at all), GPIO 0 on the FeatherS3[D], where the board uses it as the
// screen's select line.

// The motor driver (TMC2209) and what is fitted round it.
static const uint32_t TMC_BAUD          = 115200;
static const uint16_t TMC_FULL_MA_HIGH  = 1352;   // setting 31 with the 0.15 ohm sense resistors, mA RMS: 0.325 V / (0.15 + 0.02 ohm) / root 2
static const uint16_t TMC_FULL_MA_LOW   = 749;    // the same in the driver's finer low range (0.18 V)
static const uint8_t  TMC_PWM_FREQ      = 0;      // 0 = about 23 kHz. The default (35 kHz) sits inside the remote receiver's 38 kHz band
static const uint32_t TMC_REG_GCONF = 0x00, TMC_REG_GSTAT = 0x01, TMC_REG_IFCNT = 0x02, TMC_REG_IOIN = 0x06,
                      TMC_REG_IHOLD_IRUN = 0x10, TMC_REG_TPOWERDOWN = 0x11, TMC_REG_CHOPCONF = 0x6C,
                      TMC_REG_DRV_STATUS = 0x6F, TMC_REG_PWMCONF = 0x70;

static const uint32_t VM_MIN_MV         = 8000;   // below this the motor is refused
static const uint32_t VM_DIVIDER        = 11;     // the 100k / 10k divider on VM_SENSE

// The QT_OFF line. High cuts the power to the distance sensor and the
// accelerometer. Held high for three seconds and then let go, it switches the
// board's whole 3.3 V off and on again, the Feather included.
static const uint32_t QT_PULSE_MS       = 85;     // a sensor reset: 80 to 100 ms, never longer (85 leaves room for a timer that fires late)
static const uint32_t QT_MIN_GAP_MS     = 1000;   // and not more often than this
static const uint32_t QT_QUIET_START_MS = 2000;   // nor this soon after starting up (the board's timing capacitor is still part-charged)
static const uint32_t QT_BACK_MS        = 50;     // the sensors' power coming back, and both of them starting
static const uint32_t QT_ARM_MS         = 3200;   // held this long, letting go power-cycles the board
static const uint32_t WAKE_LISTEN_MS    = 3000;   // woken from sleep by infrared: how long to wait for it to be the remote

static const uint32_t RAIL_START_UM_S   = 100;    // the speed a move starts and ends at
static const uint32_t RAIL_ACCEL_UM_S2  = 5000;   // and how fast it gathers speed
static const uint32_t RAIL_IDLE_TICK_US = 20000;  // how often the step timer ticks over with nothing to do
static const uint32_t RAIL_RUN_PULSES   = 100000; // "-100 / +100 on Pos": the MJKZZ runs 100,000 steps or until STOP

// ─────────────────────────────────────────────────────────────── state ──────
// The motor. Written by the step interrupt and, with interrupts off, by loop().
static portMUX_TYPE railMux = portMUX_INITIALIZER_UNLOCKED;
static struct {
  volatile bool     moving;
  volatile int32_t  pos;            // ticks from wherever the rail was at power-on, or from the home switch once it has been found
  volatile int8_t   dirSign;        // +1 toward limit switch A, -1 toward B
  volatile uint32_t slack;          // pulses still owed to take up backlash (they do not count as movement)
  volatile uint8_t  stopCause;      // 0, or why the interrupt stopped the move (STOP_*)
  volatile uint32_t heldUp;         // times the interrupt came late and the ramp was restarted
  rail::Ramp        ramp;
  int32_t           tickPerPulse;
  int64_t           lastPulseUs;
  uint32_t          lastIntervalUs;
  int8_t            lastDir;        // the direction of the last move, for backlash; 0 = not moved yet
} mot;
enum : uint8_t { STOP_NONE = 0, STOP_LIMIT_A = 1, STOP_LIMIT_B = 2, STOP_DRIVER = 3 };

static hw_timer_t*        g_stepTimer = nullptr;
static volatile uint8_t   g_diagSeen = 0;         // step pulses in a row that found the driver's fault line up
static uint32_t           g_stepMask = 0;         // STEP's bit in the GPIO set/clear registers (it is below GPIO 32 on both Feathers)
static esp_timer_handle_t g_shutterTimer = nullptr;
static volatile bool      g_shutterHigh = false;

static rail::Settings  g_set = rail::defaults();
static rail::Job       g_job;
static rail::Sequencer g_seq;
static uint8_t  g_page = 0, g_sel = 0;            // where the remote's menu is
static uint16_t g_irCode[rail::ACT_COUNT];        // the command byte for each button, or IR_NO_CODE
static bool     g_prefsDirty = false;
static uint32_t g_prefsEditMs = 0;
static bool     g_posLost = false;                // the motor let go (a limit switch, a fault, the supply) or 0 was moved: Start and End no longer mean anything
static bool     g_faultLatched = false;           // a move was stopped by a limit or a driver fault; STOP clears it
// Homing. The home switch is the one at the end AWAY from the specimen, so
// finding it only ever backs the lens off. Position is then counted from the
// place that switch lets go. Until the rail has been homed this session its
// position is "0 where it stood at power-on", as on the MJKZZ.
enum : uint8_t { HOME_IDLE = 0, HOME_SEEK, HOME_PAUSE, HOME_BACKOFF, HOME_REST };
static const uint32_t HOME_SEEK_MAX_UM = 150000;  // gives up if the switch is not met in this far
static const uint32_t HOME_SEEK_UM_S   = 2000;    // no faster than this toward the switch
static const uint32_t HOME_BACK_MAX_UM = 2000;    // the switch must let go within this, creeping back off it
static const uint32_t HOME_REST_UM     = 200;     // where the rail is left afterwards, out from the switch
static const uint32_t HOME_STOP_UM     = 100;     // as near home as any later move may end
static const uint32_t HOME_PAUSE_MS    = 150;     // on the switch, for the driver to come back on, before creeping off
static uint8_t  g_homeEnd = 0;                    // which switch is home: 0 not chosen, 1 switch A, 2 switch B (NVS "rail"/"home")
static uint8_t  g_homing = HOME_IDLE;
static uint8_t  g_homeTries = 0;
static uint32_t g_homeAtMs = 0;
static int8_t   g_homePin = -1;
static rail::Travel g_travel;                     // homed or not, the stop at home, and the guard toward the specimen (NVS "guard", "guardOn")
static volatile bool    g_homeWatch = false;      // the step interrupt is watching for the home switch to let go
static volatile uint8_t g_homeHighs = 0;          //   pulses in a row that found it open (two make it so)
static volatile bool    g_homeEdge = false;       // it did, at:
static volatile int32_t g_homeEdgePos = 0;
static volatile bool    g_homeSeekWatch = false;  // running toward home: the step interrupt also stops if the OTHER switch closes
static volatile bool    g_homeOtherArmed = false; //   (once it has been seen open: the run may start on it)
static int8_t   g_homeOtherPin = -1;
static bool     g_homeNoLetGo = false;            // the last try ended with the home switch still reading pressed
static bool     g_homeWasHomed = false;           // the rail was already homed when this Find home began
static int32_t  g_homeShiftTicks = 0;             // how far this homing's 0 is from the 0 before it
static uint8_t  g_stackEnd = 0;                   // how the last stack ended, until the shutter watcher takes it: 1 finished, 2 stopped
static uint16_t g_waitInUse = 0;                  // the Wait the running stack was started with
// Watching the vibration while a stack runs (rail::LiveWait): the line for
// "still", the line for "strong", how long to wait before shooting anyway, and
// whether to take a shaken picture again. Kept in NVS "rail" beside the other
// settings. Waiting for stillness itself is the third choice of "Wait comes from".
static rail::LiveWait g_live;
static const uint32_t VIB_FAST_STALE_MS = 500;    // the quick reading older than this means the vibration monitor is off
static rail::RestLevel g_rest;                    // what the quick reading shows with the rig at rest
static bool     g_fireUnusual = false;            // the picture just fired came after a wait for stillness, or is a retake
static bool     g_vibLostNoted = false;           // this stack has already said that the reading stopped
enum : uint8_t { END_RESTART = 0, END_POWER_CYCLE = 1, END_SLEEP = 2 };
static uint8_t  g_endHow = END_RESTART;           // what the next deliberate restart is to be instead
static esp_timer_handle_t g_qtTimer = nullptr;
static volatile bool      g_qtHigh = false;
static uint32_t g_qtLastMs = 0;
static uint32_t g_irQuietUntilMs = 0;             // after waking from sleep: remote buttons are not acted on until then
static uint32_t g_sleepArmedMs = 0;               // the screen's SLEEP button has been tapped once
static char     g_note[128] = "";                 // the last thing worth telling the user, in plain words
static uint16_t g_irAddr = 0xFF00;                // the remote's address as it arrives (address 0, then its inverse); set by teaching a button
static uint32_t g_irLearnUntilMs = 0;             // teaching a button gives up at this time
static rail::Lash g_lash;                         // where the screw sits in its backlash
static uint32_t g_lashPlanned = 0;                // slack pulses the last move set out to take up,
static int8_t   g_lashDir = 0;                    //   which way,
static int32_t  g_lashGrid = 1;                   //   and how many ticks a pulse was

// The motor driver as last heard from.
static struct {
  bool     open;          // the serial port is up
  bool     answering;
  bool     configured;
  bool     enableAsked;   // DRV_EN is high
  bool     outputsOn;     // the driver says its outputs are on (its ENN pin reads low)
  bool     restartSeen;   // it said it had restarted while it was meant to be on: its settings went, and so did the rail's place
  uint8_t  misses;
  uint32_t status, gstat, ioin;
  uint16_t runMaInUse;
} drv;

// The charger chip (CH224A).
static struct {
  uint8_t  addr;          // 0x22 or 0x23; 0 = not found
  uint8_t  protocol;      // its status register: bit 0 BC, 1 QC2, 2 QC3, 3 PD, 4 EPR
  uint16_t maxMa;         // what the charger offers at the present voltage (PD only)
  uint8_t  askedVolts;    // 15, 12 or 9
  uint32_t askedAtMs;
  bool     settled;
} pd;
static uint32_t g_vmMv = 0;

// The remote receiver. Written by its pin interrupt.
static volatile uint32_t irLastEdgeUs = 0, irBits = 0;
static volatile uint8_t  irBitCount = 0, irCommand = 0;
static volatile bool     irInFrame = false;
static volatile uint16_t irAddress = 0;
static volatile uint32_t irSeq = 0;               // goes up by one for every whole frame received
static volatile uint32_t irRepeats = 0;           // and this for every "button still held" mark
static uint32_t irSeqSeen = 0, irLastMs = 0;
static uint8_t  irLearn = 0;                      // the button being taught, or 0

// The start-up checks.
enum : uint8_t { CK_PASS = 0, CK_WARN = 1, CK_FAIL = 2, CK_SKIP = 3 };
enum : uint8_t { CK_FEATHER = 0, CK_TOUCH, CK_TOF, CK_IMU, CK_CHARGER, CK_SUPPLY, CK_DRIVER, CK_ENABLE, CK_DIR,
                 CK_LIMITS, CK_REMOTE, CK_HEALTH, CK_EXPANDER, CK_COUNT };
static const char* const CK_NAME[CK_COUNT] = { "Feather", "Touch panel", "Distance sensor", "Accelerometer", "Charger",
  "Motor supply", "Motor driver", "Driver enable line", "Direction line", "Limit switches", "Remote receiver", "Driver health",
  "I/O expander" };
static struct { uint8_t state; char detail[72]; } g_check[CK_COUNT];

// The LEDs.
static uint8_t  g_blueBlinks = 0;
static uint32_t g_blueBlinkMs = 0;
static uint8_t  g_featherLedShown = 0xFF;

// A copy of everything the dashboard shows, made by loop() for the web task.
struct RailSnap {
  int32_t  pos, start, end, stepTicks;
  uint16_t shots, shot;
  uint8_t  phase, page, sel, learn;
  bool     moving, limA, limB, posLost, fault, shutter;
  uint32_t vmMv, drvStatus, drvGstat, irCount, heldUp;
  uint8_t  pdAddr, pdProtocol, pdAsked;
  uint16_t pdMaxMa, irAddr, runMaInUse;
  uint8_t  irLast;
  uint16_t waitInUse, waitMeasured;
  bool     drvAnswering, drvOutputsOn, drvEnableAsked;
  uint8_t  homeEnd, homing;
  bool     homed, guardSet;
  int32_t  guard;
  bool     vibOk, waitStill;          // the vibration monitor is running; the stack is holding a picture back until the rig is still
  uint32_t vibNow, heldMs;            // the quick reading, mg x 100; how long this picture has been held back
  uint32_t vibRest;                   // what it reads with the rig at rest (RestLevel::NONE until known)
  uint16_t retaken, forced;
  rail::LiveWait live;
  rail::Settings set;
  uint16_t ir[rail::ACT_COUNT];
  uint8_t  ckState[CK_COUNT];
  char     ckDetail[CK_COUNT][72];
  char     note[128];
};
// Two copies and a counter instead of a lock, so that publishing one never holds
// the step interrupt up: loop() fills the copy not on show, then bumps the
// counter; the reader copies the one on show and tries again if the counter
// moved meanwhile.
static RailSnap              g_snapBuf[2];
static std::atomic<uint32_t> g_snapSeq{0};

static void railNote(const char* fmt, ...) {
  va_list ap; va_start(ap, fmt); vsnprintf(g_note, sizeof g_note, fmt, ap); va_end(ap);
  Serial.printf("[RAIL] %s\n", g_note);
}
static void ckSet(uint8_t id, uint8_t state, const char* fmt, ...) {
  va_list ap; va_start(ap, fmt); vsnprintf(g_check[id].detail, sizeof g_check[id].detail, fmt, ap); va_end(ap);
  g_check[id].state = state;
}

// ───────────────────────────────────────────── finding out what we are on ───
// Called first thing in setup(), before any pin is used for anything.
void boardDetect() {
  g_board = BoardInfo{};
  uint32_t physical = 0;
  if (esp_flash_get_physical_size(NULL, &physical) != ESP_OK) physical = ESP.getFlashChipSize();
  g_board.flashBytes = physical;
  g_board.psramBytes = ESP.getPsramSize();
  const uint32_t MB = 1024u * 1024u;
  if (physical >= 16 * MB && g_board.psramBytes >= 7 * MB)      g_board.feather = FEATHER_UM_S3D;
  else if (physical <= 8 * MB && g_board.psramBytes <= 3 * MB)  g_board.feather = FEATHER_ADAFRUIT_S3;
  else                                                          g_board.feather = FEATHER_UNKNOWN;
  const FeatherMap& m = (g_board.feather == FEATHER_UM_S3D) ? MAP_UM_S3D : MAP_ADAFRUIT_S3;

  { Preferences p; if (p.begin("board", true)) { g_board.wiringSetting = p.getUChar("wiring", 0); p.end(); } }

  if (g_board.feather == FEATHER_UM_S3D) {
    // This firmware is built for the Adafruit Feather, whose start-up code has
    // already driven GPIO 7 and 21 high (its sensor-power and LED-power pins).
    // On this Feather 7 is the touch panel's line: let go of both at once.
    pinMode(7, INPUT);
    pinMode(21, INPUT);
    // The BOOT button shares GPIO 0 with the screen's select line here, so it is read now.
    pinMode(0, INPUT_PULLUP);
    delay(5);
    g_board.bootHeld = (digitalRead(0) == LOW);
  }

  g_pins.sda = m.sda; g_pins.scl = m.scl; g_pins.sck = m.sck; g_pins.mosi = m.mo; g_pins.miso = m.mi;

  // How is it wired? A FeatherS3[D] has only ever been on the all-in-one board.
  // An Adafruit Feather is on the hand-wired instrument unless the board's
  // charger chip or motor driver answers (both need the charger plugged in).
  bool carrier = (g_board.feather == FEATHER_UM_S3D);
  if (g_board.feather != FEATHER_UM_S3D && g_board.wiringSetting == 0) {
    recoverI2CBus();
    Wire.begin(m.sda, m.scl);
    for (uint8_t a = 0x22; a <= 0x23 && !g_board.chargerSeen; a++) {
      Wire.beginTransmission(a);
      if (Wire.endTransmission() == 0) g_board.chargerSeen = true;
    }
    Wire.end();
    Serial1.begin(TMC_BAUD, SERIAL_8N1, m.rx, m.tx);
    Serial1.setRxTimeout(1);
    uint32_t ioin = 0;
    delay(2);
    g_board.driverSeen = tmcRead(TMC_REG_IOIN, ioin) && (ioin >> 24) == 0x21;
    Serial1.end();
    carrier = g_board.chargerSeen || g_board.driverSeen;
  }
  if (g_board.wiringSetting == 1) carrier = false;
  if (g_board.wiringSetting == 2) carrier = true;
  g_board.wiring = carrier ? WIRING_CARRIER : WIRING_HAND;
  // Only the all-in-one board sleeps. If this start is a wake from sleep and
  // the board was told apart differently this time (an Adafruit Feather woken
  // with the charger unplugged), the pins held through the sleep still have to
  // be let go, or the backlight and the screen's select line stay stuck.
  if (!carrier && esp_reset_reason() == ESP_RST_DEEPSLEEP) {
    const int8_t held[] = { m.d13, m.a0, m.a1, m.a3, m.d12, m.d6, m.mi, m.a2, m.third };
    for (int8_t p : held) if (p >= 0) gpio_hold_dis((gpio_num_t)p);
    gpio_deep_sleep_hold_dis();
  }

  g_pins.lite = m.a2;  g_pins.touchInt = m.d11;  g_pins.tftDc = m.d10;
  if (carrier) {
    g_pins.tftCs = m.third;  g_pins.tftRst = -1;      // the screen has its own reset chip
    g_pins.trigLed = -1;     g_pins.camTrig = -1;     g_pins.irLed = -1;
    g_pins.step = m.a0;      g_pins.dir = m.a1;       g_pins.drvEn = m.d13;
    g_pins.drvRx = m.rx;     g_pins.drvTx = m.tx;
    g_pins.shutter = m.a3;   g_pins.limitA = m.a4;    g_pins.limitB = m.d5;   g_pins.vmSense = m.a5;
    g_pins.drvDiag = m.d6;   g_pins.ledRed = m.mi;    g_pins.irRx = m.d9;     g_pins.qtOff = m.d12;
    g_pins.miso = -1;                                 // the MI position is the red LED; nothing is read back from the screen
  } else {
    g_pins.tftCs = m.d9;     g_pins.tftRst = m.d6;
    g_pins.trigLed = m.a3;   g_pins.camTrig = m.a4;   g_pins.irLed = m.d12;
  }
  if (g_board.feather == FEATHER_UM_S3D) { g_pins.featherLed = 40; g_pins.featherLedPower = 39; g_pins.antennaSelect = 41; }
  else                                   { g_pins.featherLed = 33; g_pins.featherLedPower = 21; g_pins.antennaSelect = -1; }

  if (g_pins.antennaSelect >= 0) { digitalWrite(g_pins.antennaSelect, LOW); pinMode(g_pins.antennaSelect, OUTPUT); }   // the on-board antenna
  if (carrier) {
    // Everything that could move the motor, fire the camera or cut power starts in its safe state.
    const int8_t lows[] = { g_pins.drvEn, g_pins.step, g_pins.dir, g_pins.shutter, g_pins.qtOff, g_pins.ledRed };
    for (int8_t p : lows) if (p >= 0) { digitalWrite(p, LOW); pinMode(p, OUTPUT); digitalWrite(p, LOW); }
    pinMode(g_pins.drvDiag, INPUT_PULLDOWN);              // the driver drives it; pulled down so that no driver reads as no fault
    if (g_pins.tftCs >= 0) { digitalWrite(g_pins.tftCs, HIGH); pinMode(g_pins.tftCs, OUTPUT); digitalWrite(g_pins.tftCs, HIGH); }
    // Coming out of sleep, these pins are still held at the levels they slept
    // at. They are let go only now that each has been set to the same level,
    // so none of them moves. The backlight stays off until the screen is
    // drawn (left alone, its pin would drift up and light a blank screen).
    if (esp_reset_reason() == ESP_RST_DEEPSLEEP) { digitalWrite(g_pins.lite, LOW); pinMode(g_pins.lite, OUTPUT); digitalWrite(g_pins.lite, LOW); }
    sleepPinsRelease();
    pinMode(g_pins.limitA, INPUT_PULLUP);
    pinMode(g_pins.limitB, INPUT_PULLUP);
    pinMode(g_pins.irRx, INPUT_PULLUP);
    if (g_pins.featherLedPower >= 0 && g_board.feather == FEATHER_UM_S3D) { pinMode(g_pins.featherLedPower, OUTPUT); digitalWrite(g_pins.featherLedPower, HIGH); }
  }

  // Woken from sleep by something infrared, and not by a touch? Sunlight and
  // other people's remotes do that too. Stay dark and listen for a moment; if
  // it isn't the rail's remote, go back to sleep without starting anything up.
  if (carrier && esp_reset_reason() == ESP_RST_DEEPSLEEP && esp_sleep_get_wakeup_cause() == ESP_SLEEP_WAKEUP_EXT1) {
    const uint64_t who = esp_sleep_get_ext1_wakeup_status();
    if ((who & (1ULL << g_pins.irRx)) && !(who & (1ULL << g_pins.touchInt))) {
      if (wakeHeardRemote(WAKE_LISTEN_MS)) Serial.println("[BOARD] woken by the remote");
      else { Serial.println("[BOARD] woken by infrared that wasn't the remote: back to sleep"); sleepPinsAndGo(); }
    }
  }
}

bool boardIsCarrier() { return g_board.wiring == WIRING_CARRIER; }

// Says what boardDetect() found. Its own job is done before the serial monitor
// has had time to attach, so this is called after that wait.
void boardReport() {
  const uint32_t MB = 1024u * 1024u;
  Serial.printf("[BOARD] %s (flash %u MB, PSRAM %u MB), %s%s\n", featherName(g_board.feather),
                (unsigned)(g_board.flashBytes / MB), (unsigned)(g_board.psramBytes / MB),
                boardIsCarrier() ? "on the all-in-one board" : "hand-wired",
                g_board.wiringSetting ? " (set by hand)" : "");
}

// ─────────────────────────────────────────────────── the motor driver ───────
// One wire carries both directions, so everything sent comes straight back
// ahead of the driver's answer.
static uint8_t tmcCrc(const uint8_t* d, int n) {
  uint8_t crc = 0;
  for (int i = 0; i < n; i++) {
    uint8_t b = d[i];
    for (int j = 0; j < 8; j++) {
      if ((crc >> 7) ^ (b & 1)) crc = (uint8_t)((crc << 1) ^ 0x07); else crc = (uint8_t)(crc << 1);
      b >>= 1;
    }
  }
  return crc;
}
static int tmcCollect(uint8_t* buf, int want, uint32_t timeoutMs) {
  const uint32_t t0 = millis();
  int got = 0;
  while (got < want && (uint32_t)(millis() - t0) <= timeoutMs) {
    if (Serial1.available()) buf[got++] = (uint8_t)Serial1.read(); else delayMicroseconds(100);
  }
  return got;
}
static void tmcWrite(uint8_t reg, uint32_t v) {
  uint8_t d[8] = { 0x05, 0x00, (uint8_t)(reg | 0x80), (uint8_t)(v >> 24), (uint8_t)(v >> 16), (uint8_t)(v >> 8), (uint8_t)v, 0 };
  d[7] = tmcCrc(d, 7);
  while (Serial1.available()) Serial1.read();
  Serial1.write(d, 8);
  Serial1.flush();
  uint8_t echo[8];
  tmcCollect(echo, 8, 4);
}
static bool tmcRead(uint8_t reg, uint32_t& out) {
  uint8_t d[4] = { 0x05, 0x00, reg, 0 };
  d[3] = tmcCrc(d, 3);
  while (Serial1.available()) Serial1.read();
  Serial1.write(d, 4);
  Serial1.flush();
  uint8_t r[12];
  const int n = tmcCollect(r, 12, 8);                    // our four bytes back, then its eight
  for (int i = 0; i + 8 <= n; i++) {
    const uint8_t* p = r + i;
    if (p[0] == 0x05 && p[1] == 0xFF && p[2] == reg && tmcCrc(p, 7) == p[7]) {
      out = ((uint32_t)p[3] << 24) | ((uint32_t)p[4] << 16) | ((uint32_t)p[5] << 8) | p[6];
      return true;
    }
  }
  return false;
}

// The run current allowed on the present supply (a weak charger is held down: see carrier_core.h).
static uint16_t runMaAllowed() { return rail::runMaOnSupply(g_set.runMa, g_vmMv); }
// Is the driver's current far enough from that to be worth setting again? It
// must always come down, and always go back up to the setting itself once the
// supply allows it. In between it only goes up for two notches or more, so
// that a supply sitting on the edge of a notch doesn't mean a new setting
// every move.
static bool runMaStale() {
  const uint16_t want = runMaAllowed();
  if (want < drv.runMaInUse) return true;
  return want > drv.runMaInUse && (want == g_set.runMa || want >= drv.runMaInUse + 2 * rail::MA_NOTCH);
}

// Sets the driver up from g_set. Needed at start-up and again whenever the
// driver says it has been reset (its supply came back).
static bool tmcConfigure() {
  uint32_t gconf = 0, before = 0, after = 0;
  if (!tmcRead(TMC_REG_GCONF, gconf) || !tmcRead(TMC_REG_IFCNT, before)) { drv.configured = false; return false; }
  gconf &= ~0x0Fu;                       // current from the sense resistors and the serial setting, StealthChop, forward
  gconf |= (1u << 6) | (1u << 7) | (1u << 8);   // the serial pin is not a power-down input; microstepping comes from the register
  if (g_set.reverse) gconf |= (1u << 3);
  const uint16_t runMa = runMaAllowed();
  const bool lowRange = runMa <= TMC_FULL_MA_LOW;
  const uint16_t full = lowRange ? TMC_FULL_MA_LOW : TMC_FULL_MA_HIGH;
  uint32_t chop = 0x10000053u & ~(0x0Fu << 24);          // the maker's defaults, with step interpolation on
  chop |= (uint32_t)rail::mresFor(g_set.microsteps) << 24;
  if (lowRange) chop |= (1u << 17);
  const uint32_t ihr = (uint32_t)rail::currentSetting(g_set.idleMa, full) | ((uint32_t)rail::currentSetting(runMa, full) << 8) | (4u << 16);
  uint32_t tpd = ((uint32_t)g_set.timeoutMs * 1000u) / 21845u;   // the driver counts in steps of 21.8 ms
  tpd = tpd < 2 ? 2 : (tpd > 255 ? 255 : tpd);
  uint32_t pwm = 0xC10D0024u;
  tmcRead(TMC_REG_PWMCONF, pwm);
  pwm = (pwm & ~(3u << 16)) | ((uint32_t)TMC_PWM_FREQ << 16);
  tmcWrite(TMC_REG_GCONF, gconf);
  tmcWrite(TMC_REG_CHOPCONF, chop);
  tmcWrite(TMC_REG_IHOLD_IRUN, ihr);
  tmcWrite(TMC_REG_TPOWERDOWN, tpd);
  tmcWrite(TMC_REG_PWMCONF, pwm);
  tmcWrite(TMC_REG_GSTAT, 0x07);                         // clears its "I was reset" and fault flags
  const bool heard = tmcRead(TMC_REG_IFCNT, after);
  drv.configured = heard && (uint8_t)(after - before) == 6;   // it counts every message it accepted
  drv.runMaInUse = runMa;
  if (!drv.configured) Serial.printf("[RAIL] driver took %u of 6 settings\n", (unsigned)(uint8_t)(after - before));
  return drv.configured;
}

// Reads the driver's state. About 4 ms.
static void tmcPoll() {
  uint32_t ioin = 0, st = 0, gs = 0;
  const bool ok = tmcRead(TMC_REG_IOIN, ioin) && (ioin >> 24) == 0x21;
  if (!ok) {
    if (drv.misses < 250) drv.misses++;
    if (drv.misses >= 3) { drv.answering = false; drv.configured = false; drv.outputsOn = false; }
    return;
  }
  drv.misses = 0;
  drv.answering = true;
  drv.ioin = ioin;
  drv.outputsOn = !(ioin & 1u);                          // its ENN pin: low = outputs on
  if (tmcRead(TMC_REG_DRV_STATUS, st)) drv.status = st;
  if (tmcRead(TMC_REG_GSTAT, gs)) drv.gstat = gs;
  // A restart while it was on loses its settings: the direction bit, the
  // microstepping and the current all go back to the chip's own. loop() stops
  // everything and withdraws the rail's place before the settings are put back.
  if ((gs & 1u) && drv.enableAsked) drv.restartSeen = true;
  if (((gs & 1u) || !drv.configured) && !mot.moving) tmcConfigure();
}

// Driver faults that must stop the motor: too hot, or a shorted winding. The
// driver says so twice: on its fault line, at once, and in its status, which
// is read every half second. Taking the enable line off clears the fault line.
static bool drvDiagHigh() { return g_pins.drvDiag >= 0 && digitalRead(g_pins.drvDiag) == HIGH; }
// What the driver last said was wrong, in a few words. Its fault line rises for all of these.
static const char* drvFaultText() {
  if (drv.status & 0x02u) return "too hot";
  if (drv.status & 0x3Cu) return "a motor winding is shorted";
  if (drv.gstat & 0x04u)  return "its supply sagged";
  if (drv.gstat & 0x01u)  return "its supply dropped out and it restarted";
  return "it doesn't say why";
}
static bool drvFaulted() { return drvDiagHigh() || (drv.answering && (drv.status & 0x3Eu) != 0); }

static void drvEnable(bool on) {
  if (g_pins.drvEn < 0) return;
  digitalWrite(g_pins.drvEn, on ? HIGH : LOW);
  drv.enableAsked = on;
}

// ────────────────────────────────────────────────────── step pulses ─────────
static void ARDUINO_ISR_ATTR railStepIsr() {
  if (!mot.moving) {
    if (mot.lastIntervalUs != RAIL_IDLE_TICK_US) {       // stopped from outside: back to the slow tick
      mot.lastIntervalUs = RAIL_IDLE_TICK_US;
      timerAlarm(g_stepTimer, RAIL_IDLE_TICK_US, true, 0);
    }
    return;
  }
  // A limit switch in the way stops the move dead. (The board switches the
  // driver off by itself as well; this is so the count stops too.)
  if (gpio_get_level((gpio_num_t)(mot.dirSign > 0 ? g_pins.limitA : g_pins.limitB)) == 0) {
    mot.moving = false;
    mot.stopCause = mot.dirSign > 0 ? STOP_LIMIT_A : STOP_LIMIT_B;
    mot.lastIntervalUs = RAIL_IDLE_TICK_US;
    timerAlarm(g_stepTimer, RAIL_IDLE_TICK_US, true, 0);
    return;
  }
  // Running toward home: the switch at the OTHER end closing means the rail is
  // going the wrong way (the wrong switch is set as home, or "turn the other
  // way" is wrong). Neither this interrupt nor the board watches that switch
  // otherwise, so stop here.
  if (g_homeSeekWatch) {
    const int other = gpio_get_level((gpio_num_t)g_homeOtherPin);
    if (!g_homeOtherArmed) { if (other == 1) g_homeOtherArmed = true; }
    else if (other == 0) {
      mot.moving = false;
      mot.stopCause = g_homeOtherPin == g_pins.limitA ? STOP_LIMIT_A : STOP_LIMIT_B;
      mot.lastIntervalUs = RAIL_IDLE_TICK_US;
      timerAlarm(g_stepTimer, RAIL_IDLE_TICK_US, true, 0);
      return;
    }
  }
  // Creeping back off the home switch: where it lets go is home. Open on two
  // pulses running makes it so, and the first of the two is the place.
  if (g_homeWatch) {
    if (gpio_get_level((gpio_num_t)g_homePin) == 1) {
      if (g_homeHighs == 0) g_homeEdgePos = mot.pos;
      g_homeHighs = g_homeHighs + 1;
      if (g_homeHighs >= 2) {
        g_homeEdge = true;
        g_homeWatch = false;
        mot.moving = false;
        mot.lastIntervalUs = RAIL_IDLE_TICK_US;
        timerAlarm(g_stepTimer, RAIL_IDLE_TICK_US, true, 0);
        return;
      }
    } else g_homeHighs = 0;
  }
  // The driver's fault line, up on two pulses running (one could be a spike
  // picked up from the motor's own wiring): it has shut itself off, so stop counting.
  if (gpio_get_level((gpio_num_t)g_pins.drvDiag) == 1) {
    if (++g_diagSeen >= 2) {
      g_diagSeen = 0;
      mot.moving = false;
      mot.stopCause = STOP_DRIVER;
      mot.lastIntervalUs = RAIL_IDLE_TICK_US;
      timerAlarm(g_stepTimer, RAIL_IDLE_TICK_US, true, 0);
      return;
    }
  } else g_diagSeen = 0;
  const int64_t now = esp_timer_get_time();
  // Held up (the chip was writing its flash, which blocks this interrupt)? The
  // motor has stalled to a stop meanwhile: gather speed again from rest.
  if (mot.ramp.done && (now - mot.lastPulseUs) > (int64_t)mot.lastIntervalUs * 4 + 1000 && mot.ramp.speed() > mot.ramp.vMin * 2) {
    mot.ramp.restartFromRest();
    mot.heldUp = mot.heldUp + 1;
  }
  GPIO.out_w1ts = g_stepMask;
  if (mot.slack) mot.slack = mot.slack - 1; else mot.pos = mot.pos + mot.dirSign * mot.tickPerPulse;
  mot.ramp.done++;
  mot.lastPulseUs = now;
  uint32_t next = RAIL_IDLE_TICK_US;
  if (mot.ramp.finished()) mot.moving = false; else next = mot.ramp.intervalUs();
  mot.lastIntervalUs = next;
  GPIO.out_w1tc = g_stepMask;                            // the pulse has been high for the sums above: well over the driver's 0.1 us
  timerAlarm(g_stepTimer, next, true, 0);
}

bool railMoving() { return mot.moving; }
int32_t railPos() { portENTER_CRITICAL(&railMux); const int32_t p = mot.pos; portEXIT_CRITICAL(&railMux); return p; }
static bool limitPressed(int8_t pin) { return pin >= 0 && digitalRead(pin) == LOW; }

// Why the motor may not run in this direction, or nullptr if it may.
static const char* railRefusal(int dir) {
  if (!drv.answering)   return "The motor driver isn't answering. Is the charger plugged in?";
  if (!drv.configured)  return "The motor driver hasn't taken its settings.";
  if (g_vmMv < VM_MIN_MV) return "The motor supply is too low. It needs a charger that gives 9 V or more.";
  if (drvFaulted()) {
    static char why[80];
    snprintf(why, sizeof(why), "The motor driver reports a fault (%s).", drvFaultText());
    return why;
  }
  const bool a = limitPressed(g_pins.limitA), b = limitPressed(g_pins.limitB);
  if (a && b)           return "Both limit switches read pressed. Check the limit cable.";
  if (dir > 0 && a)     return "Limit switch A is pressed: the rail can only go the other way.";
  if (dir < 0 && b)     return "Limit switch B is pressed: the rail can only go the other way.";
  return nullptr;
}

// Starts a move by a number of ticks (positive is toward limit switch A), no
// faster than topUmS (0 = the Top speed setting). Returns false, with the
// reason in g_note, if the move was not started. It does not look at the home
// stop or the guard: railMoveBy() does, and is what everything but homing calls.
static bool railMoveStart(int32_t ticks, uint32_t topUmS) {
  if (mot.moving) { railNote("Still moving: press STOP first."); return false; }
  // The step interrupt has just stopped a move (a limit switch, the driver's
  // fault line) and loop() has not yet dealt with it. Starting another move now
  // would wipe out why it stopped, and with it the fact that the motor let go.
  if (mot.stopCause) { railNote("The rail was just stopped: try again in a moment."); return false; }
  const int32_t g = rail::grid(g_set);
  int32_t pulses = (ticks >= 0 ? ticks : -ticks) / g;
  if (pulses == 0) return true;
  const int dir = ticks > 0 ? 1 : -1;
  const char* why = railRefusal(dir);
  if (why) { railNote("%s", why); return false; }
  if (runMaStale()) tmcConfigure();                      // the supply changed since the current was set
  if (!drv.enableAsked) { drvEnable(true); delay(2); }
  digitalWrite(g_pins.dir, rail::dirLineHigh(dir) ? HIGH : LOW);
  // Backlash: book what the last move really took up (a STOP can cut a move
  // short part-way through its slack), then work out what this one owes.
  const int32_t lashFull = (int32_t)g_set.backlash128 * 2;           // the MJKZZ counts it in 1/128 steps: two ticks each
  if (g_lashPlanned) {
    const uint32_t left = mot.slack;                                 // (nothing is moving: the interrupt is not touching it)
    g_lash.took(g_lashDir, (int32_t)(g_lashPlanned - (left < g_lashPlanned ? left : g_lashPlanned)) * g_lashGrid, lashFull);
    g_lashPlanned = 0;
  }
  const uint32_t slack = (uint32_t)(g_lash.owed(dir, lashFull) / g);
  g_lashPlanned = slack; g_lashDir = (int8_t)dir; g_lashGrid = g;
  mot.lastDir = (int8_t)dir;
  const double perUm = rail::stepsPerUm(g_set);
  uint32_t vmax = (uint32_t)((topUmS ? min<uint32_t>(topUmS, g_set.speedUmS) : g_set.speedUmS) * perUm);
  if (vmax > rail::STEP_RATE_MAX) vmax = rail::STEP_RATE_MAX;
  uint32_t vmin = (uint32_t)(RAIL_START_UM_S * perUm);
  if (vmin < 20) vmin = 20;
  if (vmax < vmin) vmax = vmin;
  uint32_t acc = (uint32_t)(RAIL_ACCEL_UM_S2 * perUm);
  portENTER_CRITICAL(&railMux);
  mot.ramp.begin((uint32_t)pulses + slack, vmin, vmax, acc);
  mot.dirSign = (int8_t)dir;
  mot.slack = slack;
  mot.tickPerPulse = g;
  mot.stopCause = STOP_NONE;
  g_diagSeen = 0;                                        // a spike counted at the end of the last move doesn't count toward this one
  mot.lastPulseUs = esp_timer_get_time();
  mot.lastIntervalUs = 500;
  mot.moving = true;
  timerWrite(g_stepTimer, 0);
  timerAlarm(g_stepTimer, 500, true, 0);                 // first pulse in half a millisecond: time for the direction line to settle
  portEXIT_CRITICAL(&railMux);
  return true;
}
static void travelNote(uint8_t why, bool stopped) {
  if (why == rail::TRAVEL_NOT_HOMED)
    railNote("A guard toward the specimen is set, but the rail hasn't found home since it was switched on, so the guard can't be kept. Find home first, or clear the guard.");
  else if (why == rail::TRAVEL_AT_GUARD)
    railNote(stopped ? "The guard toward the specimen is here: the rail won't go past it." : "It will stop at the guard toward the specimen.");
  else if (why == rail::TRAVEL_AT_HOME)
    railNote(stopped ? "That is as far back as the rail goes: the home switch is just behind it." : "It will stop just short of the home switch.");
}
// A move by a number of ticks, kept inside the home stop and the guard: one
// that would pass either is cut short there, and one that cannot start says why.
static bool railMoveBy(int32_t ticks) {
  if (g_homing) { railNote("Finding home: press STOP first."); return false; }
  if (ticks == 0) return true;
  uint8_t why;
  const int32_t may = rail::travelAllowed(g_travel, railPos(), ticks, why);
  if (may == 0) { travelNote(why, true); return false; }
  const int32_t grid = rail::grid(g_set);
  if ((may < 0 ? -may : may) < grid) { travelNote(why, true); return false; }   // less than one pulse of room is no room
  if (may != ticks) travelNote(why, false);
  return railMoveStart(may, 0);
}
static bool railMoveTo(int32_t ticks) { return railMoveBy(ticks - railPos()); }

// ───────────────────────────────────────────────────────── homing ───────────
static int  homeSeekSign() { return rail::homeSeekSign(g_homeEnd); } // toward the home switch (switch A is the plus end)
static char homeLetter()   { return g_homeEnd == 1 ? 'A' : 'B'; }
// The motor let go, or was told to: where the rail is can't be trusted until it is homed again.
static void posUnknown() {
  g_posLost = true;
  g_travel.homed = false;
  g_lash = rail::Lash(); g_lashPlanned = 0;
}
static void homeCancel() { g_homing = HOME_IDLE; g_homeWatch = false; g_homeSeekWatch = false; }
// Which switch is home, and the guard. Read once at start-up, and not with the
// other settings: RECALL must not bring back an old guard over the one in use.
static void homeLoadPrefs() {
  Preferences p;
  if (!p.begin("rail", true)) return;
  g_homeEnd = p.getUChar("home", 0);
  if (g_homeEnd > 2) g_homeEnd = 0;
  g_travel = rail::Travel();
  g_travel.guardSet = g_homeEnd && p.getBool("guardOn", false);
  g_travel.guard = p.getInt("guard", 0);
  g_travel.awaySign = (int8_t)rail::homeAwaySign(g_homeEnd);
  p.end();
}
// Only ever called with the rail still: a flash write holds the step interrupt
// up. False if it could not be written, which the caller must say.
static bool homeSavePrefs() {
  Preferences p;
  if (!p.begin("rail", false)) return false;
  const bool ok = p.putUChar("home", g_homeEnd) && p.putBool("guardOn", g_travel.guardSet) && p.putInt("guard", g_travel.guard);
  p.end();
  return ok;
}
// A run toward the home switch, with the step interrupt also watching the other one.
static bool homeSeekStart(int32_t um, uint32_t topUmS) {
  g_homeOtherPin = g_homeEnd == 1 ? g_pins.limitB : g_pins.limitA;
  g_homeOtherArmed = !limitPressed(g_homeOtherPin);
  g_homeSeekWatch = true;
  if (railMoveStart(homeSeekSign() * rail::umToTicks(g_set, um), topUmS)) { g_homing = HOME_SEEK; return true; }
  g_homeSeekWatch = false;
  return false;
}
// On the home switch: turn the direction line round, which lets the board
// switch the driver back on, and give it a moment before creeping off.
static void homePause(uint32_t now) {
  g_homeSeekWatch = false;
  digitalWrite(g_pins.dir, rail::dirLineHigh(-homeSeekSign()) ? HIGH : LOW);
  if (!drv.enableAsked) drvEnable(true);                 // (the rail was found already on the switch, before any move this session)
  g_lash = rail::Lash(); g_lashPlanned = 0;              // the board cut the driver at the switch: the slack is anyone's guess
  g_homing = HOME_PAUSE;
  g_homeAtMs = now;
}
// Finds the home switch. Asked for by a button, never done unasked.
bool railFindHome() {
  if (g_seq.running()) { railNote("A stack is running: press STOP first."); return false; }
  if (mot.moving || g_homing) { railNote("Still moving: press STOP first."); return false; }
  if (!g_homeEnd) { railNote("Choose which limit switch is home first: the one at the end away from the specimen."); return false; }
  g_homePin = g_homeEnd == 1 ? g_pins.limitA : g_pins.limitB;
  const int seek = homeSeekSign();
  const bool onIt = limitPressed(g_homePin);
  if (!onIt) g_homeNoLetGo = false;
  // A line that reads pressed for good (a shorted cable, a plug half in) would
  // otherwise walk the rail toward the specimen a little more with every try.
  if (g_homeNoLetGo) {
    railNote("Limit switch %c still reads pressed, as it did when the last try gave up. Check its cable and plug before trying again.", homeLetter());
    return false;
  }
  const char* why = railRefusal(onIt ? -seek : seek);
  if (why) { railNote("%s", why); return false; }
  g_faultLatched = false;
  g_homeWasHomed = g_travel.homed;
  g_travel.homed = false;
  g_homeEdge = false; g_homeWatch = false; g_homeHighs = 0; g_homeTries = 0;
  if (onIt) homePause(millis());
  else if (!homeSeekStart(HOME_SEEK_MAX_UM, HOME_SEEK_UM_S)) return false;
  railNote("Finding home: backing away to limit switch %c.", homeLetter());
  return true;
}
// Called on every pass of loop().
static void homeService(uint32_t now) {
  if (g_homing == HOME_IDLE) return;
  if (g_faultLatched || g_seq.running()) { railHalt(false); homeCancel(); return; }
  const int seek = homeSeekSign(), away = -seek;
  if (g_homing == HOME_SEEK) {
    // The switch stops the run from the step interrupt, and loop() sends it on to homePause(). Left here, the run just ended.
    if (!mot.moving && !mot.stopCause) {
      homeCancel();
      railNote("Home not found: the rail didn't reach limit switch %c. Is the right switch set as home, and is its cable in?", homeLetter());
    }
  } else if (g_homing == HOME_PAUSE) {
    if ((uint32_t)(now - g_homeAtMs) < HOME_PAUSE_MS) return;
    if (!limitPressed(g_homePin)) {
      // It sprang back off the switch when the motor let go. Press it again, slowly, so that there is a switch to creep off.
      if (++g_homeTries > 3) { homeCancel(); railNote("Home not found: limit switch %c won't stay pressed.", homeLetter()); return; }
      if (!homeSeekStart(2000, RAIL_START_UM_S)) homeCancel();
      return;
    }
    g_homeEdge = false;
    g_homeHighs = 0;
    g_homeWatch = true;
    if (railMoveStart(away * rail::umToTicks(g_set, HOME_BACK_MAX_UM), RAIL_START_UM_S)) g_homing = HOME_BACKOFF;
    else homeCancel();
  } else if (g_homing == HOME_BACKOFF) {
    if (mot.moving) return;
    g_homeWatch = false;
    if (!g_homeEdge) {
      homeCancel();
      g_homeNoLetGo = true;
      railNote("Home not found: limit switch %c didn't let go within %u mm.", homeLetter(), (unsigned)(HOME_BACK_MAX_UM / 1000));
      return;
    }
    // The place it let go is 0 from now on.
    portENTER_CRITICAL(&railMux);
    const int32_t edge = g_homeEdgePos;
    mot.pos = mot.pos - edge;
    portEXIT_CRITICAL(&railMux);
    g_homeShiftTicks = edge;
    // Start and End: if the rail was homed already, they were counted from
    // this same switch and still are. If not, they were counted from wherever
    // the rail stood at power-on, and the motor let go at the switch on the way
    // here, so where they are now is not known well enough to shoot a stack on.
    if (!g_homeWasHomed) g_posLost = true;
    const rail::Travel was = g_travel;
    g_travel = rail::travelHomedOn(g_homeEnd, rail::umToTicks(g_set, HOME_STOP_UM), was.guardSet, was.guard);
    (void)seek;
    if (railMoveStart(away * rail::umToTicks(g_set, HOME_REST_UM) - railPos(), 0)) g_homing = HOME_REST;
    else homeCancel();
  } else if (g_homing == HOME_REST) {
    if (mot.moving) return;
    g_homing = HOME_IDLE;
    char more[96] = "";
    if (g_homeWasHomed) {
      // How far the switch's letting-go point was from where it was last time: how repeatable the switch is.
      char by[24]; fmtUm(by, sizeof by, rail::ticksToUm(g_set, g_homeShiftTicks < 0 ? -g_homeShiftTicks : g_homeShiftTicks));
      snprintf(more, sizeof more, " The switch let go %s from where it did last time.", by);
    } else if (g_posLost) snprintf(more, sizeof more, " Set Start and End for the next stack.");
    railNote("Home found: position is counted from limit switch %c%s.%s", homeLetter(),
             g_travel.guardSet ? ", and the guard is in force" : "", more);
  }
}

// STOP. gently = slow down first (a button); otherwise at once (a fault).
static void railHalt(bool gently) {
  portENTER_CRITICAL(&railMux);
  if (mot.moving) { if (gently) mot.ramp.slowToStop(); else mot.moving = false; }
  portEXIT_CRITICAL(&railMux);
}

// ─────────────────────────────────────────────────────── the camera ─────────
static void shutterOffCb(void*) {
  if (g_pins.shutter >= 0) gpio_set_level((gpio_num_t)g_pins.shutter, 0);
  g_shutterHigh = false;
}
// Closes the camera's shutter contact for ms. The white LED on the board's
// edge follows the same line by wire.
void railShoot(uint32_t ms) {
  if (g_pins.shutter < 0 || !g_shutterTimer) return;
  esp_timer_stop(g_shutterTimer);
  digitalWrite(g_pins.shutter, HIGH);
  g_shutterHigh = true;
  esp_timer_start_once(g_shutterTimer, (uint64_t)ms * 1000u);
}
// What the shutter watcher in loop() reads in place of the optocoupler.
bool carrierShutterHigh() { return g_shutterHigh; }

// ───────────────────────────────────────────────────── the remote ───────────
// The receiver's output drops at the start of every burst. A frame is a long
// lead-in, then 32 bits told apart by the gap between one drop and the next.
static void ARDUINO_ISR_ATTR irIsr() {
  const uint32_t now = (uint32_t)esp_timer_get_time();
  const uint32_t dt = now - irLastEdgeUs;
  irLastEdgeUs = now;
  if (dt > 12500 && dt < 14500) { irInFrame = true; irBits = 0; irBitCount = 0; return; }   // 9 ms on + 4.5 ms off
  if (dt > 10500 && dt < 12000) { irInFrame = false; irRepeats = irRepeats + 1; return; }   // 9 ms on + 2.25 ms off: the button is still held
  if (!irInFrame) return;
  uint32_t bit;
  if (dt > 900 && dt < 1400) bit = 0; else if (dt > 1900 && dt < 2600) bit = 1; else { irInFrame = false; return; }
  irBits = irBits | (bit << irBitCount);
  irBitCount = irBitCount + 1;
  if (irBitCount < 32) return;
  irInFrame = false;
  const uint8_t cmd = (uint8_t)(irBits >> 16), inv = (uint8_t)(irBits >> 24);
  if ((uint8_t)(cmd ^ inv) != 0xFF) return;              // a damaged frame
  irCommand = cmd;
  irAddress = (uint16_t)irBits;
  irSeq = irSeq + 1;
}

static uint8_t irActionFor(uint8_t cmd) {
  for (uint8_t a = 1; a < rail::ACT_COUNT; a++) if (g_irCode[a] == cmd) return a;
  return rail::ACT_NONE;
}

// ───────────────────────────────────────────── settings kept on the device ──
static const uint32_t RAIL_PREFS_MAGIC = 0x5241494Cu + 2;   // "RAIL", then a count that goes up when the layout changes
struct RailPrefs { uint32_t magic; rail::Settings set; int32_t stepTicks; uint16_t ir[rail::ACT_COUNT]; };

static void railLoadPrefs() {
  g_set = rail::defaults();
  g_live = rail::LiveWait();
  g_job = rail::Job();
  irDefaultCodes(g_irCode);
  Preferences p;
  if (!p.begin("rail", true)) return;
  RailPrefs rp;
  g_irAddr = p.getUShort("addr", 0xFF00);
  g_live.retake = p.getBool("vgRetake", false);
  g_live.stillLevel = p.getUInt("vgStill", g_live.stillLevel);
  g_live.strongLevel = p.getUInt("vgStrong", g_live.strongLevel);
  g_live.maxExtraMs = p.getUInt("vgMax", g_live.maxExtraMs);
  rail::sanitise(g_live);
  if (p.getBytes("prefs", &rp, sizeof rp) == sizeof rp && rp.magic == RAIL_PREFS_MAGIC) {
    g_set = rp.set;
    rail::sanitise(g_set);
    g_job.stepTicks = rp.stepTicks;
    memcpy(g_irCode, rp.ir, sizeof g_irCode);
  }
  p.end();
  rail::shotsFromStep(g_job, g_set);
}
static void railSavePrefs() {
  RailPrefs rp{};
  rp.magic = RAIL_PREFS_MAGIC; rp.set = g_set; rp.stepTicks = g_job.stepTicks;
  memcpy(rp.ir, g_irCode, sizeof rp.ir);
  Preferences p;
  if (p.begin("rail", false)) {
    p.putBytes("prefs", &rp, sizeof rp);
    if (p.getUShort("addr", 0xFF00) != g_irAddr) p.putUShort("addr", g_irAddr);   // the remote's address, kept beside the settings
    // (each only when it has changed: every write is a little wear on the flash)
    if (p.getBool("vgRetake", false) != g_live.retake)         p.putBool("vgRetake", g_live.retake);
    if (p.getUInt("vgStill", 0) != g_live.stillLevel)          p.putUInt("vgStill", g_live.stillLevel);
    if (p.getUInt("vgStrong", 0) != g_live.strongLevel)        p.putUInt("vgStrong", g_live.strongLevel);
    if (p.getUInt("vgMax", 0) != g_live.maxExtraMs)            p.putUInt("vgMax", g_live.maxExtraMs);
    p.end();
  }
  g_prefsDirty = false;
}
static void railTouched() { g_prefsDirty = true; g_prefsEditMs = millis(); }

// The remote's code table is shared with the REMOTE panel (rm4 tab): on the
// hand-wired instrument these are the codes it SENDS to the MJKZZ controller,
// on the all-in-one board the codes it listens for.
void remoteCodesLoad() { railLoadPrefs(); }
uint16_t remoteCodeGet(uint8_t act) { return act < rail::ACT_COUNT ? g_irCode[act] : rail::IR_NO_CODE; }
void remoteCodeSet(uint8_t act, uint16_t code) {
  if (act == 0 || act >= rail::ACT_COUNT) return;
  if (code != rail::IR_NO_CODE)
    for (uint8_t a = 1; a < rail::ACT_COUNT; a++) if (g_irCode[a] == code) g_irCode[a] = rail::IR_NO_CODE;   // a code means one button
  g_irCode[act] = code;
  if (boardIsCarrier()) railTouched(); else railSavePrefs();   // nothing moves on the hand-wired instrument: save at once
}
uint8_t carrierLearning() { return irLearn; }

// ─────────────────────────────────────────────────────── the charger ────────
static bool i2cTake() { return i2cMutex == nullptr || xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(40)) == pdTRUE; }
static void i2cGive() { if (i2cMutex) xSemaphoreGive(i2cMutex); }
static bool i2cAck(uint8_t addr) {
  if (!i2cTake()) return false;
  Wire.beginTransmission(addr);
  const bool ok = Wire.endTransmission() == 0;
  i2cGive();
  return ok;
}
static bool pdReadReg(uint8_t reg, uint8_t& v) {
  if (!pd.addr || !i2cTake()) return false;
  Wire.beginTransmission(pd.addr);
  Wire.write(reg);
  bool ok = Wire.endTransmission(false) == 0 && Wire.requestFrom((int)pd.addr, 1) == 1;
  if (ok) v = (uint8_t)Wire.read();
  i2cGive();
  return ok;
}
// Asks the charger for 15, 12 or 9 V. Never 20: the surge clamp on the board is a 20 V part.
static void pdAsk(uint8_t volts) {
  const uint8_t code = volts >= 15 ? 3 : volts >= 12 ? 2 : 1;
  pd.askedVolts = code == 3 ? 15 : code == 2 ? 12 : 9;
  pd.askedAtMs = millis();
  pd.settled = false;
  if (!pd.addr || !i2cTake()) return;
  Wire.beginTransmission(pd.addr);
  Wire.write(0x0A);
  Wire.write(code);
  Wire.endTransmission();
  i2cGive();
}
static void pdBegin() {
  pd.addr = i2cAck(0x22) ? 0x22 : (i2cAck(0x23) ? 0x23 : 0);
  // Whatever was last asked for stays asked for until the cable is pulled, so ask again at every start.
  pdAsk(15);
}
static void pdService(uint32_t now) {
  static uint32_t lastReadMs = 0, lastLookMs = 0;
  if (!pd.addr) {
    // The chip is powered from the charger's socket, so it isn't there when the
    // Feather is started from a computer's USB. Look again now and then: a
    // charger plugged in afterwards should be found without a restart.
    if (!mot.moving && (uint32_t)(now - lastLookMs) >= 5000) { lastLookMs = now; pdBegin(); }
    return;
  }
  if (!pd.settled && (uint32_t)(now - pd.askedAtMs) > 1500) {
    // Not every charger has 15 V. If the supply did not come up to what was asked, step down.
    if (g_vmMv < (uint32_t)pd.askedVolts * 850u && pd.askedVolts > 9 && !mot.moving) pdAsk(pd.askedVolts == 15 ? 12 : 9);
    else pd.settled = true;
  }
  if ((uint32_t)(now - lastReadMs) > 2000) {
    lastReadMs = now;
    uint8_t v;
    if (pdReadReg(0x09, v)) pd.protocol = v;
    if (pdReadReg(0x50, v)) pd.maxMa = (uint16_t)v * 50;
  }
}

// ────────────────────────────────────────────────── the I/O expander ────────
// A TCA9554 at 0x20: eight slow lines on the I2C bus, for what the Feather has
// no pin left for. Line 0 lights the blue LED, line 1 can reset the screen
// (low; it is left an input, which leaves the screen to its own reset chip),
// line 2 reads the charger's "agreed" line (low = agreed), lines 3 to 7 are
// spare pads. Every line wakes as an input pulled weakly high.
// Only loop() talks to it. A write that finds the bus busy is tried again on
// the next pass, so the LED may lag a moment; nothing else waits on it.
static const uint8_t XP_ADDR = 0x20, XP_REG_IN = 0, XP_REG_OUT = 1, XP_REG_POL = 2, XP_REG_DIR = 3;
static const uint8_t XP_DIR = (uint8_t)~(1u << 0);       // the blue LED's line is the one output
static const uint8_t XP_BLUE = 1u << 0, XP_TFT_RST = 1u << 1, XP_PD_GOOD = 1u << 2;
static struct { bool present; bool blueWant, blueIs; uint8_t in, misses; uint32_t readMs, lookMs; } xp = { false, false, false, 0xFF, 0, 0, 0 };

static bool xpWriteReg(uint8_t reg, uint8_t v, uint32_t waitMs) {
  if (i2cMutex && xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(waitMs)) != pdTRUE) return false;
  Wire.beginTransmission(XP_ADDR);
  Wire.write(reg);
  Wire.write(v);
  const bool ok = Wire.endTransmission() == 0;
  i2cGive();
  return ok;
}
static bool xpReadReg(uint8_t reg, uint8_t& v) {
  if (!i2cTake()) return false;
  Wire.beginTransmission(XP_ADDR);
  Wire.write(reg);
  bool ok = Wire.endTransmission(false) == 0 && Wire.requestFrom((int)XP_ADDR, 1) == 1;
  if (ok) v = (uint8_t)Wire.read();
  i2cGive();
  return ok;
}
// The blue LED's line low and an output, the rest inputs. The level is set
// before the direction, so the LED does not flash as the line is taken over.
// waitMs is how long to wait for the bus: long at start-up, when the sensor
// tasks are already busy on it, short when looking again from loop().
static bool xpBegin(uint32_t waitMs) {
  xp.present = xpWriteReg(XP_REG_OUT, 0x00, waitMs) && xpWriteReg(XP_REG_POL, 0x00, waitMs) && xpWriteReg(XP_REG_DIR, XP_DIR, waitMs);
  xp.blueIs = false;
  xp.misses = 0;
  if (xp.present) xpReadReg(XP_REG_IN, xp.in);
  return xp.present;
}
// A write or read that failed. Three in a row and the chip is taken as gone,
// so that a stuck bus is not waited on at every pass of loop(); it is looked
// for again every five seconds.
static void xpMissed(bool failed) {
  if (!failed) { xp.misses = 0; return; }
  if (++xp.misses >= 3) { xp.present = false; xp.misses = 0; }
}
static void xpBlue(bool on) { xp.blueWant = on; }
// For start-up and the way into sleep, where the LED must be right before the next line runs.
static void xpBlueNow(bool on) {
  xp.blueWant = on;
  if (xp.present && xpWriteReg(XP_REG_OUT, on ? XP_BLUE : 0, 40)) xp.blueIs = on;
}
static void xpService(uint32_t now) {
  if (!xp.present) {
    // Not there at start-up (the bus was busy, or the chip is missing): look again now and then.
    if (!mot.moving && (uint32_t)(now - xp.lookMs) >= 5000) { xp.lookMs = now; xpBegin(40); }
    return;
  }
  if (xp.blueWant != xp.blueIs) {
    // The bus busy is not a failure: the write is tried again on the next pass.
    if (i2cMutex == nullptr || xSemaphoreTake(i2cMutex, 0) == pdTRUE) {
      Wire.beginTransmission(XP_ADDR);
      Wire.write(XP_REG_OUT);
      Wire.write(xp.blueWant ? XP_BLUE : 0);
      const bool ok = Wire.endTransmission() == 0;
      i2cGive();
      if (ok) xp.blueIs = xp.blueWant;
      xpMissed(!ok);
    }
  }
  if (xp.present && (uint32_t)(now - xp.readMs) >= 1000) {
    xp.readMs = now;
    uint8_t v, dir;
    const bool ok = xpReadReg(XP_REG_IN, v) && xpReadReg(XP_REG_DIR, dir);
    if (ok) {
      xp.in = v;
      // Its lines' directions are checked too: if the chip was ever upset and
      // went back to all inputs, the LED would be dead until the next start.
      if (dir != XP_DIR) { xpWriteReg(XP_REG_OUT, xp.blueIs ? XP_BLUE : 0, 40); xpWriteReg(XP_REG_DIR, XP_DIR, 40); }
    }
    // A read that only found the bus busy is not counted against the chip.
  }
}

static void readSupply() {
  if (g_pins.vmSense < 0) return;
  uint32_t sum = 0;
  for (int i = 0; i < 4; i++) sum += analogReadMilliVolts(g_pins.vmSense);
  const uint32_t mv = (sum / 4) * VM_DIVIDER;
  g_vmMv = g_vmMv ? (g_vmMv * 3 + mv) / 4 : mv;
}

// Is anything at this I2C address? 1 yes, 0 no, -1 the bus was busy (so: don't know).
static int8_t i2cProbe(uint8_t addr) {
  if (!i2cTake()) return -1;
  Wire.beginTransmission(addr);
  const bool ok = Wire.endTransmission() == 0;
  i2cGive();
  return ok ? 1 : 0;
}
// The touch panel, the distance sensor and the accelerometer. Asked at
// start-up and every few seconds after, so that a sensor that comes back (or
// goes) is not left showing what was true at start-up. A busy bus changes nothing.
static void checkSensorsAnswer() {
  const int8_t touchOk = i2cProbe(0x38), tofOk = i2cProbe(0x29);
  if (touchOk >= 0) ckSet(CK_TOUCH, touchOk ? CK_PASS : CK_FAIL, "%s", touchOk ? "answering" : "not answering: is the screen seated?");
  if (tofOk >= 0)   ckSet(CK_TOF, tofOk ? CK_PASS : CK_FAIL, "%s", tofOk ? "answering" : "not answering: check the QT cable");
  ckSet(CK_IMU, imuPresent ? CK_PASS : CK_WARN, "%s", imuPresent ? "answering" : "not found (the vibration monitor is off)");
}

// ──────────────────────────────────────────────────────── the checks ────────
// full = the ones that only make sense at start-up or on request (they talk to
// the sensors and flip the direction line). The rest are cheap and run often.
static void runChecks(bool full) {
  if (full) {
    const unsigned mb = 1024u * 1024u;
    ckSet(CK_FEATHER, g_board.feather == FEATHER_UNKNOWN ? CK_WARN : CK_PASS, "%s, %u MB flash, %u MB PSRAM",
          g_board.feather == FEATHER_UNKNOWN ? "not recognised" : featherName(g_board.feather),
          (unsigned)(g_board.flashBytes / mb), (unsigned)(g_board.psramBytes / mb));
    checkSensorsAnswer();
    if (drv.answering && !mot.moving && !g_seq.running()) {
      // The direction line reaches the driver: flip it and read it back (the driver's outputs are off or holding still).
      const int was = digitalRead(g_pins.dir);
      uint32_t hi = 0, lo = 0;
      digitalWrite(g_pins.dir, HIGH); delay(1); const bool r1 = tmcRead(TMC_REG_IOIN, hi);
      digitalWrite(g_pins.dir, LOW);  delay(1); const bool r2 = tmcRead(TMC_REG_IOIN, lo);
      digitalWrite(g_pins.dir, was);
      const bool ok = r1 && r2 && (hi & (1u << 9)) && !(lo & (1u << 9));
      ckSet(CK_DIR, ok ? CK_PASS : CK_FAIL, "%s", ok ? "the driver sees it change" : "the driver doesn't see it change");
    } else if (!drv.answering) ckSet(CK_DIR, CK_SKIP, "not checked: the driver isn't answering");
  }

  static uint32_t sensorsAskedMs = 0;
  if (!full && !mot.moving && (uint32_t)(millis() - sensorsAskedMs) >= 5000) { sensorsAskedMs = millis(); checkSensorsAnswer(); }

  if (!pd.addr) ckSet(CK_CHARGER, CK_WARN, "charger chip not answering (no charger, or links JP4/JP5 cut)");
  else {
    const char* proto = (pd.protocol & 0x18) ? "USB PD" : (pd.protocol & 0x06) ? "Quick Charge" : (pd.protocol & 0x01) ? "BC 1.2" : "no fast-charge protocol";
    if (pd.maxMa) ckSet(CK_CHARGER, CK_PASS, "%s, asked for %u V, up to %u.%02u A", proto, pd.askedVolts, pd.maxMa / 1000, (pd.maxMa % 1000) / 10);
    else          ckSet(CK_CHARGER, (pd.protocol & 0x1F) ? CK_PASS : CK_WARN, "%s, asked for %u V", proto, pd.askedVolts);
  }

  const unsigned v10 = (unsigned)((g_vmMv + 50) / 100);
  if (g_vmMv < VM_MIN_MV)       ckSet(CK_SUPPLY, CK_FAIL, "%u.%u V: too low for the motor (needs 9 V or more)", v10 / 10, v10 % 10);
  else if (runMaAllowed() < g_set.runMa) ckSet(CK_SUPPLY, CK_WARN, "%u.%u V: motor current held to %u mA", v10 / 10, v10 % 10, (unsigned)runMaAllowed());
  else                          ckSet(CK_SUPPLY, CK_PASS, "%u.%u V", v10 / 10, v10 % 10);

  if (!drv.answering)        ckSet(CK_DRIVER, CK_FAIL, "not answering%s", g_vmMv < VM_MIN_MV ? " (it has no supply)" : "");
  else if (!drv.configured)  ckSet(CK_DRIVER, CK_FAIL, "answering, but it didn't take its settings");
  else                       ckSet(CK_DRIVER, CK_PASS, "answering, 1/%u step, %u mA", (unsigned)g_set.microsteps, (unsigned)drv.runMaInUse);

  if (!drv.answering)                          ckSet(CK_ENABLE, CK_SKIP, "not checked: the driver isn't answering");
  else if (!drv.enableAsked && drv.outputsOn)  ckSet(CK_ENABLE, CK_FAIL, "the driver's outputs are on though it was told off");
  else if (!drv.enableAsked)                   ckSet(CK_ENABLE, CK_PASS, "off, as asked");
  else if (drv.outputsOn)                      ckSet(CK_ENABLE, CK_PASS, "on");
  else if (limitPressed(g_pins.limitA) || limitPressed(g_pins.limitB))
                                               ckSet(CK_ENABLE, CK_WARN, "held off by a limit switch");
  else                                         ckSet(CK_ENABLE, CK_WARN, "asked on but off: the RUN link (JP3) is open");

  const bool a = limitPressed(g_pins.limitA), b = limitPressed(g_pins.limitB);
  if (a && b)      ckSet(CK_LIMITS, CK_FAIL, "both read pressed: check the limit cable");
  else if (a || b) ckSet(CK_LIMITS, CK_WARN, "switch %s is pressed", a ? "A" : "B");
  else             ckSet(CK_LIMITS, CK_PASS, "both clear");

  // The receiver's line rests high and only dips for a fraction of a millisecond at a time.
  static uint32_t irLowSinceMs = 0;
  if (digitalRead(g_pins.irRx) == LOW) { if (!irLowSinceMs) irLowSinceMs = millis() | 1; } else irLowSinceMs = 0;
  if (irLowSinceMs && (uint32_t)(millis() - irLowSinceMs) > 500) ckSet(CK_REMOTE, CK_FAIL, "its line is stuck low");
  else if (irSeqSeen) ckSet(CK_REMOTE, CK_PASS, "working: %u codes received", (unsigned)irSeqSeen);
  else ckSet(CK_REMOTE, CK_PASS, "its line is at rest; no code received yet");

  if (!drv.answering) ckSet(CK_HEALTH, CK_SKIP, "not checked: the driver isn't answering");
  else if (drv.status & 0x02u) ckSet(CK_HEALTH, CK_FAIL, "too hot: it has shut down");
  else if (drv.status & 0x3Cu) ckSet(CK_HEALTH, CK_FAIL, "a motor winding is shorted (flags 0x%02X)", (unsigned)(drv.status & 0x3C));
  else if (drv.gstat & 0x04u)  ckSet(CK_HEALTH, CK_FAIL, "its charge pump is short of voltage");
  else if (drv.status & 0x01u) ckSet(CK_HEALTH, CK_WARN, "running hot (over 120 C inside)");
  else if (drvDiagHigh())      ckSet(CK_HEALTH, CK_FAIL, "its fault line is up, though its status shows nothing");
  else ckSet(CK_HEALTH, CK_PASS, "no faults");

  // Nothing that moves depends on the expander, so its absence is a warning.
  if (!xp.present) ckSet(CK_EXPANDER, CK_WARN, "not answering: no blue LED, and the charger's line can't be read");
  else ckSet(CK_EXPANDER, CK_PASS, "answering; the charger's line says %s", (xp.in & XP_PD_GOOD) ? "not agreed" : "agreed");
}

// What the red LED says: 0 nothing, 255 on steadily, otherwise that many blinks.
static uint8_t faultBlinksFor(const uint8_t* ck, bool latched) {
  if (latched) return 255;
  if (ck[CK_SUPPLY] == CK_FAIL) return 1;
  if (ck[CK_DRIVER] == CK_FAIL || ck[CK_HEALTH] == CK_FAIL || ck[CK_ENABLE] == CK_FAIL || ck[CK_DIR] == CK_FAIL) return 2;
  if (ck[CK_LIMITS] == CK_FAIL) return 3;
  if (ck[CK_TOF] == CK_FAIL || ck[CK_TOUCH] == CK_FAIL) return 4;
  if (ck[CK_REMOTE] == CK_FAIL) return 5;
  if (ck[CK_FEATHER] != CK_PASS) return 6;
  return 0;
}
static uint8_t faultBlinks() {
  uint8_t st[CK_COUNT];
  for (uint8_t i = 0; i < CK_COUNT; i++) st[i] = g_check[i].state;
  return faultBlinksFor(st, g_faultLatched);
}
// The first failed check, as "name: what is wrong", for the one-line status on the screen.
static void faultText(char* out, size_t n) {
  for (uint8_t i = 0; i < CK_COUNT; i++)
    if (g_check[i].state == CK_FAIL) { snprintf(out, n, "%s: %s", CK_NAME[i], g_check[i].detail); return; }
  snprintf(out, n, "Feather not recognised");
}

// ─────────────────────────────────────────────────────────── the LEDs ───────
//   white  the camera's shutter contact (wired to it; nothing to do here)
//   red    something is wrong. On steadily: a move was stopped by a limit
//          switch or a driver fault; press STOP to clear it. Blinking: count
//          the blinks. 1 motor supply, 2 motor driver, 3 limit switches,
//          4 a sensor or the touch panel, 5 the remote receiver, 6 the Feather
//          was not recognised.
//   blue   the motor is turning. It also winks once for a remote button that
//          was understood and twice for one that was not, and stays on
//          through the start-up checks.
static void blueWink(uint8_t times) { g_blueBlinks = times; g_blueBlinkMs = millis(); }
static void ledService(uint32_t now) {
  const uint8_t n = faultBlinks();
  bool red = false;
  if (n == 255) red = true;
  else if (n) {
    const uint32_t cycle = (uint32_t)n * 400u + 1400u, at = now % cycle;
    red = at < (uint32_t)n * 400u && (at % 400u) < 200u;
  }
  digitalWrite(g_pins.ledRed, red ? HIGH : LOW);

  bool blue = mot.moving;
  if (g_blueBlinks) {
    const uint32_t at = now - g_blueBlinkMs;
    if (at >= (uint32_t)g_blueBlinks * 240u) g_blueBlinks = 0;
    else if ((at % 240u) < 120u) blue = !blue;           // a wink shows whether the LED was on or off
  }
  xpBlue(blue);

  // The Feather's own LED (under the case, for the bench): green all well, amber a warning, red a fault.
  uint8_t worst = CK_PASS;
  for (uint8_t i = 0; i < CK_COUNT; i++) if (g_check[i].state == CK_WARN || g_check[i].state == CK_FAIL) worst = max(worst, g_check[i].state);
  if (worst != g_featherLedShown && g_pins.featherLed >= 0) {
    g_featherLedShown = worst;
    rgbLedWrite(g_pins.featherLed, worst == CK_PASS ? 0 : 24, worst == CK_FAIL ? 0 : (worst == CK_WARN ? 12 : 16), 0);
  }
}

// ───────────────────────── the sensors' power, the board's power, and sleep ──
// All three use the QT_OFF line or deep sleep, and all three leave the I2C bus
// alone while they work, so each takes the bus's lock first.
static void qtLowCb(void*) {
  if (g_pins.qtOff >= 0) gpio_set_level((gpio_num_t)g_pins.qtOff, 0);
  g_qtHigh = false;
}

// Takes the I2C bus down and holds both lines low, so that nothing feeds the
// sensors through their data pins while their power is off. Returns holding
// the bus's lock, or false if the lock could not be had.
static bool busDown() {
  if (i2cMutex == nullptr || xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(600)) != pdTRUE) return false;
  Wire.end();
  // Clock first: with the clock low, moving data means nothing. The level is
  // set before the pin is made an output and again after: digitalWrite does
  // nothing to a pin the I2C driver has only just let go of, and the pin would
  // otherwise come up driving high.
  const int8_t lines[] = { g_pins.scl, g_pins.sda };
  for (int8_t p : lines) { gpio_set_level((gpio_num_t)p, 0); pinMode(p, OUTPUT); digitalWrite(p, LOW); }
  return true;
}
// And brings it back: clock released first, then data, which reads as "stop".
static void busUp() {
  pinMode(g_pins.scl, INPUT); delayMicroseconds(100);
  pinMode(g_pins.sda, INPUT); delay(2);
  recoverI2CBus();
  Wire.begin(g_pins.sda, g_pins.scl);
  Wire.setClock(400000);
}

// May the QT_OFF line be used just now? Says why not in g_note.
static bool qtAllowed() {
  const uint32_t now = millis();
  if (g_pins.qtOff < 0 || !g_qtTimer) return false;
  if (now < QT_QUIET_START_MS) { railNote("Too soon after starting up. Try again in a moment."); return false; }
  if (g_qtLastMs && (uint32_t)(now - g_qtLastMs) < QT_MIN_GAP_MS) { railNote("The sensors were reset a moment ago. Try again in a second."); return false; }
  return true;
}

// Switches the distance sensor and the accelerometer off for a moment and
// starts both again from cold: the heavy cure for a sensor that has stopped
// answering. About three quarters of a second, during which the screen does
// not answer touches (the touch panel shares the bus). Returns true if the
// power was cycled, whether or not the sensors then started.
bool sensorsPowerCycle() {
  if (mot.moving || g_seq.running()) { railNote("Not while the rail is moving or a stack is running."); return false; }
  // A firmware update is writing the flash, which holds up the timer that ends the pulse.
  if (wifiOtaBusy()) { railNote("Not during a firmware update."); return false; }
  // A power cycle or sleep is on its way: QT_OFF is spoken for.
  if (g_endHow != END_RESTART) return false;
  if (!qtAllowed()) return false;
  if (!busDown()) { railNote("The sensors are busy. Try again."); return false; }
  // The line is dropped by a timer of its own, so that nothing loop() is held
  // up by can stretch the pulse: held much longer it would arm the reset of
  // the whole board.
  g_qtHigh = true;
  digitalWrite(g_pins.qtOff, HIGH);
  if (esp_timer_start_once(g_qtTimer, (uint64_t)QT_PULSE_MS * 1000u) != ESP_OK) { delay(QT_PULSE_MS); qtLowCb(nullptr); }
  for (const uint32_t t0 = millis(); g_qtHigh && (uint32_t)(millis() - t0) < QT_PULSE_MS + 8;) delay(1);
  if (g_qtHigh) { esp_timer_stop(g_qtTimer); qtLowCb(nullptr); }
  g_qtLastMs = millis();
  delay(QT_BACK_MS);
  busUp();
  const bool tofOk = tofFullReinit();
  if (sensorSleeping.load(std::memory_order_acquire)) sensor.VL53L4CX_StopMeasurement();   // it was asleep by choice: leave it so
  imuSetup();
  if (imuPresent && sensorsAutoOff) { imuWriteReg(LSM6DS_REG_FIFO_CTRL4, 0x00); lsm.setAccelDataRate(LSM6DS_RATE_12_5_HZ); }   // idle, as the vibration task left it
  xSemaphoreGive(i2cMutex);
  // The distance sensor has had a real cold start: everything that treats one specially must know.
  tofReinitReq.store(false, std::memory_order_release);
  tofHealRelockReq.store(false, std::memory_order_release);
  sensorEmaReset.store(true, std::memory_order_release);
  armTofRelock();
  runChecks(true);
  railNote("Sensors switched off and on again: the distance sensor %s, the accelerometer %s.",
           tofOk ? "started" : "did NOT start", imuPresent ? "started" : "was not found");
  return true;
}

// The pins that must keep their level while the chip sleeps. Asleep, a pin
// that is not held floats: the motor's enable line, the shutter and QT_OFF
// must not.
static void sleepPinsHold(bool hold) {
  const int8_t pins[] = { g_pins.drvEn, g_pins.step, g_pins.dir, g_pins.shutter, g_pins.qtOff, g_pins.ledRed,
                          g_pins.lite, g_pins.tftCs };
  for (int8_t p : pins) if (p >= 0) { if (hold) gpio_hold_en((gpio_num_t)p); else gpio_hold_dis((gpio_num_t)p); }
  if (hold) gpio_deep_sleep_hold_en(); else gpio_deep_sleep_hold_dis();
}
static void sleepPinsRelease() { sleepPinsHold(false); }

// The last step into sleep: every output at its safe level and held there,
// then sleep until the screen is touched or the remote receiver sees anything.
// Does not come back; waking is a start from the beginning.
static void sleepPinsAndGo() {
  const int8_t lows[] = { g_pins.drvEn, g_pins.step, g_pins.dir, g_pins.shutter, g_pins.qtOff, g_pins.ledRed, g_pins.lite };
  for (int8_t p : lows) if (p >= 0) { pinMode(p, OUTPUT); digitalWrite(p, LOW); }
  if (g_pins.tftCs >= 0) { pinMode(g_pins.tftCs, OUTPUT); digitalWrite(g_pins.tftCs, HIGH); }
  sleepPinsHold(true);
  // Both wake lines rest high and go low to wake. Give a finger still on the
  // screen two seconds to lift, or it would wake at once.
  pinMode(g_pins.touchInt, INPUT_PULLUP);
  pinMode(g_pins.irRx, INPUT_PULLUP);
  for (const uint32_t t0 = millis(); digitalRead(g_pins.touchInt) == LOW && (uint32_t)(millis() - t0) < 2000;) delay(10);
  uint64_t wake = 1ULL << g_pins.touchInt;
  // A receiver line stuck low would wake it straight away, so it is left out.
  // Stuck means low for a fifth of a second without a break: a remote that is
  // sending holds it low only a millisecond or so at a time.
  bool irAtRest = false;
  for (const uint32_t t0 = millis(); !irAtRest && (uint32_t)(millis() - t0) < 200;) { irAtRest = digitalRead(g_pins.irRx) == HIGH; if (!irAtRest) delayMicroseconds(300); }
  if (irAtRest) wake |= 1ULL << g_pins.irRx;
  esp_sleep_pd_config(ESP_PD_DOMAIN_RTC_PERIPH, ESP_PD_OPTION_ON);        // keeps the wake lines' pull-ups working
  rtc_gpio_pullup_en((gpio_num_t)g_pins.touchInt); rtc_gpio_pulldown_dis((gpio_num_t)g_pins.touchInt);
  rtc_gpio_pullup_en((gpio_num_t)g_pins.irRx);     rtc_gpio_pulldown_dis((gpio_num_t)g_pins.irRx);
  esp_sleep_enable_ext1_wakeup_io(wake, ESP_EXT1_WAKEUP_ANY_LOW);
  Serial.println("[BOARD] asleep. Touch the screen, or press a remote button twice, to wake it.");
  delay(30);
  esp_deep_sleep_start();
}

// Just woken by infrared, with nothing started yet: is it the rail's remote?
// The frame that did the waking is gone by now, so this waits for the next
// one: a second press, or the "still held" marks of a button kept down.
static bool wakeHeardRemote(uint32_t ms) {
  uint16_t want = 0xFF00;                                // the remote's address: the MJKZZ's 0 unless another was taught
  { Preferences p; if (p.begin("rail", true)) { want = p.getUShort("addr", 0xFF00); p.end(); } }
  irSeq = 0; irRepeats = 0; irLastEdgeUs = 0; irInFrame = false;
  attachInterrupt(digitalPinToInterrupt(g_pins.irRx), irIsr, FALLING);
  bool heard = false;
  for (const uint32_t t0 = millis(); !heard && (uint32_t)(millis() - t0) < ms;) {
    delay(5);
    heard = (irSeq != 0 && irAddress == want) || irRepeats >= 2;
  }
  detachInterrupt(digitalPinToInterrupt(g_pins.irRx));
  irSeq = 0; irRepeats = 0;
  return heard;
}

// Asks for a power cycle of the whole board, or for sleep. Both go the way a
// restart does (the dashboard is told, the trend is saved), and the restart
// itself is swapped for them at the last moment: carrierBeforeRestart().
static void carrierEndWith(uint8_t how) {
  if (how == END_POWER_CYCLE && !qtAllowed()) return;
  railStop();
  if (!wifiRequestRestart()) { railNote("Not during a firmware update."); return; }
  g_endHow = how;
  railNote(how == END_SLEEP ? "Going to sleep. Touch the screen, or press a remote button twice, to wake it."
                            : "Switching everything off and on again. Back in about five seconds.");
  snapPublish();
}

// Called by the wifi tab in place of the last step of a deliberate restart.
// Returns only if there is nothing to do, or the power cycle did not happen
// (then the ordinary restart that follows is the fallback).
void carrierBeforeRestart() {
  if (!boardIsCarrier()) return;
  xpBlueNow(false);                                      // the expander keeps its lines through a restart: don't leave the LED lit
  if (g_endHow == END_RESTART) return;
  // Whatever happens next, the motor is off and the settings are kept.
  for (const uint32_t t0 = millis(); mot.moving && (uint32_t)(millis() - t0) < 1500;) delay(5);
  railHalt(false);
  drvEnable(false);
  if (g_shutterTimer) { esp_timer_stop(g_shutterTimer); shutterOffCb(nullptr); }
  if (g_prefsDirty) railSavePrefs();

  if (g_endHow == END_SLEEP) {
    if (i2cMutex && xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(600)) == pdTRUE) {
      // The sensors keep their power through the sleep (QT_OFF cannot be held
      // high: that arms the board's reset), so they are put to rest instead:
      // the laser off, the accelerometer down. The lock is kept: nothing else
      // may use the bus from here on.
      sensor.VL53L4CX_StopMeasurement();
      if (imuPresent) { imuWriteReg(LSM6DS_REG_FIFO_CTRL4, 0x00); lsm.setAccelDataRate(LSM6DS_RATE_SHUTDOWN); }
    }
    ledcDetach(g_pins.lite);                               // the backlight is dimmed by PWM: back to a plain pin, off
    pinMode(g_pins.lite, OUTPUT); digitalWrite(g_pins.lite, LOW);
    tft.sendCommand(0x28);                                 // picture off
    tft.sendCommand(0x10);                                 // the screen's controller to sleep
    delay(10);
    WiFi.disconnect(true);
    WiFi.mode(WIFI_OFF);
    sleepPinsAndGo();
  }

  // The whole board's 3.3 V off and on. Holding QT_OFF high only arms it; the
  // power goes when the line is let go, and comes back by itself within about
  // a second. If this code is still running two seconds later, the board did
  // not do it, and the caller restarts the ordinary way.
  while (g_qtLastMs && (uint32_t)(millis() - g_qtLastMs) < QT_MIN_GAP_MS) delay(10);   // not within a second of a sensor restart
  if (!busDown()) return;
  g_rtc.pendingReasonCode = DIAG_REASON_PWRCYCLE_FAIL;     // only read back if the power never went (a real power cycle wipes it)
  digitalWrite(g_pins.qtOff, HIGH);
  for (const uint32_t t0 = millis(); (uint32_t)(millis() - t0) < QT_ARM_MS;) delay(20);
  digitalWrite(g_pins.qtOff, LOW);
  delay(2000);
  Serial.println("[BOARD] the power cycle did not happen: restarting the ordinary way");
  busUp();
  xSemaphoreGive(i2cMutex);
}

// A button on the hand remote was just acted on: show the remote's menu, as the
// MJKZZ's own screen would. On the device that is the rail's screen, and only
// from the home screen (awake or asleep): any other screen is something being
// done, and is left where it is. The dashboard is told either way, and shows
// the same menu as a card.
static void railRemoteUsed() {
  registerActivity();
  if (isScreenSleep) {
    if (preSleepMode == MAIN) preSleepMode = IR_CONTROL;
    wakeScreen();
  } else if (currentMode == MAIN) {
    currentMode = IR_CONTROL;
    drawIrControlUI();
  }
  wifiNotifyRailRemote();
}

// ───────────────────────────────────────── what the buttons and menus do ────
static uint8_t menuItem() { return (uint8_t)(g_page * rail::ITEMS_PER_PAGE + g_sel); }

// A stack that is running ends here and now, unfinished.
static void stackAbort() {
  // Stopped on the way back to Start, with every picture taken, it still counts as finished.
  if (g_seq.running()) g_stackEnd = (g_seq.made >= g_seq.job.shots) ? 1 : 2;   // (made, not shot: a retake of the last picture under way still has them all)
  g_seq.abort();
  mjkzzStackActive = false;
}
// How the last stack ended (1 finished, 2 stopped), once. The shutter watcher in
// loop() asks, so that "stack done" comes from the stack itself and not from
// working it out after five seconds of silence, as it has to with the MJKZZ.
uint8_t carrierTakeStackEnd() { const uint8_t e = g_stackEnd; g_stackEnd = 0; return e; }

// Everything stops: the stack, the motor (slowing down), the shutter contact.
void railStop() {
  const bool was = g_seq.running() || mot.moving || g_homing;
  homeCancel();
  stackAbort();
  railHalt(true);
  if (g_shutterTimer) { esp_timer_stop(g_shutterTimer); shutterOffCb(nullptr); }
  mjkzzStackActive = false;
  g_faultLatched = false;
  if (was) railNote("Stopped.");
}

bool railStackRunning() { return g_seq.running(); }

bool railStartStack() {
  if (g_seq.running()) { railNote("A stack is already running."); return false; }
  if (mot.moving) { railNote("Still moving: press STOP first."); return false; }
  if (g_homing) { railNote("Finding home: press STOP first."); return false; }
  if (g_posLost) { railNote("The rail lost its place: set Start and End again."); return false; }
  for (const int32_t place : { g_job.start, g_job.end }) {
    uint8_t out;
    if (rail::travelInside(g_travel, place, out)) continue;
    if (out == rail::TRAVEL_NOT_HOMED) travelNote(out, true);
    else railNote("%s is %s: move it, then start again.", place == g_job.start ? "Start" : "End",
                  out == rail::TRAVEL_AT_GUARD ? "past the guard toward the specimen" : "behind the home stop");
    return false;
  }
  const int32_t pos = railPos();
  const char* why = railRefusal(g_job.end > g_job.start ? 1 : g_job.end < g_job.start ? -1 : 0);
  if (!why && g_job.start != pos) why = railRefusal(g_job.start > pos ? 1 : -1);
  if (why) { railNote("%s", why); return false; }
  g_faultLatched = false;
  // The Wait is fixed for the whole stack: the setting, or what the vibration monitor measured on earlier stacks.
  rail::Settings use = g_set;
  use.waitMs = g_waitInUse = rail::waitInUse(g_set, vibSuggestedWait.load());
  g_stackEnd = 0;
  // Watching the vibration needs an accelerometer. Whether its reading is
  // fresh is judged at every picture, not here: after half an hour with
  // nothing happening the accelerometer is asleep, and it takes a moment to
  // wake. registerActivity() is what wakes it, and the first Wait gives it time.
  registerActivity();
  rail::LiveWait live = g_live;
  live.waitStill = g_set.autoWait == 2 && imuPresent;
  live.retake = g_live.retake && imuPresent;
  g_vibLostNoted = false;
  g_fireUnusual = false;
  g_seq.start(g_job, use, live);
  mjkzzStackActive = true;
  if ((g_set.autoWait == 2 || g_live.retake) && !imuPresent)
    railNote("Stack started: %u shots. There is no accelerometer, so nothing waits for stillness and nothing is retaken.", (unsigned)g_job.shots);
  else if (live.waitStill)
    railNote("Stack started: %u shots. Each waits %u ms, then for the rig to be still%s.", (unsigned)g_job.shots, (unsigned)use.waitMs, live.retake ? "; a shaken picture is taken again" : "");
  else if (live.retake)
    railNote("Stack started: %u shots, about %lu s. A shaken picture is taken again.", (unsigned)g_job.shots, (unsigned long)rail::stackSeconds(g_job, use));
  else if (g_set.autoWait == 1 && use.waitMs != g_set.waitMs)
    railNote("Stack started: %u shots, about %lu s. Wait is %u ms, as measured.", (unsigned)g_job.shots, (unsigned long)rail::stackSeconds(g_job, use), (unsigned)use.waitMs);
  else
    railNote("Stack started: %u shots, about %lu s.", (unsigned)g_job.shots, (unsigned long)rail::stackSeconds(g_job, use));
  return true;
}

// The vibration monitor's quick reading (mg x 100). False if the monitor is not running.
static bool vibLevel(uint32_t& level) {
  level = vibFastRms.load(std::memory_order_relaxed);
  // The stamp is read before the clock: the other way round, a stamp written
  // between the two reads would be "in the future" and look four billion
  // milliseconds old.
  const uint32_t stamp = vibFastMs.load(std::memory_order_relaxed);
  return imuPresent && (int32_t)(millis() - stamp) < (int32_t)VIB_FAST_STALE_MS;
}
// For the shutter watcher in loop(): was the picture just fired one the
// settle statistics should leave out (it came after a wait for stillness, or
// is a second go at a shaken one)?
bool carrierPulseUnusual() { return boardIsCarrier() && g_fireUnusual; }

// Settings the motor driver has to be told about.
static bool itemIsDrivers(uint8_t it) {
  return it == rail::IT_MSTEP || it == rail::IT_POWER || it == rail::IT_IDLE || it == rail::IT_TOUT || it == rail::IT_REVERSE;
}

// One of the -100 ... +100 buttons on the selected menu item.
// "Turn the other way" changed: plus now runs the other way along the rail, so
// every number counted before it (the position, home, the guard, Start and End)
// points the wrong way. The rail has to be homed again.
static void reverseChanged(uint8_t was) {
  if (was == g_set.reverse) return;
  posUnknown();
  railNote("\"Turn the other way\" changed, so the rail's position no longer means anything%s.", g_homeEnd ? ": find home again" : "");
}
static void railNudge(int delta) {
  const uint8_t it = menuItem();
  if (g_homing) { railNote("Finding home: press STOP first."); return; }
  const uint8_t wasReverse = g_set.reverse;
  const int32_t step = g_job.stepTicks;
  if (it == rail::IT_POS) {
    // On Pos they move the rail: one step size, ten, or a long run that ends at STOP or a limit switch.
    const int mag = delta < 0 ? -delta : delta, sign = delta < 0 ? -1 : 1;
    if (mag >= 100) railMoveBy(sign * (int32_t)RAIL_RUN_PULSES * rail::grid(g_set));
    else            railMoveBy(sign * mag * step);
    return;
  }
  if (it == rail::IT_START) { g_job.start += delta * step; rail::shotsFromStep(g_job, g_set); return; }
  if (it == rail::IT_END)   { g_job.end   += delta * step; rail::shotsFromStep(g_job, g_set); return; }
  if (itemIsDrivers(it) && mot.moving) { railNote("Still moving: press STOP first."); return; }
  if (rail::adjust(g_set, g_job, it, delta)) {
    railTouched();
    if (itemIsDrivers(it) || it == rail::IT_MSTEP) tmcConfigure();
    reverseChanged(wasReverse);
  }
}

// A button, whether on the remote, the screen or the dashboard.
void railAction(uint8_t act) {
  if (act == rail::ACT_STOP) { railStop(); return; }
  if (g_seq.running()) { railNote("A stack is running: press STOP first."); return; }
  switch (act) {
    case rail::ACT_START:      railStartStack(); break;
    case rail::ACT_MINUS_100:  railNudge(-100); break;
    case rail::ACT_PLUS_100:   railNudge(+100); break;
    case rail::ACT_MINUS_10:   railNudge(-10); break;
    case rail::ACT_PLUS_10:    railNudge(+10); break;
    case rail::ACT_MINUS_1:    railNudge(-1); break;
    case rail::ACT_PLUS_1:     railNudge(+1); break;
    case rail::ACT_MENU_UP:    g_sel = (uint8_t)((g_sel + rail::ITEMS_PER_PAGE - 1) % rail::ITEMS_PER_PAGE); break;
    case rail::ACT_MENU_DOWN:  g_sel = (uint8_t)((g_sel + 1) % rail::ITEMS_PER_PAGE); break;
    case rail::ACT_GO_START:   railMoveTo(g_job.start); break;
    case rail::ACT_GO_END:     railMoveTo(g_job.end); break;
    case rail::ACT_PAGE_MAIN:  g_page = 0; g_sel = 0; break;
    case rail::ACT_PAGE_PARAM: g_page = 1; g_sel = 0; break;
    case rail::ACT_PAGE_TIME:  g_page = 2; g_sel = 0; break;
    case rail::ACT_SHOOT:      railShoot(g_set.snapMs); break;
    case rail::ACT_FOCUS:      railNote("This board has no focus line, only the shutter."); break;
    case rail::ACT_COPY_POS:
      if (menuItem() == rail::IT_START || menuItem() == rail::IT_END) {
        if (menuItem() == rail::IT_START) g_job.start = railPos(); else g_job.end = railPos();
        rail::shotsFromStep(g_job, g_set);
        g_posLost = false;
      }
      break;
    case rail::ACT_RECALL: { if (mot.moving || g_homing) { railNote("Still moving: press STOP first."); break; }
                             const rail::Job keep = g_job; const uint8_t wasReverse = g_set.reverse;
                             railLoadPrefs(); g_job.start = keep.start; g_job.end = keep.end;
                             rail::shotsFromStep(g_job, g_set); tmcConfigure(); railNote("Settings recalled.");
                             reverseChanged(wasReverse); } break;
    case rail::ACT_SAVE:       // writing the flash holds the step interrupt up, so not while the rail is moving
                               if (mot.moving) { railTouched(); railNote("The settings will be saved when the rail stops."); }
                               else { railSavePrefs(); railNote("Settings saved."); }
                               break;
    default: break;
  }
}

// The five buttons the hand-wired firmware sends by infrared, done directly.
// 0 START, 1 STOP, 2 UP, 3 DOWN, 4 CAPTURE.
void carrierIrButton(int idx) {
  if (idx == 1) { railStop(); return; }
  if (g_seq.running()) { railNote("A stack is running: press STOP first."); return; }
  if (idx == 4) { railShoot(g_set.snapMs); return; }
  if (idx == 0) railStartStack();
  else if (idx == 2) railMoveBy(+g_job.stepTicks);
  else if (idx == 3) railMoveBy(-g_job.stepTicks);
}

// ───────────────────────────────────────── commands from the dashboard ──────
// Runs on Core 1 (wifiLoop's dispatcher). val is one short word, or name:value.
void carrierCommand(const char* val) {
  char buf[64];
  strlcpy(buf, val, sizeof buf);
  char* arg = strchr(buf, ':');
  if (arg) *arg++ = 0;
  const char* a = arg ? arg : "";
  if (!strcmp(buf, "wiring")) {                          // auto, hand or carrier: for a board that was told apart wrongly
    const uint8_t w = !strcmp(a, "hand") ? 1 : !strcmp(a, "carrier") ? 2 : 0;
    Preferences p; if (p.begin("board", false)) { p.putUChar("wiring", w); p.end(); }
    railNote("Wiring setting saved; it takes effect at the next restart.");
    return;
  }
  if (!boardIsCarrier()) return;
  if (!strcmp(buf, "stop"))  { railStop(); return; }
  if (!strcmp(buf, "check")) {                           // (it flips the direction line, which on the home switch would cut the driver)
    if (g_homing) { railNote("Finding home: press STOP first."); return; }
    tmcPoll(); runChecks(true); return;
  }
  if (!strcmp(buf, "sensors"))    { sensorsPowerCycle(); return; }
  if (!strcmp(buf, "powercycle")) { carrierEndWith(END_POWER_CYCLE); return; }
  if (!strcmp(buf, "sleep"))      { carrierEndWith(END_SLEEP); return; }
  if (!strcmp(buf, "learn")) {
    const int n = atoi(a);
    irLearn = (n > 0 && n < rail::ACT_COUNT) ? (uint8_t)n : 0;
    g_irLearnUntilMs = millis() + 20000;                   // it gives up after twenty seconds, like teaching through an RM4
    if (irLearn) railNote("Press %s on the remote now.", rail::actionName(irLearn));
    return;
  }
  if (!strcmp(buf, "forget")) { const int n = atoi(a); if (n > 0 && n < rail::ACT_COUNT) { g_irCode[n] = rail::IR_NO_CODE; railTouched(); } return; }
  if (g_seq.running()) { railNote("A stack is running: press STOP first."); return; }
  if (!strcmp(buf, "start"))      railStartStack();
  else if (!strcmp(buf, "shoot")) railShoot(g_set.snapMs);
  else if (!strcmp(buf, "act"))   { const int n = atoi(a); if (n > 0 && n < rail::ACT_COUNT) railAction((uint8_t)n); }
  else if (!strcmp(buf, "sel"))   { const int n = atoi(a); if (n >= 0 && n < rail::IT_COUNT) { g_page = (uint8_t)(n / rail::ITEMS_PER_PAGE); g_sel = (uint8_t)(n % rail::ITEMS_PER_PAGE); } }
  else if (!strcmp(buf, "jog"))   railMoveBy(rail::umToTicks(g_set, atof(a)));
  else if (!strcmp(buf, "steps")) railMoveBy((int32_t)atol(a) * g_job.stepTicks);
  else if (!strcmp(buf, "run"))   railMoveBy((atoi(a) < 0 ? -1 : 1) * (int32_t)RAIL_RUN_PULSES * rail::grid(g_set));
  else if (!strcmp(buf, "goto")) {
    if (!strcmp(a, "start")) railMoveTo(g_job.start);
    else if (!strcmp(a, "end")) railMoveTo(g_job.end);
    else railMoveTo(rail::umToTicks(g_set, atof(a)));
  }
  else if (!strcmp(buf, "mark")) {                       // copy the position into Start or End
    if (!strcmp(a, "start")) g_job.start = railPos(); else if (!strcmp(a, "end")) g_job.end = railPos(); else return;
    rail::shotsFromStep(g_job, g_set);
    g_posLost = false;
  }
  else if (!strcmp(buf, "zero")) {                       // call this place 0, and carry Start and End with it
    if (mot.moving) { railNote("Still moving: press STOP first."); return; }
    if (g_travel.homed) { railNote("The rail is homed, so its position is counted from the home switch and can't be set to 0 here."); return; }
    portENTER_CRITICAL(&railMux);
    const int32_t p = mot.pos; mot.pos = 0;
    portEXIT_CRITICAL(&railMux);
    g_job.start -= p; g_job.end -= p;
  }
  else if (!strcmp(buf, "findhome")) railFindHome();
  else if (!strcmp(buf, "home")) {                       // which switch is home: A, B or none
    if (mot.moving || g_homing) { railNote("Still moving: press STOP first."); return; }
    const uint8_t was = g_homeEnd;
    g_homeEnd = (a[0] == 'A' || a[0] == 'a') ? 1 : (a[0] == 'B' || a[0] == 'b') ? 2 : 0;
    if (g_homeEnd != was) {
      // A guard is counted from its own home switch: with another switch as home it means nothing.
      const bool hadGuard = g_travel.guardSet;
      g_travel = rail::Travel();
      g_travel.awaySign = (int8_t)rail::homeAwaySign(g_homeEnd);
      g_homeNoLetGo = false;
      if (!homeSavePrefs()) railNote("That could not be saved, so it will be forgotten at the next restart.");
      else if (!g_homeEnd) railNote("No home switch is set%s.", hadGuard ? ", and the guard was cleared" : "");
      else railNote("Limit switch %c is home%s. Press Find home to use it.", homeLetter(), hadGuard ? ", and the old guard was cleared" : "");
    }
  }
  else if (!strcmp(buf, "guard")) {                      // set (here) or clear
    if (mot.moving || g_homing) { railNote("Still moving: press STOP first."); return; }
    if (!strcmp(a, "set")) {
      if (!g_travel.homed) { railNote("Find home first: the guard is counted from the home switch."); return; }
      // Not right at home: a guard there would leave the rail nowhere to go at all.
      const int32_t here = railPos(), out = g_travel.awaySign > 0 ? here - g_travel.homeStop : g_travel.homeStop - here;
      if (out < rail::umToTicks(g_set, 1000)) { railNote("That is within a millimetre of the home switch. Jog toward the specimen first, then set the guard."); return; }
      g_travel.guard = here;
      g_travel.guardSet = true;
      char at[24]; fmtUm(at, sizeof at, rail::ticksToUm(g_set, g_travel.guard));
      if (homeSavePrefs()) railNote("Guard set here, at %s. The rail won't go nearer the specimen than this.", at);
      else railNote("Guard set here, at %s, but it could not be saved: it will be gone after a restart.", at);
    } else if (!strcmp(a, "clear")) {
      g_travel.guardSet = false;
      if (homeSavePrefs()) railNote("Guard cleared.");
      else railNote("Guard cleared for now, but that could not be saved: the old guard will be back after a restart.");
    }
  }
  else if (!strcmp(buf, "save"))   railAction(rail::ACT_SAVE);
  else if (!strcmp(buf, "recall")) railAction(rail::ACT_RECALL);
  else if (!strcmp(buf, "set")) {                        // set:name=value
    char* eq = strchr(arg ? arg : buf, '=');
    if (!arg || !eq) return;
    *eq++ = 0;
    const double v = atof(eq);
    const rail::Settings was = g_set;
    if (g_homing) { railNote("Finding home: press STOP first."); return; }
    if (!strcmp(arg, "start"))       { g_job.start = rail::umToTicks(g_set, v); rail::shotsFromStep(g_job, g_set); g_posLost = false; return; }
    if (!strcmp(arg, "end"))         { g_job.end = rail::umToTicks(g_set, v); rail::shotsFromStep(g_job, g_set); g_posLost = false; return; }
    if (!strcmp(arg, "step"))        { g_job.stepTicks = rail::umToTicks(g_set, v); rail::shotsFromStep(g_job, g_set); railTouched(); return; }
    if (!strcmp(arg, "shots"))       { rail::stepFromShots(g_job, g_set, (int32_t)v); railTouched(); return; }
    if (!strcmp(arg, "autowait"))    { g_set.autoWait = v == 1 ? 1 : v == 2 ? 2 : 0; railTouched(); return; }
    // The vibration lines are in mg on the panel and mg x 100 here. They take effect at the next stack.
    if (!strcmp(arg, "retake"))      { g_live.retake = v != 0; railTouched(); return; }
    if (!strcmp(arg, "still") || !strcmp(arg, "strong") || !strcmp(arg, "maxwait")) {
      const double pos = (v > 0 && v < 100000.0) ? v : 0;            // (a negative number or a nonsense one becomes the least allowed)
      if (!strcmp(arg, "still"))       g_live.stillLevel  = (uint32_t)lround(pos * 100.0);
      else if (!strcmp(arg, "strong")) g_live.strongLevel = (uint32_t)lround(pos * 100.0);
      else                             g_live.maxExtraMs  = (uint32_t)lround(pos) * 1000u;   // whole seconds
      rail::sanitise(g_live);
      railTouched();
      return;
    }
    if (mot.moving) { railNote("Still moving: press STOP first."); return; }
    if (!strcmp(arg, "mstep"))       { if (rail::validMicrosteps((uint16_t)v)) g_set.microsteps = (uint16_t)v; }
    else if (!strcmp(arg, "run"))    g_set.runMa = (uint16_t)v;
    else if (!strcmp(arg, "idle"))   g_set.idleMa = (uint16_t)v;
    else if (!strcmp(arg, "pitch"))  g_set.pitchUm = (uint16_t)v;
    else if (!strcmp(arg, "trev"))   g_set.stepsPerRev = (uint16_t)v;
    else if (!strcmp(arg, "backlash")) g_set.backlash128 = (uint16_t)v;
    else if (!strcmp(arg, "wait"))   g_set.waitMs = (uint16_t)v;
    else if (!strcmp(arg, "hold"))   g_set.holdMs = (uint16_t)v;
    else if (!strcmp(arg, "snap"))   g_set.snapMs = (uint16_t)v;
    else if (!strcmp(arg, "tout"))   g_set.timeoutMs = (uint16_t)v;
    else if (!strcmp(arg, "speed"))  g_set.speedUmS = (uint16_t)v;
    else if (!strcmp(arg, "reverse")) g_set.reverse = v != 0;
    else if (!strcmp(arg, "return")) g_set.returnToStart = v != 0;
    else return;
    rail::sanitise(g_set);
    // Only a change of microstepping moves the grid the step size sits on. Any
    // other setting leaves the shot count alone (a count set by hand is not
    // quite what the step size alone would give).
    if (was.microsteps != g_set.microsteps) rail::shotsFromStep(g_job, g_set);
    railTouched();
    if (was.microsteps != g_set.microsteps || was.runMa != g_set.runMa || was.idleMa != g_set.idleMa ||
        was.timeoutMs != g_set.timeoutMs || was.reverse != g_set.reverse) tmcConfigure();
    reverseChanged(was.reverse);
  }
}

// ──────────────────────────────────────────── the screen on the device ──────
// Shown in place of the IR REMOTE screen: the MJKZZ's three menu pages, with
// its remote's buttons along the bottom.
static Button btnRailTab[3] = { Button(4, 40, 74, 22, "MAIN", COLOR_DARKBLUE, TFT_WHITE, 1, false),
                                Button(82, 40, 74, 22, "PARAM", COLOR_DARKBLUE, TFT_WHITE, 1, false),
                                Button(160, 40, 74, 22, "TIME", COLOR_DARKBLUE, TFT_WHITE, 1, false) };
static Button btnRailNudge[6] = { Button(3, 212, 36, 28, "-100", COLOR_DARKBLUE, TFT_WHITE, 1, false), Button(42, 212, 36, 28, "-10", COLOR_DARKBLUE, TFT_WHITE, 1, false),
                                  Button(81, 212, 36, 28, "-1", COLOR_DARKBLUE, TFT_WHITE, 1, false),   Button(123, 212, 36, 28, "+1", COLOR_DARKBLUE, TFT_WHITE, 1, false),
                                  Button(162, 212, 36, 28, "+10", COLOR_DARKBLUE, TFT_WHITE, 1, false), Button(201, 212, 36, 28, "+100", COLOR_DARKBLUE, TFT_WHITE, 1, false) };
static const int8_t RAIL_NUDGE[6] = { -100, -10, -1, 1, 10, 100 };
static Button btnRailCopy (3,   246, 55, 28, "=",     COLOR_TEAL,      TFT_WHITE, 1, true);
static Button btnRailGoS  (62,  246, 55, 28, "GO S",  COLOR_TEAL,      TFT_WHITE, 1, false);
static Button btnRailGoE  (121, 246, 55, 28, "GO E",  COLOR_TEAL,      TFT_WHITE, 1, false);
static Button btnRailShoot(180, 246, 57, 28, "SHOOT", COLOR_PURPLE,    TFT_WHITE, 1, false);
static Button btnRailStart(3,   280, 114, 36, "START", COLOR_DARKGREEN, TFT_WHITE, 1, true);
static Button btnRailStop (123, 280, 114, 36, "STOP",  COLOR_MAROON,    TFT_WHITE, 1, true);
static Button btnRailSleep(118, 2, 80, 33, "SLEEP", 0x4208, TFT_WHITE, 1, true);   // two taps: the second, on "SURE?", puts the board to sleep
static char    railRowShown[rail::ITEMS_PER_PAGE][28];
static char    railStatusShown[44];
static uint8_t railPageShown = 0xFF, railSelShown = 0xFF;

static void fmtUm(char* out, size_t n, double um) {
  if (um >= 10000 || um <= -10000) snprintf(out, n, "%.3f mm", um / 1000.0); else snprintf(out, n, "%.2f um", um);
}
static void railItemText(uint8_t it, char* out, size_t n) {
  switch (it) {
    case rail::IT_POS:      fmtUm(out, n, rail::ticksToUm(g_set, railPos())); break;
    case rail::IT_START:    fmtUm(out, n, rail::ticksToUm(g_set, g_job.start)); break;
    case rail::IT_END:      fmtUm(out, n, rail::ticksToUm(g_set, g_job.end)); break;
    case rail::IT_SHOTS:    snprintf(out, n, "%u", (unsigned)g_job.shots); break;
    case rail::IT_STEP:     snprintf(out, n, "%.3f um", rail::ticksToUm(g_set, g_job.stepTicks)); break;
    case rail::IT_DEPTH:    fmtUm(out, n, rail::ticksToUm(g_set, rail::depthTicks(g_job))); break;
    case rail::IT_MSTEP:    if (g_set.microsteps == 1) snprintf(out, n, "full"); else snprintf(out, n, "1/%u", (unsigned)g_set.microsteps); break;
    case rail::IT_POWER:    snprintf(out, n, "%u.%02u A", g_set.runMa / 1000, (g_set.runMa % 1000) / 10); break;
    case rail::IT_IDLE:     snprintf(out, n, "%u.%02u A", g_set.idleMa / 1000, (g_set.idleMa % 1000) / 10); break;
    case rail::IT_PITCH:    snprintf(out, n, "%u um", (unsigned)g_set.pitchUm); break;
    case rail::IT_TREV:     snprintf(out, n, "%u", (unsigned)g_set.stepsPerRev); break;
    case rail::IT_BACKLASH: snprintf(out, n, "%u", (unsigned)g_set.backlash128); break;
    case rail::IT_WAIT:     snprintf(out, n, "%u ms", (unsigned)g_set.waitMs); break;
    case rail::IT_HOLD:     snprintf(out, n, "%u ms", (unsigned)g_set.holdMs); break;
    case rail::IT_SNAP:     snprintf(out, n, "%u ms", (unsigned)g_set.snapMs); break;
    case rail::IT_TOUT:     snprintf(out, n, "%u ms", (unsigned)g_set.timeoutMs); break;
    case rail::IT_SPEED:    snprintf(out, n, "%u um/s", (unsigned)g_set.speedUmS); break;
    case rail::IT_REVERSE:  snprintf(out, n, g_set.reverse ? "yes" : "no"); break;
    default: out[0] = 0;
  }
}
static void railDrawRow(uint8_t row, const char* text) {
  const int y = 66 + row * 20;
  const bool sel = row == g_sel;
  tft.fillRect(2, y, 236, 19, sel ? COLOR_DARKTEAL : THEME_BG);
  setSmoothFont(1);
  tft.setTextColor(sel ? TFT_WHITE : themedText(COLOR_LIGHTGREY));
  tft.setCursor(8, y + 14);
  tft.print(rail::itemName((uint8_t)(g_page * rail::ITEMS_PER_PAGE + row)));
  int16_t x1, y1; uint16_t w, h;
  tft.getTextBounds(text, 0, 0, &x1, &y1, &w, &h);
  tft.setTextColor(sel ? TFT_WHITE : themedText(TFT_WHITE));
  tft.setCursor(232 - (int)w - x1, y + 14);
  tft.print(text);
}
static void railStatusText(char* out, size_t n) {
  static const char* const PH[] = { "", "to start", "settling", "shutter", "exposing", "moving", "returning" };
  if (g_seq.running())        snprintf(out, n, "shot %u of %u  %s", (unsigned)min<int>(g_seq.shot + 1, g_job.shots), (unsigned)g_job.shots,
                                       g_seq.waitingForStill() ? "shaking: waiting" : PH[g_seq.phase]);
  else if (g_homing)          snprintf(out, n, "finding home");
  else if (mot.moving)        snprintf(out, n, "moving");
  else if (g_faultLatched)    snprintf(out, n, "stopped by a fault: press STOP");
  else if (faultBlinks())     faultText(out, n);
  else                        snprintf(out, n, "ready  %u.%u V", (unsigned)(g_vmMv / 1000), (unsigned)((g_vmMv % 1000) / 100));
}
void railRefreshScreen(bool everything) {
  char text[28];
  for (uint8_t r = 0; r < rail::ITEMS_PER_PAGE; r++) {
    railItemText((uint8_t)(g_page * rail::ITEMS_PER_PAGE + r), text, sizeof text);
    if (everything || g_page != railPageShown || g_sel != railSelShown || strcmp(text, railRowShown[r])) {
      railDrawRow(r, text);
      strlcpy(railRowShown[r], text, sizeof railRowShown[r]);
    }
  }
  if (everything || g_page != railPageShown)
    for (uint8_t i = 0; i < 3; i++) btnRailTab[i].draw(tft, nullptr, i == g_page ? COLOR_TEAL : COLOR_DARKBLUE);
  railPageShown = g_page; railSelShown = g_sel;
  char st[44];
  railStatusText(st, sizeof st);
  if (everything || strcmp(st, railStatusShown)) {
    strlcpy(railStatusShown, st, sizeof railStatusShown);
    tft.fillRect(2, 190, 236, 18, THEME_BG);
    tft.setFont(); tft.setTextSize(1);
    tft.setTextColor(faultBlinks() || g_faultLatched ? COLOR_ORANGE : themedText(COLOR_GREENYELLOW));
    tft.setCursor(8, 196);
    tft.print(st);
  }
}
void railDrawScreen() {
  tft.fillScreen(THEME_BG);
  drawLeftBoxedText("RAIL", 5, 5, COLOR_PURPLE);
  btnIrBack.draw(tft);
  g_sleepArmedMs = 0;
  btnRailSleep.draw(tft);
  for (auto& b : btnRailNudge) b.draw(tft);
  btnRailCopy.draw(tft); btnRailGoS.draw(tft); btnRailGoE.draw(tft); btnRailShoot.draw(tft);
  btnRailStart.draw(tft); btnRailStop.draw(tft);
  railRefreshScreen(true);
}
// Returns false if the touch was the close button (the caller leaves the screen).
bool railHandleTouch(int x, int y) {
  if (btnIrBack.contains(x, y)) { g_sleepArmedMs = 0; return false; }
  if (btnRailSleep.contains(x, y)) {
    if (!g_sleepArmedMs) { g_sleepArmedMs = millis() | 1; btnRailSleep.draw(tft, "SURE?", COLOR_ORANGE, TFT_WHITE); }
    else { g_sleepArmedMs = 0; btnRailSleep.draw(tft, "BYE...", COLOR_DARKGREY, TFT_WHITE); carrierEndWith(END_SLEEP); }
    return true;
  }
  if (g_sleepArmedMs) { g_sleepArmedMs = 0; btnRailSleep.draw(tft); }
  if (btnRailStop.contains(x, y))  { railAction(rail::ACT_STOP); return true; }
  if (btnRailStart.contains(x, y)) { railAction(rail::ACT_START); return true; }
  for (uint8_t i = 0; i < 3; i++) if (btnRailTab[i].contains(x, y)) { g_page = i; g_sel = 0; return true; }
  if (y >= 66 && y < 66 + rail::ITEMS_PER_PAGE * 20) { g_sel = (uint8_t)((y - 66) / 20); return true; }
  for (uint8_t i = 0; i < 6; i++) if (btnRailNudge[i].contains(x, y)) { railAction((uint8_t)(RAIL_NUDGE[i] == -100 ? rail::ACT_MINUS_100 : RAIL_NUDGE[i] == 100 ? rail::ACT_PLUS_100 :
      RAIL_NUDGE[i] == -10 ? rail::ACT_MINUS_10 : RAIL_NUDGE[i] == 10 ? rail::ACT_PLUS_10 : RAIL_NUDGE[i] == -1 ? rail::ACT_MINUS_1 : rail::ACT_PLUS_1)); return true; }
  if (btnRailCopy.contains(x, y))  { railAction(rail::ACT_COPY_POS); return true; }
  if (btnRailGoS.contains(x, y))   { railAction(rail::ACT_GO_START); return true; }
  if (btnRailGoE.contains(x, y))   { railAction(rail::ACT_GO_END); return true; }
  if (btnRailShoot.contains(x, y)) { railAction(rail::ACT_SHOOT); return true; }
  return true;
}

// ───────────────────────────────────────────────── start-up and loop ────────
// After the sensors and the I2C lock exist, before the first screen is drawn.
void carrierSetup() {
  if (!boardIsCarrier()) return;
  for (uint8_t i = 0; i < CK_COUNT; i++) ckSet(i, CK_SKIP, "not checked yet");
  xpBegin(600);
  xpBlueNow(true);                                       // on through the checks
  railLoadPrefs();
  homeLoadPrefs();

  g_stepMask = 1u << g_pins.step;
  g_stepTimer = timerBegin(1000000);                     // counts microseconds
  if (g_stepTimer) {
    timerAttachInterrupt(g_stepTimer, &railStepIsr);
    timerAlarm(g_stepTimer, RAIL_IDLE_TICK_US, true, 0);
  }
  const esp_timer_create_args_t sh = { .callback = &shutterOffCb, .arg = nullptr, .dispatch_method = ESP_TIMER_TASK, .name = "shutter", .skip_unhandled_events = false };
  esp_timer_create(&sh, &g_shutterTimer);
  const esp_timer_create_args_t qt = { .callback = &qtLowCb, .arg = nullptr, .dispatch_method = ESP_TIMER_TASK, .name = "qt", .skip_unhandled_events = false };
  esp_timer_create(&qt, &g_qtTimer);
  attachInterrupt(digitalPinToInterrupt(g_pins.irRx), irIsr, FALLING);
  // Woken from sleep: the press that did the waking (or one made while this was
  // starting up) is not acted on. It was "wake up", not START.
  if (esp_reset_reason() == ESP_RST_DEEPSLEEP) g_irQuietUntilMs = (millis() + 1500) | 1;

  Serial1.begin(TMC_BAUD, SERIAL_8N1, g_pins.drvRx, g_pins.drvTx);
  Serial1.setRxTimeout(1);
  drv.open = true;

  readSupply();
  pdBegin();
  delay(30);
  readSupply();
  tmcPoll(); tmcPoll(); tmcPoll();                       // three tries before it is called absent
  { uint8_t v; if (pdReadReg(0x09, v)) pd.protocol = v; if (pdReadReg(0x50, v)) pd.maxMa = (uint16_t)v * 50; }
  runChecks(true);
  for (uint8_t i = 0; i < CK_COUNT; i++)
    Serial.printf("[CHECK] %-18s %s  %s\n", CK_NAME[i], g_check[i].state == CK_PASS ? "ok  " : g_check[i].state == CK_WARN ? "warn" : g_check[i].state == CK_FAIL ? "FAIL" : "-   ", g_check[i].detail);
  xpBlueNow(false);
  snapPublish();                                         // so the dashboard has something true to read from the start
}

static void snapPublish() {
  const uint32_t seq = g_snapSeq.load(std::memory_order_relaxed);
  RailSnap& s = g_snapBuf[(seq + 1) & 1];                // the copy not on show
  s.pos = railPos(); s.start = g_job.start; s.end = g_job.end; s.stepTicks = g_job.stepTicks;
  s.shots = g_job.shots; s.shot = g_seq.shot; s.phase = (uint8_t)g_seq.phase; s.page = g_page; s.sel = g_sel; s.learn = irLearn;
  s.moving = mot.moving; s.limA = limitPressed(g_pins.limitA); s.limB = limitPressed(g_pins.limitB);
  s.posLost = g_posLost; s.fault = g_faultLatched; s.shutter = g_shutterHigh;
  s.vmMv = g_vmMv; s.drvStatus = drv.status; s.drvGstat = drv.gstat; s.irCount = irSeqSeen; s.heldUp = mot.heldUp;
  s.pdAddr = pd.addr; s.pdProtocol = pd.protocol; s.pdAsked = pd.askedVolts; s.pdMaxMa = pd.maxMa;
  s.irAddr = irAddress; s.irLast = irCommand; s.runMaInUse = drv.runMaInUse;
  s.waitMeasured = (uint16_t)min<uint32_t>(65535, vibSuggestedWait.load());
  s.waitInUse = g_seq.running() ? g_waitInUse : rail::waitInUse(g_set, s.waitMeasured);
  s.drvAnswering = drv.answering; s.drvOutputsOn = drv.outputsOn; s.drvEnableAsked = drv.enableAsked;
  s.vibOk = vibLevel(s.vibNow); s.waitStill = g_seq.waitingForStill(); s.heldMs = g_seq.heldForMs(millis());
  s.retaken = g_seq.retaken; s.forced = g_seq.forced; s.live = g_live; s.vibRest = g_rest.value();
  s.homeEnd = g_homeEnd; s.homing = g_homing; s.homed = g_travel.homed; s.guardSet = g_travel.guardSet; s.guard = g_travel.guard;
  s.set = g_set;
  memcpy(s.ir, g_irCode, sizeof s.ir);
  for (uint8_t i = 0; i < CK_COUNT; i++) { s.ckState[i] = g_check[i].state; memcpy(s.ckDetail[i], g_check[i].detail, sizeof s.ckDetail[i]); }
  memcpy(s.note, g_note, sizeof s.note);
  g_snapSeq.store(seq + 1, std::memory_order_release);
}

// Once round loop().
void carrierLoop() {
  if (!boardIsCarrier()) return;
  const uint32_t now = millis();

  // The remote.
  if (g_irQuietUntilMs && (int32_t)(now - g_irQuietUntilMs) >= 0) g_irQuietUntilMs = 0;
  const uint32_t seq = irSeq;
  if (seq != irSeqSeen) {
    irSeqSeen = seq;
    const uint8_t cmd = irCommand;
    const uint16_t addr = irAddress;
    if (g_irQuietUntilMs) {
      blueWink(1);                                       // seen, and deliberately not acted on
    } else if ((uint32_t)(now - irLastMs) > 150) {       // one press, however long the button is held
      if (irLearn && irLearn != rail::ACT_STOP && addr == g_irAddr && cmd == g_irCode[rail::ACT_STOP]) {
        // STOP is always STOP. Pressed while another button is being taught,
        // it calls the teaching off and stops the rail; it is not swallowed.
        irLearn = 0;
        blueWink(1);
        railAction(rail::ACT_STOP);
        railNote("Stopped. Teaching was called off.");
      } else if (irLearn) {
        for (uint8_t a = 1; a < rail::ACT_COUNT; a++) if (g_irCode[a] == cmd) g_irCode[a] = rail::IR_NO_CODE;   // a code means one thing
        g_irCode[irLearn] = cmd;
        g_irAddr = addr;                                 // the remote being taught is the one that is listened to
        railNote("The %s button is code 0x%02X.", rail::actionName(irLearn), cmd);
        irLearn = 0;
        railTouched();
        blueWink(1);
      } else if (addr != g_irAddr) {
        // Some other remote in the room (a television's, a lamp's): the same
        // code from it must not move the rail or fire the camera.
        blueWink(2);
        railNote("Ignored a code from a different remote (address 0x%02X).", (unsigned)(addr & 0xFF));
      } else {
        const uint8_t act = irActionFor(cmd);
        blueWink(act ? 1 : 2);
        if (act) { railAction(act); railRemoteUsed(); }
        else railNote("The remote sent 0x%02X, which isn't set to anything yet.", cmd);
      }
    }
    irLastMs = now;
  }
  if (irLearn && (int32_t)(now - g_irLearnUntilMs) >= 0) {
    railNote("No button was pressed, so teaching %s was called off.", rail::actionName(irLearn));
    irLearn = 0;
  }

  // Finding home: the home switch is where that run is meant to end, so it is not a fault.
  if (g_homing == HOME_SEEK && mot.stopCause == (g_homeEnd == 1 ? STOP_LIMIT_A : STOP_LIMIT_B)) {
    mot.stopCause = STOP_NONE;
    homePause(now);
  }
  // A move the interrupt stopped at a limit switch.
  if (mot.stopCause) {
    const uint8_t c = mot.stopCause;
    mot.stopCause = STOP_NONE;
    const bool wasStack = g_seq.running(), wasHoming = g_homing != HOME_IDLE;
    stackAbort();
    homeCancel();
    posUnknown();                                        // the driver was switched off there, or shut itself off: the motor let go
    g_faultLatched = true;
    if (wasHoming && c != STOP_DRIVER) {
      railNote("Finding home stopped: the rail met limit switch %s, at the other end from the one set as home. Either the wrong switch is set as home, or \"Turn the other way\" is set wrong.", c == STOP_LIMIT_A ? "A" : "B");
    } else if (c == STOP_DRIVER) {
      tmcPoll();                                         // what it says is wrong, for the checks and the message
      const char* why = drvFaultText();
      drvEnable(false);                                  // which also lets its fault line down
      railNote("Stopped%s: the motor driver shut itself off (%s). Set Start and End again.", wasStack ? " during a stack" : "", why);
    } else
    railNote("Stopped at limit switch %s%s. Move off it the other way, then set Start and End again.", c == STOP_LIMIT_A ? "A" : "B", wasStack ? " during a stack" : "");
  }

  homeService(now);

  // The stack.
  if (g_seq.running()) {
    uint32_t level = 0;
    const bool heard = vibLevel(level);
    if (!heard) {
      // The reading has stopped (the accelerometer went quiet, or is waking).
      // Carry on as if all were still, so that the stack cannot hang, and say so once.
      level = 0;
      if ((g_seq.live.waitStill || g_seq.live.retake) && !g_vibLostNoted && g_seq.phase == rail::PH_SNAP) {
        g_vibLostNoted = true;
        railNote("The vibration reading has stopped, so from picture %u this stack is not waiting for stillness or retaking.", (unsigned)(g_seq.shot + 1));
      }
    }
    // The "still" line this picture goes by: the setting, or a quarter over what the rig reads at rest.
    g_seq.live.stillLevel = rail::stillLineInUse(g_live.stillLevel, g_rest.value());
    const rail::Want w = g_seq.poll(now, mot.moving, level);
    if (w.kind == rail::Want::FIRE) g_fireUnusual = g_seq.lastHeldMs > g_seq.live.quietMs || g_seq.retaking();
    if (w.kind == rail::Want::MOVE_TO) {
      if (!railMoveTo(w.ticks)) { stackAbort(); g_faultLatched = true; }
    } else if (w.kind == rail::Want::FIRE) {
      railShoot(w.ms);
    } else if (w.kind == rail::Want::FINISHED) {
      mjkzzStackActive = false;
      g_stackEnd = 1;
      char more[112] = "";
      if (g_seq.retaken || g_seq.forced || g_seq.extraMs >= 1000) {
        int at = 0;
        if (g_seq.retaken) at += snprintf(more + at, sizeof more - at, " %u taken again after a shake.", (unsigned)g_seq.retaken);
        if (g_seq.forced)  at += snprintf(more + at, sizeof more - at, " %u taken while still shaking.", (unsigned)g_seq.forced);
        if (g_seq.extraMs >= 1000 && at < (int)sizeof more) snprintf(more + at, sizeof more - at, " %lu s spent waiting for stillness.", (unsigned long)(g_seq.extraMs / 1000));
      }
      railNote("Stack finished: %u shots.%s", (unsigned)g_seq.shot, more);
    }
  }

  static uint32_t fastMs = 0, slowMs = 0, screenMs = 0;
  if ((uint32_t)(now - fastMs) >= 100) {
    fastMs = now;
    { uint32_t lv; if (vibLevel(lv)) g_rest.feed(now, lv); }   // the rest level, for the "still" line
    readSupply();
    pdService(now);
    snapPublish();
  }
  if ((uint32_t)(now - slowMs) >= 500) {
    slowMs = now;
    tmcPoll();
    // The motor supply gone, a driver fault, the driver restarted, or the driver
    // silent: in each the motor has let go or is no longer doing what the step
    // pulses say (a restarted driver has lost its direction bit, its
    // microstepping and its current). Moving or not, everything stops here, the
    // enable line is dropped so that the driver comes back off, and the rail's
    // place is withdrawn: it has to be homed again, and Start and End set again.
    const bool lowSupply = g_vmMv < VM_MIN_MV, restarted = drv.restartSeen;
    if (drv.enableAsked && (lowSupply || restarted || !drv.answering || drvFaulted())) {
      const bool wasStack = g_seq.running(), wasBusy = wasStack || mot.moving || g_homing != HOME_IDLE;
      char why[64];
      if (lowSupply)           snprintf(why, sizeof why, "The motor supply fell to %u.%u V", (unsigned)(g_vmMv / 1000), (unsigned)((g_vmMv % 1000) / 100));
      else if (restarted)      snprintf(why, sizeof why, "The motor driver restarted (its supply dipped)");
      else if (!drv.answering) snprintf(why, sizeof why, "The motor driver stopped answering");
      else                     snprintf(why, sizeof why, "The motor driver reports a fault (%s)", drvFaultText());
      railHalt(false);
      stackAbort();
      homeCancel();
      drvEnable(false);
      posUnknown();
      if (wasBusy) g_faultLatched = true;
      railNote("%s, so the motor was switched off%s. Set Start and End again.", why, wasStack ? " and the stack stopped" : wasBusy ? " and the move stopped" : "");
    }
    drv.restartSeen = false;
    runChecks(false);
  }
  ledService(now);
  xpService(now);

  // Settings changed a moment ago are written once things are still (a flash write holds the step interrupt up).
  if (g_prefsDirty && !mot.moving && !g_seq.running() && (uint32_t)(now - g_prefsEditMs) > 1500) railSavePrefs();

  if (currentMode == IR_CONTROL && (uint32_t)(now - screenMs) >= 150) {
    screenMs = now;
    if (g_sleepArmedMs && (uint32_t)(now - g_sleepArmedMs) > 3000) { g_sleepArmedMs = 0; btnRailSleep.draw(tft); }   // "SURE?" times out
    railRefreshScreen(false);
  }
}

// ─────────────────────────────────────── for the dashboard (GET /rail) ──────
// Runs on the AsyncTCP task: reads only the copy loop() made.
void carrierJson(String& out) {
  static RailSnap s;                                     // one request at a time builds this (the web server's one task)
  for (int tries = 0; tries < 5; tries++) {
    const uint32_t before = g_snapSeq.load(std::memory_order_acquire);
    memcpy(&s, &g_snapBuf[before & 1], sizeof s);
    if (g_snapSeq.load(std::memory_order_acquire) == before) break;
  }
  JsonDocument doc;
  doc["board"]   = featherName(g_board.feather);
  doc["carrier"] = boardIsCarrier() ? 1 : 0;
  doc["wiringSetting"] = g_board.wiringSetting;
  doc["flashMB"] = g_board.flashBytes / (1024u * 1024u);
  doc["psramMB"] = g_board.psramBytes / (1024u * 1024u);
  if (boardIsCarrier() && s.set.microsteps) {            // (0 = asked before the first copy was made: there is nothing to show yet)
    const double k = rail::umPerTick(s.set);
    doc["pos"] = s.pos * k;  doc["start"] = s.start * k;  doc["end"] = s.end * k;
    doc["step"] = s.stepTicks * k;
    doc["pulse"] = rail::grid(s.set) * k;                // the smallest move at this microstepping
    rail::Job j; j.start = s.start; j.end = s.end; j.stepTicks = s.stepTicks; j.shots = s.shots;
    doc["stepActual"] = rail::actualStepTicks(j) * k;
    doc["depth"] = rail::depthTicks(j) * k;
    doc["shots"] = s.shots;  doc["shot"] = s.shot;  doc["phase"] = s.phase;
    { rail::Settings use = s.set; use.waitMs = s.waitInUse; doc["seconds"] = rail::stackSeconds(j, use); }
    doc["waitInUse"] = s.waitInUse;  doc["waitMeasured"] = s.waitMeasured;
    doc["moving"] = s.moving;  doc["limA"] = s.limA;  doc["limB"] = s.limB;
    doc["posLost"] = s.posLost;  doc["fault"] = s.fault;  doc["shutter"] = s.shutter;
    doc["vm"] = s.vmMv / 1000.0;  doc["heldUp"] = s.heldUp;
    doc["page"] = s.page;  doc["sel"] = s.sel;  doc["note"] = s.note;
    JsonObject vb = doc["vib"].to<JsonObject>();
    vb["ok"] = s.vibOk;  vb["now"] = s.vibNow / 100.0;  vb["waiting"] = s.waitStill;  vb["held"] = s.heldMs / 1000.0;
    vb["retaken"] = s.retaken;  vb["forced"] = s.forced;
    vb["retake"] = s.live.retake;  vb["still"] = s.live.stillLevel / 100.0;  vb["strong"] = s.live.strongLevel / 100.0;
    vb["maxwait"] = s.live.maxExtraMs / 1000;
    if (s.vibRest != rail::RestLevel::NONE) vb["rest"] = s.vibRest / 100.0;
    vb["stillUse"] = rail::stillLineInUse(s.live.stillLevel, s.vibRest) / 100.0;
    JsonObject hm = doc["home"].to<JsonObject>();
    hm["end"] = s.homeEnd;  hm["homed"] = s.homed;  hm["busy"] = s.homing != 0;  hm["guardOn"] = s.guardSet;  hm["guard"] = s.guard * k;
    JsonObject p = doc["pd"].to<JsonObject>();
    p["found"] = s.pdAddr != 0;  p["protocol"] = s.pdProtocol;  p["asked"] = s.pdAsked;  p["maxMa"] = s.pdMaxMa;
    JsonObject d = doc["drv"].to<JsonObject>();
    d["answering"] = s.drvAnswering;  d["on"] = s.drvOutputsOn;  d["asked"] = s.drvEnableAsked;
    d["status"] = s.drvStatus;  d["gstat"] = s.drvGstat;  d["runMa"] = s.runMaInUse;
    JsonObject st = doc["set"].to<JsonObject>();
    st["mstep"] = s.set.microsteps;  st["run"] = s.set.runMa;  st["idle"] = s.set.idleMa;  st["pitch"] = s.set.pitchUm;
    st["trev"] = s.set.stepsPerRev;  st["backlash"] = s.set.backlash128;  st["wait"] = s.set.waitMs;  st["hold"] = s.set.holdMs;
    st["snap"] = s.set.snapMs;  st["tout"] = s.set.timeoutMs;  st["speed"] = s.set.speedUmS;  st["reverse"] = s.set.reverse;
    st["return"] = s.set.returnToStart;  st["autowait"] = s.set.autoWait;
    JsonObject ir = doc["ir"].to<JsonObject>();
    ir["count"] = s.irCount;  ir["last"] = s.irLast;  ir["addr"] = s.irAddr;  ir["learn"] = s.learn;
    JsonArray codes = ir["codes"].to<JsonArray>();
    for (uint8_t a = 1; a < rail::ACT_COUNT; a++) {
      JsonObject c = codes.add<JsonObject>();
      c["a"] = a;  c["n"] = rail::actionName(a);
      if (s.ir[a] != rail::IR_NO_CODE) c["c"] = s.ir[a];
    }
    JsonArray ck = doc["checks"].to<JsonArray>();
    for (uint8_t i = 0; i < CK_COUNT; i++) {
      JsonObject c = ck.add<JsonObject>();
      c["n"] = CK_NAME[i];  c["s"] = s.ckState[i];  c["d"] = s.ckDetail[i];
    }
    doc["red"] = faultBlinksFor(s.ckState, s.fault);       // what the red LED is showing
  }
  serializeJson(doc, out);
}
