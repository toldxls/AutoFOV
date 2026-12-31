// Tests broadlink_core.h on a computer against packets made by the python-broadlink
// library (tools/broadlink_vectors.h): bash tools/test_broadlink_core.sh
#include "../broadlink_core.h"
#include "broadlink_vectors.h"
#include <CommonCrypto/CommonCryptor.h>
#include <cstdio>

static int failures = 0, checks = 0;
#define CHECK(cond, ...) do { checks++; if (!(cond)) { failures++; printf("FAIL %s:%d  %s\n      ", __FILE__, __LINE__, #cond); printf(__VA_ARGS__); printf("\n"); } } while (0)

static void aes(bool encrypt, const uint8_t key[16], const uint8_t iv[16], const uint8_t* in, uint8_t* out, size_t len) {
  size_t moved = 0;
  CCCrypt(encrypt ? kCCEncrypt : kCCDecrypt, kCCAlgorithmAES128, 0, key, 16, iv, in, len, out, len, &moved);
}

static bool same(const char* what, const uint8_t* got, size_t n, const uint8_t* want, size_t wn) {
  if (n == wn && memcmp(got, want, n) == 0) return true;
  printf("      %s: %zu bytes made, %zu wanted", what, n, wn);
  for (size_t i = 0; i < n && i < wn; i++) if (got[i] != want[i]) { printf("; first difference at byte 0x%zx (0x%02x, wanted 0x%02x)", i, got[i], want[i]); break; }
  printf("\n");
  return false;
}

static bl::Session fresh(uint16_t devtype) {
  bl::Session s{};
  const uint8_t mac[6] = { 0xa1, 0xb2, 0xc3, 0xd4, 0xe5, 0xf6 };
  memcpy(s.mac, mac, 6);
  s.devtype = devtype; s.count = 0x8123;
  bl::reset(s);
  return s;
}

int main() {
  uint8_t buf[600], data[300];
  int16_t err = 99;

  // the hello broadcast (30 December 2026, a Wednesday, 18:45)
  size_t n = bl::buildHello(buf, 2026, 12, 30, 3, 18, 45);
  CHECK(same("hello", buf, n, V_HELLO, V_HELLO_len), "the hello broadcast matches the library's");

  // signing in
  bl::Session s = fresh(0x520C);
  n = bl::buildAuth(s, buf, sizeof buf, aes);
  CHECK(same("auth", buf, n, V_AUTH_REQ, V_AUTH_REQ_len), "the sign-in request matches");
  CHECK(bl::parseAuth(s, V_AUTH_REPLY, V_AUTH_REPLY_len, err, aes) && err == 0, "the sign-in reply is accepted (err %d)", err);
  CHECK(s.id == 0x12345678 && s.signedIn, "session id 0x%08x", (unsigned)s.id);
  bool keyOk = true; for (int i = 0; i < 16; i++) if (s.key[i] != 0x40 + i) keyOk = false;
  CHECK(keyOk, "the session key is taken from the reply");

  // one NEC frame as an infrared packet
  uint8_t ir[bl::NEC_IR_LEN];
  size_t irn = bl::necToIr(0x00, 0x0D, ir);
  CHECK(same("START as infrared", ir, irn, V_IR_START, V_IR_START_len), "MJKZZ START (address 0, command 0x0D) matches");
  uint8_t ir2[bl::NEC_IR_LEN];
  size_t ir2n = bl::necToIr(0x1234, 0x47, ir2);
  CHECK(same("16-bit address", ir2, ir2n, V_IR_EXT, V_IR_EXT_len), "a 16-bit address is sent whole");
  CHECK(irn <= bl::NEC_IR_LEN && ir2n <= bl::NEC_IR_LEN, "an infrared packet fits its buffer (%zu, %zu of %zu)", irn, ir2n, bl::NEC_IR_LEN);

  // sending it, asking to learn, collecting what was learned
  n = bl::buildCommand(s, bl::CMD_SEND, ir, irn, buf, sizeof buf, aes);
  CHECK(same("send", buf, n, V_SEND_REQ, V_SEND_REQ_len), "the send command matches");
  n = bl::buildCommand(s, bl::CMD_LEARN, nullptr, 0, buf, sizeof buf, aes);
  CHECK(same("learn", buf, n, V_LEARN_REQ, V_LEARN_REQ_len), "the learn command matches");
  n = bl::buildCommand(s, bl::CMD_CHECK, nullptr, 0, buf, sizeof buf, aes);
  CHECK(same("check", buf, n, V_CHECK_REQ, V_CHECK_REQ_len), "the collect command matches");
  size_t dn = bl::parseCommand(s, V_CHECK_REPLY, V_CHECK_REPLY_len, data, sizeof data, err, aes);
  CHECK(err == 0 && same("learned", data, dn, V_LEARNED, V_LEARNED_len), "the learned packet comes back whole");
  uint16_t addr = 0xFFFF; uint8_t cmd = 0xFF;
  CHECK(bl::irToNec(data, dn, addr, cmd) && addr == 0x00 && cmd == 0x09, "a slightly-off capture reads as STOP: address 0x%02x, command 0x%02x", addr, cmd);
  CHECK(bl::irToNec(ir2, ir2n, addr, cmd) && addr == 0x1234 && cmd == 0x47, "a 16-bit address reads back: 0x%04x 0x%02x", addr, cmd);
  dn = bl::parseCommand(s, V_NOTHING_REPLY, V_NOTHING_REPLY_len, data, sizeof data, err, aes);
  CHECK(dn == 0 && err == -5, "\"nothing learned yet\" is an error code, not data (err %d)", err);

  // every command code round trips through its own packet
  for (int c = 0; c < 256; c++) {
    uint8_t p[bl::NEC_IR_LEN]; size_t pn = bl::necToIr(0x00, (uint8_t)c, p);
    uint16_t a = 1; uint8_t k = 0;
    if (!(bl::irToNec(p, pn, a, k) && a == 0 && k == c)) { CHECK(false, "command 0x%02x does not read back", c); break; }
  }
  checks++;

  // damaged or foreign packets are refused
  uint8_t bad[200]; memcpy(bad, V_CHECK_REPLY, V_CHECK_REPLY_len); bad[0x40] ^= 1;
  CHECK(!bl::checkReply(bad, V_CHECK_REPLY_len, err), "a reply with a flipped bit fails its checksum");
  CHECK(!bl::checkReply(V_CHECK_REPLY, 0x20, err), "a short reply is refused");
  uint8_t junk[40] = { 0x26, 0, 30, 0, 10, 10, 10, 10 };
  CHECK(!bl::irToNec(junk, sizeof junk, addr, cmd), "a packet that is not NEC is refused");

  // the older RM mini 3 wraps a command differently
  bl::Session o = fresh(0x2737);
  bl::buildAuth(o, buf, sizeof buf, aes);
  bl::parseAuth(o, V_AUTH_REPLY, V_AUTH_REPLY_len, err, aes);
  n = bl::buildCommand(o, bl::CMD_SEND, ir, irn, buf, sizeof buf, aes);
  CHECK(same("old send", buf, n, V_OLD_SEND_REQ, V_OLD_SEND_REQ_len), "an RM mini 3's send command matches");
  for (size_t i = 0; i < V_OLD_TYPES_len; i++) CHECK(!bl::rm4Framing(V_OLD_TYPES[i]), "0x%04X is an older device", V_OLD_TYPES[i]);
  for (size_t i = 0; i < V_NEW_TYPES_len; i++) CHECK(bl::rm4Framing(V_NEW_TYPES[i]), "0x%04X is an RM4-style device", V_NEW_TYPES[i]);

  // a hello reply: type, address bytes, name, lock flag
  uint8_t hello[0x80] = { 0 };
  hello[0x34] = 0x0C; hello[0x35] = 0x52;
  const uint8_t mac[6] = { 0xa1, 0xb2, 0xc3, 0xd4, 0xe5, 0xf6 };
  memcpy(hello + 0x3A, mac, 6); memcpy(hello + 0x40, "Studio", 6); hello[0x7F] = 1;
  bl::Session h{}; char name[24]; bool locked = false;
  CHECK(bl::parseHello(hello, sizeof hello, h, name, sizeof name, locked), "a hello reply is read");
  CHECK(h.devtype == 0x520C && memcmp(h.mac, mac, 6) == 0 && !strcmp(name, "Studio") && locked, "type 0x%04X, name \"%s\", locked %d", h.devtype, name, locked);

  printf("%d checks, %d failed\n", checks, failures);
  return failures ? 1 : 0;
}
