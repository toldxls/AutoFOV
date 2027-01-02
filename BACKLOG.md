# AutoFOV backlog

Open items that have survived at least one review. Update this file in the same
commit that fixes (or deliberately closes) an item. Not a firmware path — edits
here never bump the version.

## Investigating

- **Socket drops — believed solved 9/20/26, confirm on hardware.** The "periodic
  blackouts" were the BROWSER: a hidden (or fully covered) dashboard tab is
  throttled and then frozen (Chrome wakes a frozen tab ~10 s every 15 min), stops
  reading its socket, the device's queue fills and its stall watchdog closes the
  client. An overnight forgotten tab logged 40 drops / 33 stall closes; "link died
  after 0.0 s silent" rows were buffered frames delivered just before the close
  event on a wake. Fix: background mode (`{"bg":1}` after 30 s hidden — no fast
  telemetry or vib spectrum for that client) + drops from a long-hidden tab are
  labelled `tab idle`. **To confirm:** leave a tab hidden overnight on the new
  build — expect few or no rows, all greyed, and `stall closes` near 0.
  9/20 daytime on v12.7.42: `stall closes 0` (was 33) — confirmed. The remaining
  `tab idle` rows were the page's own dead-link check firing on a frozen tab's
  wake, before the buffered frames were delivered (fixed: a long timer gap now
  refreshes the window on hidden tabs too).
  **Not chasing:** an instant `1006 … after 0.0 s silent` on a live socket, 1–2 a
  day (plus one 18-drop burst on 9/19, 17:41–17:45), reconnects in ~2 s, nothing
  lost, device healthy. Only Chrome's DevTools console can say why; reopen only
  if the rate climbs.
- **Socket drop BURSTS (reopened 11/26/26).** 9 instant 1006s in a minute on
  11/15, 8 in four minutes on 11/26, each reconnect dying seconds later; device
  counted plain disconnects (0 stall closes, 0 wifi drops). Not the library's
  queue-full path (it discards, never closes) and not the 18 s ACK timeout.
  The device now files why each socket ended (`/diag` `wsEnds`: lwIP err −14
  peer reset / −13 local abort, ACK timeout, browser close code) — SOCKET →
  COPY prints them as `device end:` lines. **Next:** read them after a burst.
- **Web server stopped accepting connections (12/24/26), cause unknown.** On
  12.7.71, within its first hour: the device answered ping and mDNS but every
  TCP connect to port 80 timed out (no refusal), so Update from GitHub failed
  with "Auth failed: signal timed out". No panic or watchdog reset was logged,
  so the AsyncTCP task wasn't stuck in a handler; the likeliest reading is
  connections piling up until lwIP had no slot for a new one. A power cycle
  cleared it and wiped the RAM counters. 12.7.71 was the first build to run the
  11/26 `wsEnds` code (it re-points each WebSocket's onError/onTimeout), which
  makes that the suspect, but the replacements match the library's handlers and
  nothing in a read-through explains it. 12.7.70 ran 271 h and 566 h without
  this. Added: `netWatchTick()` counts lwIP's open connections and the port-80
  listener backlog every 5 s; a count that stays high for a minute files a
  record in NVS `diag` (`nw*`) listing every open connection, and DIAGNOSTICS →
  COPY prints it. **Unproven:** that a full table is what happened — a wedge
  that leaves no record rules it out. **Next:** read the record after the next
  wedge, or catch it on Serial before rebooting.
- **TOF wedged until reboot (11/26/26), trigger unknown.** Chip powered but
  silent through self-heals, sleep/wake and an OTA restart — none of which
  reset the chip (XSHUT is not wired). Added: full re-init with a chip soft
  reset after 30 s of silence, a persisted silent-episode record (NVS `diag`
  `tf*`, with the chip's registers before the reset) and a live PROBE, both on
  the web TOF HEALTH screen. **Unproven:** that the soft reset revives a chip in
  that state — a record ending `NOT recovered` means wire XSHUT to a GPIO.
- **sensorTask heartbeat stalls > 6 s** (I²C stall that self-recovers). The
  self-heal reboot is disabled for this reason (`loop()` F3 block). Root cause
  unknown. Added 1/2/27: every take of `i2cMutex` goes through `i2cLock()`,
  which names the piece of code that has the bus, and each stall over 2 s
  files a record (RAM, the last 8, cleared by a restart): what the ToF task
  was doing, who had the bus and for how long, how the slowest ToF cycle
  spent its time (wait for the bus, ready check, frame read, restart), the
  driver's error codes, and the longest gap in `loop()`. `/diag` has it under
  `i2c`; DIAGNOSTICS → COPY prints it, with the longest each piece of code has
  kept the bus. **Unproven:** all of it; built, not yet run on the instrument.
  **Next:** flash it, wait for a stall, and read the record. It settles which
  of three different faults this is:
  - the ToF task *waiting for the bus* while something in `loop()` keeps it
    (the record names what) → shorten that hold;
  - the ToF task *inside a driver call* for seconds, holding the bus itself
    → failed transactions adding up (each waits Wire's default 50 ms), so the
    bus or the chip is at fault: see the timeout and recovery items below;
  - the ToF task *between reads* with nobody on the bus → not I²C at all;
    look at what else runs on Core 0.

## I²C bus: what to do after the stall record has spoken (1/2/27)

The bus is not short of capacity: by the code it is busy about a tenth of the
time (the motion sensor's 416 samples a second are nearly all of it; the
all-in-one board's expander and charger chip add well under 1 %). Its weakness
is that one fault stops everything: one lock, and the ToF task waits for it
with no time limit. In order:

1. Read a stall record first (above). Nothing below is worth doing blind.
2. Cut the traffic that is free to cut (safe whatever the record says):
   - poll the ToF's data-ready at 20 to 25 Hz, not 100 (it makes 5 frames a
     second);
   - read the motion sensor's FIFO in one burst per pass, not one transaction
     a sample (check the FIFO address-wrap behaviour first);
   - in `vibTask`, copy the chunk out under the lock and do the per-sample
     maths after releasing it.
3. Contain a fault (also safe):
   - give the ToF task a bounded wait for the lock, so a stuck holder is a
     counted miss (`i2cMissed`) and not a frozen task;
   - set Wire's timeout on purpose, shorter than the default 50 ms;
   - clock the bus free when SDA is stuck low (`recoverI2CBus()` runs at
     start-up and after the all-in-one board's sensor power cycle, never on a
     live stall).
4. Split the bus, FeatherS3[D] only, and only if the record shows one device
   stalling another: the ToF and the motion sensor on the Feather's own QT
   socket (GPIO 15 and 16, a second I²C controller the board leaves free),
   the touch panel, expander and charger chip on the first. What it costs:
   the sensor cable plugs into the Feather and not the board, so the case
   opening moves; the board's `QT_OFF` switch no longer powers the sensors
   (the Feather has its own switched 3.3 V there; not looked into); the
   hand-wired instrument stays on one bus, so the code needs a bus per board.

## Needs a bench session

- TOF data-ready is polled at 100 Hz for a 5 Hz sensor (see the I²C list
  above, item 2).
- IMU FIFO is read one 7-byte word per I²C transaction; a burst read needs a
  check of the FIFO address-wrap behaviour first (same list).
- TFT layout eyes-on check from the 8/22/26 device-side batch (MEM_INFO rows,
  Z/T tags on MAIN, STACK DONE banner, REBOOT SURE?).
- Reviewed 10/11/26 (whole codebase, nine slices): `sensorTask` / `vibTask`
  internals, the TFT screen triads, the camera-trigger watcher, JSON builders
  vs the dashboard parser. The firmware↔dashboard contract was clean; the
  mediums shipped in v12.7.52 and the worthwhile lows in the following build.

## Open, low priority

- Captive-portal `/save` has no CSRF defence (a hostile tab in a browser that
  is on the setup AP can submit it). An `Origin` check is NOT safe as-is: `/`
  serves the form under whatever Host the OS probe used, so a legitimate
  Origin can be anything. Needs a per-boot form token, or `/` redirecting to
  `192.168.4.1` first — both want testing on iOS/Android/Windows portals.
- Published `firmware.bin` contains three `/Users/…/Arduino15/…` path strings
  (`-fmacro-prefix-map` via a build property; forces a full core rebuild).
- `web/recovery.html` loads esp-web-tools 10.4.0 from unpkg — pinned, not
  vendored. Vendoring `dist/web` into gh-pages needs a real USB flash to verify.
- Six `calibrations/tofdbg-2026-08-1[23]-*.json` dumps are tracked, so they
  publish to gh-pages. `git rm --cached` if unintended.
- `StaticJsonDocument<N>` / `DynamicJsonDocument(N)` sizes and the comments
  budgeting them are obsolete: the installed ArduinoJson is 7.x, which ignores N
  (elastic heap pool). Migrate to `JsonDocument` and drop the comments.
- Web `calPoints` / `calWidth` / `demarcDist` are accepted while a calibration
  is running on the TFT (only `calStart`/`calCapture`/imports are fenced).

- Possible issues from the 10/11/26 review, judged not worth a change yet:
  - `PSRAMCanvas16::begin()` failure only counts `allocFailCount`; the 42
    blit sites then dereference a NULL buffer (panic on the first repaint).
    Needs `ps_malloc` AND `malloc` to fail at boot — practically unreachable.
  - `tofTrendCheckpoint()` samples `tofTrendCount` once; a CLEAR landing in
    the same 5 s tick writes the pre-clear rows, which the next tick rewrites.
    Only a reboot inside that window resurrects cleared rows.
  - Cal-graph "outlier" marks fire at 1 σ (`|resid| > rmse`), so a healthy
    set shows about a third orange; the CAL_RUN mini-graph uses absolute
    0.015 / 0.03 mm thresholds instead. A semantics choice (2 σ, or the same
    absolute thresholds) — decide before changing.
  - The web `highRefl` command / `highReflMode` key are dead on the
    dashboard (kept for bench use); `hasCustomPw` and `stackStart.ep` are
    emitted but never read.
  - The CAL RUN "POINT n/N" counter is `#0000CD` on the dark themes — it
    mirrors the TFT's `COLOR_DARKBLUE`; change both sides or neither.
  - A refused rollback (inactive slot blank) sends no event; the dashboard's
    overlay gives up after 15 s with a "may have been refused" line.

## Accepted risks (deliberate — do not re-open without new information)

- No TLS, no flash encryption / secure boot (see the security notes in
  `AutoFOV_V12_wifi.ino`); power the device from a wall charger.
- A sniffed login exchange allows an offline guess of a SHORT custom password
  (HMAC-SHA256 challenge-response over plaintext HTTP). The 12-character default
  is out of reach; choose a long custom one.
- Login lockout can be dodged by rotating source IPs (6-slot table); the nonce
  ring can be flushed by spamming `/login-challenge`; the setup-AP code is 40
  bits; `otaRollback` needs only the session token; the web-server library
  parses request bodies before our handlers can authenticate them.
- The portal trims the WiFi passphrase: phone keyboards append a trailing space
  far more often than a passphrase legitimately starts or ends with one.
