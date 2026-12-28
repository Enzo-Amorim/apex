#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""app/engine.c on a PC, built into a library of its own with nothing else of Apex: what it asks for, what it believes, and
the sums that it writes down when it stops. The same file runs in the unit's program; tests/test_unit.py plays that.

    python3 tests/test_engine.py       the exit code is 1 if a check fails; CC names the compiler

The page behind the wheel is a stand-in. No car took part."""
import ctypes as C
import os
import shlex
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RPM, TORQUE_A, TORQUE_B, SHAFT, IN_DRIVE, WINDOWS, DOORS = 1, 2, 4, 8, 16, 32, 64
GATE_WORDS, GATE_CODE, VALUES = 0xE8080000, 0xE809C000, 0xE80AF000
STAND_IN = bytes.fromhex("6d6164652075702030303030314b0a8dc3")       # 17 made-up bytes with the hash that app/engine.c asks for; not the unit's
OTHER = bytes.fromhex("01000000") + b"\x21\x00\x0f" + bytes(33)

made = tempfile.TemporaryDirectory()
so = os.path.join(made.name, "engine.so")
subprocess.run([*shlex.split(os.environ.get("CC", "cc")), "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", "-shared", "-fPIC", "-fsanitize=undefined", "-fno-sanitize-recover=undefined",
                "-o", so, os.path.join(ROOT, "app", "engine.c")], check=True)
LIB = C.CDLL(so)


class Values(C.Structure):
    _fields_ = [("has", C.c_uint), ("rpm", C.c_float), ("torque_a", C.c_int), ("torque_b", C.c_int), ("shaft", C.c_int), ("in_drive", C.c_int),
                ("windows", C.c_ubyte * 5), ("doors", C.c_ubyte * 5)]


MAP = C.CFUNCTYPE(C.c_void_p, C.c_void_p, C.c_uint)
COPY = C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_void_p, C.c_uint, C.c_void_p, C.c_uint)
GIVE = C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_void_p)
LOG = C.CFUNCTYPE(None, C.c_void_p, C.c_char_p)


class Env(C.Structure):
    _fields_ = [("ctx", C.c_void_p), ("map", MAP), ("copy", COPY), ("give", GIVE), ("log", LOG)]


class Unit:
    """the three pages"""

    def __init__(self):
        self.mem = {a: bytearray(4096) for a in (GATE_WORDS, GATE_CODE, VALUES)}
        self.mem[GATE_WORDS][0xB20:0xB28] = struct.pack("<II", 0xE63A0000, 0x2000)
        self.mem[GATE_CODE][0x132:0x132 + 17] = STAND_IN
        self.asked, self.reads, self.lines, self.held, self.gives, self.refuse, self.fail = [], [], [], {}, [], set(), set()
        self.token, self.copies, self.torn = 0x1000, 0, False
        self.env = Env(None, MAP(self.map), COPY(self.copy), GIVE(self.give), LOG(lambda _, t: self.lines.append(t.decode())))
        self.e = C.create_string_buffer(4096)
        LIB.engine_init(self.e, C.byref(self.env))
        self.now, self.counter = 1000, 0

    def map(self, _, address):
        self.asked.append(address)
        if address in self.refuse: return 0
        self.token += 0x1000; self.held[self.token] = address
        return self.token

    def copy(self, _, page, off, to, n):
        address = self.held[page]
        self.reads.append((address, off, n))
        if address in self.fail: return 0
        data = bytearray(self.mem[address][off:off + n])
        self.copies += 1
        if self.torn and self.copies % 2 == 0: data[9] ^= 1
        C.memmove(to, bytes(data), n)
        return 1

    def give(self, _, page):
        self.gives.append(self.held.pop(page))
        return 1

    def message(self, rpm=800, a=0, b=0, shaft=0, gear=0, windows=b"\1\1\1\1\1", doors=b"\2\2\2\2\2", counter=None, raw=None):
        m = bytearray(36)
        m[0:3] = b"\x30\x00\x0f"
        m[4] = self.counter if counter is None else counter
        struct.pack_into("<H", m, 5, int(rpm * 2) if raw is None else raw)
        struct.pack_into("<H", m, 7, a + 1024)
        struct.pack_into("<H", m, 0xC, shaft + 0x4000)
        struct.pack_into("<H", m, 0xE, b // 4 + 2047)
        m[0x13] = gear
        m[0x14:0x19] = windows
        m[0x19:0x1E] = doors
        self.mem[VALUES][0x380:0x3A8] = struct.pack("<I", 0x23) + bytes(m)

    def look(self, step=66, speed=-1.0, live=True, **said):
        """one picture later: the counter has gone on, unless it is said to stand"""
        self.now += step
        if live: self.counter = (self.counter + 7) % 15
        if said or live: self.message(**said)
        v = Values()
        LIB.engine_look(self.e, C.c_uint(self.now), C.c_float(speed), C.byref(v))
        return v

    def stop(self, why=b"the page is gone"): LIB.engine_stop(self.e, why)


BAD = []


def check(what, ok, more=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   " + str(more)[:600]))
    if not ok: BAD.append(what)


u = Unit()
v = u.look(rpm=1500)
check("the first look alone is not believed: it could have stood there for hours", v.has == 0, v.has)
v = u.look(rpm=1500, a=-57, b=48, shaft=-19, gear=1, windows=b"\x1f\1\x0c\1\7", doors=b"\1\2\2\2\2")
check("a message that has changed: every value, as the message has it", v.has == 127 and (v.rpm, v.torque_a, v.torque_b, v.shaft, v.in_drive) == (1500, -57, 48, -19, 1) and bytes(v.windows) == b"\x1f\1\x0c\1\7" and bytes(v.doors) == b"\1\2\2\2\2", (v.has, v.rpm, v.torque_a, v.torque_b, v.shaft, v.in_drive))
v = u.look(rpm=0, gear=0)
check("0 rpm is a value: the engine is off", v.has & RPM and v.rpm == 0 and v.has & IN_DRIVE and v.in_drive == 0, (v.has, v.rpm))
v = u.look(rpm=0, gear=0x0E)
check("another gear byte than 0 or 1: not known whether it drives", v.has & RPM and not v.has & IN_DRIVE, v.has)
check("on was said, once", u.lines == ["[engine] on"], u.lines)
check("one mapping of each page, in this order; the two gates given back at once", u.asked == [GATE_WORDS, GATE_CODE, VALUES] and u.gives == [GATE_WORDS, GATE_CODE], (u.asked, u.gives))
check("nothing else is ever read", set(u.reads) == {(GATE_WORDS, 0xB20, 8), (GATE_CODE, 0x132, 17), (VALUES, 0x380, 0x28)}, sorted(set(u.reads)))
u.stop(); u.stop()
check("given back exactly once", u.gives == [GATE_WORDS, GATE_CODE, VALUES] and not u.held, u.gives)
u.look(rpm=900); v = u.look(rpm=900)
check("the next showing maps the values again, and not the gates", u.asked[3:] == [VALUES] and v.has & RPM, u.asked)

for what, spoil in (("other words", lambda u: u.mem[GATE_WORDS].__setitem__(0xB24, 1)), ("other code", lambda u: u.mem[GATE_CODE].__setitem__(0x132 + 16, 0)),
                    ("the first gate's map refused", lambda u: u.refuse.add(GATE_WORDS)), ("a gate's copy refused", lambda u: u.fail.add(GATE_CODE))):
    u = Unit(); spoil(u)
    got = [u.look(rpm=900).has for _ in range(5)]
    u.stop(); got += [u.look(rpm=900).has for _ in range(5)]
    check("%s: no rpm, one line, never asked for again, and what was mapped is given back" % what,
          not any(got) and len(u.lines) == 1 and VALUES not in u.asked and len(u.asked) <= 2 and not u.held and len(u.gives) == len(u.asked) - len(u.refuse), (got, u.lines, u.asked, u.gives))

u = Unit(); u.refuse.add(VALUES)
got = [u.look(rpm=900).has for _ in range(5)]
check("the values' page refused: no rpm, one line, asked once", not any(got) and u.asked.count(VALUES) == 1 and len(u.lines) == 1, (u.lines, u.asked))
u.refuse.clear(); u.stop(); u.look(rpm=900); v = u.look(rpm=900)
check("and asked again when the page is shown anew", v.has & RPM and u.asked.count(VALUES) == 2, u.asked)

u = Unit(); u.look(rpm=900); u.look(rpm=900); u.fail.add(VALUES)
got = [u.look(rpm=900).has for _ in range(5)]
check("a copy refused: given back once, no rpm, not tried again", not any(got) and u.gives.count(VALUES) == 1 and u.asked.count(VALUES) == 1 and not u.held and any("copy" in x for x in u.lines), (got, u.lines, u.gives))
u.fail.clear(); u.stop(); u.look(rpm=900); v = u.look(rpm=900)
check("until the page is shown anew", v.has & RPM and u.gives.count(VALUES) == 1, u.gives)

u = Unit(); u.look(rpm=900); u.look(rpm=900); u.torn = True
v = u.look(rpm=3000)
check("two copies that differ are not believed: the last good one stays", v.has & RPM and v.rpm == 900, (v.has, v.rpm))
got = [u.look(rpm=3000) for _ in range(10)]
check("and after half a second of them nothing is known", got[-1].has == 0 and all(x.rpm == 900 for x in got if x.has), [(x.has, x.rpm) for x in got])

u = Unit(); u.look(rpm=900); u.look(rpm=900)
for spoil in (OTHER, struct.pack("<I", 0x23) + b"\x30\x00\x0b" + bytes(33), struct.pack("<I", 0x22) + b"\x30\x00\x0f" + bytes(33)):
    u.mem[VALUES][0x380:0x3A8] = spoil
    v = u.look(live=False)
    check("another message there (%s): the last good one stays" % spoil[:7].hex(), v.has & RPM and v.rpm == 900, (v.has, v.rpm))
for spoil in (b"\x31\x00\x0f", b"\x30\x01\x0f"):
    u.mem[VALUES][0x384:0x387] = spoil
    v = u.look(live=False); check("a message that begins %s is not ours" % spoil.hex(), v.rpm == 900, v.rpm)

u = Unit(); u.look(rpm=900); v = u.look(rpm=9000)
check("9,000 rpm is believed", v.rpm == 9000, v.rpm)
v = u.look(raw=18001)
check("and nothing above it", v.rpm == 9000, v.rpm)

u = Unit(); u.look(rpm=900); u.look(rpm=900)
got = [(u.look(step=50, live=False).has, u.now) for _ in range(14)]
stood = u.now - 14 * 50
check("a counter that stands: known for half a second after the last change, then not", all(bool(h) == (t - stood < 500) for h, t in got), [(bool(h), t - stood) for h, t in got])
v = u.look(rpm=900)
check("and known again with the next change", v.has & RPM, v.has)
u.look(rpm=900); got = []
for k in range(14): got.append(u.look(step=50, live=False, rpm=900 + k, counter=3).has)
check("the rpm that changes is a change too, though the counter does not", all(got), got)
u = Unit(); u.look(rpm=900); u.look(rpm=900)
got = [u.look(step=800, rpm=900).has for _ in range(3)]
check("a painter that looks every 800 ms still sees that it lives", all(got), got)

# ---- the sums ----
u = Unit(); u.look()
want = []
for k in range(60):
    speed = k * 0.4
    u.look(speed=speed, rpm=1000 + 10 * k, a=(k * 7) % 100 - 20, b=4 * ((k * 3) % 40 - 10), shaft=int(round(200 - 50 * speed)))
    if speed > 3: want.append(speed)
u.look(speed=-1.0, shaft=9999, a=3, b=0); u.look(speed=2.9, shaft=-9999, a=3, b=0)
u.stop(b"the camera has the screen")
line = u.lines[-1]
high_a = max(range(60), key=lambda k: (k * 7) % 100 - 20); high_b = max(range(60), key=lambda k: (k * 3) % 40)
check("one line when it stops, with why and the fit of the shaft against the speed", len(u.lines) == 2 and line.startswith("[engine] off (the camera has the screen): ") and "n=%d, shaft = 200.0 + -50.00 x m/s, spread 0.0;" % len(want) in line, (len(want), u.lines))
check("and the least and the most of the two torques, with the rpm at the most", "torque_a -20..%d at %d rpm" % ((high_a * 7) % 100 - 20, 1000 + 10 * high_a) in line and "torque_b -40..%d at %d rpm" % (4 * ((high_b * 3) % 40 - 10), 1000 + 10 * high_b) in line, line)
u.look(); u.look(speed=10.0, shaft=5); u.look(speed=10.0, shaft=5); u.stop()
check("the next showing begins its own sums", "n=2" in u.lines[-1] and "n=%d" % len(want) not in u.lines[-1], u.lines[-1])
u = Unit(); u.look()
for k in range(40): u.look(speed=4.0 + k // 2, shaft=100 * (4 + k // 2) + (30 if k % 2 else -30))     # two shafts at each speed, 30 above and below
u.stop()
check("the spread is how far the shaft lies from the line", "shaft = 0.0 + 100.00 x m/s, spread 30.0;" in u.lines[-1], u.lines[-1])
u = Unit(); u.look(); u.look(speed=2.0); u.stop()
check("a car that never drove: said so, no fit", "n=0" in u.lines[-1] and "x m/s" not in u.lines[-1], u.lines)
u = Unit(); u.look(); u.stop()
check("nothing was ever known: no line of sums", u.lines == ["[engine] on", "[engine] off (the page is gone)"], u.lines)

print("\nall checks hold" if not BAD else "\n%d checks FAIL" % len(BAD))
sys.exit(1 if BAD else 0)
