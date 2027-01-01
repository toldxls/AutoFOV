// Tests for carrier_core.h, run on a computer: bash tools/test_carrier_core.sh
#include "../carrier_core.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

static int failures = 0, checks = 0;
#define CHECK(cond, ...) do { checks++; if (!(cond)) { failures++; printf("FAIL %s:%d  %s\n      ", __FILE__, __LINE__, #cond); printf(__VA_ARGS__); printf("\n"); } } while (0)

using namespace rail;

static void units() {
  Settings s = defaults();
  CHECK(grid(s) == 16, "1/16 microstepping moves 16 ticks a pulse, got %d", grid(s));
  // 1 mm screw, 400 steps a turn, 1/16: one pulse is 0.15625 um (the firmware's BASE_STEP_UM)
  CHECK(std::fabs(ticksToUm(s, grid(s)) - 0.15625) < 1e-9, "one pulse = %.6f um", ticksToUm(s, grid(s)));
  CHECK(umToTicks(s, 1000.0) == 400 * 256, "1 mm = one turn, got %d ticks", umToTicks(s, 1000.0));
  CHECK(umToTicks(s, -0.2) == -16, "-0.2 um rounds to one pulse back, got %d", umToTicks(s, -0.2));
  CHECK(umToTicks(s, 0.05) == 0, "0.05 um is under half a pulse, got %d", umToTicks(s, 0.05));
  CHECK(std::fabs(stepsPerUm(s) - 6.4) < 1e-9, "pulses per um %.4f", stepsPerUm(s));
  CHECK(mresFor(256) == 0 && mresFor(16) == 4 && mresFor(1) == 8 && mresFor(128) == 1, "driver microstep codes");
  // 0.15 ohm sense resistors: full scale 1352 mA RMS
  CHECK(currentSetting(880, 1352) == 20, "880 mA -> setting %d", currentSetting(880, 1352));
  CHECK(currentSetting(1350, 1352) == 31, "1350 mA -> setting %d", currentSetting(1350, 1352));
  CHECK(currentSetting(0, 1352) == 0 && currentSetting(5000, 1352) == 31, "current setting stays in 0..31");
  Settings bad = s; bad.microsteps = 12; bad.runMa = 5000; bad.idleMa = 9000; bad.snapMs = 0; bad.timeoutMs = 60000;
  CHECK(sanitise(bad), "sanitise reports a change");
  CHECK(bad.microsteps == 16 && bad.runMa == RUN_MA_MAX && bad.idleMa == RUN_MA_MAX && bad.snapMs == SNAP_MS_MIN && bad.timeoutMs == TIMEOUT_MS_MAX,
        "out-of-range settings pulled in: %u %u %u %u %u", bad.microsteps, bad.runMa, bad.idleMa, bad.snapMs, bad.timeoutMs);
  Settings ok = defaults();
  CHECK(!sanitise(ok), "defaults are already in range");
}

// The Wait a stack uses, and the motor current a weak charger is held to.
static void waitAndSupply() {
  Settings s = defaults();
  CHECK(waitInUse(s, 800) == s.waitMs, "auto wait off: the Wait setting, whatever was measured");
  s.autoWait = 1;
  CHECK(waitInUse(s, 0) == s.waitMs, "auto wait on but nothing measured yet: the Wait setting");
  CHECK(waitInUse(s, 800) == 800, "auto wait on: the measured settle time, got %u", waitInUse(s, 800));
  CHECK(waitInUse(s, 30) == AUTO_WAIT_MIN_MS && waitInUse(s, 90000) == AUTO_WAIT_MAX_MS, "a measured time is held between sensible limits");
  Settings odd = defaults(); odd.autoWait = 7;
  CHECK(sanitise(odd) && odd.autoWait == 0, "a Wait source that doesn't exist becomes the number");
  odd.autoWait = 2;
  CHECK(!sanitise(odd) && odd.autoWait == 2, "wait-until-still is a Wait source");
  s.autoWait = 2;
  CHECK(waitInUse(s, 800) == s.waitMs, "wait-until-still starts from the Wait setting, whatever was measured");
  s.autoWait = 1;

  CHECK(runMaOnSupply(1350, 0) == 1350, "supply not measured yet: no cap");
  CHECK(runMaOnSupply(1350, 15000) == 1350 && runMaOnSupply(1350, 12000) == 1350, "12 V and up: all of it");
  CHECK(runMaOnSupply(1350, 9000) == 600 && runMaOnSupply(1350, 8200) == 600, "9 V and under: 600 mA");
  CHECK(runMaOnSupply(500, 9000) == 500, "a setting under the cap is left alone");
  CHECK(runMaOnSupply(1350, 10500) == 950, "half way between: %u mA", runMaOnSupply(1350, 10500));
  uint16_t prev = 0;
  for (uint32_t mv = 8000; mv <= 16000; mv += 10) {
    const uint16_t ma = runMaOnSupply(1350, mv);
    CHECK(ma >= prev && ma % MA_NOTCH == 0 && ma >= 600 && ma <= 1350, "at %u mV the cap is %u mA", mv, ma);
    prev = ma;
  }
}

static void sqrtCheck() {
  for (uint32_t v : {0u, 1u, 2u, 3u, 4u, 15u, 16u, 17u, 99u, 100u, 65535u * 65535u, 4294967295u, 1600000000u}) {
    uint32_t r = isqrt32(v);
    CHECK((uint64_t)r * r <= v && (uint64_t)(r + 1) * (r + 1) > v, "isqrt32(%u) = %u", v, r);
  }
}

// Runs a whole move and checks it the way a motor would feel it.
static void rampRun(uint32_t steps, uint32_t vmin, uint32_t vmax, uint32_t a, const char* what) {
  Ramp r; r.begin(steps, vmin, vmax, a);
  uint32_t prev = 0, peak = 0, n = 0; double worstJump = 0; uint32_t worstAt = 0;
  while (!r.finished()) {
    uint32_t v = r.speed();
    CHECK(v >= r.vMin && v <= r.vMax, "%s: speed %u outside %u..%u at pulse %u", what, v, r.vMin, r.vMax, n);
    if (n == 0) CHECK(v == r.vMin, "%s: starts at %u, not the start speed %u", what, v, r.vMin);
    if (n) {
      // the change in speed between two pulses must be what the acceleration allows over that interval (with rounding room)
      double dv = std::fabs((double)v - prev), allowed = (double)a / (prev ? prev : 1) * 2.2 + 2;   // up to two pulses' worth where the ramp meets top speed
      if (dv - allowed > worstJump) { worstJump = dv - allowed; worstAt = n; }
    }
    if (v > peak) peak = v;
    prev = v; r.done++; n++;
  }
  CHECK(n == steps, "%s: made %u pulses of %u", what, n, steps);
  CHECK(worstJump <= 0, "%s: speed jumps %.1f steps/s more than the acceleration allows, at pulse %u", what, worstJump, worstAt);
  if (steps) CHECK(prev <= r.vMin + (uint32_t)((double)a / r.vMin * 1.6) + 2, "%s: last pulse at %u, start speed is %u", what, prev, r.vMin);
  if (steps > 2 * r.nRamp + 2) CHECK(peak == r.vMax, "%s: a long move reaches top speed (%u of %u)", what, peak, r.vMax);
}

static void ramps() {
  rampRun(0, 640, 12800, 32000, "nothing");
  rampRun(1, 640, 12800, 32000, "one pulse");
  rampRun(32, 640, 12800, 32000, "a 5 um step");
  rampRun(6400, 640, 12800, 32000, "1 mm at 1/16");
  rampRun(100000, 640, 12800, 32000, "a long run");
  rampRun(200000, 5120, 40000, 512000, "1/256, at the pulse-rate ceiling");
  rampRun(5000, 100, 100, 1000, "flat (top speed = start speed)");
  // absurd inputs must not divide by zero or overflow
  Ramp z; z.begin(10, 0, 0, 0); CHECK(z.speed() >= 1 && z.intervalUs() <= 1000000, "zero speeds are raised to 1");
  Ramp big; big.begin(10, 100000, 900000, 4000000000u); CHECK(big.vMax == 65535, "top speed is capped, got %u", big.vMax);

  // STOP half way through a long run: it must end soon, by slowing, not at once
  Ramp r; r.begin(100000, 640, 12800, 32000);
  while (r.done < 20000) r.done++;
  CHECK(r.speed() == 12800, "at top speed before the stop");
  r.slowToStop();
  uint32_t left = r.total - r.done, prev = r.speed();
  CHECK(left > 100 && left <= r.nRamp + 2, "a stop takes %u pulses (the ramp is %u)", left, r.nRamp);
  while (!r.finished()) { uint32_t v = r.speed(); CHECK(v <= prev, "slowing: %u after %u", v, prev); prev = v; r.done++; }
  CHECK(prev < 1500, "ends near the start speed, at %u", prev);
  // a stop during the first pulses of a move ends at once
  Ramp e; e.begin(100000, 640, 12800, 32000); e.done = 1; e.slowToStop();
  CHECK(e.total - e.done <= 2, "a stop right at the start leaves %u pulses", e.total - e.done);

  // held up half way: the rest starts again from rest
  Ramp h; h.begin(10000, 640, 12800, 32000); h.done = 5000; h.restartFromRest();
  CHECK(h.total == 5000 && h.done == 0 && h.speed() == 640, "restart: %u left, speed %u", h.total, h.speed());
}

static void jobs() {
  Settings s = defaults();
  Job j; j.start = 0; j.end = umToTicks(s, 100.0); j.stepTicks = umToTicks(s, 5.0);
  shotsFromStep(j, s);
  CHECK(j.shots == 21, "100 um in 5 um steps is 21 shots, got %u", j.shots);
  CHECK(shotTicks(j, s, 0) == j.start && shotTicks(j, s, 20) == j.end, "first shot at Start, last at End");
  int32_t prev = j.start; bool even = true, onGrid = true;
  for (uint32_t i = 1; i < j.shots; i++) {
    int32_t p = shotTicks(j, s, i);
    if (p <= prev) even = false;
    if (p % grid(s)) onGrid = false;
    if (std::abs((p - prev) - (int32_t)actualStepTicks(j)) > grid(s)) even = false;
    prev = p;
  }
  CHECK(even, "shots go one way, evenly, within a pulse");
  CHECK(onGrid, "every shot is on a whole pulse");

  // backwards stacks work the same
  Job b = j; b.start = j.end; b.end = 0; shotsFromStep(b, s);
  CHECK(b.shots == 21 && shotTicks(b, s, 0) == b.start && shotTicks(b, s, 20) == 0 && shotTicks(b, s, 1) < b.start, "a stack toward smaller positions");

  // a depth the step does not divide: still one shot at each end, spacing within half a step of what was asked
  Job o; o.start = 0; o.end = umToTicks(s, 103.0); o.stepTicks = umToTicks(s, 5.0); shotsFromStep(o, s);
  CHECK(o.shots == 22 || o.shots == 21, "103 um / 5 um gives %u shots", o.shots);
  CHECK(std::fabs(ticksToUm(s, 1) * actualStepTicks(o) - 5.0) < 0.3, "actual spacing %.3f um", ticksToUm(s, 1) * actualStepTicks(o));

  // Start = End is one shot; more shots than pulses is refused
  Job z; z.start = z.end = 4096; shotsFromStep(z, s); CHECK(z.shots == 1, "no depth, one shot");
  Job t; t.start = 0; t.end = 3 * grid(s); stepFromShots(t, s, 50);
  CHECK(t.shots == 4, "three pulses of depth hold at most 4 shots, got %u", t.shots);
  stepFromShots(t, s, 1); CHECK(t.shots == 2, "with depth the least is two shots, got %u", t.shots);

  // the shot count sets the step
  Job c; c.start = 0; c.end = umToTicks(s, 100.0); stepFromShots(c, s, 11);
  CHECK(c.shots == 11 && c.stepTicks == umToTicks(s, 10.0), "11 shots over 100 um is 10 um steps, got %d ticks", c.stepTicks);

  // the -100 ... +100 buttons on settings
  Job m = j; Settings ms = s;
  CHECK(adjust(ms, m, IT_MSTEP, +100) && ms.microsteps == 32, "any + is one notch of microstepping, got %u", ms.microsteps);
  CHECK(adjust(ms, m, IT_MSTEP, -1) && ms.microsteps == 16, "and any - one notch back");
  for (int i = 0; i < 20; i++) adjust(ms, m, IT_MSTEP, -1);
  CHECK(ms.microsteps == 1, "stops at full steps, got %u", ms.microsteps);
  CHECK(m.stepTicks % grid(ms) == 0 && m.stepTicks >= grid(ms), "the step size follows the coarser grid (%d)", m.stepTicks);
  ms = s; m = j;
  CHECK(adjust(ms, m, IT_POWER, +10) && ms.runMa == 930, "power up one notch: %u", ms.runMa);
  for (int i = 0; i < 40; i++) adjust(ms, m, IT_POWER, +1);
  CHECK(ms.runMa == RUN_MA_MAX, "power stops at the board's ceiling: %u", ms.runMa);
  for (int i = 0; i < 40; i++) adjust(ms, m, IT_IDLE, +1);
  CHECK(ms.idleMa == ms.runMa, "idle never exceeds run: %u", ms.idleMa);
  CHECK(adjust(ms, m, IT_WAIT, +100) && ms.waitMs == 2500, "wait +100 is one second: %u", ms.waitMs);
  CHECK(adjust(ms, m, IT_STEP, +10) && m.stepTicks == j.stepTicks + 10 * 16 && m.shots < j.shots, "a bigger step, fewer shots (%u)", m.shots);
  CHECK(adjust(ms, m, IT_SHOTS, +5), "shots can be set");
  CHECK(!adjust(ms, m, IT_DEPTH, +1) && !adjust(ms, m, IT_POS, +1), "Depth is read only; Pos is not a setting");
}

static void sequence() {
  Settings s = defaults(); s.waitMs = 100; s.snapMs = 30; s.holdMs = 50; s.returnToStart = 1;
  Job j; j.start = 1600; j.end = 1600 + 4 * 160; j.stepTicks = 160; shotsFromStep(j, s);   // five shots
  Sequencer q; q.start(j, s);
  std::vector<int32_t> firedAt; int32_t pos = 0, target = 0; bool busy = false; uint32_t now = 1000, busyUntil = 0;
  bool finished = false; uint32_t lastFire = 0, fires = 0; int guard = 0;
  uint32_t arrivedAt = 0;
  while (!finished && guard++ < 100000) {
    if (busy && now >= busyUntil) { busy = false; pos = target; arrivedAt = now; }
    Want w = q.poll(now, busy);
    if (w.kind == Want::MOVE_TO) {
      CHECK(!busy, "a move is asked for only when the last has ended");
      if (fires) CHECK(now - lastFire >= (uint32_t)s.snapMs + s.holdMs, "moved %u ms after the shot; snap + hold is %u", now - lastFire, s.snapMs + s.holdMs);
      target = w.ticks; busy = true; busyUntil = now + 40;
    } else if (w.kind == Want::FIRE) {
      CHECK(!busy, "never fires while moving");
      CHECK(now - arrivedAt >= s.waitMs, "fired %u ms after arriving; the wait is %u", now - arrivedAt, s.waitMs);
      CHECK(w.ms == s.snapMs, "shutter held for the snap time");
      firedAt.push_back(pos); lastFire = now; fires++;
    } else if (w.kind == Want::FINISHED) finished = true;
    now += 1;
  }
  CHECK(finished, "the stack ends");
  CHECK(fires == 5 && q.shot == 5, "five shots taken, got %u", fires);
  for (size_t i = 0; i < firedAt.size(); i++) CHECK(firedAt[i] == shotTicks(j, s, (uint32_t)i), "shot %zu at %d, wanted %d", i, firedAt[i], shotTicks(j, s, (uint32_t)i));
  CHECK(pos == j.start, "it went back to Start (at %d)", pos);
  CHECK(!q.running(), "and is idle");

  // no return: ends at End
  s.returnToStart = 0; q.start(j, s); busy = false; pos = 0; finished = false; guard = 0; now = 5000;
  while (!finished && guard++ < 100000) {
    if (busy && now >= busyUntil) { busy = false; pos = target; }
    Want w = q.poll(now, busy);
    if (w.kind == Want::MOVE_TO) { target = w.ticks; busy = true; busyUntil = now + 40; }
    else if (w.kind == Want::FINISHED) finished = true;
    now++;
  }
  CHECK(finished && pos == j.end, "without the return it ends at End (at %d)", pos);

  // one shot, no depth
  Job one; one.start = one.end = 320; shotsFromStep(one, s); q.start(one, s); finished = false; guard = 0; fires = 0; busy = false;
  while (!finished && guard++ < 100000) {
    if (busy && now >= busyUntil) busy = false;
    Want w = q.poll(now, busy);
    if (w.kind == Want::MOVE_TO) { busy = true; busyUntil = now + 5; }
    if (w.kind == Want::FIRE) fires++;
    if (w.kind == Want::FINISHED) finished = true;
    now++;
  }
  CHECK(finished && fires == 1, "a single shot stack fires once (%u)", fires);

  // abort in the middle
  q.start(j, s); q.poll(now, false); q.abort();
  CHECK(!q.running() && q.poll(now + 10, false).kind == Want::NOTHING, "abort stops it asking for anything");

  // the millisecond clock wrapping round does not hang a wait
  Settings ws = s; ws.waitMs = 100; q.start(one, ws); now = 0xFFFFFFC0u; finished = false; guard = 0; busy = false;
  while (!finished && guard++ < 2000) { Want w = q.poll(now, false); if (w.kind == Want::FINISHED) finished = true; now++; }
  CHECK(finished, "a stack that crosses the clock's wrap-round still ends");
}

// Backlash: what a move owes, and that a move cut short still owes the rest.
// A stack run against a made-up vibration level. level(now, phase, shot, sinceArrived)
// says what the monitor reads; the run returns where and when each picture was taken.
// "shot" is pictures taken so far: it is k while picture k+1 is waited for and its
// shutter is closed, and k+1 during that picture's Hold. sinceArrived counts from
// the poll that put the stack into its Wait.
struct LiveRun { std::vector<int32_t> at; std::vector<uint32_t> when; bool finished = false; };
template <typename F> static LiveRun liveRun(Sequencer& q, const Job& j, const Settings& s, const LiveWait& w, F level, uint32_t t0 = 1000) {
  LiveRun r;
  q.start(j, s, w);
  int32_t pos = 0, target = 0; bool busy = false; uint32_t now = t0, busyUntil = 0, arrived = t0; int guard = 0; Phase last = PH_IDLE;
  while (!r.finished && guard++ < 4000000) {
    if (busy && (int32_t)(now - busyUntil) >= 0) { busy = false; pos = target; }
    if (q.phase == PH_WAIT && last != PH_WAIT) arrived = now - 1;      // (the poll before this one entered the Wait)
    last = q.phase;
    const Want wnt = q.poll(now, busy, level(now, q.phase, q.shot, now - arrived));
    if (wnt.kind == Want::MOVE_TO) { target = wnt.ticks; busy = true; busyUntil = now + 40; }
    else if (wnt.kind == Want::FIRE) { r.at.push_back(pos); r.when.push_back(now); }
    else if (wnt.kind == Want::FINISHED) r.finished = true;
    now += 1;
  }
  return r;
}
static void liveWait() {
  Settings s = defaults(); s.waitMs = 100; s.snapMs = 30; s.holdMs = 50; s.returnToStart = 0;
  Job j; j.start = 1600; j.end = 1600 + 4 * 160; j.stepTicks = 160; shotsFromStep(j, s);   // five shots
  Sequencer q;
  typedef uint32_t U;

  // Off: the level is not looked at, however bad.
  LiveWait off;
  LiveRun r = liveRun(q, j, s, off, [](U, Phase, uint16_t, U) { return 99999u; });
  CHECK(r.finished && r.at.size() == 5 && q.retaken == 0 && q.forced == 0 && q.extraMs == 0 && q.made == 5, "with nothing asked for, vibration changes nothing");

  // Wait until still: shaking for 500 ms after each arrival, then quiet.
  LiveWait w; w.waitStill = true; w.stillLevel = 170; w.quietMs = 250; w.maxExtraMs = 5000;
  r = liveRun(q, j, s, w, [](U, Phase ph, uint16_t, U t) { return (ph == PH_WAIT && t < 500) ? 900u : 40u; });
  CHECK(r.finished && r.at.size() == 5, "wait until still: five pictures, got %zu", r.at.size());
  CHECK(q.forced == 0 && q.retaken == 0, "none forced, none retaken");
  // each: Wait over at 100, shaking until 500, then 250 of quiet: fired 750 after arriving, 650 beyond the Wait
  CHECK(q.extraMs >= 5 * 640 && q.extraMs <= 5 * 660, "waited about 650 ms extra for each, got %u in all", q.extraMs);
  CHECK(q.lastHeldMs >= 640 && q.lastHeldMs <= 660, "and the last one says so (%u)", q.lastHeldMs);
  for (size_t i = 0; i < r.at.size(); i++) CHECK(r.at[i] == shotTicks(j, s, (uint32_t)i), "picture %zu in its place", i);

  // A calm rig is not held back at all once the Wait is at least the quiet spell: the quiet clock runs through the Wait.
  Settings longWait = s; longWait.waitMs = 400;
  bool everHeld = false;
  r = liveRun(q, j, longWait, w, [&](U, Phase, uint16_t, U) { if (q.waitingForStill()) everHeld = true; return 40u; });
  CHECK(r.finished && q.extraMs == 0 && !everHeld && q.forced == 0, "a calm rig loses no time and is never shown as waiting (%u ms, held %d)", q.extraMs, (int)everHeld);
  for (size_t i = 1; i < r.when.size(); i++) CHECK(r.when[i] - r.when[i - 1] <= 30 + 50 + 40 + 400 + 3, "calm: picture %zu came %u ms after the one before", i, r.when[i] - r.when[i - 1]);
  // With a Wait shorter than the quiet spell, a calm rig still gets its full quiet spell.
  r = liveRun(q, j, s, w, [](U, Phase, uint16_t, U) { return 40u; });
  for (size_t i = 1; i < r.when.size(); i++) CHECK(r.when[i] - r.when[i - 1] >= 30 + 50 + 40 + 250, "short Wait: picture %zu came %u ms after the one before", i, r.when[i] - r.when[i - 1]);

  // A lull shorter than quietMs does not count as still.
  r = liveRun(q, j, s, w, [](U, Phase ph, uint16_t, U t) {
    if (ph != PH_WAIT) return 40u;
    if (t < 300) return 900u;
    if (t < 400) return 40u;          // 100 ms of quiet: not enough
    if (t < 600) return 900u;
    return 40u;
  });
  CHECK(r.finished && q.extraMs >= 5 * 740 && q.extraMs <= 5 * 760, "a short lull is not stillness: %u ms extra in all", q.extraMs);

  // Never still: the picture is taken anyway when the limit runs out, and counted.
  w.maxExtraMs = 2000;
  r = liveRun(q, j, s, w, [](U, Phase, uint16_t, U) { return 900u; });
  CHECK(r.finished && r.at.size() == 5 && q.forced == 5, "never still: all five taken anyway, and counted as forced (%u)", (unsigned)q.forced);
  CHECK(q.extraMs >= 5 * 2000 && q.extraMs <= 5 * 2010, "each waited out its limit: %u", q.extraMs);
  // The same with the clock about to wrap round: the timers are differences, so nothing changes.
  const uint32_t extraPlain = q.extraMs;
  r = liveRun(q, j, s, w, [](U, Phase, uint16_t, U) { return 900u; }, 0xFFFFFFFFu - 3000u);
  CHECK(r.finished && r.at.size() == 5 && q.forced == 5 && q.extraMs == extraPlain, "the give-up timer across the clock's wrap (%u against %u)", q.extraMs, extraPlain);
  w.maxExtraMs = 5000;
  r = liveRun(q, j, s, w, [](U, Phase ph, uint16_t, U t) { return (ph == PH_WAIT && t < 500) ? 900u : 40u; }, 0xFFFFFFFFu - 1700u);
  CHECK(r.finished && q.forced == 0 && q.extraMs >= 5 * 640 && q.extraMs <= 5 * 660, "the quiet timer across the clock's wrap (%u)", q.extraMs);

  // Level exactly at the line is not under it.
  w.maxExtraMs = 1000;
  r = liveRun(q, j, s, w, [](U, Phase, uint16_t, U) { return 170u; });
  CHECK(q.forced == 5, "at the line is not still");
  // Waiting for stillness does not switch retakes on.
  r = liveRun(q, j, s, w, [](U, Phase ph, uint16_t, U) { return (ph == PH_SNAP || ph == PH_HOLD) ? 9000u : 40u; });
  CHECK(r.finished && r.at.size() == 5 && q.retaken == 0, "wait-until-still alone never retakes");

  // Retake: the third picture's exposure is shaken once, during its Hold.
  LiveWait rt; rt.retake = true; rt.strongLevel = 800; rt.retakeMax = 2;
  int hits = 0;
  r = liveRun(q, j, s, rt, [&](U, Phase ph, uint16_t shot, U) {
    if (ph == PH_HOLD && shot == 3 && hits == 0) { hits = 1; return 5000u; }
    return 40u;
  });
  CHECK(r.finished && r.at.size() == 6, "one retake: six shutter pulses, got %zu", r.at.size());
  CHECK(q.retaken == 1 && q.shot == 5 && q.made == 5, "retaken once, and five pictures counted (%u)", (unsigned)q.shot);
  CHECK(r.at.size() == 6 && r.at[2] == shotTicks(j, s, 2) && r.at[3] == shotTicks(j, s, 2) && r.at[4] == shotTicks(j, s, 3) && r.at[5] == shotTicks(j, s, 4),
        "the retake is from the same place, and the rest follow");
  // Retakes do not switch waiting-for-stillness on: a level over the "still" line in the Wait holds nothing back.
  r = liveRun(q, j, s, rt, [](U, Phase ph, uint16_t, U) { return ph == PH_WAIT ? 700u : 40u; });
  CHECK(r.finished && q.forced == 0 && q.extraMs == 0 && q.retaken == 0, "retake alone never waits for stillness");

  // Shaken only while the shutter contact is closed (Snap), not in Hold: still a shaken exposure.
  r = liveRun(q, j, s, rt, [](U, Phase ph, uint16_t shot, U) { return (ph == PH_SNAP && shot == 2 && true) ? 5000u : 40u; });
  CHECK(r.finished && q.retaken == 2, "a shake during Snap counts (retaken %u)", (unsigned)q.retaken);
  // Shaken only at the instant the picture is fired: that reading is where the exposure's peak starts.
  hits = 0;
  r = liveRun(q, j, s, rt, [&](U, Phase ph, uint16_t shot, U t) {
    if (ph == PH_WAIT && shot == 2 && t == 100 && hits == 0) { hits = 1; return 5000u; }
    return 40u;
  });
  CHECK(r.finished && hits == 1 && q.retaken == 1, "a shake at the instant of firing counts (retaken %u)", (unsigned)q.retaken);
  // Shaken just after Hold ends: the reading looks back a tenth of a second, so the verdict waits a moment for it.
  hits = 0;
  r = liveRun(q, j, s, rt, [&](U now, Phase ph, uint16_t shot, U) {
    static uint32_t holdAt = 0; static Phase was = PH_IDLE;
    if (ph == PH_HOLD && was != PH_HOLD) holdAt = now;
    was = ph;
    if (ph == PH_HOLD && shot == 3 && hits == 0 && now - holdAt == 50 + 20) { hits = 1; return 5000u; }
    return 40u;
  });
  CHECK(r.finished && hits == 1 && q.retaken == 1, "a shake reported just after Hold still counts (hit %d, retaken %u)", hits, (unsigned)q.retaken);

  // An exposure that stays shaken is retaken retakeMax times and then kept; and the count starts again for the next picture.
  r = liveRun(q, j, s, rt, [](U, Phase ph, uint16_t shot, U) {
    const bool third = (ph == PH_SNAP && shot == 2) || (ph == PH_HOLD && shot == 3);
    const bool fifth = (ph == PH_SNAP && shot == 4) || (ph == PH_HOLD && shot == 5);
    return third ? 5000u : fifth ? 60000u : 40u;
  });
  CHECK(r.finished && r.at.size() == 9 && q.retaken == 4, "two pictures, each retaken twice: nine pulses (%zu), four retaken (%u)", r.at.size(), (unsigned)q.retaken);

  // The first picture of a stack is never retaken: there is nothing yet to call usual.
  r = liveRun(q, j, s, rt, [](U, Phase ph, uint16_t shot, U) {
    return ((ph == PH_SNAP && shot == 0) || (ph == PH_HOLD && shot == 1)) ? 5000u : 40u;
  });
  CHECK(r.finished && r.at.size() == 5 && q.retaken == 0, "the first picture is kept whatever it felt");

  // A camera whose own shutter shakes every exposure well over the strong line: no retakes at all.
  r = liveRun(q, j, s, rt, [](U, Phase ph, uint16_t, U) { return (ph == PH_SNAP || ph == PH_HOLD) ? 2500u : 40u; });
  CHECK(r.finished && r.at.size() == 5 && q.retaken == 0, "the shutter's own shake, the same every time, is not a reason to retake (%u)", (unsigned)q.retaken);

  // "Usual" and the mark at three times it. Each exposure's level is given by picture number (1 to 5).
  auto byPicture = [&](const uint32_t lv[5]) {
    return liveRun(q, j, s, rt, [&](U, Phase ph, uint16_t shot, U) {
      if (ph == PH_SNAP) return lv[shot];
      if (ph == PH_HOLD) return lv[shot - 1];
      return 40u;
    });
  };
  { const uint32_t lv[5] = { 1000, 1000, 2900, 1000, 1000 }; r = byPicture(lv);
    CHECK(r.finished && q.retaken == 0, "just under three times the usual is kept (%u)", (unsigned)q.retaken); }
  { const uint32_t lv[5] = { 1000, 1000, 3100, 1000, 1000 }; r = byPicture(lv);
    CHECK(r.finished && q.retaken == 2, "just over three times the usual is retaken (%u)", (unsigned)q.retaken); }
  // It follows a quieter exposure quickly: 1000 then 200 makes usual 600, the mark 1800.
  { const uint32_t lv[5] = { 1000, 200, 1900, 200, 200 }; r = byPicture(lv);
    CHECK(r.finished && q.retaken == 2, "usual comes down fast (%u)", (unsigned)q.retaken); }
  { const uint32_t lv[5] = { 1000, 200, 1700, 200, 200 }; r = byPicture(lv);
    CHECK(r.finished && q.retaken == 0, "...to 600, not lower (%u)", (unsigned)q.retaken); }
  // And a louder one slowly: 1000 then a kept 2900 makes usual 1237, the mark 3712.
  { const uint32_t lv[5] = { 1000, 2900, 3800, 1000, 1000 }; r = byPicture(lv);
    CHECK(r.finished && q.retaken == 2, "usual goes up slowly (%u)", (unsigned)q.retaken); }
  { const uint32_t lv[5] = { 1000, 2900, 3600, 1000, 1000 }; r = byPicture(lv);
    CHECK(r.finished && q.retaken == 0, "...to 1237, not lower (%u)", (unsigned)q.retaken); }
  // A picture kept after its retakes ran out still moves usual: 100, then 5000 kept makes usual 712, the mark 2137.
  { const uint32_t lv[5] = { 100, 5000, 2000, 100, 100 }; r = byPicture(lv);
    CHECK(r.finished && q.retaken == 2, "a picture kept in the end counts toward usual (%u)", (unsigned)q.retaken); }

  // Both at once: a retake waits for stillness again before it is taken.
  LiveWait both; both.waitStill = true; both.retake = true; both.maxExtraMs = 3000;
  hits = 0;
  r = liveRun(q, j, s, both, [&](U, Phase ph, uint16_t shot, U) {
    if (ph == PH_HOLD && shot == 2 && hits == 0) { hits = 1; return 5000u; }
    return 40u;
  });
  CHECK(r.finished && r.at.size() == 6 && q.retaken == 1 && q.forced == 0, "wait and retake together");
  for (size_t i = 1; i < r.when.size(); i++) CHECK(r.when[i] - r.when[i - 1] >= s.snapMs + s.holdMs + both.quietMs, "picture %zu came %u ms after the one before", i, r.when[i] - r.when[i - 1]);

  // With no Wait and no Hold, a retake still leaves the shutter contact time to open.
  Settings quick = s; quick.waitMs = 0; quick.holdMs = 0;
  hits = 0;
  r = liveRun(q, j, quick, rt, [&](U, Phase ph, uint16_t shot, U) {
    if (ph == PH_SNAP && shot == 2 && hits == 0) { hits = 1; return 5000u; }
    return 40u;
  });
  CHECK(r.finished && q.retaken == 1 && r.when.size() == 6 && r.when[3] - r.when[2] >= quick.snapMs + LIVE_RETAKE_GAP_MS,
        "a retake fires %u ms after the picture it replaces", r.when.size() == 6 ? r.when[3] - r.when[2] : 0);

  // Stopped during the retake of the last picture: every picture has been taken once, and it says so.
  q.start(j, s, rt);
  { int32_t pos = 0, target = 0; bool busy = false; uint32_t now = 1000, busyUntil = 0; bool stopped = false; int guard = 0;
    while (!stopped && guard++ < 100000) {
      if (busy && now >= busyUntil) { busy = false; pos = target; }
      const uint32_t lv = ((q.phase == PH_SNAP && q.shot == 4) || (q.phase == PH_HOLD && q.shot == 5)) ? 5000u : 40u;
      const Want wnt = q.poll(now, busy, lv);
      if (wnt.kind == Want::MOVE_TO) { target = wnt.ticks; busy = true; busyUntil = now + 40; }
      if (q.retaking() && q.shot == 4) stopped = true;      // the last picture is about to be taken again
      now += 1;
    }
    (void)pos;
    CHECK(stopped && q.made == 5 && q.shot == 4, "during the last picture's retake: %u made, %u counted", (unsigned)q.made, (unsigned)q.shot);
    q.abort();
  }

  // The limits on the settings.
  LiveWait bad; bad.stillLevel = 0; bad.strongLevel = 0; bad.maxExtraMs = 0; bad.quietMs = 0; bad.retakeMax = 0;
  sanitise(bad);
  CHECK(bad.stillLevel == LIVE_STILL_MIN && bad.maxExtraMs == 1000 && bad.quietMs == 50 && bad.retakeMax == 1, "live-wait settings are kept in range");
  LiveWait cross; cross.stillLevel = 900; cross.strongLevel = 500;
  sanitise(cross);
  CHECK(cross.strongLevel == 900, "the shaken line is never under the still line");

  // The rest level: the quietest five-second average of the last minute.
  RestLevel rest;
  CHECK(!rest.known() && stillLineInUse(300, rest.value()) == 300, "nothing heard yet: the setting stands");
  uint32_t t = 5000;
  for (int k = 0; k < 4000 / 30; k++, t += 30) rest.feed(t, 200);
  CHECK(!rest.known(), "four seconds is not yet enough");
  for (int k = 0; k < 20000 / 30; k++, t += 30) rest.feed(t, (k & 1) ? 190 : 210);
  CHECK(rest.known() && rest.value() >= 195 && rest.value() <= 205, "a rig at rest reading about 2 mg: %u", rest.value());
  CHECK(stillLineInUse(300, rest.value()) == 300, "a setting well over the rest level stands");
  CHECK(stillLineInUse(170, rest.value()) >= 243 && stillLineInUse(170, rest.value()) <= 257, "a setting under the rest level is raised to a quarter over it (%u)", stillLineInUse(170, rest.value()));
  for (int k = 0; k < 30000 / 30; k++, t += 30) rest.feed(t, 900);        // half a minute of footsteps
  CHECK(rest.value() >= 195 && rest.value() <= 205, "half a minute of noise does not raise it: %u", rest.value());
  for (int k = 0; k < 70000 / 30; k++, t += 30) rest.feed(t, 900);        // a bench that now always hums
  CHECK(rest.value() >= 890 && rest.value() <= 910, "noise that never stops becomes the rest level: %u", rest.value());
  rest.feed(t + 10 * 60 * 1000, 300);                                     // after a long silence from the monitor, it starts again
  CHECK(!rest.known(), "a long gap starts it afresh");
}

static void lash() {
  const int32_t full = 400;                       // 200 on the MJKZZ's scale
  Lash l;
  CHECK(l.owed(+1, full) == 0, "the first move owes nothing");
  l.took(+1, 0, full);
  CHECK(l.owed(+1, full) == 0, "nor does another the same way");
  CHECK(l.owed(-1, full) == full, "a reversal owes all of it, got %d", l.owed(-1, full));
  l.took(-1, 96, full);                           // stopped after 96 ticks of the 400
  CHECK(l.owed(-1, full) == full - 96, "stopped part-way, the same way still owes the rest: %d", l.owed(-1, full));
  CHECK(l.owed(+1, full) == 96, "and turning back owes only what was taken: %d", l.owed(+1, full));
  l.took(-1, full - 96, full);
  CHECK(l.owed(-1, full) == 0 && l.owed(+1, full) == full, "taken up in full, it bears the other way");
  l.took(-1, 5000, full);
  CHECK(l.owed(+1, full) == full, "taking more than there is changes nothing");
  CHECK(l.owed(+1, 100) == 100 && l.owed(-1, 100) == 0, "a smaller backlash setting pulls the place inside it");
  Lash z;
  CHECK(z.owed(-1, 0) == 0 && z.owed(+1, 0) == 0, "no backlash set, nothing owed either way");
  Lash n; n.owed(-1, full);
  CHECK(n.owed(+1, full) == full, "a first move the other way starts from the other side");

  // A shot count set by hand survives settings that don't move the grid.
  Settings s = defaults();
  Job j; j.start = 0; j.end = umToTicks(s, 100.0);
  stepFromShots(j, s, 100);
  CHECK(j.shots == 100, "100 shots asked for, got %u", j.shots);
  adjust(s, j, IT_PITCH, +1); adjust(s, j, IT_TREV, +1); adjust(s, j, IT_WAIT, +10); adjust(s, j, IT_SNAP, -100);
  CHECK(j.shots == 100, "and still 100 after pitch, steps per turn, wait and snap were changed: %u", j.shots);
  CHECK(s.snapMs == SNAP_MS_MIN, "snap stops at %u ms, got %u", SNAP_MS_MIN, s.snapMs);
}

static void names() {
  for (uint8_t a = 0; a < ACT_COUNT; a++) CHECK(actionName(a)[0] != '?', "action %u has a name", a);
  for (uint8_t i = 0; i < IT_COUNT; i++) CHECK(itemName(i)[0] != '?', "item %u has a name", i);
  CHECK(IT_COUNT == ITEMS_PER_PAGE * PAGES, "three full pages of settings");
}

static void travel() {
  uint8_t why = 9;
  // Not homed and no guard: as on the MJKZZ, anything goes.
  Travel t;
  CHECK(travelAllowed(t, 0, +5000, why) == 5000 && why == TRAVEL_FREE, "not homed, no guard: free");
  CHECK(travelAllowed(t, 0, -5000, why) == -5000 && why == TRAVEL_FREE, "not homed, no guard: free the other way");
  CHECK(travelInside(t, 123456, why) && why == TRAVEL_FREE, "not homed, no guard: any place will do for a stack");

  // A guard saved, but the rail not homed this session: nothing toward the specimen.
  t.guardSet = true; t.guard = 80000; t.awaySign = +1;
  CHECK(travelAllowed(t, 0, +10, why) == 0 && why == TRAVEL_NOT_HOMED, "guard set, not homed: no move toward the specimen");
  CHECK(travelAllowed(t, 0, -10, why) == -10 && why == TRAVEL_FREE, "guard set, not homed: away from it is fine");
  CHECK(!travelInside(t, 100, why) && why == TRAVEL_NOT_HOMED, "guard set, not homed: no stack");
  t.awaySign = -1;
  CHECK(travelAllowed(t, 0, -10, why) == 0 && why == TRAVEL_NOT_HOMED, "the same with the specimen on the minus side");
  CHECK(travelAllowed(t, 0, +10, why) == +10, "and away from it is plus");

  // Homed, home at the minus end (switch B), the specimen toward plus.
  t = Travel(); t.homed = true; t.awaySign = +1; t.homeStop = 640; t.guardSet = true; t.guard = 80000;
  CHECK(travelAllowed(t, 1280, +1000, why) == 1000 && why == TRAVEL_FREE, "inside: all of it");
  CHECK(travelAllowed(t, 79000, +5000, why) == 1000 && why == TRAVEL_AT_GUARD, "cut short at the guard");
  CHECK(travelAllowed(t, 80000, +1, why) == 0 && why == TRAVEL_AT_GUARD, "at the guard: no further");
  CHECK(travelAllowed(t, 80500, +1, why) == 0 && why == TRAVEL_AT_GUARD, "past the guard (it was set nearer since): no further");
  CHECK(travelAllowed(t, 80500, -300, why) == -300 && why == TRAVEL_FREE, "past the guard: back out is free");
  CHECK(travelAllowed(t, 1280, -5000, why) == -640 && why == TRAVEL_AT_HOME, "cut short at home");
  CHECK(travelAllowed(t, 640, -1, why) == 0 && why == TRAVEL_AT_HOME, "at home: no further back");
  CHECK(travelAllowed(t, 2000000000, -2100000000, why) == -1999999360 && why == TRAVEL_AT_HOME, "a very long run does not overflow");
  CHECK(travelInside(t, 640, why) && travelInside(t, 80000, why), "both ends are inside");
  CHECK(!travelInside(t, 639, why) && why == TRAVEL_AT_HOME, "behind home is outside");
  CHECK(!travelInside(t, 80001, why) && why == TRAVEL_AT_GUARD, "beyond the guard is outside");
  t.guardSet = false;
  CHECK(travelAllowed(t, 79000, +5000000, why) == 5000000 && why == TRAVEL_FREE, "no guard: toward the specimen is free");
  CHECK(travelInside(t, 99999999, why), "no guard: anywhere out from home will do");

  // The mirror image: home at the plus end (switch A), the specimen toward minus.
  t = Travel(); t.homed = true; t.awaySign = -1; t.homeStop = -640; t.guardSet = true; t.guard = -80000;
  CHECK(travelAllowed(t, -1280, -1000, why) == -1000 && why == TRAVEL_FREE, "mirror: inside");
  CHECK(travelAllowed(t, -79000, -5000, why) == -1000 && why == TRAVEL_AT_GUARD, "mirror: cut short at the guard");
  CHECK(travelAllowed(t, -1280, +5000, why) == +640 && why == TRAVEL_AT_HOME, "mirror: cut short at home");
  CHECK(travelAllowed(t, -640, +1, why) == 0 && why == TRAVEL_AT_HOME, "mirror: at home");
  CHECK(travelInside(t, -640, why) && travelInside(t, -80000, why) && !travelInside(t, -639, why) && !travelInside(t, -80001, why), "mirror: the ends");
  // The home stop holds with no guard set as well (a mistake here once passed every other check).
  t = Travel(); t.homed = true; t.awaySign = +1; t.homeStop = 640;
  CHECK(travelAllowed(t, 1280, -5000, why) == -640 && why == TRAVEL_AT_HOME, "no guard: still cut short at home");
  CHECK(travelAllowed(t, 640, -1, why) == 0 && why == TRAVEL_AT_HOME, "no guard: at home, no further back");
  // One tick short of a limit, a move of two is cut to one, at each end and each way round.
  t.guardSet = true; t.guard = 80000;
  CHECK(travelAllowed(t, 79999, +2, why) == +1 && why == TRAVEL_AT_GUARD, "one tick of room at the guard");
  CHECK(travelAllowed(t, 641, -2, why) == -1 && why == TRAVEL_AT_HOME, "one tick of room at home");
  t = Travel(); t.homed = true; t.awaySign = -1; t.homeStop = -640; t.guardSet = true; t.guard = -80000;
  CHECK(travelAllowed(t, -79999, -2, why) == -1 && why == TRAVEL_AT_GUARD, "mirror: one tick of room at the guard");
  CHECK(travelAllowed(t, -641, +2, why) == +1 && why == TRAVEL_AT_HOME, "mirror: one tick of room at home");

  // Both ways round, with and without a guard: what is allowed never runs the
  // other way, never goes further than asked, says why when it is cut short,
  // and a move that starts inside the limits ends inside them.
  for (uint8_t homeEnd = 1; homeEnd <= 2; homeEnd++)
    for (int guarded = 0; guarded <= 1; guarded++) {
      const int away = homeAwaySign(homeEnd);
      const Travel tr = travelHomedOn(homeEnd, 640, guarded != 0, away * 80000);
      CHECK(tr.awaySign == away && tr.homeStop == away * 640, "limits for home switch %u point away from it", (unsigned)homeEnd);
      for (int32_t out = -3000; out <= 90000; out += 1777) {          // how far out from home, toward the specimen
        const int32_t pos = away * out;
        uint8_t in0;
        const bool inside = travelInside(tr, pos, in0);
        for (int32_t ticks = -100000; ticks <= 100000; ticks += 4999) {
          const int32_t got = travelAllowed(tr, pos, ticks, why);
          CHECK((ticks >= 0 ? (got >= 0 && got <= ticks) : (got <= 0 && got >= ticks)), "from %d by %d gave %d", pos, ticks, got);
          if (got != ticks) CHECK(why != TRAVEL_FREE, "a shortened move says why (from %d by %d)", pos, ticks);
          uint8_t in1;
          if (inside) CHECK(travelInside(tr, pos + got, in1), "home %u, guard %d: from %d by %d ends outside, at %d", (unsigned)homeEnd, guarded, pos, ticks, pos + got);
        }
      }
      // A move in the seek direction is the one the home stop limits; one the other way, the guard.
      const int seek = homeSeekSign(homeEnd);
      CHECK(travelAllowed(tr, away * 1000, seek * 100000, why) == seek * 360 && why == TRAVEL_AT_HOME, "home %u: toward the switch stops at the home stop", (unsigned)homeEnd);
      if (guarded) CHECK(travelAllowed(tr, away * 1000, away * 100000, why) == away * 79000 && why == TRAVEL_AT_GUARD, "home %u: toward the specimen stops at the guard", (unsigned)homeEnd);
    }
  // Switch A is the plus end, and DIR high is what drives toward it.
  CHECK(homeSeekSign(1) == +1 && homeSeekSign(2) == -1 && homeAwaySign(1) == -1 && homeAwaySign(2) == +1, "which way home is");
  CHECK(dirLineHigh(homeSeekSign(1)) && !dirLineHigh(homeSeekSign(2)), "DIR is high seeking switch A and low seeking switch B");
  CHECK(!dirLineHigh(homeAwaySign(1)) && dirLineHigh(homeAwaySign(2)), "and the other way coming back off it");
}

int main() {
  units(); waitAndSupply(); sqrtCheck(); ramps(); jobs(); sequence(); liveWait(); lash(); travel(); names();
  printf("%d checks, %d failed\n", checks, failures);
  return failures ? 1 : 0;
}
