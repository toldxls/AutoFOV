"""Writes tools/broadlink_vectors.h: packets made by the python-broadlink library,
for tools/test_broadlink_core.cpp to compare broadlink_core.h against.

Nothing goes on the network: the library's socket is replaced by one that keeps
what it was asked to send and hands back a reply made here.

Run it only to refresh the vectors (it needs `pip install broadlink`):
    python3 tools/make_broadlink_vectors.py
The header it writes is kept in the repository, so the test needs no Python.
"""
import datetime as dt
import os
import socket
import sys

import broadlink
import broadlink.device as device
import broadlink.remote as remote
from broadlink import protocol

RAW_MAC = bytes.fromhex("a1b2c3d4e5f6")      # as a device gives it in its hello reply
SESSION_ID = 0x12345678
SESSION_KEY = bytes(range(0x40, 0x50))
COUNT0 = 0x8123

sent = []
reply = [b""]


class FakeSocket:
    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def setsockopt(self, *a): pass
    def settimeout(self, *a): pass
    def bind(self, *a): pass
    def getsockname(self): return ("0.0.0.0", 0)
    def close(self): pass
    def sendto(self, packet, host): sent.append(bytes(packet))
    def recvfrom(self, n):
        if not reply[0]:
            raise socket.timeout()
        return reply[0], ("192.0.2.1", 80)


device.socket.socket = FakeSocket


def make_reply(dev, payload, error=0):
    """A device's reply carrying payload, encrypted with the device object's present key."""
    r = bytearray(0x38)
    r[0x22:0x24] = (error & 0xFFFF).to_bytes(2, "little")
    pad = (16 - len(payload)) % 16
    r.extend(dev.encrypt(bytes(payload) + bytes(pad)))
    c = sum(r, 0xBEAF) & 0xFFFF
    r[0x20:0x22] = c.to_bytes(2, "little")
    return bytes(r)


out = ["// Made by tools/make_broadlink_vectors.py from python-broadlink %s. Do not edit." % getattr(broadlink, "__version__", "0.19"),
       "#pragma once", "#include <stdint.h>", "#include <stddef.h>", ""]


def emit(name, data):
    data = bytes(data)
    body = ", ".join("0x%02x" % b for b in data) or "0"
    out.append("static const uint8_t %s[] = { %s };" % (name, body))
    out.append("static const size_t %s_len = %d;" % (name, len(data)))


def new_dev(devtype):
    cls = remote.rm4mini if devtype == 0x520C else remote.rmmini
    d = cls(("192.0.2.1", 80), RAW_MAC[::-1], devtype)
    d.count = COUNT0
    return d


# 1. the hello broadcast, at a fixed time with no timezone offset
fixed = dt.datetime(2026, 12, 30, 18, 45, tzinfo=dt.timezone.utc)
protocol.Datetime.now = staticmethod(lambda: fixed)
device.Datetime = protocol.Datetime
reply[0] = b""
list(device.scan(timeout=0))
if not sent:
    list(device.scan(timeout=1))
emit("V_HELLO", sent[-1])

# 2. signing in
dev = new_dev(0x520C)
reply[0] = make_reply(dev, SESSION_ID.to_bytes(4, "little") + SESSION_KEY)
dev.auth()
emit("V_AUTH_REQ", sent[-1])
emit("V_AUTH_REPLY", reply[0])
assert dev.id == SESSION_ID

# 3. send one NEC code (MJKZZ START: address 0x00, command 0x0D)
def nec_pulses(address, command):
    b = [address & 0xFF, (address >> 8) if address > 0xFF else (~address & 0xFF), command, ~command & 0xFF]
    p = [9000, 4500]
    for i in range(32):
        p += [562, 1687 if (b[i // 8] >> (i % 8)) & 1 else 562]
    p += [562, 109470]
    return p

ir = remote.pulses_to_data(nec_pulses(0x00, 0x0D))
emit("V_IR_START", ir)
emit("V_IR_EXT", remote.pulses_to_data(nec_pulses(0x1234, 0x47)))
reply[0] = make_reply(dev, (4).to_bytes(2, "little") + (2).to_bytes(4, "little"))
dev.send_data(ir)
emit("V_SEND_REQ", sent[-1])

# 4. learning: ask, then collect
dev.enter_learning()
emit("V_LEARN_REQ", sent[-1])
learned = remote.pulses_to_data([9021, 4476, 580, 540] + nec_pulses(0x00, 0x09)[4:])   # a slightly-off capture of STOP
reply[0] = make_reply(dev, (len(learned) + 4).to_bytes(2, "little") + (4).to_bytes(4, "little") + learned)
got = dev.check_data()
assert got == learned, (got.hex(), learned.hex())
emit("V_CHECK_REQ", sent[-1])
emit("V_CHECK_REPLY", reply[0])
emit("V_LEARNED", learned)
reply[0] = make_reply(dev, b"", error=-5)
emit("V_NOTHING_REPLY", reply[0])

# 5. the older RM mini 3 wraps commands differently
old = new_dev(0x2737)
reply[0] = make_reply(old, SESSION_ID.to_bytes(4, "little") + SESSION_KEY)
old.auth()
reply[0] = make_reply(old, (2).to_bytes(4, "little"))
old.send_data(ir)
emit("V_OLD_SEND_REQ", sent[-1])

# 6. which device types use the older wrapping
olds = sorted(t for cls in (remote.rmmini, remote.rmpro) for t in broadlink.SUPPORTED_TYPES.get(cls, {}))
out.append("static const uint16_t V_OLD_TYPES[] = { %s };" % ", ".join("0x%04X" % t for t in olds))
out.append("static const size_t V_OLD_TYPES_len = %d;" % len(olds))
news = sorted(t for cls in (remote.rmminib, remote.rm4mini, remote.rm4pro) for t in broadlink.SUPPORTED_TYPES.get(cls, {}))
out.append("static const uint16_t V_NEW_TYPES[] = { %s };" % ", ".join("0x%04X" % t for t in news))
out.append("static const size_t V_NEW_TYPES_len = %d;" % len(news))

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "broadlink_vectors.h")
open(path, "w").write("\n".join(out) + "\n")
print("wrote", path, "with", len(olds), "old-style and", len(news), "RM4-style device types")
