// AutoFOV_V12_rm4.ino — sending the MJKZZ remote's codes through a Broadlink
// RM4 mini (a WiFi infrared blaster), and the dashboard's REMOTE panel.
//
// The hand-wired instrument talks to the MJKZZ controller by infrared from one
// small LED, and a missed STOP lets a stack run on. An RM4 mini on the same
// WiFi is a much stronger sender, so the AutoFOV can ask it to send instead.
// Which sender is used is a setting (the "route"): the board's own LED, the
// RM4, or both. If the RM4 is chosen and doesn't take a code, the LED sends it.
//
// The REMOTE panel is the MJKZZ remote on the phone: every one of its buttons.
// On the hand-wired instrument a button sends that button's code. On the
// all-in-one board, which is the controller itself, it simply does the action
// (carrier tab), and no infrared is involved.
//
// The packets are built and read by broadlink_core.h, which is tested on a
// computer against the python-broadlink library. THIS FILE HAS NOT TALKED TO A
// REAL RM4 YET: both of the owner's were locked when it was written (in the
// Broadlink app: the device, then the "..." menu, then turn "Lock device"
// off). A locked RM4 refuses the sign-in, and the panel says so.
//
// Everything here runs on Core 1 (loop() and wifiLoop()'s dispatcher), and
// waits for the RM4's answer: about 50 ms when all is well, up to a second or
// two when it has gone. Only rm4Json() runs on the AsyncTCP task, and it reads
// a copy kept for it.

static WiFiUDP     rmUdp;
static bool        rmUdpUp = false;
static bl::Session rmSes;                 // the RM4 in use
static IPAddress   rmIp;
static bool        rmChosen = false;
static char        rmName[24] = "";
static bool        rmLocked = false;
static int16_t     rmLastErr = 0;
static uint8_t     irRoute = 0;           // 0 the board's own LED, 1 the RM4, 2 both
static char        rmNote[80] = "";
static uint32_t    rmSent = 0, rmFailed = 0;

struct RmFound { bl::Session ses; uint32_t ip; char name[24]; bool locked; };
static RmFound rmFound[4];
static uint8_t rmFoundCount = 0;

static uint8_t  rmLearnAct = 0;           // the button being taught through the RM4, or 0
static uint32_t rmLearnUntilMs = 0, rmLearnPollMs = 0;

// A copy for the web task.
struct RmSnap {
  bool     carrier, wifi, chosen, locked, signedIn;
  uint8_t  route, learn, foundCount;
  int16_t  err;
  uint32_t ip, sent, failed;
  uint16_t type;
  uint8_t  mac[6];
  char     name[24], note[80];
  struct { uint32_t ip; uint16_t type; uint8_t mac[6]; bool locked; char name[24]; } found[4];
  uint16_t codes[rail::ACT_COUNT];
};
static RmSnap       rmSnap;
static portMUX_TYPE rmSnapMux = portMUX_INITIALIZER_UNLOCKED;

static void rmSay(const char* fmt, ...) {
  va_list ap; va_start(ap, fmt); vsnprintf(rmNote, sizeof rmNote, fmt, ap); va_end(ap);
  Serial.printf("[RM4] %s\n", rmNote);
}

static void rmAes(bool encrypt, const uint8_t key[16], const uint8_t iv[16], const uint8_t* in, uint8_t* out, size_t len) {
  mbedtls_aes_context c;
  mbedtls_aes_init(&c);
  uint8_t v[16];
  memcpy(v, iv, 16);                       // the library moves the IV along as it goes
  if (encrypt) mbedtls_aes_setkey_enc(&c, key, 128); else mbedtls_aes_setkey_dec(&c, key, 128);
  mbedtls_aes_crypt_cbc(&c, encrypt ? MBEDTLS_AES_ENCRYPT : MBEDTLS_AES_DECRYPT, len, v, in, out);
  mbedtls_aes_free(&c);
}

static bool rmNetUp() {
  if (WiFi.status() != WL_CONNECTED) return false;
  if (!rmUdpUp) rmUdpUp = rmUdp.begin(0) != 0;
  return rmUdpUp;
}
static void rmDrain() {
  uint8_t junk[64];
  while (rmUdp.parsePacket() > 0) while (rmUdp.available()) rmUdp.read(junk, sizeof junk);
}

// Sends a packet to the RM4 in use and waits for its answer. One retry.
static bool rmExchange(const uint8_t* req, size_t n, uint8_t* resp, size_t cap, size_t& got, uint32_t timeoutMs) {
  if (!rmNetUp()) return false;
  for (int attempt = 0; attempt < 2; attempt++) {
    rmDrain();
    if (!rmUdp.beginPacket(rmIp, bl::PORT)) continue;
    rmUdp.write(req, n);
    if (!rmUdp.endPacket()) continue;
    const uint32_t t0 = millis();
    while ((uint32_t)(millis() - t0) < timeoutMs) {
      if (rmUdp.parsePacket() > 0) {
        const int len = rmUdp.read(resp, cap);
        if (len > 0) { got = (size_t)len; return true; }
      }
      delay(2);
    }
  }
  return false;
}

static void rmSavePrefs() {
  Preferences p;
  if (!p.begin("rm4", false)) return;
  p.putUChar("route", irRoute);
  p.putBool("chosen", rmChosen);
  if (rmChosen) {
    p.putBytes("mac", rmSes.mac, 6);
    p.putUShort("type", rmSes.devtype);
    p.putUInt("ip", (uint32_t)rmIp);
    p.putString("name", rmName);
  }
  p.end();
}
static void rmLoadPrefs() {
  Preferences p;
  if (!p.begin("rm4", true)) return;
  irRoute = p.getUChar("route", 0);
  if (irRoute > 2) irRoute = 0;
  rmChosen = p.getBool("chosen", false);
  if (rmChosen) {
    memset(&rmSes, 0, sizeof rmSes);
    rmChosen = p.getBytes("mac", rmSes.mac, 6) == 6;
    rmSes.devtype = p.getUShort("type", 0);
    rmIp = IPAddress(p.getUInt("ip", 0));
    strlcpy(rmName, p.getString("name", "").c_str(), sizeof rmName);
    bl::reset(rmSes);
  }
  p.end();
}

// Looks for Broadlink devices on the network: about three quarters of a second.
// The one in use, if it answers, has its address refreshed (routers move them).
static void rmFind() {
  rmFoundCount = 0;
  if (!rmNetUp()) { rmSay("WiFi isn't connected, so the RM4 can't be looked for."); return; }
  const time_t now = time(nullptr);
  struct tm t;
  localtime_r(&now, &t);
  uint8_t hello[bl::HELLO_LEN];
  bl::buildHello(hello, (uint16_t)(t.tm_year + 1900), (uint8_t)(t.tm_mon + 1), (uint8_t)t.tm_mday, (uint8_t)(t.tm_wday ? t.tm_wday : 7), (uint8_t)t.tm_hour, (uint8_t)t.tm_min);
  rmDrain();
  const IPAddress everyone[2] = { IPAddress(255, 255, 255, 255), WiFi.broadcastIP() };
  for (const IPAddress& to : everyone) {
    if (rmUdp.beginPacket(to, bl::PORT)) { rmUdp.write(hello, sizeof hello); rmUdp.endPacket(); }
  }
  uint8_t r[160];
  const uint32_t t0 = millis();
  while ((uint32_t)(millis() - t0) < 750) {
    if (rmUdp.parsePacket() > 0) {
      const int len = rmUdp.read(r, sizeof r);
      RmFound f;
      if (len > 0 && rmFoundCount < 4 && bl::parseHello(r, (size_t)len, f.ses, f.name, sizeof f.name, f.locked)) {
        f.ip = (uint32_t)rmUdp.remoteIP();
        bool seen = false;
        for (uint8_t i = 0; i < rmFoundCount; i++) if (!memcmp(rmFound[i].ses.mac, f.ses.mac, 6)) seen = true;
        if (!seen) rmFound[rmFoundCount++] = f;
        if (rmChosen && !memcmp(f.ses.mac, rmSes.mac, 6)) {
          if ((uint32_t)rmIp != f.ip) { rmIp = IPAddress(f.ip); rmSavePrefs(); }
          rmLocked = f.locked;
        }
      }
    }
    delay(2);
  }
  if (!rmFoundCount) rmSay("No Broadlink device answered on this network.");
  else rmSay("Found %u Broadlink device%s.", (unsigned)rmFoundCount, rmFoundCount == 1 ? "" : "s");
}

static void rmUse(uint8_t index) {
  if (index >= rmFoundCount) return;
  rmSes = rmFound[index].ses;
  rmIp = IPAddress(rmFound[index].ip);
  strlcpy(rmName, rmFound[index].name, sizeof rmName);
  rmLocked = rmFound[index].locked;
  rmChosen = true;
  rmLastErr = 0;
  rmSavePrefs();
  if (rmLocked) rmSay("\"%s\" is locked. In the Broadlink app, open it and turn Lock device off.", rmName);
  else rmSay("Using \"%s\".", rmName);
}

// Signs in to the RM4 in use. If it doesn't answer where it was last seen, looks for it once.
static bool rmSignIn() {
  if (!rmChosen) { rmSay("No RM4 has been picked yet."); return false; }
  uint8_t req[bl::HEADER + bl::AUTH_PAYLOAD + 16], resp[160];
  size_t got = 0;
  for (int round = 0; round < 2; round++) {
    const size_t n = bl::buildAuth(rmSes, req, sizeof req, rmAes);
    if (n && rmExchange(req, n, resp, sizeof resp, got, 450)) {
      int16_t err = 0;
      if (bl::parseAuth(rmSes, resp, got, err, rmAes)) { rmLastErr = 0; rmLocked = false; return true; }
      rmLastErr = err;
      if (err == -1) { rmLocked = true; rmSay("\"%s\" refused the sign-in: it is locked. Turn Lock device off in the Broadlink app.", rmName); }
      else rmSay("\"%s\" answered the sign-in with error %d.", rmName, (int)err);
      return false;
    }
    if (round == 0) rmFind();              // its address may have changed
  }
  rmLastErr = -4000;
  rmSay("\"%s\" isn't answering.", rmName);
  return false;
}

// One command to the RM4 in use, signing in first if need be, and once more if
// the sign-in has run out. data gets what the reply carries.
static bool rmCommand(uint32_t command, const uint8_t* payload, size_t len, uint8_t* data, size_t cap, size_t& dataLen, bool quiet) {
  dataLen = 0;
  if (!rmSes.signedIn && !rmSignIn()) return false;
  uint8_t req[bl::HEADER + 128], resp[bl::HEADER + 320];
  for (int round = 0; round < 2; round++) {
    const size_t n = bl::buildCommand(rmSes, command, payload, len, req, sizeof req, rmAes);
    size_t got = 0;
    if (!n || !rmExchange(req, n, resp, sizeof resp, got, 450)) {
      rmSes.signedIn = false;
      rmLastErr = -4000;
      if (!quiet) rmSay("\"%s\" isn't answering.", rmName);
      return false;
    }
    int16_t err = 0;
    dataLen = bl::parseCommand(rmSes, resp, got, data, cap, err, rmAes);
    rmLastErr = err;
    if (err == 0) return true;
    if ((err == -7 || err == -1) && round == 0) { if (!rmSignIn()) return false; continue; }
    if (!quiet) rmSay("\"%s\": %s (error %d).", rmName, bl::errorText(err), (int)err);
    return false;
  }
  return false;
}

// Asks the RM4 to send one NEC code. True if it said it did.
static bool rmSendNec(uint16_t address, uint8_t command) {
  uint8_t ir[bl::NEC_IR_LEN], data[8];
  size_t dn = 0;
  const size_t n = bl::necToIr(address, command, ir);
  const bool ok = rmCommand(bl::CMD_SEND, ir, n, data, sizeof data, dn, false);
  if (ok) rmSent++; else rmFailed++;
  return ok;
}

// Sends one MJKZZ code (address 0) by whichever sender is chosen. If the RM4 is
// the choice and doesn't take it, the board's own LED sends it, so a STOP is
// never lost to a network hiccup.
void mjkzzSendCode(uint8_t command) {
  bool taken = false;
  if (irRoute != 0 && rmChosen) taken = rmSendNec(0x00, command);
  if (irRoute != 1 || !taken) irLed.sendNEC(irLed.encodeNEC(0x00, command));
}

// A button on the REMOTE panel.
void remoteAction(uint8_t act) {
  if (act == 0 || act >= rail::ACT_COUNT) return;
  if (boardIsCarrier()) { railAction(act); return; }          // this board is the controller: just do it
  if (act == rail::ACT_STOP)  { irSendStop(); return; }       // the STOP burst, and the dashboard's stack state
  if (act == rail::ACT_START) { irSendStart(); return; }
  const uint16_t code = remoteCodeGet(act);
  if (code == rail::IR_NO_CODE) { rmSay("The %s button's code isn't known yet. Teach it first.", rail::actionName(act)); return; }
  mjkzzSendCode((uint8_t)code);
}

// Teaching a button: the RM4 listens, and what it hears is read as an NEC code.
static void rmLearnBegin(uint8_t act) {
  rmLearnAct = 0;
  if (act == 0 || act >= rail::ACT_COUNT) { rmSay("Teaching cancelled."); return; }
  uint8_t data[8];
  size_t dn = 0;
  if (!rmCommand(bl::CMD_LEARN, nullptr, 0, data, sizeof data, dn, false)) return;
  rmLearnAct = act;
  rmLearnUntilMs = millis() + 20000;
  rmLearnPollMs = millis() + 600;
  rmSay("Point the MJKZZ remote at the RM4 and press %s.", rail::actionName(act));
}
static void rmLearnPoll(uint32_t now) {
  if (!rmLearnAct) return;
  if ((int32_t)(now - rmLearnUntilMs) >= 0) { rmSay("Nothing was heard for %s. Try again, closer to the RM4.", rail::actionName(rmLearnAct)); rmLearnAct = 0; return; }
  if ((int32_t)(now - rmLearnPollMs) < 0) return;
  rmLearnPollMs = now + 500;
  uint8_t data[300];
  size_t dn = 0;
  if (!rmCommand(bl::CMD_CHECK, nullptr, 0, data, sizeof data, dn, true)) {
    if (rmLastErr == -4000) { rmSay("\"%s\" stopped answering while listening.", rmName); rmLearnAct = 0; }
    return;                                                    // otherwise: nothing heard yet
  }
  uint16_t address = 0;
  uint8_t command = 0;
  if (!bl::irToNec(data, dn, address, command)) { rmSay("That wasn't a code of the kind the MJKZZ remote sends. Press %s again.", rail::actionName(rmLearnAct)); return; }
  remoteCodeSet(rmLearnAct, command);
  rmSay("The %s button is code 0x%02X.", rail::actionName(rmLearnAct), command);
  rmLearnAct = 0;
}

// Commands from the dashboard: {"remote": "..."}. Runs on Core 1.
void rm4Command(const char* val) {
  char buf[48];
  strlcpy(buf, val, sizeof buf);
  char* arg = strchr(buf, ':');
  if (arg) *arg++ = 0;
  const int n = arg ? atoi(arg) : 0;
  if (!strcmp(buf, "act"))        remoteAction((uint8_t)n);
  else if (!strcmp(buf, "find"))  rmFind();
  else if (!strcmp(buf, "use"))   { rmUse((uint8_t)n); if (rmChosen && !rmLocked) rmSignIn(); }
  else if (!strcmp(buf, "drop"))  { rmChosen = false; rmSes.signedIn = false; rmName[0] = 0; if (irRoute) irRoute = 0; rmSavePrefs(); rmSay("The RM4 is no longer used; the board's own LED sends."); }
  else if (!strcmp(buf, "route")) {
    if (n < 0 || n > 2) return;
    if (n && !rmChosen) { rmSay("Pick an RM4 first."); return; }
    irRoute = (uint8_t)n;
    rmSavePrefs();
    rmSay(n == 0 ? "Codes go out from the board's own LED." : n == 1 ? "Codes go out through the RM4 (the board's LED steps in if it doesn't answer)." : "Codes go out from both.");
  }
  else if (!strcmp(buf, "learn")) {
    if (boardIsCarrier()) { char c[16]; snprintf(c, sizeof c, "learn:%d", n); carrierCommand(c); }   // its own receiver listens
    else rmLearnBegin((uint8_t)n);
  }
  else if (!strcmp(buf, "unset")) { if (n > 0 && n < rail::ACT_COUNT) remoteCodeSet((uint8_t)n, rail::IR_NO_CODE); }
  else if (!strcmp(buf, "code")) {                              // code:<button>=<hex>, typed in by hand
    char* eq = arg ? strchr(arg, '=') : nullptr;
    if (!eq || n <= 0 || n >= rail::ACT_COUNT) return;
    const long v = strtol(eq + 1, nullptr, 16);
    if (v >= 0 && v <= 0xFF) remoteCodeSet((uint8_t)n, (uint16_t)v);
  }
}

void rm4Setup() {
  bl::reset(rmSes);
  rmLoadPrefs();
  if (!boardIsCarrier()) remoteCodesLoad();                    // the carrier tab loads them itself on its board
}

void rm4Loop() {
  const uint32_t now = millis();
  rmLearnPoll(now);
  static uint32_t snapMs = 0;
  if ((uint32_t)(now - snapMs) < 200) return;
  snapMs = now;
  static RmSnap s;
  s.carrier = boardIsCarrier(); s.wifi = WiFi.status() == WL_CONNECTED; s.chosen = rmChosen; s.locked = rmLocked;
  s.signedIn = rmSes.signedIn; s.route = irRoute; s.learn = boardIsCarrier() ? carrierLearning() : rmLearnAct;
  s.foundCount = rmFoundCount; s.err = rmLastErr; s.ip = (uint32_t)rmIp; s.sent = rmSent; s.failed = rmFailed;
  s.type = rmSes.devtype; memcpy(s.mac, rmSes.mac, 6);
  memcpy(s.name, rmName, sizeof s.name); memcpy(s.note, rmNote, sizeof s.note);
  for (uint8_t i = 0; i < 4; i++) {
    s.found[i].ip = rmFound[i].ip; s.found[i].type = rmFound[i].ses.devtype; s.found[i].locked = rmFound[i].locked;
    memcpy(s.found[i].mac, rmFound[i].ses.mac, 6); memcpy(s.found[i].name, rmFound[i].name, sizeof s.found[i].name);
  }
  for (uint8_t a = 0; a < rail::ACT_COUNT; a++) s.codes[a] = remoteCodeGet(a);
  portENTER_CRITICAL(&rmSnapMux);
  rmSnap = s;
  portEXIT_CRITICAL(&rmSnapMux);
}

// For the dashboard (GET /remote). Runs on the AsyncTCP task.
void rm4Json(String& out) {
  static RmSnap s;
  portENTER_CRITICAL(&rmSnapMux);
  s = rmSnap;
  portEXIT_CRITICAL(&rmSnapMux);
  JsonDocument doc;
  doc["carrier"] = s.carrier ? 1 : 0;
  doc["wifi"] = s.wifi;
  doc["route"] = s.route;
  doc["learn"] = s.learn;
  doc["note"] = s.note;
  // The device's address on the network is written device-first, so its tail is its first three bytes.
  char mac[10];
  JsonObject r = doc["rm4"].to<JsonObject>();
  r["chosen"] = s.chosen;
  if (s.chosen) {
    snprintf(mac, sizeof mac, "%02x:%02x:%02x", s.mac[2], s.mac[1], s.mac[0]);
    r["name"] = s.name;  r["ip"] = IPAddress(s.ip).toString();  r["mac"] = mac;  r["type"] = s.type;
    r["locked"] = s.locked;  r["signedIn"] = s.signedIn;  r["err"] = s.err;  r["sent"] = s.sent;  r["failed"] = s.failed;
  }
  JsonArray f = doc["found"].to<JsonArray>();
  for (uint8_t i = 0; i < s.foundCount && i < 4; i++) {
    JsonObject o = f.add<JsonObject>();
    snprintf(mac, sizeof mac, "%02x:%02x:%02x", s.found[i].mac[2], s.found[i].mac[1], s.found[i].mac[0]);
    o["i"] = i;  o["name"] = s.found[i].name;  o["ip"] = IPAddress(s.found[i].ip).toString();  o["mac"] = mac;
    o["type"] = s.found[i].type;  o["locked"] = s.found[i].locked;
    o["inUse"] = s.chosen && !memcmp(s.found[i].mac, s.mac, 6);
  }
  JsonArray codes = doc["codes"].to<JsonArray>();
  for (uint8_t a = 1; a < rail::ACT_COUNT; a++) {
    JsonObject c = codes.add<JsonObject>();
    c["a"] = a;  c["n"] = rail::actionName(a);
    if (s.codes[a] != rail::IR_NO_CODE) c["c"] = s.codes[a];
  }
  serializeJson(doc, out);
}
