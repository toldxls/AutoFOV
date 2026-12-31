// broadlink_core.h — talking to a Broadlink RM4 mini (a WiFi infrared blaster),
// with no network or hardware in it.
//
// The AutoFOV asks the RM4 to send the MJKZZ remote's codes, and to learn them.
// This file only builds and reads the packets; AutoFOV_V12_rm4.ino sends them.
// It is plain C++ that also compiles on a computer, where
// tools/test_broadlink_core.sh checks every packet byte for byte against the
// python-broadlink library, which is where the protocol was read from.
//
// The protocol, in short: UDP to port 80. Every packet has a 0x38-byte header
// and an AES-128-CBC payload. A device is found by a broadcast "hello", signed
// in to once ("auth", which hands back a session key and id), and then sent
// commands. A device that is LOCKED in the Broadlink app refuses the sign-in.
#pragma once
#include <stdint.h>
#include <stddef.h>
#include <string.h>

namespace bl {

// AES-128-CBC over whole 16-byte blocks, no padding. The caller supplies it
// (mbedTLS on the device, the system's on a computer).
typedef void (*AesFn)(bool encrypt, const uint8_t key[16], const uint8_t iv[16], const uint8_t* in, uint8_t* out, size_t len);

constexpr size_t   HEADER = 0x38;
constexpr uint16_t PORT = 80;
constexpr size_t   HELLO_LEN = 0x30, AUTH_PAYLOAD = 0x50, MAX_PACKET = 512;

static const uint8_t INIT_KEY[16] = { 0x09, 0x76, 0x28, 0x34, 0x3f, 0xe9, 0x9e, 0x23, 0x76, 0x5c, 0x15, 0x13, 0xac, 0xcf, 0x8b, 0x02 };
static const uint8_t INIT_IV[16]  = { 0x56, 0x2e, 0x17, 0x99, 0x6d, 0x09, 0x3d, 0x28, 0xdd, 0xb3, 0xba, 0x69, 0x5a, 0x2e, 0x6f, 0x58 };

// The device's commands (inside packet type 0x6A).
constexpr uint32_t CMD_SEND = 0x02, CMD_LEARN = 0x03, CMD_CHECK = 0x04;

struct Session {
  uint8_t  mac[6];       // as the device gave it in its hello reply (bytes 0x3A..0x3F)
  uint16_t devtype;
  uint16_t count;        // goes up with every packet sent
  uint32_t id;           // 0 until signed in
  uint8_t  key[16];
  bool     signedIn;
};

inline void reset(Session& s) { s.id = 0; s.signedIn = false; memcpy(s.key, INIT_KEY, 16); }

// The RM4 family wraps its commands with a length; the older RM mini 3 does not.
inline bool rm4Framing(uint16_t devtype) {
  static const uint16_t OLD[] = { 0x2712, 0x272A, 0x2737, 0x273D, 0x277C, 0x2783, 0x2787, 0x278B, 0x278F, 0x2797, 0x279D, 0x27A1, 0x27A6,
                                  0x27A9, 0x27B7, 0x27C2, 0x27C3, 0x27C7, 0x27CC, 0x27CD, 0x27D0, 0x27D1, 0x27D3, 0x27DC, 0x27DE };
  for (uint16_t t : OLD) if (t == devtype) return false;
  return true;
}

inline uint16_t sum16(const uint8_t* p, size_t n) {
  uint32_t s = 0xBEAF;
  for (size_t i = 0; i < n; i++) s += p[i];
  return (uint16_t)s;
}

// ── finding a device ─────────────────────────────────────────────────────────
// The broadcast that every Broadlink device on the network answers.
inline size_t buildHello(uint8_t* out, uint16_t year, uint8_t month, uint8_t day, uint8_t weekday, uint8_t hour, uint8_t minute) {
  memset(out, 0, HELLO_LEN);
  out[0x0C] = (uint8_t)year; out[0x0D] = (uint8_t)(year >> 8);
  out[0x0E] = minute; out[0x0F] = hour; out[0x10] = (uint8_t)(year % 100); out[0x11] = weekday; out[0x12] = day; out[0x13] = month;
  out[0x26] = 6;
  const uint16_t c = sum16(out, HELLO_LEN);
  out[0x20] = (uint8_t)c; out[0x21] = (uint8_t)(c >> 8);
  return HELLO_LEN;
}

// Reads a hello reply into a fresh session. name gets the device's name.
inline bool parseHello(const uint8_t* r, size_t n, Session& s, char* name, size_t nameCap, bool& locked) {
  if (n < 0x40) return false;
  memset(&s, 0, sizeof s);
  s.devtype = (uint16_t)(r[0x34] | (r[0x35] << 8));
  memcpy(s.mac, r + 0x3A, 6);
  reset(s);
  size_t k = 0;
  for (size_t i = 0x40; i < n && r[i] && k + 1 < nameCap; i++) name[k++] = (r[i] >= 32 && r[i] < 127) ? (char)r[i] : '?';
  if (nameCap) name[k] = 0;
  locked = n > 0x7F && r[0x7F] != 0;
  return true;
}

// ── packets ──────────────────────────────────────────────────────────────────
// Wraps a payload in the header, encrypted with the session's present key.
// Returns the packet's length, or 0 if it would not fit.
inline size_t buildPacket(Session& s, uint16_t type, const uint8_t* payload, size_t len, uint8_t* out, size_t cap, AesFn aes) {
  const size_t padded = (len + 15) & ~(size_t)15;
  if (HEADER + padded > cap || padded > MAX_PACKET) return 0;
  s.count = (uint16_t)((s.count + 1) | 0x8000);
  memset(out, 0, HEADER);
  static const uint8_t MAGIC[8] = { 0x5a, 0xa5, 0xaa, 0x55, 0x5a, 0xa5, 0xaa, 0x55 };
  memcpy(out, MAGIC, 8);
  out[0x24] = (uint8_t)s.devtype; out[0x25] = (uint8_t)(s.devtype >> 8);
  out[0x26] = (uint8_t)type;      out[0x27] = (uint8_t)(type >> 8);
  out[0x28] = (uint8_t)s.count;   out[0x29] = (uint8_t)(s.count >> 8);
  memcpy(out + 0x2A, s.mac, 6);
  out[0x30] = (uint8_t)s.id; out[0x31] = (uint8_t)(s.id >> 8); out[0x32] = (uint8_t)(s.id >> 16); out[0x33] = (uint8_t)(s.id >> 24);
  const uint16_t pc = sum16(payload, len);
  out[0x34] = (uint8_t)pc; out[0x35] = (uint8_t)(pc >> 8);
  uint8_t plain[MAX_PACKET];
  memset(plain, 0, padded);
  memcpy(plain, payload, len);
  if (padded) aes(true, s.key, INIT_IV, plain, out + HEADER, padded);
  const uint16_t c = sum16(out, HEADER + padded);
  out[0x20] = (uint8_t)c; out[0x21] = (uint8_t)(c >> 8);
  return HEADER + padded;
}

// Is this a whole, undamaged reply? err gets the device's verdict: 0 is "done",
// -1 "sign-in refused" (the device is locked), -7 "sign in again".
inline bool checkReply(const uint8_t* r, size_t n, int16_t& err) {
  if (n < 0x30) return false;
  uint32_t s = 0xBEAF;
  for (size_t i = 0; i < n; i++) if (i != 0x20 && i != 0x21) s += r[i];
  if ((uint16_t)s != (uint16_t)(r[0x20] | (r[0x21] << 8))) return false;
  err = (int16_t)(r[0x22] | (r[0x23] << 8));
  return true;
}

// Decrypts a reply's payload into out. Returns its length (whole blocks).
inline size_t openReply(const Session& s, const uint8_t* r, size_t n, uint8_t* out, size_t cap, AesFn aes) {
  if (n <= HEADER) return 0;
  const size_t len = (n - HEADER) & ~(size_t)15;
  if (!len || len > cap) return 0;
  aes(false, s.key, INIT_IV, r + HEADER, out, len);
  return len;
}

// ── signing in ───────────────────────────────────────────────────────────────
inline size_t buildAuth(Session& s, uint8_t* out, size_t cap, AesFn aes) {
  reset(s);
  uint8_t p[AUTH_PAYLOAD];
  memset(p, 0, sizeof p);
  memset(p + 0x04, 0x31, 16);
  p[0x1E] = 0x01; p[0x2D] = 0x01;
  memcpy(p + 0x30, "Test 1", 6);
  return buildPacket(s, 0x65, p, sizeof p, out, cap, aes);
}
// Takes the session id and key from the reply. err is as for checkReply.
inline bool parseAuth(Session& s, const uint8_t* r, size_t n, int16_t& err, AesFn aes) {
  if (!checkReply(r, n, err) || err != 0) return false;
  uint8_t p[64];
  if (openReply(s, r, n, p, sizeof p, aes) < 0x14) return false;
  s.id = (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
  memcpy(s.key, p + 4, 16);
  s.signedIn = true;
  return true;
}

// ── commands ─────────────────────────────────────────────────────────────────
inline size_t buildCommand(Session& s, uint32_t command, const uint8_t* data, size_t len, uint8_t* out, size_t cap, AesFn aes) {
  uint8_t p[MAX_PACKET];
  size_t k = 0;
  if (len + 8 > sizeof p) return 0;
  if (rm4Framing(s.devtype)) { const uint16_t l = (uint16_t)(len + 4); p[k++] = (uint8_t)l; p[k++] = (uint8_t)(l >> 8); }
  p[k++] = (uint8_t)command; p[k++] = (uint8_t)(command >> 8); p[k++] = (uint8_t)(command >> 16); p[k++] = (uint8_t)(command >> 24);
  if (len) memcpy(p + k, data, len);
  return buildPacket(s, 0x6A, p, k + len, out, cap, aes);
}
// The data a command's reply carries (for CMD_CHECK, the learned infrared packet).
// Returns its length; err is as for checkReply (-5 or -10 while nothing has been learned yet).
inline size_t parseCommand(const Session& s, const uint8_t* r, size_t n, uint8_t* data, size_t cap, int16_t& err, AesFn aes) {
  if (!checkReply(r, n, err) || err != 0) return 0;
  uint8_t p[MAX_PACKET];
  const size_t got = openReply(s, r, n, p, sizeof p, aes);
  if (!got) return 0;
  size_t from = 4, to = got;
  if (rm4Framing(s.devtype)) {
    const size_t plen = (size_t)(p[0] | (p[1] << 8));
    from = 6; to = plen + 2;
    if (to > got) to = got;
  }
  if (to <= from) return 0;
  const size_t len = to - from;
  if (len > cap) return 0;
  memcpy(data, p + from, len);
  return len;
}

// ── infrared packets ─────────────────────────────────────────────────────────
// Broadlink writes an infrared signal as a run of on and off times, each in
// units of 32.84 microseconds: one byte, or 0x00 and two bytes for long ones.
inline void irPut(uint8_t* out, size_t& k, uint32_t us) {
  const uint32_t t = (uint32_t)(((uint64_t)us * 100u) / 3284u);
  if (t > 255) { out[k++] = 0; out[k++] = (uint8_t)(t >> 8); }
  out[k++] = (uint8_t)t;
}
constexpr size_t NEC_IR_LEN = 4 + 4 + 64 + 1 + 3 + 4;      // room for one NEC frame, with a little over

// One NEC frame as a Broadlink infrared packet. address is 8 bits (sent with
// its inverse, as the MJKZZ remote does) or 16 (sent whole). Returns the length.
inline size_t necToIr(uint16_t address, uint8_t command, uint8_t* out) {
  const uint8_t b[4] = { (uint8_t)address, (uint8_t)(address > 0xFF ? address >> 8 : ~address), command, (uint8_t)~command };
  size_t k = 4;
  irPut(out, k, 9000); irPut(out, k, 4500);
  for (int i = 0; i < 32; i++) {
    irPut(out, k, 562);
    irPut(out, k, ((b[i / 8] >> (i % 8)) & 1) ? 1687 : 562);
  }
  irPut(out, k, 562);
  out[k++] = 0x00; out[k++] = 0x0D; out[k++] = 0x05;          // the long silence a learned code ends with
  const size_t len = k - 4;
  out[0] = 0x26; out[1] = 0x00; out[2] = (uint8_t)len; out[3] = (uint8_t)(len >> 8);
  return k;
}

// Reads a learned infrared packet as an NEC frame. Returns false if it is not one.
inline bool irToNec(const uint8_t* d, size_t n, uint16_t& address, uint8_t& command) {
  if (n < 8 || d[0] != 0x26) return false;
  size_t end = (size_t)(d[2] | (d[3] << 8)) + 4;
  if (end > n) end = n;
  uint32_t times[80];
  size_t count = 0, i = 4;
  while (i < end && count < 80) {
    uint32_t t = d[i++];
    if (t == 0) { if (i + 1 >= end) break; t = (uint32_t)((d[i] << 8) | d[i + 1]); i += 2; }
    times[count++] = (uint32_t)(((uint64_t)t * 3284u) / 100u);
  }
  if (count < 67) return false;
  if (times[0] < 7500 || times[0] > 10500 || times[1] < 3600 || times[1] > 5400) return false;   // 9 ms on, 4.5 ms off
  uint8_t b[4] = { 0, 0, 0, 0 };
  for (int bit = 0; bit < 32; bit++) {
    const uint32_t on = times[2 + bit * 2], off = times[3 + bit * 2];
    if (on < 250 || on > 950) return false;
    if (off > 1100 && off < 2300) b[bit / 8] |= (uint8_t)(1u << (bit % 8));
    else if (off < 250 || off > 1100) return false;
  }
  if ((uint8_t)(b[2] ^ b[3]) != 0xFF) return false;
  command = b[2];
  address = ((uint8_t)(b[0] ^ b[1]) == 0xFF) ? b[0] : (uint16_t)(b[0] | (b[1] << 8));
  return true;
}

inline const char* errorText(int16_t err) {
  switch (err) {
    case 0:   return "done";
    case -1:  return "it refused the sign-in: it is locked in the Broadlink app";
    case -3:  return "it says it is offline";
    case -4:  return "it doesn't know that command";
    case -5:  return "nothing learned yet";
    case -7:  return "the sign-in has run out";
    case -10: return "nothing learned yet";
    default:  return "it answered with an error";
  }
}

}  // namespace bl
