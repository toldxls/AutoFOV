// carrier_core.h — the all-in-one board's arithmetic, with no hardware in it.
//
// Everything here is plain C++ that also compiles on a computer, so the parts
// that are easy to get subtly wrong (the speed ramp, where each shot of a stack
// goes, the stack's sequence, how the shot count and step size follow each
// other) are tested without a rail: tools/test_carrier_core.sh.
//
// The hardware side (pins, the motor driver's serial line, the step interrupt,
// the infrared receiver, the LEDs) is in AutoFOV_V12_carrier.ino.
#pragma once
#include <stdint.h>

// ───────────────────────────────────────────────────────────── the board ─────
// Which Feather is plugged in, and how it is wired. Worked out once at start-up
// (boardDetect) and never changed afterwards.
enum FeatherKind : uint8_t {
  FEATHER_ADAFRUIT_S3 = 0,   // Adafruit ESP32-S3 Feather (4 MB flash, 2 MB PSRAM): today's instrument
  FEATHER_UM_S3D      = 1,   // Unexpected Maker FeatherS3[D] (16 MB flash, 8 MB PSRAM)
  FEATHER_UNKNOWN     = 2,   // an ESP32-S3 with some other memory: treated as the Adafruit one
};
enum WiringKind : uint8_t {
  WIRING_HAND    = 0,        // the hand-wired instrument: watches the MJKZZ controller and talks to it by infrared
  WIRING_CARRIER = 1,        // the all-in-one board: drives the rail and the camera itself
};

// One GPIO number for each job; -1 where the job does not exist on this wiring.
struct BoardPins {
  // both wirings
  int8_t sda, scl, sck, mosi, miso;
  int8_t tftCs, tftDc, tftRst, lite, touchInt;
  // the hand-wired instrument only
  int8_t trigLed, camTrig, irLed;
  // the all-in-one board only
  int8_t step, dir, drvEn, drvRx, drvTx;
  int8_t shutter, limitA, limitB, vmSense;
  int8_t drvDiag, ledRed, irRx, qtOff;   // drvDiag: the motor driver's fault and stall line (the blue LED is on the expander)
  // on the Feather itself
  int8_t featherLed;         // its colour LED's data pin
  int8_t featherLedPower;    // the pin that powers that LED (high = on)
  int8_t antennaSelect;      // FeatherS3[D]: low = the on-board antenna
};

// What start-up found.
struct BoardInfo {
  FeatherKind feather;
  WiringKind  wiring;
  uint32_t    flashBytes, psramBytes;   // what the Feather was told apart by
  uint8_t     wiringSetting;            // 0 = work it out, 1 = hand-wired, 2 = all-in-one board (kept in NVS "board")
  bool        bootHeld;                 // the BOOT button was down at start-up (read before its pin is used for anything else)
  bool        chargerSeen, driverSeen;  // the charger chip / the motor driver answered while working out the wiring
};

inline const char* featherName(uint8_t f) {
  return f == FEATHER_UM_S3D ? "FeatherS3[D]" : f == FEATHER_ADAFRUIT_S3 ? "Adafruit ESP32-S3 Feather" : "unrecognised ESP32-S3 board";
}

namespace rail {

// ─────────────────────────────────────────────────────────────── units ───────
// Position is kept in "ticks": 1/256 of a full motor step, the finest the driver
// can divide one. A step pulse at 1/16 microstepping moves 16 ticks. Keeping the
// position in ticks means it stays true when the microstepping is changed.
constexpr int32_t TICKS_PER_FULL_STEP = 256;

// What the MJKZZ keeps in its PARAM and TIME menus, plus two things it has no
// setting for (top speed, and which way the motor turns).
struct Settings {
  uint16_t microsteps;     // 1, 2, 4 ... 256 (the MJKZZ stops at 128)
  uint16_t runMa;          // motor current while moving, mA RMS
  uint16_t idleMa;         // and while standing still
  uint16_t pitchUm;        // how far the screw moves the carriage in one turn
  uint16_t stepsPerRev;    // the motor's full steps per turn (400 for a 0.9 degree motor)
  uint16_t backlash128;    // slack taken up on every change of direction, in 1/128 steps as the MJKZZ counts it
  uint16_t waitMs;         // after a move, before the shot: lets everything settle
  uint16_t snapMs;         // how long the shutter contact is held closed
  uint16_t holdMs;         // after the contact opens, before the next move: the exposure
  uint16_t timeoutMs;      // standing still this long, the motor drops to its idle current
  uint16_t speedUmS;       // top speed of a long move
  uint8_t  reverse;        // 1 turns the motor the other way (so that "forward" runs toward limit switch A)
  uint8_t  returnToStart;  // 1 = go back to Start when a stack ends
  uint8_t  autoWait;       // where Wait comes from: 0 the number, 1 the settle time the vibration monitor measured on earlier
                           // stacks (when it has one), 2 the number and then for as long as it takes the rig to be still
};

inline Settings defaults() {
  Settings s{};
  s.microsteps = 16;   s.runMa = 880;     s.idleMa = 300;
  s.pitchUm = 1000;    s.stepsPerRev = 400; s.backlash128 = 0;
  s.waitMs = 1500;     s.snapMs = 300;    s.holdMs = 500;  s.timeoutMs = 5000;
  s.speedUmS = 2000;   s.reverse = 0;     s.returnToStart = 1;  s.autoWait = 0;
  return s;
}

// What the board can do, whatever is asked for.
// 1.35 A RMS (1.9 A peak) is the sense resistors' full scale, and about what the driver chip can hold without
// overheating (its datasheet: 1.4 A RMS for continuous running). The MJKZZ's 1.25 A, a peak figure, is 880 mA here.
constexpr uint16_t RUN_MA_MIN = 125, RUN_MA_MAX = 1350, MA_NOTCH = 50;
constexpr uint16_t TIMEOUT_MS_MAX = 5500;                                // the driver's own stand-still timer stops there
constexpr uint32_t STEP_RATE_MAX = 40000;                                // step pulses a second the interrupt is allowed
constexpr uint16_t SHOTS_MAX = 9999;
// The shortest shutter pulse. The firmware's own shutter watcher only counts a
// pulse it has seen held for 15 ms, looking once each time round loop(), so a
// pulse much shorter than this could go uncounted. Cameras want about this much anyway.
constexpr uint16_t SNAP_MS_MIN = 50;
constexpr uint16_t AUTO_WAIT_MIN_MS = 200, AUTO_WAIT_MAX_MS = 10000;     // what a measured settle time is held between
// The motor current a weak supply is held to. A 9 V charger has to give more
// current for the same motor power than the board's input fuse carries for
// long, so the run current comes down with the voltage: all of it from 12 V
// up, no more than 600 mA at 9 V, and evenly between.
constexpr uint32_t SUPPLY_FULL_MV = 12000, SUPPLY_WEAK_MV = 9000;
constexpr uint16_t SUPPLY_WEAK_RUN_MA = 600;

inline bool validMicrosteps(uint16_t m) { return m >= 1 && m <= 256 && (m & (m - 1)) == 0; }

template <typename T> inline T clampTo(T v, T lo, T hi) { return v < lo ? lo : (v > hi ? hi : v); }

// Pulls every setting into the range the board can do. Returns true if anything was changed.
inline bool sanitise(Settings& s) {
  Settings o = s;
  if (!validMicrosteps(s.microsteps)) s.microsteps = 16;
  s.runMa       = clampTo<uint16_t>(s.runMa, RUN_MA_MIN, RUN_MA_MAX);
  s.idleMa      = clampTo<uint16_t>(s.idleMa, 0, s.runMa);
  s.pitchUm     = clampTo<uint16_t>(s.pitchUm, 100, 20000);
  s.stepsPerRev = clampTo<uint16_t>(s.stepsPerRev, 20, 1000);
  s.backlash128 = clampTo<uint16_t>(s.backlash128, 0, 20000);
  s.waitMs      = clampTo<uint16_t>(s.waitMs, 0, 60000);
  s.snapMs      = clampTo<uint16_t>(s.snapMs, SNAP_MS_MIN, 5000);
  s.holdMs      = clampTo<uint16_t>(s.holdMs, 0, 60000);
  s.timeoutMs   = clampTo<uint16_t>(s.timeoutMs, 100, TIMEOUT_MS_MAX);
  s.speedUmS    = clampTo<uint16_t>(s.speedUmS, 50, 10000);
  s.reverse = s.reverse ? 1 : 0;  s.returnToStart = s.returnToStart ? 1 : 0;  s.autoWait = s.autoWait > 2 ? 0 : s.autoWait;
  return o.microsteps != s.microsteps || o.runMa != s.runMa || o.idleMa != s.idleMa || o.pitchUm != s.pitchUm ||
         o.stepsPerRev != s.stepsPerRev || o.backlash128 != s.backlash128 || o.waitMs != s.waitMs ||
         o.snapMs != s.snapMs || o.holdMs != s.holdMs || o.timeoutMs != s.timeoutMs || o.speedUmS != s.speedUmS ||
         o.reverse != s.reverse || o.returnToStart != s.returnToStart || o.autoWait != s.autoWait;
}

// The Wait a stack really uses. measuredMs is the settle time the vibration
// monitor worked out from earlier stacks (0 = it has none yet).
inline uint16_t waitInUse(const Settings& s, uint32_t measuredMs) {
  if (s.autoWait != 1 || measuredMs == 0) return s.waitMs;
  return (uint16_t)clampTo<uint32_t>(measuredMs, AUTO_WAIT_MIN_MS, AUTO_WAIT_MAX_MS);
}

// The run current allowed on this supply, in whole 50 mA notches. supplyMv 0 = not measured yet.
inline uint16_t runMaOnSupply(uint16_t askedMa, uint32_t supplyMv) {
  if (supplyMv == 0 || supplyMv >= SUPPLY_FULL_MV) return askedMa;
  uint32_t cap = SUPPLY_WEAK_RUN_MA;
  if (supplyMv > SUPPLY_WEAK_MV)
    cap += (supplyMv - SUPPLY_WEAK_MV) * (uint32_t)(RUN_MA_MAX - SUPPLY_WEAK_RUN_MA) / (SUPPLY_FULL_MV - SUPPLY_WEAK_MV);
  cap -= cap % MA_NOTCH;
  return askedMa < cap ? askedMa : (uint16_t)cap;
}

// Ticks moved by one step pulse: the grid every position sits on.
inline int32_t grid(const Settings& s) { return TICKS_PER_FULL_STEP / s.microsteps; }
inline double umPerTick(const Settings& s) { return (double)s.pitchUm / ((double)s.stepsPerRev * TICKS_PER_FULL_STEP); }
inline double ticksToUm(const Settings& s, int32_t ticks) { return ticks * umPerTick(s); }
inline double stepsPerUm(const Settings& s) { return (double)s.stepsPerRev * s.microsteps / (double)s.pitchUm; }

// The nearest whole number of step pulses, as ticks.
inline int32_t snapToGrid(const Settings& s, double ticks) {
  const int32_t g = grid(s);
  const double n = ticks / g;
  return (int32_t)(n >= 0 ? n + 0.5 : n - 0.5) * g;
}
inline int32_t umToTicks(const Settings& s, double um) { return snapToGrid(s, um / umPerTick(s)); }

// The motor driver's 5-bit current setting for a current in mA RMS.
// fullScaleMa is what setting 31 gives with the sense resistors fitted.
inline uint8_t currentSetting(uint16_t ma, uint16_t fullScaleMa) {
  int32_t cs = ((int32_t)ma * 32 + fullScaleMa / 2) / fullScaleMa - 1;
  return (uint8_t)clampTo<int32_t>(cs, 0, 31);
}

// The driver's code for a microstep count (256 -> 0, 128 -> 1 ... full step -> 8).
inline uint8_t mresFor(uint16_t microsteps) {
  uint8_t code = 8;
  for (uint16_t m = microsteps; m > 1; m >>= 1) code--;
  return code;
}

// ──────────────────────────────────────────────────────────── the ramp ───────
// A move speeds up at a steady rate, runs at top speed, and slows at the same
// rate, so the motor is never asked to jump to a speed it cannot reach. Whole
// numbers only, because it is worked out inside the step interrupt.
inline uint32_t isqrt32(uint32_t v) {
  uint32_t r = 0, bit = 1u << 30;
  while (bit > v) bit >>= 2;
  while (bit) {
    if (v >= r + bit) { v -= r + bit; r = (r >> 1) + bit; } else r >>= 1;
    bit >>= 2;
  }
  return r;
}

struct Ramp {
  uint32_t total = 0, done = 0;       // step pulses in this move, and made so far
  uint32_t vMin = 1, vMax = 1;        // steps a second: the speed it starts and stops at, and the top speed
  uint32_t accel = 1;                 // steps a second, every second
  uint32_t nRamp = 0;                 // pulses it takes to get from vMin to vMax

  void begin(uint32_t steps, uint32_t vmin, uint32_t vmax, uint32_t a) {
    if (vmax > 65535) vmax = 65535;   // keeps every sum below inside 32 bits
    if (vmax < 1) vmax = 1;
    if (vmin < 1) vmin = 1;
    if (vmin > vmax) vmin = vmax;
    if (a < 1) a = 1;
    total = steps; done = 0; vMin = vmin; vMax = vmax; accel = a;
    nRamp = (vmax * vmax - vmin * vmin) / (2 * a);
  }
  bool finished() const { return done >= total; }
  // The speed for the pulse about to be made: set by whichever is nearer, the start or the end.
  uint32_t speed() const {
    if (done >= total) return vMin;
    uint32_t k = done, left = total - 1 - done;
    if (left < k) k = left;
    if (k >= nRamp) return vMax;
    uint32_t v = isqrt32(vMin * vMin + 2 * accel * k);
    return v > vMax ? vMax : (v < vMin ? vMin : v);
  }
  uint32_t intervalUs() const { return 1000000u / speed(); }
  // STOP while moving: cut the move short so that it ends by slowing from the present speed.
  void slowToStop() {
    if (done >= total) return;
    const uint32_t v = speed();
    const uint32_t need = (v * v - vMin * vMin) / (2 * accel) + 1;
    if (total - done > need) total = done + need;
  }
  // The interrupt was held up (the chip was writing its flash): the motor has stopped, so start
  // the rest of the move from rest instead of jumping back to speed.
  void restartFromRest() { total -= done; done = 0; }
};

// ──────────────────────────────────────────────────────── backlash ───────────
// A screw has slack: after a change of direction the motor turns a little
// before the carriage follows. "at" is where the screw sits in that slack, in
// ticks: 0 when it bears on the carriage for a move toward smaller positions,
// "full" when it bears for a move toward larger ones. Keeping the place, and
// not just the last direction, means a move that was stopped part-way through
// taking up the slack still owes the rest.
struct Lash {
  int32_t at = 0;
  bool    known = false;      // false until the first move, and again after the motor has let go

  // Ticks of slack to take up before a move this way (dir +1 or -1) carries the carriage.
  int32_t owed(int dir, int32_t full) {
    if (full < 0) full = 0;
    if (!known) { known = true; at = dir > 0 ? full : 0; }   // the first move is taken to be bearing already
    at = clampTo<int32_t>(at, 0, full);                      // (the backlash setting may have been made smaller)
    return dir > 0 ? full - at : at;
  }
  // The move is over: this many ticks of slack were really taken up.
  void took(int dir, int32_t ticks, int32_t full) {
    if (full < 0) full = 0;
    at = clampTo<int32_t>(at + (dir > 0 ? ticks : -ticks), 0, full);
  }
};

// ──────────────────────────────────────────────── where the rail may go ──────
// Once the rail has found its home switch (the one at the end away from the
// specimen), position is counted from the place that switch lets go, and two
// ends are known: home itself, and, if one has been set, a guard toward the
// specimen that the rail must not pass. Until it has been homed this session
// the rail's place is only "wherever it stood when the power came on", as on
// the MJKZZ, and a guard cannot be kept.
struct Travel {
  bool    homed = false;
  int8_t  awaySign = 1;      // the direction away from home, toward the specimen: +1 or -1
  int32_t homeStop = 0;      // as near home as a move may end: a little short of the switch
  bool    guardSet = false;
  int32_t guard = 0;         // as near the specimen as a move may end
};
enum : uint8_t { TRAVEL_FREE = 0, TRAVEL_AT_HOME = 1, TRAVEL_AT_GUARD = 2, TRAVEL_NOT_HOMED = 3 };

// Which way things point for a home switch (1 = switch A, at the plus end;
// 2 = switch B). Here, and not in the firmware's own file, so that the tests
// can hold them against each other.
inline int  homeSeekSign(uint8_t homeEnd) { return homeEnd == 1 ? +1 : -1; }    // toward the home switch
inline int  homeAwaySign(uint8_t homeEnd) { return -homeSeekSign(homeEnd); }    // away from it, toward the specimen
inline bool dirLineHigh(int dir)          { return dir > 0; }                   // the board's interlock takes DIR high to mean "toward switch A"
// The limits for a rail homed on this switch: stopTicks is how far short of the switch a move must end.
inline Travel travelHomedOn(uint8_t homeEnd, int32_t stopTicks, bool guardSet, int32_t guard) {
  Travel t;
  t.homed = true;
  t.awaySign = (int8_t)homeAwaySign(homeEnd);
  t.homeStop = t.awaySign * (stopTicks < 0 ? -stopTicks : stopTicks);
  t.guardSet = guardSet;
  t.guard = guard;
  return t;
}

// How much of a move of `ticks` from `pos` is allowed: all of it, part of it,
// or none (0). why says what cut it short.
inline int32_t travelAllowed(const Travel& t, int32_t pos, int32_t ticks, uint8_t& why) {
  why = TRAVEL_FREE;
  if (ticks == 0) return 0;
  const bool towardSpecimen = (ticks > 0) == (t.awaySign > 0);
  if (!t.homed) {
    // A guard that cannot be kept is not ignored: nothing moves toward the specimen until the rail is homed.
    if (t.guardSet && towardSpecimen) { why = TRAVEL_NOT_HOMED; return 0; }
    return ticks;
  }
  if (towardSpecimen && !t.guardSet) return ticks;
  const int64_t limit = towardSpecimen ? t.guard : t.homeStop;
  const uint8_t cause = towardSpecimen ? TRAVEL_AT_GUARD : TRAVEL_AT_HOME;
  const int64_t room = ticks > 0 ? limit - (int64_t)pos : (int64_t)pos - limit;   // how far it may still go this way
  if (room <= 0) { why = cause; return 0; }
  const int64_t want = ticks > 0 ? (int64_t)ticks : -(int64_t)ticks;
  if (want <= room) return ticks;
  why = cause;
  return (int32_t)(ticks > 0 ? room : -room);
}

// Is this a place a stack may use? why says which end it is beyond.
inline bool travelInside(const Travel& t, int32_t p, uint8_t& why) {
  why = TRAVEL_FREE;
  if (!t.homed) { if (t.guardSet) why = TRAVEL_NOT_HOMED; return !t.guardSet; }
  const int64_t fromHome = t.awaySign > 0 ? (int64_t)p - t.homeStop : (int64_t)t.homeStop - p;   // how far out from home
  if (fromHome < 0) { why = TRAVEL_AT_HOME; return false; }
  if (t.guardSet) {
    const int64_t pastGuard = t.awaySign > 0 ? (int64_t)p - t.guard : (int64_t)t.guard - p;
    if (pastGuard > 0) { why = TRAVEL_AT_GUARD; return false; }
  }
  return true;
}

// ───────────────────────────────────────────────────────────── a stack ───────
// Start and End as the MJKZZ has them, a step size, and the number of shots.
// The shots are spread evenly from Start to End with one at each end, as the
// MJKZZ's manual says; the step size is what picks how many there are.
struct Job {
  int32_t  start = 0, end = 0;     // ticks
  int32_t  stepTicks = 16;         // the step size asked for
  uint16_t shots = 1;
};

inline int32_t depthTicks(const Job& j) { return j.end >= j.start ? j.end - j.start : j.start - j.end; }
// The most shots that fit: no two can be closer than one step pulse.
inline uint16_t shotsMax(const Job& j, const Settings& s) {
  const int32_t n = depthTicks(j) / grid(s) + 1;
  return (uint16_t)clampTo<int32_t>(n, 1, SHOTS_MAX);
}
// Start, End or the step size changed: work the shot count out again.
inline void shotsFromStep(Job& j, const Settings& s) {
  const int32_t g = grid(s), d = depthTicks(j);
  if (j.stepTicks < g) j.stepTicks = g;
  j.stepTicks -= j.stepTicks % g;
  if (d == 0) { j.shots = 1; return; }
  int32_t n = (d + j.stepTicks / 2) / j.stepTicks + 1;
  j.shots = (uint16_t)clampTo<int32_t>(n, 2, shotsMax(j, s));
}
// The shot count was set: the step size follows it.
inline void stepFromShots(Job& j, const Settings& s, int32_t shots) {
  const int32_t g = grid(s), d = depthTicks(j);
  if (d == 0) { j.shots = 1; return; }
  j.shots = (uint16_t)clampTo<int32_t>(shots, 2, shotsMax(j, s));
  int32_t st = d / (j.shots - 1);
  st -= st % g;
  j.stepTicks = st < g ? g : st;
}
// Where shot number i (counted from 0) is taken.
inline int32_t shotTicks(const Job& j, const Settings& s, uint32_t i) {
  if (j.shots <= 1 || i == 0) return j.start;
  if (i >= (uint32_t)(j.shots - 1)) return j.end;
  const int64_t span = (int64_t)j.end - j.start;
  const int32_t g = grid(s);
  const int64_t num = span * (int64_t)i, den = (int64_t)(j.shots - 1) * g;
  const int64_t q = (num >= 0 ? num + den / 2 : num - den / 2) / den;       // rounded to the nearest pulse
  return j.start + (int32_t)(q * g);
}
// The spacing the shots really have, in ticks (not always a whole number of pulses).
inline double actualStepTicks(const Job& j) { return j.shots > 1 ? (double)depthTicks(j) / (j.shots - 1) : 0.0; }
// How long the whole stack takes, not counting the moves themselves.
inline uint32_t stackSeconds(const Job& j, const Settings& s) {
  return (uint32_t)(((uint64_t)j.shots * ((uint32_t)s.waitMs + s.snapMs + s.holdMs) + 500) / 1000);
}

// The sequence: go to Start, then for every shot wait, fire, hold, move on.
// It owns no hardware. poll() is called over and over and says what to do next.
enum Phase : uint8_t { PH_IDLE = 0, PH_TO_START, PH_WAIT, PH_SNAP, PH_HOLD, PH_MOVE, PH_RETURN };

// Watching the vibration while a stack runs. Levels are in the units the
// vibration monitor's quick reading comes in (mg x 100).
//   waitStill  the picture is not taken until the Wait is over AND the level
//              has stayed under stillLevel for quietMs. The quiet clock runs
//              through the Wait too, so a rig that was already still when the
//              Wait ended is not held back at all. If it has not settled
//              maxExtraMs after the Wait ended, the picture is taken anyway
//              (and counted as "taken while shaking"), so that a stack left
//              alone cannot hang for ever.
//   retake     a picture during whose exposure (shutter and Hold) the level
//              went over the "shaken" mark is taken again from the same
//              place, at most retakeMax times. The mark is strongLevel, or
//              three times what an exposure in this stack usually reaches,
//              whichever is higher: a camera's own shutter shakes every
//              exposure alike, and that must not count. "Usual" starts as
//              the first exposure's own peak, so the first picture of a stack
//              is never taken again; after that it follows quieter exposures
//              quickly and louder ones slowly.
struct LiveWait {
  bool     waitStill = false;
  bool     retake = false;
  // 3 mg. It has to sit above what the quick reading shows on a rig at rest,
  // which is mostly the sensor's own noise: about 1.75 to 2.5 mg by the
  // datasheet and the main tab's notes. (It was first put at 1.7 mg, the
  // monitor's own line for "calm", which is under that: every picture would
  // have waited out the limit.) The firmware raises the line in use to a
  // quarter over the rest level it measures (stillLineInUse, below).
  uint32_t stillLevel = 300;
  uint32_t strongLevel = 800;      // 8 mg: the vibration monitor's own line between moderate and strong
  uint32_t quietMs = 250;
  uint32_t maxExtraMs = 60000;
  uint8_t  retakeMax = 2;
};
constexpr uint32_t LIVE_STILL_MIN = 20, LIVE_STILL_MAX = 5000;      // 0.2 to 50 mg
constexpr uint32_t LIVE_STRONG_MIN = 50, LIVE_STRONG_MAX = 20000;   // 0.5 to 200 mg
constexpr uint32_t LIVE_MAX_EXTRA_MIN_S = 1, LIVE_MAX_EXTRA_MAX_S = 600;
constexpr uint32_t LIVE_VERDICT_MS = 40;      // after Hold, before judging the exposure: the reading is published every 30 ms and looks back 100
constexpr uint32_t LIVE_RETAKE_GAP_MS = 100;  // the least a retake waits, whatever Wait is: the shutter contact has to open first
inline void sanitise(LiveWait& w) {
  w.stillLevel  = clampTo<uint32_t>(w.stillLevel, LIVE_STILL_MIN, LIVE_STILL_MAX);
  w.strongLevel = clampTo<uint32_t>(w.strongLevel, LIVE_STRONG_MIN, LIVE_STRONG_MAX);
  if (w.strongLevel < w.stillLevel) w.strongLevel = w.stillLevel;
  w.maxExtraMs  = clampTo<uint32_t>(w.maxExtraMs, LIVE_MAX_EXTRA_MIN_S * 1000, LIVE_MAX_EXTRA_MAX_S * 1000);
  w.quietMs     = clampTo<uint32_t>(w.quietMs, 50, 5000);
  w.retakeMax   = clampTo<uint8_t>(w.retakeMax, 1, 5);
}

struct Want {
  enum Kind : uint8_t { NOTHING = 0, MOVE_TO, FIRE, FINISHED } kind;
  int32_t  ticks;      // MOVE_TO: where
  uint32_t ms;         // FIRE: how long to hold the shutter contact
};

class Sequencer {
 public:
  Phase    phase = PH_IDLE;
  uint16_t shot = 0;               // shots taken so far
  Job      job;
  Settings set{};

  LiveWait live{};                 // off unless start() is given one
  // What the vibration did to this stack.
  uint16_t retaken = 0;            // pictures taken again because the exposure was shaken
  uint16_t forced = 0;             // pictures taken while still shaking, because the wait ran out
  uint32_t extraMs = 0;            // time spent waiting for stillness, beyond the Wait, in all
  uint16_t made = 0;               // different pictures taken (a retake does not add one)
  uint32_t lastHeldMs = 0;         // how long the picture just fired was held back beyond its Wait

  bool running() const { return phase != PH_IDLE; }
  // Past the Wait and holding the picture back until the rig is still.
  bool waitingForStill() const { return phase == PH_WAIT && holding_; }
  uint32_t heldForMs(uint32_t now) const { return waitingForStill() ? now - holdSince_ : 0; }
  // The picture being waited for or exposed is a second (or third) go at one already taken.
  bool retaking() const { return retakes_ > 0; }

  void start(const Job& j, const Settings& s) { start(j, s, LiveWait{}); }
  void start(const Job& j, const Settings& s, const LiveWait& w) {
    job = j; set = s; live = w; shot = 0; phase = PH_TO_START; moveOwed_ = true;
    retaken = forced = 0; extraMs = 0; made = 0; lastHeldMs = 0;
    holding_ = false; quiet_ = false; retakes_ = 0; peak_ = 0; usual_ = 0; exposures_ = 0; minWait_ = 0;
  }
  void abort() { phase = PH_IDLE; moveOwed_ = false; holding_ = false; }

  // now: a millisecond clock. motorBusy: is a move still under way.
  Want poll(uint32_t now, bool motorBusy) { return poll(now, motorBusy, 0); }
  // level: the vibration right now. It is only looked at if `live` asks.
  Want poll(uint32_t now, bool motorBusy, uint32_t level) {
    switch (phase) {
      case PH_IDLE: break;
      case PH_TO_START:
        if (moveOwed_) { moveOwed_ = false; return {Want::MOVE_TO, job.start, 0}; }
        if (!motorBusy) enter(PH_WAIT, now);
        break;
      case PH_WAIT: {
        if (live.waitStill) {
          // Still means under the line for quietMs without a break. The clock runs through the Wait as well.
          if (level < live.stillLevel) { if (!quiet_) { quiet_ = true; quietSince_ = now; } }
          else quiet_ = false;
        }
        if (now - since_ < (set.waitMs > minWait_ ? set.waitMs : minWait_)) break;
        lastHeldMs = 0;
        if (live.waitStill) {
          if (!holding_) { holding_ = true; holdSince_ = now; }
          const bool still = quiet_ && now - quietSince_ >= live.quietMs;
          const bool gaveUp = now - holdSince_ >= live.maxExtraMs;
          if (!still && !gaveUp) break;
          lastHeldMs = now - holdSince_;
          extraMs += lastHeldMs;
          if (!still) forced++;
          holding_ = false;
        }
        peak_ = level;                                   // the exposure starts here
        enter(PH_SNAP, now);
        return {Want::FIRE, 0, set.snapMs};
      }
      case PH_SNAP:
        if (level > peak_) peak_ = level;
        if (now - since_ >= set.snapMs) { shot++; if (shot > made) made = shot; enter(PH_HOLD, now); }
        break;
      case PH_HOLD:
        if (level > peak_) peak_ = level;
        if (now - since_ >= set.holdMs + (live.retake ? LIVE_VERDICT_MS : 0)) {
          if (live.retake) {
            // Shaken: over the strong line, and well over what an exposure in this stack usually reaches.
            const bool first = exposures_ == 0;
            const uint32_t mark = (!first && usual_ * 3 > live.strongLevel) ? usual_ * 3 : live.strongLevel;
            if (!first && peak_ > mark && retakes_ < live.retakeMax) {
              retakes_++; retaken++;
              shot--;                                    // the same picture again, from the same place
              minWait_ = LIVE_RETAKE_GAP_MS;
              enter(PH_WAIT, now);
              break;
            }
            // A picture that is kept moves "usual": down quickly, up slowly, so that one bad exposure does not raise the mark.
            usual_ = first ? peak_ : (peak_ < usual_ ? (usual_ + peak_) / 2 : (usual_ * 7 + peak_) / 8);
            if (exposures_ < 255) exposures_++;
            retakes_ = 0;
            minWait_ = 0;
          }
          if (shot >= job.shots) {
            if (set.returnToStart && job.end != job.start) { phase = PH_RETURN; moveOwed_ = true; break; }
            phase = PH_IDLE; return {Want::FINISHED, 0, 0};
          }
          phase = PH_MOVE;
          return {Want::MOVE_TO, shotTicks(job, set, shot), 0};
        }
        break;
      case PH_MOVE:
        if (!motorBusy) enter(PH_WAIT, now);
        break;
      case PH_RETURN:
        if (moveOwed_) { moveOwed_ = false; return {Want::MOVE_TO, job.start, 0}; }
        if (!motorBusy) { phase = PH_IDLE; return {Want::FINISHED, 0, 0}; }
        break;
    }
    return {Want::NOTHING, 0, 0};
  }

 private:
  uint32_t since_ = 0;
  bool     moveOwed_ = false;
  bool     holding_ = false, quiet_ = false;
  uint32_t holdSince_ = 0, quietSince_ = 0;
  uint32_t peak_ = 0, usual_ = 0, minWait_ = 0;
  uint8_t  retakes_ = 0, exposures_ = 0;
  void enter(Phase p, uint32_t now) {
    phase = p; since_ = now;
    if (p == PH_WAIT) { quiet_ = false; holding_ = false; }
  }
};

// The level the quick reading shows with the rig at rest: mostly the sensor's
// own noise, plus whatever the room never stops doing. It is the quietest
// five-second average of the last minute, so that a minute of footsteps does
// not raise it but a bench that always hums does.
class RestLevel {
 public:
  static constexpr int      BUCKETS = 12;
  static constexpr uint32_t BUCKET_MS = 5000;
  void feed(uint32_t now, uint32_t level) {
    if (!started_ || now - t0_ >= BUCKET_MS * BUCKETS * 2) { reset(); started_ = true; t0_ = now; }
    while (now - t0_ >= BUCKET_MS) {                     // the five seconds are up: keep their average, start the next
      mean_[head_] = n_ ? sum_ / n_ : NONE;
      head_ = (head_ + 1) % BUCKETS;
      mean_[head_] = NONE;
      sum_ = 0; n_ = 0;
      t0_ += BUCKET_MS;
    }
    if (level > 1000000u) level = 1000000u;              // (so that the sum cannot overflow)
    if (n_ < 4000) { sum_ += level; n_++; }
  }
  bool known() const { return value() != NONE; }
  // The rest level, or NONE if five seconds have not yet been heard.
  uint32_t value() const {
    uint32_t best = NONE;
    for (int i = 0; i < BUCKETS; i++) if (mean_[i] < best) best = mean_[i];
    return best;
  }
  void reset() { for (int i = 0; i < BUCKETS; i++) mean_[i] = NONE; head_ = 0; sum_ = 0; n_ = 0; started_ = false; }
  static constexpr uint32_t NONE = 0xFFFFFFFFu;
 private:
  uint32_t mean_[BUCKETS] = { NONE, NONE, NONE, NONE, NONE, NONE, NONE, NONE, NONE, NONE, NONE, NONE };
  uint32_t t0_ = 0, sum_ = 0, n_ = 0;
  int      head_ = 0;
  bool     started_ = false;
};
// The "still" line a stack goes by: the setting, or a quarter over the rest
// level if that is higher. A line at or under the rest level would never be met.
inline uint32_t stillLineInUse(uint32_t setting, uint32_t rest) {
  if (rest == RestLevel::NONE) return setting;
  const uint32_t over = rest + rest / 4;
  return over > setting ? over : setting;
}

// ─────────────────────────────────────────────────────── the remote ──────────
// What a button on the MJKZZ remote asks for. The names follow its manual.
enum Action : uint8_t {
  ACT_NONE = 0,
  ACT_STOP, ACT_START,
  ACT_MINUS_100, ACT_PLUS_100, ACT_MINUS_10, ACT_PLUS_10, ACT_MINUS_1, ACT_PLUS_1,
  ACT_MENU_UP, ACT_MENU_DOWN,
  ACT_GO_START, ACT_GO_END,
  ACT_PAGE_MAIN, ACT_PAGE_PARAM, ACT_PAGE_TIME,
  ACT_SHOOT, ACT_FOCUS,
  ACT_COPY_POS,          // the "=" button: copies the position into Start or End
  ACT_RECALL, ACT_SAVE,
  ACT_COUNT
};

inline const char* actionName(uint8_t a) {
  static const char* const N[ACT_COUNT] = {
    "none", "STOP", "START", "-100", "+100", "-10", "+10", "-1", "+1", "menu up", "menu down",
    "go to Start", "go to End", "MAIN page", "PARAM page", "TIME page", "take a picture", "focus",
    "= (copy position)", "recall", "save" };
  return a < ACT_COUNT ? N[a] : "?";
}

constexpr uint16_t IR_NO_CODE = 0xFFFF;

// The menu the remote steps through: three pages, as on the MJKZZ.
enum Item : uint8_t {
  IT_POS = 0, IT_START, IT_END, IT_SHOTS, IT_STEP, IT_DEPTH,            // MAIN
  IT_MSTEP, IT_POWER, IT_IDLE, IT_PITCH, IT_TREV, IT_BACKLASH,          // PARAM
  IT_WAIT, IT_HOLD, IT_SNAP, IT_TOUT, IT_SPEED, IT_REVERSE,             // TIME (the last two are this board's own)
  IT_COUNT
};
constexpr uint8_t ITEMS_PER_PAGE = 6, PAGES = 3;
inline const char* itemName(uint8_t it) {
  static const char* const N[IT_COUNT] = {
    "Pos", "Start", "End", "Shots", "Step", "Depth",
    "M.Step", "Power", "Idle", "Pitch", "T/Rev", "B.Lash",
    "Wait", "Hold", "Snap", "T.Out", "Speed", "Reverse" };
  return it < IT_COUNT ? N[it] : "?";
}
inline const char* pageName(uint8_t p) {
  static const char* const N[PAGES] = { "MAIN", "PARAM", "TIME" };
  return p < PAGES ? N[p] : "?";
}

// One of the six -100 ... +100 buttons, on a setting (not Pos, Start or End: those move the
// rail or count in step sizes, and are the hardware side's business).
// Returns true if the setting changed.
inline bool adjust(Settings& s, Job& j, uint8_t item, int delta) {
  const Settings before = s; const Job jb = j;
  const int notch = delta > 0 ? 1 : -1;
  switch (item) {
    case IT_SHOTS:    stepFromShots(j, s, (int32_t)j.shots + delta); break;
    case IT_STEP:     { int32_t st = j.stepTicks + delta * grid(s); j.stepTicks = st < grid(s) ? grid(s) : st; shotsFromStep(j, s); } break;
    case IT_MSTEP:    { int m = s.microsteps; m = notch > 0 ? m * 2 : m / 2; s.microsteps = (uint16_t)clampTo<int>(m, 1, 256); } break;
    case IT_POWER:    s.runMa  = (uint16_t)clampTo<int>((int)s.runMa + notch * MA_NOTCH, RUN_MA_MIN, RUN_MA_MAX); break;
    case IT_IDLE:     s.idleMa = (uint16_t)clampTo<int>((int)s.idleMa + notch * MA_NOTCH, 0, s.runMa); break;
    case IT_PITCH:    s.pitchUm = (uint16_t)clampTo<int>((int)s.pitchUm + delta, 100, 20000); break;
    case IT_TREV:     s.stepsPerRev = (uint16_t)clampTo<int>((int)s.stepsPerRev + delta, 20, 1000); break;
    case IT_BACKLASH: s.backlash128 = (uint16_t)clampTo<int>((int)s.backlash128 + delta, 0, 20000); break;
    case IT_WAIT:     s.waitMs = (uint16_t)clampTo<int>((int)s.waitMs + delta * 10, 0, 60000); break;
    case IT_HOLD:     s.holdMs = (uint16_t)clampTo<int>((int)s.holdMs + delta * 10, 0, 60000); break;
    case IT_SNAP:     s.snapMs = (uint16_t)clampTo<int>((int)s.snapMs + delta * 10, SNAP_MS_MIN, 5000); break;
    case IT_TOUT:     s.timeoutMs = (uint16_t)clampTo<int>((int)s.timeoutMs + delta * 10, 100, TIMEOUT_MS_MAX); break;
    case IT_SPEED:    s.speedUmS = (uint16_t)clampTo<int>((int)s.speedUmS + delta * 10, 50, 10000); break;
    case IT_REVERSE:  s.reverse = notch > 0 ? 1 : 0; break;
    default: return false;
  }
  sanitise(s);
  if (item == IT_MSTEP) shotsFromStep(j, s);   // the grid moved under the job (pitch and steps per turn change what a tick is worth, not the grid)
  return before.microsteps != s.microsteps || before.runMa != s.runMa || before.idleMa != s.idleMa ||
         before.pitchUm != s.pitchUm || before.stepsPerRev != s.stepsPerRev || before.backlash128 != s.backlash128 ||
         before.waitMs != s.waitMs || before.holdMs != s.holdMs || before.snapMs != s.snapMs ||
         before.timeoutMs != s.timeoutMs || before.speedUmS != s.speedUmS || before.reverse != s.reverse ||
         jb.shots != j.shots || jb.stepTicks != j.stepTicks;
}

}  // namespace rail
