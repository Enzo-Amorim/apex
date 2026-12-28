#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The dashboard's logic (C) on a PC, with a made-up drive.

    python3 tools/dash.py shots        pictures of the track-day pages into build/shots (needs pillow; tools/sheet.py makes the sheet)

`make pc` first. A drive here is positions once a second, as the tests give them: no car, no head unit."""
import bisect
import ctypes
import math
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 640, 480
PAGE_COMPASS, PAGE_FRAME, PAGE_SPORT, PAGE_RANGE, PAGE_TRIP, PAGE_SHOW, PAGE_TRACK, PAGE_OVER = range(8)
CMD_PAGE, CMD_MILES, CMD_RESET, CMD_SWAP, CMD_DEMO, CMD_LINE, CMD_CLEAR = range(1, 8)
LINE_NONE, LINE_SET, LINE_CANNOT = range(3)
GPS = {"off": 0, "asked": 1, "fix": 2, "missing": 3}
START = (10.0000, 20.0000)              # a made-up place: no real one is in these files


class Car(ctypes.Structure):
    """dash_car of sport.h"""
    _fields_ = [("has", ctypes.c_uint32), ("demo", ctypes.c_int)] + [(n, ctypes.c_float) for n in ("side", "ahead", "speed", "rpm")] + [("gear", ctypes.c_int)] + \
               [(n, ctypes.c_float) for n in ("range_km", "left_s", "use")] + [("doors", ctypes.c_uint32), ("tyres", ctypes.c_uint32)] + \
               [(n, ctypes.c_float) for n in ("trip_km", "average", "top")] + [("moving_s", ctypes.c_uint32)] + [(n, ctypes.c_float) for n in ("heading", "grip", "pace", "corner")]


HAS = dict(side=1, ahead=1, speed=2, rpm=4, gear=8, range_km=16, left_s=32, use=64, doors=128, tyres=256, trip_km=512, average=512, top=512, moving_s=512, heading=1024, grip=2048, pace=2048, corner=2048)


class Quick(ctypes.Structure):
    """dash_quick of dash.h"""
    _fields_ = [("ticks", ctypes.c_uint32), ("speed", ctypes.c_float), ("turn", ctypes.c_float), ("ahead", ctypes.c_float), ("has", ctypes.c_int)]


class Line(ctypes.Structure):
    """lap_line of lap.h"""
    _fields_ = [("lat", ctypes.c_int32), ("lon", ctypes.c_int32), ("heading", ctypes.c_float), ("set", ctypes.c_int)]


class Laps(ctypes.Structure):
    """lap_state of lap.h"""
    _fields_ = [(n, ctypes.c_int) for n in ("line", "can", "runs", "lost", "doubt", "laps")] + [(n, ctypes.c_uint32) for n in ("now_ms", "last_ms", "best_ms")] + \
               [("last_doubt", ctypes.c_int), ("metres", ctypes.c_float), ("has_diff", ctypes.c_int), ("diff", ctypes.c_float), ("new_best", ctypes.c_int), ("has_gain", ctypes.c_int),
                ("gain", ctypes.c_float), ("ended_ms", ctypes.c_uint32), ("has_most", ctypes.c_int)] + [(n, ctypes.c_float) for n in ("right", "left", "brake", "pull", "top")]


class Dash:
    def __init__(self, miles=False, lib="libdash.so"):
        self.c = ctypes.CDLL(os.path.join(HERE, "build", lib))
        self.c.dash_frame.restype = ctypes.POINTER(ctypes.c_ubyte * (W * H * 4))
        self.c.dash_frame.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
        self.c.dash_state_json.restype = ctypes.c_char_p
        self.c.pc_start(1 if miles else 0)
        self.c.dash_motion.argtypes = [ctypes.c_uint32, ctypes.c_float, ctypes.c_float]
        self.c.dash_motion.restype = None
        self.c.lap_position.argtypes = [ctypes.c_uint32, ctypes.c_int32, ctypes.c_int32, ctypes.c_float]
        self.c.lap_most.argtypes = [ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_float]
        self.c.lap_position.restype = self.c.lap_most.restype = None
        self.ticks, self.clock = 1000, 1798405200.0          # a Sunday evening: 21:00 UTC, 18:00 in Brazil
        self.pos, self.gps = list(START), "fix"
        self.fix = self.clock

    def command(self, what, value=0):
        self.c.dash_command(what, value)

    def news(self, **said):
        """what the car says: only the values that are named here are known"""
        car = Car(**said)
        for name in said:
            car.has |= HAS[name]
        self.c.dash_news(ctypes.byref(car))

    def quickly(self, ticks, speed, turn, ahead=0.0, has=3):
        """one message of the quick way: metres a second, degrees a second"""
        self.c.dash_quickly(ctypes.byref(Quick(int(ticks) & 0xFFFFFFFF, speed, turn, ahead, has)))

    def laps(self):
        """what the lap timer says now"""
        to = Laps()
        self.c.lap_read(self.ticks & 0xFFFFFFFF, ctypes.byref(to))
        return to

    def beat(self):
        s, f = self.clock, self.fix
        self.c.pc_beat(int(s), int(s % 1 * 1000), self.ticks & 0xFFFFFFFF, GPS[self.gps], int(round(self.pos[0] * 1e6)), int(round(self.pos[1] * 1e6)), int(f), int(f % 1 * 1000))

    def frame(self):
        serial = ctypes.c_uint32()
        px = self.c.dash_frame(self.ticks & 0xFFFFFFFF, ctypes.byref(serial))
        return bytes(px.contents), serial.value

    def state(self):
        import json
        return json.loads(self.c.dash_state_json())

    def drive(self, seconds, speed, course, turn=0.0, frames=0):
        """the car goes on for so many seconds, at metres a second, towards course (degrees), turning so many degrees a
        second; a position every second, and so many pictures a second asked for in between"""
        for _ in range(int(seconds)):
            course += turn
            north, east = speed * math.cos(math.radians(course)), speed * math.sin(math.radians(course))
            self.pos[0] += north / 111195.0
            self.pos[1] += east / (111195.0 * math.cos(math.radians(self.pos[0])))
            self.clock += 1
            self.fix = self.clock
            self.ticks += 1000
            self.beat()
            for k in range(frames):
                self.c.dash_frame((self.ticks + (k + 1) * 1000 // frames) & 0xFFFFFFFF, None)
        return course


class Circuit:
    """An invented circuit of 1,200 m around START, and laps on it, each at its own pace: where the car is at a moment,
    its speed and direction, and when exactly it crosses the line, all worked out here and not by what is tested.
    paces: one number for each lap, 1 is the pace of the tyres; or a function of the part of the lap (0..1). The line
    lies at start and is driven over in the direction heading; line: how far round from the fastest place, 0..1."""
    GRIP = 0.85

    def __init__(self, paces=(0.9, 0.96, 0.93, 1.0), before=150.0, start=START, heading=62.0, length=1200.0, line=0.0):
        n = self.n = 2400
        ring = [k * 2 * math.pi / n for k in range(n)]
        raw = [(1.35 * math.cos(a) + 0.13 * math.cos(2 * a + 0.6), 0.55 * math.sin(a) + 0.42 * math.cos(2 * a) + 0.10 * math.sin(3 * a)) for a in ring]
        step = [math.dist(raw[k], raw[(k + 1) % n]) for k in range(n)]
        size, far, at, self.path = length / sum(step), 0.0, 0, []
        for k in range(n):                                              # 2,400 points, all as far apart
            want = k * sum(step) / n
            while far + step[at] < want: far += step[at]; at += 1
            q, a, b = (want - far) / step[at], raw[at], raw[(at + 1) % n]
            self.path.append(((a[0] + (b[0] - a[0]) * q) * size, (a[1] + (b[1] - a[1]) * q) * size))
        d = self.d = length / n
        way = [math.atan2(self.path[(k + 4) % n][1] - self.path[k - 4][1], self.path[(k + 4) % n][0] - self.path[k - 4][0]) for k in range(n)]
        bend = [abs(math.remainder(way[(k + 6) % n] - way[k - 6], 2 * math.pi)) / (12 * d) for k in range(n)]
        v = [min(48.0, math.sqrt(self.GRIP * 9.81 / max(b, 1e-6))) for b in bend]
        for _ in range(2):                                              # no faster than it can pull away and brake
            for k in range(n): v[k] = min(v[k], math.sqrt(v[k - 1] ** 2 + 2 * 0.42 * 9.81 * d))
            for k in reversed(range(n)): v[k] = min(v[k], math.sqrt(v[(k + 1) % n] ** 2 + 2 * 0.8 * 9.81 * d))
        self.v, self.first = v, (max(range(n), key=lambda k: v[k]) + int(line * n)) % n
        turn = math.radians(heading) - way[self.first]                  # and is driven over in this direction
        x0, y0 = self.path[self.first]
        self.path = [((x - x0) * math.cos(turn) - (y - y0) * math.sin(turn), (x - x0) * math.sin(turn) + (y - y0) * math.cos(turn)) for x, y in self.path]
        self.way = [math.degrees(w + turn) % 360 for w in way]
        self.start, self.heading = start, heading
        self.times, self.pace_at, t = [], [], 0.0                      # when each of them was passed, from before the line
        self.skip = int(before / d)
        for k in range(-self.skip, n * len(paces) + 1):
            lap, part = max(0, min(k // n, len(paces) - 1)), (k % n) / n
            pace = lambda i, x: paces[i](x) if callable(paces[i]) else paces[i]
            p = pace(lap, part if 0 <= k < n * len(paces) else 0.0 if k < 0 else 1.0)
            if lap and part < 0.08: q = part / 0.08; p = pace(lap - 1, 1.0) + (p - pace(lap - 1, 1.0)) * q * q * (3 - 2 * q)       # no car changes its speed in a moment
            self.times.append(t); self.pace_at.append(p)
            t += d / (v[(k + self.first) % n] * p)
        self.crossings = [self.times[self.skip + n * k] for k in range(len(paces) + 1)]

    def at(self, t):
        """latitude, longitude, speed, direction and metres since the first crossing"""
        k = max(0, min(bisect.bisect_right(self.times, t) - 1, len(self.times) - 2))
        q = min(1.0, (t - self.times[k]) / (self.times[k + 1] - self.times[k]))
        i = k - self.skip + self.first
        a, b, w = self.path[i % self.n], self.path[(i + 1) % self.n], self.way[i % self.n]
        north, east = a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q
        w += math.remainder(self.way[(i + 1) % self.n] - w, 360) * q
        lat = self.start[0] + north / 111195.0
        return lat, self.start[1] + east / (111195.0 * math.cos(math.radians(self.start[0]))), self.v[i % self.n] * self.pace_at[k], w % 360, (k - self.skip + q) * self.d

    def when(self, metres):
        """the moment it is so many metres after the first crossing"""
        k = self.skip + metres / self.d
        return self.times[int(k)] + (self.times[int(k) + 1] - self.times[int(k)]) * (k - int(k))

    def drive(self, dash, until, begun, frames=100, late=240):
        """the car goes on to that second of the circuit (begun: the ticks of its second 0): two positions and two
        speeds a second, as the unit tells them, and a picture every so many milliseconds"""
        while dash.ticks - begun < until * 1000:
            dash.ticks += 20; dash.clock += 0.02
            ms = dash.ticks - begun
            lat, lon, v, w, _ = self.at(ms / 1000)
            if ms % 500 == 0: dash.pos, dash.fix = [lat, lon], dash.clock
            if ms % 500 == late // 20 * 20: dash.beat()
            if ms % 500 == 300: dash.c.dash_motion(dash.ticks & 0xFFFFFFFF, round(v * 3.6) / 3.6, round(w * 10) / 10 % 360)
            if frames and ms % frames == 0: dash.frame()


def picture(dash):
    from PIL import Image
    data, _ = dash.frame()
    return Image.frombytes("RGBA", (W, H), data)


def main():
    out = os.path.join(HERE, "build", "shots")
    os.makedirs(out, exist_ok=True)
    c = Circuit()
    for name, page, at in (("free", PAGE_TRACK, 20), ("track", PAGE_TRACK, 70), ("over", PAGE_OVER, 70)):
        d = Dash()
        d.command(CMD_PAGE, page)
        d.news(range_km=287)
        begun = d.ticks
        if name != "free": c.drive(d, c.crossings[0], begun); d.command(CMD_LINE)
        c.drive(d, at, begun)
        picture(d).save(os.path.join(out, name + ".png"))
    print("pictures in build/shots")


if __name__ == "__main__":
    if sys.argv[1:] == ["shots"]:
        main()
    else:
        sys.exit(__doc__)
