#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The painter for the driver display on a PC: its pictures, what it works out from speed, direction and position, and
the lap timer.

    python3 tests/test_core.py              after `make pc`; the exit code is 1 if a check fails
    python3 tests/test_core.py track pages  only these parts, so that some can run side by side: pictures, sport, motion,
                                            quick (G and speed from the quick messages), track (the lap timer), pages (the two
                                            track-day pages)

A pass says that the program does what we mean it to do. No car took part."""
import ctypes as C
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
import dash as D                                            # noqa: E402

LIB = C.CDLL(os.path.join(HERE, "build", "libdash.so"))
W, H = 640, 480


GOOD = BAD = 0


def check(what, ok, more=""):
    global GOOD, BAD
    if ok: GOOD += 1
    else: BAD += 1
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   " + str(more)[:600]))


def fresh_painter(page=D.PAGE_FRAME):
    d = D.Dash()
    d.command(D.CMD_PAGE, page)
    d.beat()
    return d


def is_solid(data): return data[3::4] == b"\xff" * (W * H)
def px(data, x, y): return tuple(data[(y * W + x) * 4:(y * W + x) * 4 + 4])


# ---------------------------------------------------------------- the calibration frame and the compass
def pictures():
    print("-- the pictures")
    d = fresh_painter(D.PAGE_FRAME)
    a, s1 = d.frame()
    b, s2 = d.frame()
    check("the calibration page is drawn, and the same twice", len(a) == W * H * 4 and a == b and s1 == s2)
    check("every point of it is solid: nothing of the map shines through", is_solid(a))
    check("its outermost line is white, all round", all(px(a, x, 0) == (255, 255, 255, 255) and px(a, x, H - 1) == (255, 255, 255, 255) for x in range(0, W, 7))
          and all(px(a, 0, y) == (255, 255, 255, 255) and px(a, W - 1, y) == (255, 255, 255, 255) for y in range(0, H, 7)))
    check("its four corners have their colours: red, green, blue, yellow", [px(a, x, y)[:3] for x, y in ((10, 10), (W - 11, 10), (10, H - 11), (W - 11, H - 11))] ==
          [(0xff, 0x6b, 0x57), (0x4a, 0xde, 0x80), (0x5a, 0xa2, 0xff), (0xff, 0xe1, 0x4a)], [px(a, 10, 10), px(a, W - 11, 10), px(a, 10, H - 11), px(a, W - 11, H - 11)])
    lines = [k * 20 for k in range(1, 8)]
    check("a frame every 20 points, seven of them, at each of the four sides",
          all(px(a, k, 240)[:3] != (5, 7, 10) and px(a, W - 1 - k, 240)[:3] != (5, 7, 10) and px(a, 200, k)[:3] != (5, 7, 10) and px(a, 200, H - 1 - k)[:3] != (5, 7, 10) for k in lines))
    check("between the frames it is the dark ground", all(px(a, k + 10, 300)[:3] == (5, 7, 10) for k in (20, 40, 60)) and px(a, 150, 150)[:3] == (5, 7, 10))
    check("the cross in the middle is gold", px(a, 320, 200)[:3] == (0xe3, 0xb3, 0x41) and px(a, 310, 210)[:3] == (0xe3, 0xb3, 0x41), (px(a, 320, 200), px(a, 310, 210)))
    white = sum(1 for i in range(0, len(a), 4) if a[i] > 200 and a[i + 1] > 200 and a[i + 2] > 200)
    check("numbers and words are written on it", 9000 < white < 40000, white)

    d = fresh_painter(D.PAGE_COMPASS)
    w, _ = d.frame()
    d.drive(20, 12, 90, frames=4)
    c, _ = d.frame()
    orange = count(c, (0xff, 0x8a, 0x1f))
    check("the compass page is another picture, solid, with orange on it", c != a and c != w and is_solid(c) and orange > 200, orange)
    e, _ = d.frame()
    check("and stands still when the car does not turn", c == e)
    d.drive(6, 12, 90, turn=15, frames=4)
    f, _ = d.frame()
    check("it turns with the car", f != c)
    st = d.state()
    check("the painter names its version and tells no position", st.get("version") == "0.2.1-beta" and not {"lat", "lon"} & set(st), st)
    for name, page in SPORT + (("track", D.PAGE_TRACK),):
        d = sport_at(page, 4000, 0, **ALL_KNOWN)
        own, _ = d.frame()
        d.command(D.CMD_PAGE, D.PAGE_COMPASS); other, _ = d.frame()
        d.command(D.CMD_PAGE, page)
        check(name + ": it comes back after another page was shown, though nothing on it has changed", other != own and d.frame()[0] == own)


# ---------------------------------------------------------------- the sport pages
GREEN, INK, RED = (0x97, 0xff, 0x4a), (0xf6, 0xf1, 0xe4), (0xff, 0x2d, 0x2d)
SPORT = (("grip", D.PAGE_SPORT), ("range", D.PAGE_RANGE), ("trip", D.PAGE_TRIP))
ALL_KNOWN = dict(side=0, ahead=0, speed=3, rpm=2000, gear=2, range_km=300, use=5, doors=0, tyres=0, trip_km=3, average=30, top=50, moving_s=600, heading=10)


def edge(y):
    """the first point of a line that was seen in a car: y 60 to 415, less where the round dials stand before it"""
    return max(80.0, -156 + (278.0 ** 2 - (y - 255) ** 2) ** 0.5)


def hidden(data, rgb):
    """how many points of this colour lie where the driver cannot see them, and the first of them"""
    want, out = bytes(rgb) + b"\xff", []
    for y in range(H):
        a = 0 if y < 60 or y > 415 else edge(y) - 3
        row, at = data[y * W * 4:(y + 1) * W * 4], -4
        while (at := row.find(want, at + 4)) >= 0:
            if at % 4 == 0 and (a == 0 or not a <= at // 4 < W - a or (y < 79 and 200 < at // 4 < 440)): out.append((at // 4, y))
    return out


def count(data, rgb, box=(0, 0, W, H)):
    want, n = bytes(rgb) + b"\xff", 0
    for y in range(box[1], box[3]):
        row, at = data[(y * W + box[0]) * 4:(y * W + box[2]) * 4], -1
        while (at := row.find(want, at + 1)) >= 0: n += at % 4 == 0
    return n


def sport_at(page, ms, demo=1, **said):
    d = D.Dash()
    d.beat()
    if said: d.news(**said)
    d.command(D.CMD_DEMO, demo)
    d.command(D.CMD_PAGE, page)
    begun = d.ticks
    d.frame()
    while d.ticks - begun < ms: d.ticks += 125; d.frame()
    return d


def launch(rate, step=125):
    """from standing still, faster by so many metres a second each second; the time to 100 km/h that the app gives"""
    d = sport_at(D.PAGE_SPORT, 3000, 0, speed=0)
    v = 0.0
    while v < 30:
        d.ticks += step; v += rate * step / 1000
        d.news(speed=v); d.frame()
    return d.c.sport_sprint_ms()


def sport():
    print("-- the sport pages")
    tag = (290, 40, 350, 385)
    for name, page in SPORT:
        a, _ = sport_at(page, 17000).frame()
        b, _ = sport_at(page, 17000).frame()
        check(name + ": the same moment gives the same picture, and all of it is solid", a == b and is_solid(a))
        n, _ = sport_at(page, 17000, 0).frame()
        check(name + ": with nothing known there is no green, no red and no warning: no number is made up", count(n, GREEN) == 0 and count(n, RED) == 0, (count(n, GREEN), count(n, RED)))
        # the made-up drive is marked; the same page with the car's own numbers is not
        real, _ = sport_at(page, 6000, 0, **ALL_KNOWN).frame()
        edges = lambda data, y: all(px(data, x, y)[:3] == INK for x in (293, 294, 295, 345, 346, 347))
        solid = lambda data: any(all(edges(data, y + k) for k in range(20)) and count(data, (0, 0, 0), (298, y, 342, y + 20)) > 150 for y in range(tag[1], tag[3]))       # a light tag with dark letters in it
        check(name + ": the made-up drive says DEMO, the car's own numbers do not", solid(a) and not solid(real) and count(real, GREEN) > 0)
        out = [hidden(real, colour) for colour in (GREEN, INK, RED)]
        check(name + ": every number and light lies where the driver can see it", not any(out), [o[:3] for o in out])
        check(name + ": nothing under line 404, where the car writes its own text", not any(any(a[405 * W * 4 + k::4]) for k in range(3)))
    compass = fresh_painter(D.PAGE_COMPASS); compass.drive(20, 12, 300, frames=4)
    check("compass: its letters and numbers too", not hidden(compass.frame()[0], INK) and not hidden(compass.frame()[0], GREEN), hidden(compass.frame()[0], INK)[:3])
    left, _ = sport_at(D.PAGE_SPORT, 4000, 0, side=0.6, ahead=0).frame()
    right, _ = sport_at(D.PAGE_SPORT, 4000, 0, side=-0.6, ahead=0).frame()
    half = lambda data: (count(data, INK, (190, 180, 316, 250)), count(data, INK, (324, 180, 450, 250)))
    check("in a corner to the right the dot is pushed to the left, and the other way round", half(left)[0] > 100 > half(left)[1] - 60 and half(right)[1] > 100 and half(left) != half(right), (half(left), half(right)))
    calm, _ = sport_at(D.PAGE_SPORT, 4000, 0, rpm=5800, gear=3).frame()
    shift, _ = sport_at(D.PAGE_SPORT, 4000, 0, rpm=6000, gear=3).frame()
    strip = (108, 62, 532, 92)
    check("the shift strip comes over 5,900 a minute, and only then", count(calm, RED, strip) == 0 and count(shift, RED, strip) > 2000, (count(calm, RED, strip), count(shift, RED, strip)))
    shut, _ = sport_at(D.PAGE_RANGE, 4000, 0, range_km=300, doors=0).frame()
    door, _ = sport_at(D.PAGE_RANGE, 4000, 0, range_km=300, doors=2).frame()
    check("an open door is told on every page", count(shut, RED, (92, 372, 548, 406)) == 0 and count(door, RED, (92, 372, 548, 406)) > 1500)
    for name, page in SPORT:
        d = sport_at(page, 4000, 0, **ALL_KNOWN)
        first = d.frame()[1]
        for _ in range(8): d.ticks += 125; d.beat(); d.news(**ALL_KNOWN); d.frame()
        same = d.frame()[1]
        d.news(**dict(ALL_KNOWN, side=0.4, range_km=250)); d.ticks += 125
        check(name + ": what would look the same is not painted again, and what would not, is", same == first and d.frame()[1] > first, (first, same, d.frame()[1]))
    low, _ = sport_at(D.PAGE_RANGE, 4000, 0, range_km=45).frame()
    check("a short range is red", count(low, RED, (116, 100, 524, 240)) > 2000 and count(low, GREEN, (116, 100, 524, 240)) == 0)
    for rate in (4.0, 6.5, 9.0):
        ms, true = launch(rate), 27.7778 / rate * 1000
        check("0 to 100 km/h in %.2f s is told as %.2f" % (true / 1000, ms / 1000), abs(ms - true) <= 130, (ms, true))
    d = sport_at(D.PAGE_SPORT, 3000, 0, speed=0)
    for v in (5, 10, 15): d.ticks += 1000; d.news(speed=v); d.frame()
    d.ticks += 5000; d.news(speed=30); d.frame()
    check("after a gap in the pictures no time is told", d.c.sport_sprint_ms() == 0, d.c.sport_sprint_ms())
    show = sport_at(D.PAGE_SHOW, 24000, 0)
    check("the show has a made-up drive and says so, though nobody asked for one, and goes to the next page by itself", show.frame()[0] == sport_at(D.PAGE_RANGE, 24000).frame()[0])
    d = sport_at(D.PAGE_SPORT, 0)
    d.ticks = 0xFFFFFFFF - 5000
    for _ in range(100): d.ticks += 125; d.frame()
    check("the unit's clock may run over", d.frame()[0] != bytes(W * H * 4))


# ---------------------------------------------------------------- what is worked out from speed, direction and position
def told(d, seconds, speed, course, every=500, step=100, whole=True, each=None):
    """the car tells speed and direction every half second (speed in whole km/h, direction in tenths, as it does); pictures in between"""
    begun = d.ticks
    for n in range(int(seconds * 1000 / step)):
        d.ticks += step
        t = (d.ticks - begun) / 1000
        if (d.ticks - begun) % every == 0:
            v, c = speed(t), course(t) % 360
            d.c.dash_motion(d.ticks & 0xFFFFFFFF, round(v * 3.6) / 3.6 if whole else v, round(c * 10) / 10 % 360)
        d.frame()
        if each: each(t, now_g())


def now_g():
    car = D.Car()
    LIB.dash_shown.argtypes = [C.POINTER(D.Car)]
    LIB.dash_shown(C.byref(car))
    return car


def motion():
    print("-- the numbers worked out from speed and direction")
    G, RAD = 9.81, 57.29578
    d = fresh_painter(D.PAGE_SPORT)
    told(d, 6, lambda t: 20.0, lambda t: 90.0)
    car = now_g()
    check("straight on at a steady speed: no G", car.has & D.HAS["side"] and abs(car.side) < 0.02 and abs(car.ahead) < 0.02, (car.side, car.ahead))
    for what, sign in (("right", 1), ("left", -1)):
        d = fresh_painter(D.PAGE_SPORT)
        sides = []
        told(d, 8, lambda t: 20.0, lambda t: 360 + sign * 0.5 * G / 20 * RAD * (t - 5), each=lambda t, car: sides.append(car.side) if t > 4 else None)      # north, where the direction jumps by 360, comes after 5 s
        car = now_g()
        check("and nothing jumps while north goes by (%s)" % what, all(abs(a - sign * 0.5) < 0.08 for a in sides), (min(sides), max(sides)))
        check("a steady bend to the %s at half a g is told as that, through north too" % what, abs(car.side - sign * 0.5) < 0.05 and abs(car.ahead) < 0.03, (car.side, car.ahead))
    for what, a in (("pulling away", 0.4), ("braking", -0.6)):
        d = fresh_painter(D.PAGE_SPORT)
        told(d, 4, lambda t: 30 + a * G * t if a < 0 else a * G * t, lambda t: 90.0)
        car = now_g()
        check("%s at %.1f g is told as that" % (what, abs(a)), abs(car.ahead - a) < 0.06 and abs(car.side) < 0.02, (car.side, car.ahead))
    d = fresh_painter(D.PAGE_SPORT)
    told(d, 6, lambda t: 0.0, lambda t: 40 * t)
    car = now_g()
    check("standing still, a direction that wanders is no corner", abs(car.side) < 0.01 and abs(car.ahead) < 0.01, (car.side, car.ahead))
    d, sides = fresh_painter(D.PAGE_SPORT), []
    told(d, 5, lambda t: 15.0, lambda t: 90.0); told(d, 4, lambda t: 0.0, lambda t: 90 + 97 * t)
    told(d, 8, lambda t: 3.0 * t, lambda t: 90.0, each=lambda t, car: sides.append(abs(car.side)))
    check("and pulling away from there straight on is no corner either", max(sides) < 0.03, max(sides))
    # the car's stamp can lie a little after the picture's: another thread sets it
    d, lost = fresh_painter(D.PAGE_SPORT), []
    told(d, 6, lambda t: 20.0, lambda t: 25 * t)
    for n in range(20):
        d.c.dash_motion(d.ticks + 530, 20.0, (25 * (6 + (n + 1) * .5)) % 360)
        for _ in range(5): d.ticks += 100; d.frame(); lost.append(not now_g().has & D.HAS["side"] or now_g().side < 0.4)
    check("a speed that is stamped after the picture it comes with takes nothing off the screen", not any(lost), sum(lost))
    d = fresh_painter(D.PAGE_SPORT)
    for _ in range(40): d.ticks += 100; d.frame()
    before = d.frame()[0]; d.ticks -= 40; after = d.frame()[0]
    check("a clock that goes back a moment does not begin the opening again", before == after)
    d = fresh_painter(D.PAGE_SPORT)
    told(d, 6, lambda t: 20.0, lambda t: 30 * t)
    for _ in range(60): d.ticks += 100; d.beat(); d.frame()
    car = now_g()
    check("when the car tells nothing more, the G goes, and the speed too: nothing old stays on the screen", not car.has & D.HAS["side"] and not car.has & D.HAS["speed"], car.has)
    for bad in ((float("nan"), 10.0), (10.0, float("nan")), (-1.0, 10.0), (500.0, 10.0), (10.0, 400.0)):
        d = fresh_painter(D.PAGE_SPORT); d.ticks += 500; d.c.dash_motion(d.ticks, *bad); d.frame()
        if now_g().has & D.HAS["speed"]: check("a number that is none is not taken", False, bad); break
    else: check("a number that is none is not taken", True)
    for a in (3.0, 4.5, 6.0):
        for late in (0, 170, 340):
            d = fresh_painter(D.PAGE_SPORT)
            told(d, 5, lambda t: 0.0, lambda t: 90.0)
            told(d, 14, lambda t: max(0.0, min(40.0, a * (t - late / 1000))), lambda t: 90.0)
            ms, true = d.c.sport_sprint_ms(), 27.7778 / a * 1000
            if abs(ms - true) > 350: check("a sprint of %.1f s is told within a third of a second, though the speed comes twice a second" % (true / 1000), False, (ms, true, late)); break
        else: check("a sprint of %.1f s is told within a third of a second, though the speed comes twice a second" % (27.7778 / a), True)
    d = fresh_painter(D.PAGE_SPORT)
    told(d, 5, lambda t: 0.0, lambda t: 90.0); told(d, 30, lambda t: min(30.0, t * 1.2), lambda t: 90.0)
    check("an ordinary start is no sprint: no time is told", d.c.sport_sprint_ms() == 0, d.c.sport_sprint_ms())
    d = fresh_painter(D.PAGE_SPORT); d.command(D.CMD_MILES, 1)
    told(d, 5, lambda t: 0.0, lambda t: 90.0); told(d, 12, lambda t: min(40.0, 5.0 * t), lambda t: 90.0)
    check("where the car counts in miles it is 0 to 60 mph", abs(d.c.sport_sprint_ms() - 26.8224 / 5 * 1000) < 90, d.c.sport_sprint_ms())
    # no word from the car: worked out from the positions, once a second
    d = fresh_painter(D.PAGE_SPORT)
    c = 90.0
    for _ in range(12):
        c = d.drive(1, 20, c, turn=0.4 * G / 20 * RAD, frames=10)
    car = now_g()
    check("if the car does not tell its speed, a bend is worked out from the positions", abs(car.speed - 20) < 1 and 0.3 < car.side < 0.5, (car.speed, car.side))
    told(d, 4, lambda t: 10.0, lambda t: 200.0)
    check("and as soon as it tells it, that goes first", abs(now_g().speed - 10) < 0.2 and abs(now_g().side) < 0.05, (now_g().speed, now_g().side))
    d = fresh_painter(D.PAGE_TRIP)
    d.news(range_km=250)
    d.drive(120, 25, 45, frames=2)
    car = now_g()
    check("the trip: distance, average, top speed and time", abs(car.trip_km - 3.0) < 0.1 and abs(car.average - 90) < 3 and abs(car.top - 90) < 4 and 110 <= car.moving_s <= 121 and car.range_km == 250,
          (car.trip_km, car.average, car.top, car.moving_s))
    check("no part of it is made up: rpm, gear, battery, doors and tyres are not there", not car.has & (D.HAS["rpm"] | D.HAS["gear"] | D.HAS["left_s"] | D.HAS["doors"] | D.HAS["tyres"]) and not car.demo, car.has)


# ---------------------------------------------------------------- the lap timer
def micro(v): return int(round(v * 1e6))


class Timer:
    """the lap timer alone: positions go in as they are, at the ticks they are given"""

    def __init__(self, line=None, ticks=1000):
        self.d, self.base, self.ticks = D.Dash(), ticks, ticks
        if line: self.line(*line)

    def line(self, lat, lon, heading):
        n = D.Line(micro(lat), micro(lon), heading, 1)
        return self.d.c.dash_line_set(C.byref(n))

    def at(self, t, lat, lon, heading=-1.0):
        self.ticks, lon = self.base + int(round(t * 1000)), (lon + 180) % 360 - 180
        self.d.c.lap_position(self.ticks & 0xFFFFFFFF, micro(lat), micro(lon), heading)
        return self.now()

    def now(self, later=0):
        self.d.ticks = self.ticks + later
        return self.d.laps()

    def drive(self, c, every=0.5, first=0.0, noise=0.0, rng=None, until=None, skip=lambda t: False, each=None, told=True, shift=0.0):
        """the laps of a circuit, a position each so many seconds; every lap that ends: (its time, was it certain, is it the best)"""
        out, t, until = [], first, until if until is not None else c.times[-1]
        while t < until:
            if not skip(t):
                lat, lon, v, w, m = c.at(t)
                if noise:
                    lat += rng.gauss(0, noise) / 111195
                    lon += rng.gauss(0, noise) / 111195 / math.cos(math.radians(lat))
                was = LIB.dash_laps()
                s = self.at(t + shift, lat, lon, w if told else -1.0)
                if s.laps > was: out.append((s.last_ms, not s.last_doubt, bool(s.new_best)))
                if each: each(t, m, s)
            t += every() if callable(every) else every
        return out


def true_laps(c): return [(b - a) * 1000 for a, b in zip(c.crossings, c.crossings[1:])]


def rms(a): return (sum(x * x for x in a) / len(a)) ** 0.5


def beside(start, heading, metres):
    """that far to the right of a place, looking along heading"""
    a = math.radians(heading + 90)
    return start[0] + metres * math.cos(a) / 111195, start[1] + metres * math.sin(a) / 111195 / math.cos(math.radians(start[0]))


def track():
    print("-- the lap timer")
    rng = random.Random(28)
    worst, count_ok, off = 0, True, []
    for n in range(60):                                      # anywhere, any direction, fast and slow places for the line
        lat, lon = rng.uniform(-66, 66), rng.choice((rng.uniform(-180, 180), 179.9995, -179.9995))
        c = D.Circuit([rng.uniform(0.6, 1.05) for _ in range(3)], start=(lat, lon), heading=rng.uniform(0, 360), line=rng.random(), before=rng.uniform(60, 200))
        every = rng.choice((0.5, 0.45, lambda: rng.uniform(0.35, 0.75)))
        laps = Timer((lat, lon, c.heading)).drive(c, every, rng.uniform(0, 0.5), told=n % 2)
        laps, true = [a for a, _, _ in laps], true_laps(c)[:2]                      # the last crossing is the end of the data
        count_ok &= len(laps) in (2, 3)
        off += [a - b for a, b in zip(laps, true)]
    worst = max(map(abs, off))
    check("60 circuits anywhere on earth, two positions a second: every lap is told", count_ok and len(off) == 120, len(off))
    check("and its time is right to 0.15 s (at the worst %.0f ms, rms %.0f ms, exact positions)" % (worst, rms(off)), worst < 150)
    for where, line in (("a fast place, 47 m/s", 0.0), ("a slow place, 14 m/s", 0.3)):
        off = []
        for n in range(60):
            c = D.Circuit([rng.uniform(0.8, 1.0) for _ in range(3)], heading=rng.uniform(0, 360), line=line)
            laps = [a for a, _, _ in Timer((*D.START, c.heading)).drive(c, 0.5, rng.uniform(0, 0.5), noise=2.0, rng=rng)]
            off += [abs(a - b) for a, b in zip(laps, true_laps(c)[:2])]
        off.sort()
        check("with positions 2 m off at random, the line at %s: rms %.0f ms, 95 of 100 under %.0f ms" % (where, rms(off), off[int(len(off) * .95)]), len(off) >= 118 and off[int(len(off) * .95)] < 500 and off[-1] < 900, (len(off), off[-1]))

    # directions of the compass, the equator, 60 degrees north, the other side of the earth
    for name, start, heading in [("%s at %d degrees" % (n, lat), (lat, 20.0), h) for lat in (0.0, 60.0, -60.0) for n, h in (("north", 0.0), ("east", 90.0), ("south", 180.0), ("west", 270.0))] + [("across 180 degrees east", (10.0, 179.99999), 90.0)]:
        c = D.Circuit((0.9, 1.0, 0.95), start=start, heading=heading)
        laps = Timer((*start, heading)).drive(c, 0.5, 0.13)
        if not (len(laps) >= 2 and all(abs(a[0] - b) < 60 for a, b in zip(laps, true_laps(c)))): check("the line driven to the " + name, False, (laps, true_laps(c))); break
    else: check("the line driven north, east, south and west, at 0 and 60 degrees north and south, and across 180 degrees east", True)

    c = D.Circuit((0.9, 1.0, 0.95))
    for metres, want in ((20, 2), (-20, 2), (40, 0), (-40, 0)):
        n = len(Timer((*beside(D.START, c.heading, metres), c.heading)).drive(c, until=c.crossings[2] + 2))
        check("a line whose middle is %d m to the %s: %s" % (abs(metres), "right" if metres > 0 else "left", "it counts" if want else "it does not"), n == want, n)
    for turned, want in ((50, 2), (-50, 2), (70, 0), (-70, 0), (180, 0)):
        n = len(Timer((*D.START, c.heading + turned)).drive(c, until=c.crossings[2] + 2))
        check("a line that is meant for %d degrees %s: %s" % (abs(turned), "another way" if abs(turned) < 180 else "round", "it counts" if want else "it does not"), n == want, n)

    # standing on the line, as at the start of a race
    for noise in (0.0, 0.4, 2.0):
        T, r2 = Timer((*D.START, c.heading)), random.Random(5)
        for k in range(300):
            s = T.at(k / 2, D.START[0] + r2.gauss(0, noise) / 111195, D.START[1] + r2.gauss(0, noise) / 111195, c.heading)
        standing = s.laps
        go = D.Circuit((0.9, 1.0, 0.95), before=0)
        laps = T.drive(go, until=go.crossings[2] + 2, shift=150.0)
        check("150 s standing on the line, the position wandering by %.1f m: no lap; and the first one begins when it drives off (%d ms off)" % (noise, laps[0][0] - true_laps(go)[0] if laps else -1),
              standing == 0 and len(laps) == 2 and abs(laps[0][0] - true_laps(go)[0]) < 40 + 550 * (noise > 0) and abs(laps[1][0] - true_laps(go)[1]) < 40, (standing, laps, true_laps(go)))
    T = Timer((*D.START, 0.0))
    for k in range(400): s = T.at(k / 2, D.START[0] + math.sin(k / 16) / 111195, D.START[1], 0.0)                      # over the line and back, every 50 s
    check("nor is a lap told when it rolls a metre back and forth over the line, however slowly", s.laps == 0 and s.runs, s.laps)
    T = Timer((*D.START, 0.0))
    ring = D.Circuit((1, 1, 1, 1), heading=0.0, length=330)
    laps = T.drive(ring)
    check("rounds of %.0f s are none: under 20 s" % (true_laps(ring)[0] / 1000), true_laps(ring)[0] < 20000 and not laps, laps)

    # positions that stop
    c = D.Circuit((0.9, 0.97, 1.0, 0.95, 0.98))
    a = c.crossings
    T = Timer((*D.START, c.heading))
    laps = T.drive(c, skip=lambda t: a[2] + 10 < t < a[2] + 15, until=a[4] + 2)
    check("5 s without a position: that lap is told, called uncertain, and is not the best though it was the fastest", [x[1:] for x in laps] == [(True, True), (True, True), (False, False), (True, False)] and abs(laps[2][0] - true_laps(c)[2]) < 60, laps)
    T = Timer((*D.START, c.heading))
    laps = T.drive(c, skip=lambda t: a[2] - 1.7 < t < a[2] + 1.7, until=a[4] + 2)
    check("a gap across the line: the lap before it and the lap after it are uncertain, the next one is not", [x[1] for x in laps] == [True, False, False, True], laps)
    T = Timer((*D.START, c.heading))
    T.drive(c, until=a[1] + 10)
    s2, s4, s31 = T.now(2000), T.now(4000), T.now(31000)
    check("the running time goes on without positions, the difference goes after 3 s, and after 30 s nothing is told any more", s2.runs and s2.has_diff and not s2.lost and s4.runs and s4.lost and not s4.has_diff
          and s4.now_ms - s2.now_ms == 2000 and s31.lost and not s31.runs and not s31.now_ms, (s2.has_diff, s4.lost, s31.runs))
    T = Timer((*D.START, c.heading))
    laps = T.drive(c, skip=lambda t: a[1] + 5 < t < a[1] + 37, until=a[4] + 2)
    check("a lap with 32 s missing is given up: no time that could be that of two laps", len(laps) == 3 and abs(laps[1][0] - true_laps(c)[2]) < 60 and all(x[1] for x in laps), laps)
    T, wild = Timer((*D.START, c.heading)), []
    T.drive(c, until=a[1] + 12)
    s = T.at(a[1] + 12.3, D.START[0] + 0.004, D.START[1], 0.0)
    laps = T.drive(c, first=a[1] + 12.7, until=a[2] + 1)
    check("one position 400 m away is left out: the lap goes on and stays certain", s.runs and laps and laps[0][1] and abs(laps[0][0] - true_laps(c)[1]) < 60, laps)
    T.at(a[2] + 1.2, *c.at(a[2] + 1.2)[:2]); m = T.now().metres
    s = T.at(a[2] + 1.0, *c.at(a[2] + 1.0)[:2])
    check("an older position, or the same again, changes nothing", s.runs and s.metres == m and T.at(a[2] + 1.2, *c.at(a[2] + 1.2)[:2]).metres == m and T.now().runs, (s.runs, s.metres, m))

    # the difference to the best lap, against what the circuit knows
    c = D.Circuit((0.9, lambda k: 0.98 - 0.12 * math.sin(k * 9), lambda k: 0.9 + 0.1 * k, lambda k: 1.02 - 0.1 * k, 0.95))
    own, best, off, seen = [], 0, [], 0
    for k in range(5):
        i = c.skip + c.n * k
        own.append([c.times[i + j] - c.times[i] for j in range(c.n + 1)])

    def against(t, m, s):
        nonlocal seen
        lap = int(m // 1200)
        if m < 1200 or lap > 4 or t - c.crossings[lap] < 0.6: return
        at, ref = (m - 1200 * lap) / c.d, own[min(range(lap), key=lambda k: own[k][-1])]
        j = int(at)
        want = own[lap][j] + (own[lap][min(j + 1, c.n)] - own[lap][j]) * (at - j) - ref[j] - (ref[min(j + 1, c.n)] - ref[j]) * (at - j)
        seen += 1
        off.append(abs(s.diff - want) if s.has_diff else 99)
    Timer((*D.START, c.heading)).drive(c, 0.5, 0.21, each=against)
    check("the live difference is right to 0.15 s all round four laps (at the worst %.0f ms, %d places)" % (max(off) * 1000, seen), seen > 250 and max(off) < 0.15, max(off))
    T, first = Timer((*D.START, c.heading)), []
    T.drive(c, until=c.crossings[1] - 1, each=lambda t, m, s: first.append(s.has_diff))
    check("in the first lap there is no difference: nothing to measure it against", not any(first))

    # which lap the others are measured against
    def chain(*parts):
        """laps one after the other on circuits of different lengths that share the line: (length, pace)"""
        T, at, out = Timer((*D.START, 62.0)), 0.0, []
        for k, (length, pace) in enumerate(parts):
            c = D.Circuit((pace, 1.0), length=length, before=100 if k == 0 else 0)
            out += T.drive(c, first=0.0 if k == 0 else 0.5 - (at % 0.5 or 0.5) + 0.001, until=c.crossings[1], shift=at)
            at += c.crossings[1]
        c = D.Circuit((1.0, 1.0), length=parts[-1][0], before=0)
        out += T.drive(c, first=0.001, until=2, shift=at)
        return out, T.now()
    laps, s = chain((1200, 0.9), (1100, 0.95), (1200, 0.92))
    check("a quicker lap that is 8 % shorter is told, but it is not the best; the next of the full length is", [x[2] for x in laps] == [True, False, True] and s.best_ms == laps[2][0] < laps[0][0] and laps[1][0] < laps[0][0], laps)
    laps, s = chain((1200, 0.9), (1180, 0.95), (1200, 0.8))
    check("one that is 2 % shorter may be the best", [x[2] for x in laps] == [True, True, False] and s.best_ms == laps[1][0], laps)
    laps, s = chain((1500, 1.0), (1200, 0.7), (1200, 0.72), (1200, 0.71))
    check("was the first lap itself the odd one, two others of one length after each other take its place", [x[2] for x in laps] == [True, False, True, False] and s.best_ms == laps[2][0], laps)
    laps, s = chain((1200, 1.0), (1200, 0.9), (1200, 0.95))
    check("the gain is told against the best lap so far", s.has_gain and abs(s.gain * 1000 - (laps[2][0] - laps[0][0])) < 1.5 and s.best_ms == laps[0][0], (s.gain, laps))
    long = D.Circuit((0.9, 1.0, 0.95), length=24000)
    told_m, T = [], Timer((*D.START, long.heading))
    laps = T.drive(long, until=long.crossings[2] - 1, each=lambda t, m, s: told_m.append((m - 24000, s.has_diff)) if m > 24050 else None)
    check("a lap of 24 km: its time is told, the difference as far as 20 km", len(laps) == 1 and abs(laps[0][0] - true_laps(long)[0]) < 60 and all(h == (m < 19990) for m, h in told_m if abs(m - 19990) > 60), laps)

    # the clock of the unit runs over after 49.7 days
    c = D.Circuit((0.9, 0.95, 1.0))
    T = Timer((*D.START, c.heading), ticks=0x100000000 - 60000)
    laps, seen = T.drive(c, each=lambda t, m, s: wild.append(abs(s.now_ms - (t - c.crossings[int(m // 1200)]) * 1000)) if m > 0 else None), None
    check("the unit's clock may run over in the middle of a lap", len(laps) == 2 and all(abs(x[0] - y) < 60 for x, y in zip(laps, true_laps(c))) and max(wild) < 60, (laps, max(wild)))

    # the line, as the host sees it
    d, got = D.Dash(), D.Line()
    lib = d.c
    d.gps = "asked"; d.beat()
    check("no position: the line cannot be set, and says so", lib.dash_line_state() == D.LINE_CANNOT and d.laps().lost and not d.laps().can and not lib.dash_line_get(C.byref(got)))
    d.gps = "fix"
    for _ in range(4): d.ticks += 500; d.clock += .5; d.fix = d.clock; d.beat()
    d.command(D.CMD_LINE)
    check("a position but no direction yet: the same", lib.dash_line_state() == D.LINE_CANNOT and not lib.dash_line_get(C.byref(got)))
    d.drive(5, 12, 77)
    check("after a few metres it can be set", lib.dash_line_state() == D.LINE_NONE)
    d.command(D.CMD_LINE)
    ok = lib.dash_line_get(C.byref(got))
    check("and is set across the way, where the car is", ok and lib.dash_line_state() == D.LINE_SET and got.set == 1 and (got.lat, got.lon) == (micro(d.pos[0]), micro(d.pos[1])) and abs(got.heading - 77) < 1, (got.heading, lib.dash_line_state()))
    d = D.Dash(); d.beat(); d.drive(5, 12, 77); d.gps = "asked"; d.ticks += 5000; d.clock += 5; d.beat(); d.command(D.CMD_LINE)
    check("not with a position from 5 s ago", lib.dash_line_state() == D.LINE_CANNOT)
    ok = lib.dash_line_set(C.byref(got)); back = D.Line(); lib.dash_line_get(C.byref(back))
    check("a line that was kept can be given back", ok and bytes(got) == bytes(back) and lib.dash_line_state() == D.LINE_SET)
    bad = [D.Line(95000000, 0, 10, 1), D.Line(0, 190000000, 10, 1), D.Line(0, 0, float("nan"), 1), D.Line(0, 0, 400, 1), D.Line(0, 0, -5, 1)]
    check("one that is none is refused, and the old one stays", not any(lib.dash_line_set(C.byref(b)) for b in bad) and lib.dash_line_get(C.byref(back)) and bytes(got) == bytes(back))
    lib.dash_line_set(C.byref(D.Line(0, 0, 0, 0)))
    check("and it can be taken away", lib.dash_line_state() != D.LINE_SET)

    # through the whole of it: the host's beats come later than the positions, the car tells speed and direction itself
    c, d = D.Circuit((0.9, 1.0, 0.95)), D.Dash()
    begun = d.ticks
    c.drive(d, c.crossings[0], begun, frames=0); d.command(D.CMD_LINE)
    line = c.at((int(c.crossings[0] * 1000 + 19) // 20 * 20 - 240) // 500 / 2)[4]          # it lies where the last position was, which came 240 ms late
    c.drive(d, c.crossings[2] + 2, begun, frames=0)
    s, over = d.laps(), [c.when(line + 1200 * k) for k in range(3)]
    true = [(b - a) * 1000 for a, b in zip(over, over[1:])]
    check("two laps as the host tells them, with the line set while driving: %d ms after %.0f, true %.0f and %.0f" % (s.last_ms, s.last_ms - s.gain * 1000, true[1], true[0]), lib.dash_laps() == 2 and s.new_best and abs(s.last_ms - true[1]) < 40 and abs(s.last_ms - s.gain * 1000 - true[0]) < 40)
    check("the lap that runs is timed from the line, not from when the position came", abs(s.now_ms - (d.ticks - begun - over[2] * 1000)) < 40, s.now_ms)
    side = lambda t: math.radians(math.remainder(c.at(t + .05)[3] - c.at(t - .05)[3], 360)) / .1 * c.at(t)[2] / 9.81
    ahead = lambda t: (c.at(t + .05)[2] - c.at(t - .05)[2]) / .1 / 9.81
    mean = lambda f, t: sum(f(t - k * .1) for k in range(24)) / 24
    span = [2.4 + k * .1 for k in range(int((c.crossings[2] - .5) * 10))]
    sides, aheads = [mean(side, t) for t in span], [mean(ahead, t) for t in span]
    want = (max(sides), -min(sides), -min(aheads), max(aheads), max(c.at(t)[2] for t in span))
    check("and the most G each way is that of the circuit, as a mean over 2.3 s: right %.2f, left %.2f, brake %.2f, pull %.2f" % want[:4], all(abs(a - b) < 0.09 for a, b in zip((s.right, s.left, s.brake, s.pull), want)) and abs(s.top - want[4]) < 0.5,
          (s.right, s.left, s.brake, s.pull, s.top))
    best = s.best_ms
    n = D.Line(); lib.dash_line_get(C.byref(n)); lib.dash_line_set(C.byref(n))
    check("the same line given again forgets nothing", d.laps().best_ms == best)
    d.command(D.CMD_CLEAR); s = d.laps()
    check("clearing forgets laps, best and peaks, and keeps the line", lib.dash_laps() == 0 and not s.best_ms and not s.runs and not s.has_most and not s.top and not s.right and lib.dash_line_state() == D.LINE_SET, (s.laps, s.best_ms, s.top))
    c.drive(d, c.crossings[3] - 1, begun, frames=0)
    check("and nothing runs until the line is crossed again", not d.laps().runs)
    for what, v, w, name in (("right", lambda t: 20.0, lambda t: 14.05 * t, "right"), ("left", lambda t: 20.0, lambda t: -14.05 * t, "left"), ("braking", lambda t: 45 - 4.905 * t, lambda t: 9.0, "brake"), ("pulling away", lambda t: 4.905 * t, lambda t: 9.0, "pull")):
        d = fresh_painter(D.PAGE_COMPASS)
        told(d, 8, v, w, whole=False)
        s = d.laps(); most = {n: getattr(s, n) for n in ("right", "left", "brake", "pull")}
        check("half a g %s is kept as that, whatever page is shown, and as nothing else" % what, 0.46 < most.pop(name) < 0.54 and max(most.values()) < 0.06, most)
    d.news(side=0.9, ahead=0.1, speed=61.0)
    check("a G and a speed that the car tells itself count too", abs(d.laps().right - 0.9) < 0.01 and d.laps().top == 61)


# ---------------------------------------------------------------- the two track-day pages
ORANGE, DARK = (0xff, 0x8a, 0x1f), 100                       # DARK: a point none of whose colours is above this is ground, or a light that is off


class Canvas(C.Structure):
    _fields_ = [("px", C.c_void_p)] + [(n, C.c_int) for n in ("w", "h", "x0", "y0", "x1", "y1", "left", "cut", "px0", "py0", "px1", "py1")]


class Paint:
    """the painter of these pages alone, with any numbers"""

    def __init__(self):
        self.d = D.Dash()                                   # the library, begun anew
        self.px, self.ticks = (C.c_uint32 * (W * H))(), 50000
        self.cv = Canvas(C.addressof(self.px), W, H, 0, 0, W, H)
        LIB.track_paint.argtypes = [C.c_void_p, C.c_int, C.c_void_p, C.c_void_p, C.c_uint32, C.c_int, C.c_int]

    def __call__(self, over, car, laps, miles=0, anew=1, step=100):
        self.ticks += step
        self.new = LIB.track_paint(C.byref(self.cv), over, C.byref(car), C.byref(laps), self.ticks, miles, anew)
        return bytes(self.px)


def car_of(**said):
    car = D.Car(**said)
    for name in said: car.has |= D.HAS.get(name, 0)
    return car


def laps_of(**said):
    s = D.Laps(line=1, can=1, runs=1, ended_ms=0xffffffff, has_most=1)
    for name, v in said.items(): setattr(s, name, v)
    return s


SEGMENTS = {0x3f: "0", 0x06: "1", 0x5b: "2", 0x4f: "3", 0x66: "4", 0x6d: "5", 0x7d: "6", 0x07: "7", 0x7f: "8", 0x6f: "9", 0x40: "-", 0: " "}


def read(data, shape, x, y, h, align="right"):
    """reads the digits that stand there: looks at the middle of each of the seven lights. shape is like 0:00.0"""
    w, k = h * 0.5, h * 0.135
    wide = lambda ch: h * (0.2 if ch in ".:" else 0.62)
    x -= {"right": 1, "centre": 0.5, "left": 0}[align] * (sum(map(wide, shape)) - h * 0.1)
    out = ""
    for ch in shape:
        if ch in ".:": out += ch
        else:
            at = ((w / 2, k / 2 - h), (w - k / 2, -.75 * h), (w - k / 2, -.25 * h), (w / 2, -k / 2), (k / 2, -.25 * h), (k / 2, -.75 * h), (w / 2, -h / 2))
            out += SEGMENTS.get(sum((max(px(data, int(x + a - 0.09 * b), int(y + b))[:3]) > DARK + 50) << i for i, (a, b) in enumerate(at)), "?")
        x += wide(ch)
    return out


def clock_of(tenths): return "%d:%02d.%d" % (tenths // 600, tenths // 10 % 60, tenths % 10)
def shape_of(text): return "".join(c if c in ".:" else "0" for c in text)


def time_at(data, text, *where): return read(data, shape_of(text), *where) == text


def sign_at(data, digits, right, y, h):
    """-1, 0 or 1: what stands before the difference"""
    w = sum(h * (0.2 if ch == "." else 0.62) for ch in digits) - h * 0.1
    x = right - w - h * 0.1 - h * 0.21
    bar, up = (max(px(data, int(x + dx), int(y - h * a))[:3]) > DARK + 50 for dx, a in ((-h * 0.15, 0.5), (0, 0.35)))
    return 1 if bar and up else -1 if bar else 0


HERO, TIME, LAST, BEST, G_NOW, CORNER, BRAKE = (394, 200, 84), (508, 304, 58), (246, 350, 24), (246, 392, 24), (378, 377, 32), (522, 350, 24), (522, 392, 24)


def outside(data, black=True):
    """the first points that are painted where the car's own dials and texts are"""
    out, none = [], b"\0\0\0\xff" if black else b"\0\0\0\0"
    for y in range(H):
        a = W // 2 if y < 60 or y > 415 else math.ceil(edge(y))
        row = data[y * W * 4:(y + 1) * W * 4]
        for x0, x1 in ((0, a), (W - a, W)) + (((220, 420),) if y < 78 else ()):
            if row[x0 * 4:x1 * 4] != none * (x1 - x0): out.append((x0, y))
    return out


def free_columns(data, x0, y0, x1, y1):
    """the widest run of columns with nothing on them between two things that stand side by side"""
    best = run = 0
    for x in range(x0, x1):
        run = run + 1 if all(max(px(data, x, y)[:3]) <= DARK for y in range(y0, y1)) else 0
        best = max(best, run)
    return best


def pages():
    print("-- the track-day pages")
    c = D.Circuit((0.9, 0.97, 0.93, 1.0))

    def drive_to(at, page=D.PAGE_TRACK, line=True, miles=False, frames=100, **said):
        d = D.Dash(miles)
        d.command(D.CMD_PAGE, page)
        if said: d.news(**said)
        begun = d.ticks
        if line: c.drive(d, c.crossings[0], begun, frames); d.command(D.CMD_LINE)
        c.drive(d, at, begun, frames)
        return d, begun

    # what is written is what the lap timer says
    d, begun = drive_to(c.crossings[1] + 5)
    wrong, both, stale, before = [], set(), [], d.frame()
    t = c.crossings[1] + 5
    while t < c.crossings[4] - 1:
        t += 0.7
        c.drive(d, t, begun)
        d.ticks += 100; d.clock += .1; now = d.frame(); s = d.laps()                     # 100 ms on without news: all of it is of this moment
        d.ticks -= 100; d.clock -= .1
        if s.now_ms < 5200: continue
        diff = round(abs(s.diff) * 10 + 1e-4)
        text = "%d.%d" % (diff // 10, diff % 10)
        both.add((s.diff > 0) - (s.diff < 0) if diff else 0)
        good = time_at(now[0], clock_of(s.now_ms // 100), *TIME) and time_at(now[0], text, *HERO) and sign_at(now[0], text, *HERO) == ((s.diff > 0) - (s.diff < 0) if diff else 0)
        good &= time_at(now[0], clock_of((s.last_ms + 50) // 100), *LAST) and time_at(now[0], clock_of((s.best_ms + 50) // 100), *BEST)
        g = now_g(); g = math.hypot(g.side, g.ahead)
        corner = max(s.right, s.left)
        for v, where in ((g, G_NOW), (corner, CORNER), (s.brake, BRAKE)): good &= any(time_at(now[0], "%.1f" % (v + e), *where) for e in (0, .001, -.001))
        hero = (150, 100, 490, 205)
        good &= count(now[0], RED, hero) == 0 if s.diff < -.05 else count(now[0], GREEN, hero) == 0 if s.diff > .05 else True
        if not good: wrong.append((round(t, 1), clock_of(s.now_ms // 100), text, s.diff, g, corner, s.brake, [read(now[0], x, *w) for x, w in (("0:00.0", TIME), ("0.0", HERO), ("0:00.0", LAST), ("0:00.0", BEST), ("0.0", G_NOW), ("0.0", CORNER), ("0.0", BRAKE))]))
        # painted part by part it is the same as painted at once
        d.ticks += 100
        d.command(D.CMD_PAGE, D.PAGE_COMPASS); d.command(D.CMD_PAGE, D.PAGE_TRACK)
        if d.frame()[0] != now[0]: stale.append(t)
        d.ticks -= 100
    check("time, difference with its sign and colour, last, best and G read from 150 pictures are those of the lap timer", not wrong and both >= {-1, 1}, (wrong[:3], both))
    check("a page that was painted part by part is, point for point, the one painted at once", not stale, stale[:5])

    # any numbers at all: parts that change leave nothing behind and do not run into each other
    P, rng, bad, out, thin = Paint(), random.Random(7), [], [], []
    times = lambda: rng.choice((0, rng.randrange(20000, 99999), rng.randrange(100000, 5999999)))
    for over in (0, 1):
        for n in range(150):
            g = lambda: rng.choice((0.0, rng.uniform(0, 1.5)))
            s = laps_of(line=rng.random() < .8, can=rng.random() < .5, runs=rng.random() < .8, lost=rng.random() < .2, doubt=rng.random() < .2, laps=rng.choice((0, 3, 12, 123)), now_ms=times(), last_ms=times(), best_ms=times(),
                        last_doubt=rng.random() < .3, has_diff=rng.random() < .8, diff=rng.uniform(-3, 3) * rng.choice((.02, 1, 50)), has_gain=rng.random() < .7, gain=rng.uniform(-3, 3), new_best=rng.random() < .5,
                        ended_ms=rng.choice((100, 0xffffffff, 0xffffffff, 0xffffffff)), has_most=rng.random() < .9, right=g(), left=g(), brake=g(), pull=g())
            car = car_of(side=rng.uniform(-1.5, 1.5), ahead=rng.uniform(-1.5, 1.5), speed=rng.uniform(0, 95), range_km=rng.choice((3, 45, 412, 1234)), trip_km=rng.choice((0, 9.9, 123.4, 2345)))
            car.has &= rng.choice((0xffffffff, 0xffffffff, rng.getrandbits(11)))
            step = rng.choice((100, 137))
            s.now_ms = s.now_ms // 1000 * 1000 + n % 10 * 100                 # each a tenth of a second of its own, as they are
            if s.ended_ms < 4000: s.laps = 200 + n                            # and no two laps end in the same four seconds
            one = P(over, car, s, anew=0, step=step)
            for _ in range(rng.randrange(3)): P(over, car, s, anew=0)            # and some that say the same
            one = P(over, car, s, anew=0); again = P(over, car, s, anew=1, step=0)
            if one != again: bad.append((over, n))
            if outside(again, not over): out.append((over, n, outside(again, not over)[:2]))
    check("300 pages of random numbers, each painted over the one before: the same as painted at once", not bad, bad[:5])
    check("nothing of them lies under the car's dials, its warning icons or its texts", not out, out[:3])
    wide = laps_of(laps=122, now_ms=5999900, last_ms=5999900, best_ms=5999900, last_doubt=1, has_diff=1, diff=99.9, right=1.5, left=1.5, brake=1.5, pull=1.5)
    car = car_of(side=-1.5, ahead=0.2, speed=277.0, range_km=9999, trip_km=999.9)
    a = P(0, car, wide)
    for name, box in (("LAP 123 and the time", (240, 262, 330, 304)), ("LAST? and its time", (155, 332, 175, 350)), ("BEST and its time", (155, 374, 175, 392)), ("the times and the field", (240, 330, 262, 390)), ("the field and its number", (326, 352, 344, 376)),
                      ("G and CORNER", (390, 332, 414, 390)), ("CORNER and its number", (470, 332, 492, 350)), ("時差 and the difference", (205, 122, 245, 128))):
        if free_columns(a, *box) < 3: thin.append((name, free_columns(a, *box)))
    a = P(1, car, wide)
    for name, box in (("speed and its unit", (150, 380, 170, 405)), ("unit and line", (180, 380, 200, 405)), ("line and field", (196, 380, 206, 405)), ("field and G", (230, 380, 242, 405)), ("G and line", (262, 380, 278, 405)), ("line and lap time", (274, 380, 286, 405)),
                      ("lap time and difference", (370, 380, 390, 405)), ("difference and line", (424, 380, 440, 405)), ("line and RANGE", (435, 380, 446, 405)), ("RANGE and its number", (470, 380, 494, 405))):
        if free_columns(a, *box) < 2: thin.append((name, free_columns(a, *box)))
    a = P(1, car, laps_of(line=0), miles=1)
    if free_columns(a, 325, 380, 360, 405) < 2: thin.append("MILES and the trip")
    check("the widest numbers there can be do not touch what stands beside them", not thin, thin)

    # when it paints
    d, begun = drive_to(c.crossings[1] + 6)
    first, t0 = d.frame(), d.ticks
    serials, pics, same = [first[1]], [first[0]], True
    while d.ticks < t0 + 6000:
        c.drive(d, (d.ticks - begun + 20) / 1000, begun, frames=0)
        a, n = d.frame()
        same &= (n == serials[-1]) == (a == pics[-1])
        serials.append(n); pics.append(a)
    check("asked fifty times a second it paints ten times a second, not more (%d in 6 s)" % (serials[-1] - serials[0]), 55 <= serials[-1] - serials[0] <= 61)
    check("and the number of the picture changes when the picture does, and only then", same)
    d, begun = drive_to(20, line=False)
    for k in range(100):
        d.ticks += 100; d.clock += .1; d.fix = d.clock; d.beat(); d.c.dash_motion(d.ticks, 0.0, 10.0); d.frame()
        if k == 40: n = d.frame()[1]
    check("before there is a line, a car that stands gets no new picture", d.frame()[1] == n, (n, d.frame()[1]))

    # a lap that has just ended
    d, begun = drive_to(c.crossings[2] + 1.2)
    s, a = d.laps(), d.frame()[0]
    check("the end of a lap: its time stands there large, green, with the stripes and what was won", s.new_best and time_at(a, clock_of((s.last_ms + 50) // 100), 316, 302, 90, "centre") and count(a, ORANGE, (110, 80, 530, 100)) > 3000 and count(a, GREEN, (150, 212, 490, 302)) > 3000
          and not outside(a), (s.new_best, outside(a)[:3]))
    c.drive(d, c.crossings[2] + 3.6, begun); still = d.frame()[0]
    c.drive(d, c.crossings[2] + 4.8, begun); gone = d.frame()[0]
    check("for four seconds, then the next lap", time_at(still, clock_of((s.last_ms + 50) // 100), 316, 302, 90, "centre") and time_at(gone, clock_of(d.laps().now_ms // 100), *TIME))
    d, begun = drive_to(c.crossings[3] + 1.2)
    s, a = d.laps(), d.frame()[0]
    check("one that is slower has no stripes and no green, and says by how much", not s.new_best and s.has_gain and time_at(a, clock_of((s.last_ms + 50) // 100), 316, 298, 90, "centre") and count(a, ORANGE, (110, 80, 530, 100)) == 0 and count(a, GREEN) == 0 and count(a, RED, (200, 310, 320, 345)) > 60, s.has_gain)

    # nothing that is not known
    d = fresh_painter(D.PAGE_TRACK); d.gps = "asked"; d.ticks += 5000; d.beat()
    a = d.frame()[0]
    b = drive_to(20, line=False)[0].frame()[0]
    check("with nothing known there is no number and no light on it", count(a, GREEN) == 0 and count(a, RED) == 0 and read(a, "0.0", 392, 316, 42) == "-.-" and read(a, "0.0", 130, 164, 34, "left") == "-.-".replace("-", " ") or read(a, "0.0", 392, 316, 42) == " . ", read(a, "0.0", 392, 316, 42))
    check("before there is a line it asks for one, and shows G and the most of it", count(b, ORANGE, (160, 338, 480, 370)) > 900 and a[340 * W * 4:370 * W * 4] != b[340 * W * 4:370 * W * 4] and read(b, "0.0", 392, 316, 42)[0].isdigit() and not outside(a) and not outside(b), outside(b)[:3])
    d, begun = drive_to(c.crossings[0] + 20)
    a = d.frame()[0]
    check("the first lap: its time runs, and in the place of the difference stands none", time_at(a, clock_of(d.laps().now_ms // 100), *TIME) and read(a, "0.0", *HERO) == " . " and read(a, "0:00.0", *BEST) == " :  . " and count(a, GREEN, (134, 90, 506, 230)) == 0 == count(a, RED), read(a, "0.0", *HERO))
    d, begun = drive_to(c.crossings[1] + 10)
    for _ in range(40): d.ticks += 100; d.frame()
    a = d.frame()[0]
    check("no position for 4 s: the difference goes, the time runs on", read(a, "0.0", *HERO) == " . " and time_at(a, clock_of(d.laps().now_ms // 100), *TIME))
    for _ in range(300): d.ticks += 100; d.frame()
    check("and after half a minute the time goes too", read(d.frame()[0], "0:00.0", *TIME) == " :  . ", read(d.frame()[0], "0:00.0", *TIME))

    # the band over the map
    for name, page_line, miles in (("a lap", True, False), ("a trip", False, True)):
        d, begun = drive_to(c.crossings[1] + 20, D.PAGE_OVER, page_line, miles, range_km=287)
        a = d.frame()[0]
        alpha = [a[y * W * 4 + 3:(y + 1) * W * 4:4] for y in range(H)]
        check("the band with %s: alpha is 0 everywhere outside rows 372 to 411, and beside the band" % name, all(not any(r) for y, r in enumerate(alpha) if y < 371 or y > 412) and all(not any(r[:98]) and not any(r[542:]) for r in alpha) and all(any(r) for r in alpha[373:411]))
        check("every colour in it is multiplied by its alpha", all(max(a[i:i + 3]) <= a[i + 3] for i in range(371 * W * 4, 413 * W * 4, 4)))
        ground = [px(a, x, 375)[3] for x in range(170, 190)] + [px(a, x, 409)[3] for x in range(282, 420)]
        check("its ground is dark at three quarters", all(188 <= v <= 194 for v in ground) and px(a, 180, 375)[:3] == (0, 0, 0), sorted(set(ground)))
        g, s, unit = now_g(), d.laps(), 2.236936 if miles else 3.6
        speed, left = str(int(g.speed * unit + .5)), str(int(287 / (1.609344 if miles else 1) + .5))
        check("speed %s, G and range %s stand there" % (speed, left), time_at(a, speed, 157, 406, 28) and time_at(a, left, 531, 406, 27) and time_at(a, "%.1f" % math.hypot(g.side, g.ahead), 268, 404, 24), (read(a, "000", 157, 406, 28), read(a, "000", 531, 406, 27)))
        if page_line: check("and the lap time with the difference", time_at(a, clock_of(s.now_ms // 100), 281, 406, 28, "left") and time_at(a, "%.1f" % abs(s.diff), 432, 404, 20) and sign_at(a, "0.0", 432, 404, 20) == (1 if s.diff > 0 else -1), (read(a, "0:00.0", 281, 406, 28, "left"), s.diff))
        else: check("and the trip", time_at(a, "%.1f" % (g.trip_km / 1.609344), 424, 406, 28), (read(a, "0.0", 424, 406, 28), g.trip_km))
    d.command(D.CMD_PAGE, D.PAGE_TRACK)
    check("the page after it is solid again", is_solid(d.frame()[0]))

    # the made-up drive says so, and stays out of the real laps
    for page, box in ((D.PAGE_TRACK, (425, 120, 492, 148)), (D.PAGE_OVER, (440, 372, 540, 412))):
        d = D.Dash(); d.beat(); d.command(D.CMD_PAGE, page); d.command(D.CMD_DEMO, 1)
        for _ in range(100): d.ticks += 100; d.frame()
        a = d.frame()[0]
        d.command(D.CMD_DEMO, 0); d.ticks += 100; b = d.frame()[0]
        check("the made-up drive says DEMO, and nothing of it is left after it (%s)" % ("track" if page == D.PAGE_TRACK else "over"), count(a, INK, box) > 600 and count(b, GREEN) == 0 == count(b, INK, box) and d.c.dash_laps() == 0 and not d.laps().has_most, (count(a, INK, box), count(b, INK, box)))


# ---------------------------------------------------------------- the quick messages, against a car that is worked out here
class Road:
    """A car on a road, in steps of 5 ms, and what its unit makes of it. ahead(t) and side(t): the G that the driver wants
    at that second, side above 0 to the right; a car follows no quicker than JERK. speed: at the start, below 0 backwards.
    Nothing of this is taken from what is tested: the wheels give a pulse every 2 cm, the pulses of each block of time are
    counted, and a low-pass of the second order (0.3626 Hz, damping 0.704; faster: so many times that) makes the speed of it."""
    DT, JERK, PULSE, F0, DAMP = 0.005, 4.0, 0.02, 0.3626, 0.704

    def __init__(self, seconds, speed=0.0, ahead=lambda t: 0.0, side=lambda t: 0.0, course=80.0):
        self.v, self.ahead, self.side, self.turn, self.far, self.course = [], [], [], [], [], []
        v, a, far, way, back = speed, ahead(0), 0.37, course, speed < 0
        self.start = far
        for k in range(int(seconds / self.DT)):
            t = k * self.DT
            a += max(-self.JERK * self.DT, min(self.JERK * self.DT, ahead(t) - a))
            was = v
            v += a * 9.81 * self.DT
            if (v > 0 if back else v < 0): v = 0.0                          # the brakes stop it, and hold it
            turn = side(t) * 9.81 / v * 57.29578 if abs(v) > 0.5 else 0.0
            way += turn * self.DT
            far += (was + v) / 2 * self.DT
            for to, x in ((self.v, v), (self.ahead, (v - was) / self.DT / 9.81), (self.side, side(t) if turn else 0.0), (self.turn, turn), (self.far, far), (self.course, way)): to.append(x)
        self.seconds = seconds

    def told(self, every=0.1, faster=1.0, block=None):
        """each block of time: when it ended, the speed in steps of 10 mm/s, the mean turn rate, the direction at its end.
        every: how often it tells; the unit's own blocks are 100 ms whatever that is"""
        n, out = int(round((block or 0.1) / self.DT)), []
        w = 2 * math.pi * self.F0 * faster
        k = w * n * self.DT / 2                                              # the low-pass, by the bilinear rule
        b, a1, a2 = k * k / (1 + 2 * self.DAMP * k + k * k), 2 * (k * k - 1) / (1 + 2 * self.DAMP * k + k * k), (1 - 2 * self.DAMP * k + k * k) / (1 + 2 * self.DAMP * k + k * k)
        x1 = x2 = y1 = y2 = self.v[0]
        under = 0.0
        at = math.floor(self.start / self.PULSE)
        for i in range(n - 1, len(self.v), n):
            p = math.floor(self.far[i] / self.PULSE)
            x = (p - at) * self.PULSE / (n * self.DT)
            y = b * (x + 2 * x1 + x2) - a1 * y1 - a2 * y2
            under = under + y if p == at and y * self.v[0] < 0 or p == at and y < 0 <= self.v[0] else 0.0
            if p == at and (abs(y) < 0.002 or abs(under) > 0.02): x = x1 = y = y1 = 0.0        # it stands: the low-pass is emptied, also when it swings through 0
            x2, x1, y2, y1, at = x1, x, y1, y, p
            turn = sum(self.turn[i - n + 1:i + 1]) / n if p != at or x or y else 0.0
            out.append(((i + 1) * self.DT, math.trunc(y * 100) / 100, round(turn, 3), self.course[i]))
        step = every / (n * self.DT)
        return [out[int(j * step)] for j in range(int(len(out) / step))] if step > 1.01 else out


class Drive:
    """the same road told to the page in both ways, and what the page shows: every 20 ms the G that stand there.
    learned=False: a unit that does not know its sensors yet, speed and turn rate are 0 all the time. late=(from, to): the
    painter does not come between these seconds, and then gets all at once: the last speed of the slow way, every quick message"""

    def __init__(self, road, quick, page=D.PAGE_OVER, every=0.1, jitter=0.02, frame=0.1, seed=1, faster=1.0, right=1, noise=0.03, skip=lambda t: False, twice=0.0, wild=(), start=1000, slow=True, keep=None, miles=False, learned=True, late=()):
        rng, self.d = random.Random(seed), keep or D.Dash(miles)
        d = self.d
        if not keep: d.command(D.CMD_PAGE, page); d.gps = "asked"; d.ticks = start; d.beat()
        news, first = [], rng.uniform(0, 0.1)
        told, begun = road.told(0.1, faster), d.ticks
        if slow:
            for t, v, _, c in told[int(rng.uniform(0, 5))::5]: news.append((t + 0.01 + rng.uniform(0, 0.03), "slow", abs(round(v * 3.6) / 3.6), round(c, 1) % 360))
        if quick:
            for k, (t, v, w, _) in enumerate(road.told(every, faster, min(every, 0.1))):
                if skip(t): continue
                at = t + 0.01 + rng.uniform(0, jitter)
                w = (w + rng.gauss(0, noise)) * right if w or v else 0.0
                for when, dv, dw in wild:
                    if t <= when < t + every - 1e-6: v, w = v if dv is None else dv, w if dw is None else dw
                if not learned: v = w = 0.0
                news.append((at, "quick", v, w))
                if rng.random() < twice: news.append((at + rng.choice((0, 0.001, 0.008)), "quick", v, w))
        own = random.Random(seed + 1000)                                        # the pictures come at the same moments whatever else is told
        news += [(first + k * frame + own.uniform(0, 0.012), "frame", 0, 0) for k in range(int((road.seconds - first) / frame))]
        self.side, self.ahead, self.speed, self.grip, self.frames, self.has, side, ahead, speed, step = [], [], [], [], [], [], 0.0, 0.0, 0.0, 0
        news = [(t, "slow quick frame".split().index(what), what, a, b, t) for t, what, a, b in sorted(news)]
        if late:
            missed = [n for n in news if late[0] < n[0] < late[1]]
            news = [n for n in news if n not in missed] + [(late[1],) + n[1:] for n in [n for n in missed if n[2] == "slow"][-1:] + [n for n in missed if n[2] == "quick"]]
        for t, _, what, a, b, told_at in sorted(news, key=lambda n: (n[0], n[1], n[5])):
            while step * 0.02 < t: self.side.append(side); self.ahead.append(ahead); self.speed.append(speed); step += 1
            d.ticks = begun + int(round(t * 1000))
            stamp = begun + int(round(told_at * 1000))
            if what == "slow": d.c.dash_motion(stamp & 0xFFFFFFFF, a, b)
            elif what == "quick": d.quickly(stamp, a, b)
            else:
                d.c.dash_frame(d.ticks & 0xFFFFFFFF, None)
                car = now_g(); side, ahead, speed = car.side, car.ahead, car.speed
                self.grip.append(car.grip); self.has.append(car.has); self.frames.append((t, side, ahead, speed))
        self.most = d.laps()


def lateness(road, truth, shown, begin=1.0):
    """by how many seconds the shown curve has to be moved to fit the true one best, the error that is left then, and the error as it is seen (rms)"""
    def off(late):
        n, s = 0, 0.0
        for k in range(int(begin / 0.02), len(shown)):
            i = int(round((k * 0.02 - late) / road.DT))
            if 0 <= i < len(truth): n += 1; s += (shown[k] - truth[i]) ** 2
        return (s / n) ** 0.5
    best = min((off(k * 0.1), k * 0.1) for k in range(-2, 28))
    best = min((off(best[1] + k * 0.02), best[1] + k * 0.02) for k in range(-5, 6))
    return best[1], best[0], off(0.0)


def ramp(*points):
    """steps from one value to the next: (from this second, this value)"""
    return lambda t: [v for at, v in points if at <= t][-1]


def soft(*points):
    """straight from one to the next"""
    def at(t):
        for (t0, a), (t1, b) in zip(points, points[1:]):
            if t0 <= t < t1: return a + (b - a) * (t - t0) / (t1 - t0)
        return points[-1][1]
    return at


LAUNCH = soft((0, 0), (3, 0), (3.3, .62), (5.5, .6), (8, .42), (10.5, .3), (11, 0), (14, 0))
ROADS = {"launch": ("ahead", lambda: Road(14, 0, LAUNCH)), "hard braking": ("ahead", lambda: Road(12, 38, ramp((0, 0), (4, -.95), (12, 0)))), "braking": ("ahead", lambda: Road(12, 40, ramp((0, 0), (4, -.9), (6.6, 0)))), "short braking": ("ahead", lambda: Road(12, 40, ramp((0, 0), (4, -.7), (4.9, 0)))), "lift-off": ("ahead", lambda: Road(14, 22, ramp((0, 0), (2, .15), (6, -.12), (10, .05)))),
         "slalom": ("side", lambda: Road(16, 17, side=lambda t: .75 * math.sin(2 * math.pi * t / 3.2) * min(1, t / 2))), "long bend": ("side", lambda: Road(16, 22, side=soft((0, 0), (3, 0), (4, .6), (11, .6), (12, 0), (16, 0))))}


def quick():
    print("-- the quick messages: ten times a second turn rate and fine speed")
    span = lambda a: "%.2f to %.2f" % (min(a), max(a))
    mean = lambda a: sum(a) / len(a)

    # how late, and how wrong: the way it was until now beside the new one, eight times each with other moments and jitter
    print("      %-15s %-7s %-22s %-22s %-22s" % ("", "", "late, s", "error left when moved", "error as it is seen, g"))
    late, seen = {}, {}
    for name, (what, make) in ROADS.items():
        road = make()
        for new in (0, 1):
            x = [lateness(road, getattr(road, what), getattr(Drive(road, new, seed=k), what)) for k in range(8)]
            late[name, new], seen[name, new] = [a for a, _, _ in x], mean([c for _, _, c in x])
            print("      %-15s %-7s %-22s %-22s %-22s" % (name, "new" if new else "old", "%s, mean %.2f" % (span(late[name, new]), mean(late[name, new])), "%.3f" % mean([b for _, b, _ in x]), "%.3f" % seen[name, new]))
    for name in ("slalom", "long bend"): check("%s: G to the side is at most 0.35 s late (%s)" % (name, span(late[name, 1])), max(late[name, 1]) <= 0.35)
    for name in ("launch", "braking", "short braking", "hard braking"):
        check("%s: at most 0.5 s late on average (%s)" % (name, span(late[name, 1])), mean(late[name, 1]) <= 0.5 and max(late[name, 1]) <= 0.54, late[name, 1])
    check("and in every one of them what is seen is nearer to the truth than before, by half or more; in a braking of 0.9 s, half of which is over before it is seen, by a sixth", all(seen[n, 1] < (.85 if n == "short braking" else .52) * seen[n, 0] for n in ROADS), {n: (round(seen[n, 0], 3), round(seen[n, 1], 3)) for n in ROADS})

    # straight on. The pulses of the wheels beat against the 100 ms: some speeds are noisier than others, so all of them are tried
    out = []
    for k in range(60):
        x = Drive(Road(16, 14 + k * 0.01), 1, seed=k)
        a = [f[2] for f in x.frames if f[0] > 3]
        out.append((rms(a), max(map(abs, a)), max(abs(f[1]) for f in x.frames), max(x.most.brake, x.most.pull)))
    check("straight on at 60 speeds: noise under 0.03 g (rms %.3f in the middle, %.3f at the worst speed; the largest value %.3f), and none of it is a record" % (mean([o[0] for o in out]), max(o[0] for o in out), max(o[1] for o in out)),
          max(o[0] for o in out) < 0.03 and max(o[1] for o in out) < 0.045 and max(o[2] for o in out) < 0.02 and max(o[3] for o in out) < 0.02, max(out))
    x = Drive(Road(10, 0), 1)
    check("standing still there is no G at all", all(s == a == v == 0 for _, s, a, v in x.frames) and not x.d.c.sport_sprint_ms())
    road = Road(12, 20, ramp((0, 0), (4, -.9), (20, 0)))
    stands = next(i for i, v in enumerate(road.v) if v == 0) * Road.DT
    x = [max(abs(f[2]) for f in Drive(road, 1, seed=k).frames if f[0] > stands + 1.5) for k in range(4)] + [max(f[2] for f in Drive(road, 1, seed=k).frames) for k in range(4)]
    check("a hard stop is over 1.5 s after it stands (%.3f g), and is never told as a pull (%.3f g)" % (max(x[:4]), max(x[4:])), max(x[:4]) < .02 and max(x[4:]) < .06, x)
    back = Road(12, -4, side=lambda t: -.1 * min(1, max(0, t - 3)))
    x = Drive(back, 1)
    check("reversing: the side is right, and the speed has no sign", abs(x.frames[-1][1] + .1) < .01 and abs(x.frames[-1][3] - 4) < .1, x.frames[-1])
    for name, road in (("a crawl", Road(8, 1.2, side=lambda t: .05)), ("just over 5 km/h", Road(8, 1.6, side=lambda t: .05))):
        side = Drive(road, 1).frames[-1][1]
        check("a bend at %s (%.1f km/h): %s" % (name, road.v[0] * 3.6, "no G to the side" if road.v[0] < 1.39 else "there is"), side == 0 if road.v[0] < 1.39 else abs(side - .05) < .01, side)

    # is the low-pass of the car another than the one we undo, it must not run away
    for faster in (0.77, 1.3):
        out = {n: (Drive(ROADS[n][1](), 1, faster=faster), ROADS[n]) for n in ("launch", "braking")}
        l = {n: lateness(r[1](), getattr(r[1](), r[0]), getattr(x, r[0]))[0] for n, (x, r) in out.items()}
        top = {n: max(abs(f[2]) for f in x.frames) / (0.62 if n == "launch" else 0.9) for n, (x, r) in out.items()}
        check("were the car's low-pass 30 %% %s: %.2f and %.2f s late, the peak %.2f and %.2f times the true one, and calm again after it" % ("faster" if faster > 1 else "slower", l["launch"], l["braking"], top["launch"], top["braking"]),
              max(l.values()) < 0.72 and max(top.values()) < 1.5 and all(abs(x.frames[-1][2]) < 0.04 for x, _ in out.values()), (l, top))

    # five to twenty a second, early and late ones, missing ones, some twice, and a clock that runs over
    for every in (0.05, 0.0667, 0.1, 0.15, 0.2):
        out = {}
        for name in ("launch", "braking", "slalom"):
            what, road = ROADS[name][0], ROADS[name][1]()
            out[name] = []
            for k in range(4):
                rng = random.Random(k)
                out[name].append(lateness(road, getattr(road, what), getattr(Drive(road, 1, every=every, jitter=min(.03, .4 * every), skip=lambda t: rng.random() < .1, twice=.1, seed=k), what)))
        l, e = {n: max(a[0] for a in v) for n, v in out.items()}, {n: max(a[1] for a in v) for n, v in out.items()}
        most = 0.58 if every <= 0.1 else 0.66 if every < 0.2 else 0.9
        check("%2.0f a second, up to %.0f ms late, one of ten missing and one of ten twice: launch %.2f, braking %.2f, slalom %.2f s late at the worst" % (1 / every, min(30, 400 * every), l["launch"], l["braking"], l["slalom"]),
              l["launch"] <= most and l["braking"] <= most and l["slalom"] <= .35 and max(e.values()) < (0.15 if every < 0.2 else 0.27), (l, e))
    road = ROADS["braking"][1]()
    a, b = Drive(road, 1), Drive(road, 1, start=0x100000000 - 5000)
    check("the unit's clock may run over", a.frames == b.frames)

    # what is wrong goes past
    straight, bad = Road(12, 20), []
    for what, wild in [("a speed of %s" % v, [(6.0, v, None)]) for v in (0.0, -20.0, 19.8, 20.1, 20.2, 20.4, 21.0, 25.0, 60.0, 5000.0, float("nan"))] + [("a turn of %s" % w, [(6.0, None, w)]) for w in (10.0, 40.0, -60.0, 190.0, 900.0, float("nan"))] + [("both", [(6.0, 30.0, 40.0)])]:
        for twice in (0, 1):
            x = Drive(straight, 1, wild=wild, twice=twice)
            m = x.most
            if max(m.right, m.left, m.brake, m.pull) > .04 or not all(f[1] == f[1] and abs(f[1]) < 1.51 and abs(f[2]) < 1.51 for f in x.frames) or abs(x.frames[-1][2]) > .02: bad.append((what, twice, m.right, m.left, m.brake, m.pull))
    check("one wild message, whatever is in it and also if it comes twice, is no record and is over soon", not bad, bad)
    far = {(w, twice): max(abs(f[1]) for f in Drive(straight, 1, wild=[(6.0, None, w)], twice=twice).frames) for w in (16.0, 40.0, -60.0, 190.0) for twice in (0, 1)}
    check("and a turn rate that is wild by more than half a g is not even shown", max(far.values()) < .04, far)
    d = Drive(straight, 1, page=D.PAGE_SPORT, wild=[(6.0, None, 13.0)]).d
    best = [read(d.frame()[0], "0.0", 448, 399, 44)]
    d = Drive(Road(12, 20, side=lambda t: .52), 1, page=D.PAGE_SPORT).d
    best.append(read(d.frame()[0], "0.0", 448, 399, 44))
    check("nor is it the best corner of the sport page; a real one is", best == ["0.0", "0.5"], best)
    x = Drive(straight, 1, wild=[(6.0 + k * .1, 60.0, None) for k in range(60)])
    check("a speed that jumps and stays there is another source: no G comes of it", max(abs(f[2]) for f in x.frames) < .02 and abs(x.frames[-1][3] - 60) < .1, max(abs(f[2]) for f in x.frames))
    rec = {n: [(Drive(ROADS[n][1](), 1, seed=k).most, .62 if n == "launch" else .95 if n == "hard braking" else .7 if n == "short braking" else .9) for k in range(6)] for n in ("launch", "braking", "short braking", "hard braking")}
    part = {n: [(m.pull if n == "launch" else m.brake) / true for m, true in v] for n, v in rec.items()}
    check("the hardest pull and braking that are kept are the true ones to a tenth: " + ", ".join("%s %s" % (n, span(v)) for n, v in part.items()), all(.9 < p < 1.1 for v in part.values() for p in v), part)
    road = Road(12, 30, ramp((0, 0), (4, -1), (4.7, -.5), (8, 0)))
    x = [Drive(road, 1, seed=k).most.brake for k in range(8)]
    check("also that of a braking that eases off after 0.7 s: %s of 1.00" % span(x), all(.9 < b < 1.1 for b in x), x)
    road = ROADS["slalom"][1]()
    m = Drive(road, 1).most
    check("and so are the corners", abs(m.right - max(road.side)) < .05 and abs(m.left + min(road.side)) < .05, (m.right, m.left))

    # it stops, and it comes back
    road = Road(24, 25, side=soft((0, 0), (2, 0), (3, .5), (24, .5)), ahead=ramp((0, 0), (4, .05)))
    for gap in (0.6, 5.0):
        x, old = Drive(road, 1, skip=lambda t: 9 < t < 9 + gap), Drive(road, 0)
        step = max(abs(b[1] - a[1]) for a, b in zip(x.frames, x.frames[1:]) if a[0] > 4)
        quick_bit = [t for (t, *_), h in zip(x.frames, x.has) if h & D.HAS["grip"] and t > 8]
        pause = max(b - a for a, b in zip(quick_bit, quick_bit[1:]))
        after = [abs(a[1] - b[1]) for a, b in zip(x.frames, old.frames) if 11 < a[0] < 13.8]
        if gap < 1: check("%.1f s without a message: nothing changes" % gap, pause < .13 and step < .05, (pause, step))
        else: check("after 0.7 s without a message it is as it was before there were any, without a jump, and with the next one it is quick again", 4 < pause < 5 and step < .06 and max(after) < .01, (pause, step, max(after)))
    brake = Road(14, 40, ramp((0, 0), (5, -.6)))
    x = Drive(brake, 1, skip=lambda t: 7 < t < 12)
    y = Drive(brake, 1, skip=lambda t: t < 7)
    check("also in the middle of braking", max(abs(b[2] - a[2]) for a, b in zip(x.frames, x.frames[1:]) if 7.2 < a[0] < 10) < .1 and max(abs(b[2] - a[2]) for a, b in zip(y.frames, y.frames[1:]) if 6.5 < a[0] < 10) < .2, (max(abs(b[2] - a[2]) for a, b in zip(x.frames, x.frames[1:]) if 7.2 < a[0] < 10), max(abs(b[2] - a[2]) for a, b in zip(y.frames, y.frames[1:]) if 6.5 < a[0] < 10)))
    y = Drive(Road(12, 20, side=ramp((0, 0), (6, .6))), 1, skip=lambda t: t < 6.4)
    step = max(abs(b[1] - a[1]) for a, b in zip(y.frames, y.frames[1:]))
    check("a bend that is there when they begin is not jumped to", .1 < step < .32 and abs(y.frames[-1][1] - .6) < .02, step)
    # the car says 0 also when it does not know its speed
    x = Drive(Road(12, 20, side=lambda t: .3), 1, wild=[(k * .1, 0.0, None) for k in range(130)])
    check("a speed of 0 while the slow way says 72 km/h is none: the slow one is taken, and the turn rate still counts", abs(x.frames[-1][3] - 20) < .1 and abs(x.frames[-1][1] - .3) < .03, x.frames[-1])

    # a unit that has not learned its sensors yet says 0 and 0 all the time: that alone is not standing
    def same(x, y, begin): at = {f[0]: f for f in y.frames}; return max(max(abs(p - q) for p, q in zip(f[1:], at[f[0]][1:])) for f in x.frames if f[0] > begin)
    bend = Road(14, 20, side=lambda t: .3)
    x = Drive(bend, 1, learned=False, slow=False)
    check("speed 0 and turn 0, and nobody else says that it stands: no G and no speed, not 0", not any(h & (D.HAS["side"] | D.HAS["speed"]) for h in x.has), sorted(set(x.has)))
    x, y = Drive(bend, 1, learned=False), Drive(bend, 0)
    check("the slow way says that it drives: all is as it was without the quick one", same(x, y, 0) < .001 and x.most.right == y.most.right, (same(x, y, 0), x.most.right, y.most.right))
    road = Road(16, 0, LAUNCH)
    x, y = Drive(road, 1, learned=False), Drive(road, 0)
    moves = next(t for t, _, _, v in y.frames if v > .6)
    check("the slow way says that it stands: 0 G. It drives off: from then on (%.1f s) as it was without the quick one" % moves, all(f[2] == 0 and h & D.HAS["side"] for f, h in zip(x.frames, x.has) if 2 < f[0] < 3) and same(x, y, moves + .8) < .02, same(x, y, moves + .8))
    x = Drive(Road(14, 14, ramp((0, 0), (4, -.4))), 1, slow=False)
    check("a speed that has come down to 0 before our eyes is standing, whoever else is silent", max(map(abs, x.frames[-1][1:])) < .01 and x.has[-1] & D.HAS["side"] and x.has[-1] & D.HAS["speed"], (x.frames[-1], x.has[-1]))

    x = Drive(bend, 1, slow=False, wild=[(k * .1, 0.0, 0.0) for k in range(60, 140)])
    check("a speed that falls from 72 km/h to 0 at once is lost, not standing: no G", not any(h & D.HAS["side"] for f, h in zip(x.frames, x.has) if f[0] > 7), x.has[-1])
    d, seen = D.Dash(), []
    d.command(D.CMD_PAGE, D.PAGE_OVER); d.gps = "asked"; d.ticks = 1000; d.beat()
    for k in range(100):
        d.ticks += 100; d.quickly(d.ticks, 0.0, 0.0)
        if k < 40 and k % 5 == 0: d.c.dash_motion(d.ticks, 0.0, 80.0)
        d.frame(); seen.append(bool(now_g().has & D.HAS["side"]))
    check("and what the slow way said of standing counts for 3 s, not for ever", seen[39] and not any(seen[72:]), seen)

    # each message is of its own time, whenever the painter gets it
    road = Road(30, 0, soft((0, 0), (5, 0), (5.3, .62), (10, .45), (15, .1), (17, -.6), (19, 0), (30, 0)), lambda t: .5 if 20 < t < 23 else 0)
    x = Drive(road, 1, late=(3, 15.8)); clock = [LIB.sport_sprint_ms()]
    y = Drive(road, 1); clock.append(LIB.sport_sprint_ms())
    new = [(f, h) for f, h in zip(x.frames, x.has) if f[0] > 15.8]
    check("12.8 s of messages at one stroke: from the first picture on it is as if they had come in time", new[0][1] & D.HAS["grip"] and same(x, y, 16.2) < .02, (same(x, y, 16.2), new[0]))
    check("and so are the records; the clock from 0 to 100 has the same time or none", all(abs(getattr(x.most, k) - getattr(y.most, k)) < .01 for k in ("pull", "brake", "right", "left")) and clock[1] > 3000 and clock[0] in (0, clock[1]), (x.most.pull, y.most.pull, clock))
    bend, bad = Road(16, 20, side=lambda t: .3), []
    for name, old in (("one", [0]), ("100 of them", range(100))):
        for before in (0, 1):                                                # 0: they are the first that ever come, 1: there were some of now
            y = Drive(bend, before, seed=5)
            d, t = y.d, y.d.ticks
            was = now_g()
            for k in old: d.quickly(t - 12800 + k * 100, 33.0, -40.0)
            d.frame(); car = now_g()
            if (car.has & D.HAS["grip"]) != (was.has & D.HAS["grip"]) or abs(car.side - was.side) > .01 or abs(car.speed - was.speed) > .1: bad.append((name, before, car.side, was.side, car.speed, was.speed))
            if d.laps().left > .02 and (before or name == "one"): bad.append((name, before, "record", d.laps().left))
            if before:
                d.ticks += 90; d.quickly(d.ticks - 5, 20.0, .3 * 9.81 / 20 * 57.29578); d.frame()
                if not now_g().has & D.HAS["grip"] or abs(now_g().side - .3) > .02: bad.append((name, "the next one of now", now_g().side))
    check("messages that are 3 to 13 s old are not shown as now, and take nothing away from those of now; one alone is no record", not bad, bad)
    road = Road(14, 0, LAUNCH)
    out = []
    for old in (0, 1):
        x = Drive(Road(6.5, 0, LAUNCH), 0, seed=2)
        d, t = x.d, x.d.ticks
        if old:
            for k in range(20): d.quickly(t - 12000 + k * 100, 12.0, 0.1)
        for k in range(16): d.c.dash_motion((t + 200 + 500 * k) & 0xFFFFFFFF, 15.0 + k * 1.2, 80.0)
        out.append(d.c.sport_sprint_ms())
    check("nor do they stop the clock from 0 to 100 that runs on the slow way", out[0] == out[1] > 0, out)
    d = D.Dash()
    d.command(D.CMD_PAGE, D.PAGE_OVER); d.gps = "asked"; d.ticks = 1000; d.beat()
    course = 0.0
    for k in range(3):                                                       # late three times: a corner to the right was missed, and there is one to the left just now
        d.ticks += 12800; d.c.dash_motion(d.ticks, 8.0, course % 360)
        for n in range(128): d.quickly(d.ticks - 12790 + n * 100, 8.0, 26.0 if 40 <= n < 100 else 0.1)
        for n in range(60):
            d.ticks += 100; turns = -40.0 if n < 15 else 0.1
            course += turns / 10; d.quickly(d.ticks, 8.0, turns)
            if n % 5 == 4: d.c.dash_motion(d.ticks, 8.0, course % 360)
    check("a corner that is over is no evidence of the sign of the one that is now", d.state()["right"] != -1, d.state()["right"])

    # which sign is a turn to the right? the direction says so
    def late_course(road, late=.8): k = int(late / Road.DT); road.course = [road.course[0]] * k + road.course[:-k]; return road
    bends = late_course(Road(44, 8, side=lambda t: (.35 if int(t / 10) % 2 else -.35) if 4 <= t % 10 < 7.7 else 0.0, course=40))          # street corners of 90 degrees, left and right, over north
    for right in (1, -1):
        x = Drive(bends, 1, right=right, seed=3)
        fit = [f[1] * bends.side[min(len(bends.side) - 1, int((f[0] - .15) / Road.DT))] for f in x.frames]
        when = [f[0] for f, k in zip(x.frames, fit) if k < -.03]
        flips = sum((a > 0) != (b > 0) for a, b in zip([k for k in fit if abs(k) > .03], [k for k in fit if abs(k) > .03][1:]))
        m = x.d.state()["right"]
        if right > 0: check("a turn to the right is told with plus: it is shown right from the first moment on", not when and m == 1, (when[:3], m))
        else: check("it is told with minus: in the second corner (after %.0f s) that is learned, and it is never changed again" % max(when), when and max(when) < 20 and flips == 1 and m == -1, (when[-3:], flips, m))
        check("and the hardest corner each way is on its side", abs(x.most.right - .35) < .04 and abs(x.most.left - .35) < .04, (x.most.right, x.most.left))
    x = Drive(Road(30, 14, side=lambda t: .3 if t > 15 else -.12 if t > 2 else 0), 1, right=-1, seed=2)
    check("also the most that was kept before it was learned is put on its side", abs(x.most.right - .3) < .03 and abs(x.most.left - .12) < .03 and x.d.state()["right"] == -1, (x.most.right, x.most.left, x.d.state()["right"]))
    weave = {(p, late, g, v): Drive(late_course(Road(40, v, side=lambda t: g * math.sin(2 * math.pi * t / p)), late), 1, seed=3).d.state()["right"] for p, g, v in ((2, .4, 17), (2.5, .3, 20), (3.2, .7, 17), (4, .5, 12), (6, .35, 9), (8, .5, 9), (12, .35, 14)) for late in (.6, 1.0, 1.2)}
    check("a direction that comes up to 1.2 s late never teaches the wrong one", -1 not in weave.values(), weave)
    d = Drive(bends, 1, right=1, seed=3)
    for k in range(3): y = Drive(bends, 1, right=-1, seed=4 + k, keep=d.d)
    check("once learned it stays, whatever comes", y.d.state()["right"] == 1)
    x = Drive(Road(20, 0), 1)
    y = Drive(Road(20, 20), 1)
    check("standing and driving straight on teach nothing", x.d.state()["right"] is None and y.d.state()["right"] is None)

    # what is read stands still for a moment, what is looked at does not
    for frame in (0.1, 0.066, 0.05):
        road = Road(12, 25, soft((0, 0), (1, .5), (3, -.7), (5, .4), (7, -.6), (9, .5), (12, -.5)), lambda t: .6 * math.sin(t * 2.2))
        x = Drive(road, 1, frame=frame)
        x.grip, x.frames = zip(*[(g, f) for g, f in zip(x.grip, x.frames) if f[0] > 1.5])
        news = [t for (t, *_), a, b in zip(x.frames[1:], x.grip, x.grip[1:]) if a != b]
        dots = sum(a[1:3] != b[1:3] for a, b in zip(x.frames, x.frames[1:]))
        check("a picture every %.0f ms: the dot moves in %d of %d, the number in %d: at most every %.0f ms" % (frame * 1000, dots, len(x.frames), len(news), 1000 * min(b - a for a, b in zip(news, news[1:]))),
              dots > (.7 if frame == 0.1 else .95) * len(x.frames) and min(b - a for a, b in zip(news, news[1:])) > .17 and len(news) > 35, (dots, len(news)))
    hold = {p: 0 for p in (D.PAGE_SPORT, D.PAGE_TRACK, D.PAGE_OVER)}
    where = {D.PAGE_SPORT: (170, 399, 44, "left"), D.PAGE_TRACK: (392, 316, 42), D.PAGE_OVER: (268, 404, 24)}
    for page in hold:
        d = Drive(Road(4, 25), 1, page=page).d
        texts, t0, v = [], d.ticks, 25.0
        for k in range(120):
            d.ticks = t0 + k * 50
            if k % 2 == 0: d.quickly(d.ticks - 7, v, 40 * math.sin(k / 9))
            data = d.frame()[0]
            texts.append((read(data, "0.0", *where[page]), "%.1f" % now_g().grip))
        hold[page] = sum(a[0] != b[0] for a, b in zip(texts, texts[1:]))
        if any(a != b for a, b in texts): hold[page] = -1
    check("the G that is printed on the three pages is that one, and changes %s times in 6 s" % ", ".join(map(str, hold.values())), all(10 < n <= 34 for n in hold.values()), hold)

    # the clock from 0 to 100
    print("      %-22s %-6s %-34s %-34s" % ("0 to 100 km/h", "true", "old: off by, s", "new: off by, s"))
    shapes = {"hard, then less": lambda k: soft((0, 0), (3, 0), (3.3, .62 * k), (5.5, .6 * k), (8, .42 * k), (10.5, .3 * k), (20, .25 * k)), "even": lambda k: ramp((0, 0), (3, .55 * k)),
              "first the wheels spin": lambda k: soft((0, 0), (3, 0), (3.2, .35 * k), (4.2, .4 * k), (4.6, .7 * k), (6.5, .55 * k), (9, .4 * k), (20, .3 * k))}
    off = {0: [], 1: []}
    for name, shape in shapes.items():
        for k in (.75, 1.0, 1.2):
            road, line = Road(15, 0, shape(k)), []
            true = (next(i for i, v in enumerate(road.v) if v >= 27.7778) - next(i for i, v in enumerate(road.v) if v > 0)) * Road.DT
            for new in (0, 1):
                e = [LIB.sport_sprint_ms() / 1000 - true for n in range(8) if Drive(road, new, seed=n)]
                off[new] += e; line.append("%+.2f to %+.2f, mean %+.2f" % (min(e), max(e), mean(e)))
            print("      %-22s %-6.2f %-34s %-34s" % (name, true, *line))
    check("the clock is right to a tenth of a second (at the worst %.0f ms, before %.0f ms)" % (1000 * max(map(abs, off[1])), 1000 * max(map(abs, off[0]))), max(map(abs, off[1])) < .1)
    road = Road(72, 0, soft((0, 0), (60, 0), (60.3, .62), (72, .5)))
    true = (next(i for i, v in enumerate(road.v) if v >= 27.7778) - next(i for i, v in enumerate(road.v) if v > 0)) * Road.DT
    x = [Drive(road, 1, seed=k).d.c.sport_sprint_ms() / 1000 - true for k in range(4)]
    check("also after a minute of standing (%+.2f s at the worst)" % max(x, key=abs), max(map(abs, x)) < .1, x)
    road = Road(15, 0, shapes["even"](1.0))
    x = [Drive(road, 1, skip=lambda t: t > 5, seed=k).d.c.sport_sprint_ms() for k in range(4)] + [Drive(road, 1, skip=lambda t: t < 5, seed=k).d.c.sport_sprint_ms() for k in range(4)]
    check("if the messages stop or begin in the middle of it, no time is told: the two speeds are not as late as each other", not any(x), x)
    check("in miles it is 60 mph", abs(Drive(road, 1, page=D.PAGE_SPORT, miles=True).d.c.sport_sprint_ms() / 1000 - (next(i for i, v in enumerate(road.v) if v >= 26.8224) - next(i for i, v in enumerate(road.v) if v > 0)) * Road.DT) < .1)
    road = ROADS["launch"][1]()
    x = [lateness(road, road.v, Drive(road, n).speed)[0] for n in (0, 1)]
    check("the speed itself is %.2f s late instead of %.2f" % (x[1], x[0]), x[1] < .25 < x[0])

    # how often the pages paint
    d = Drive(Road(6, 25, side=lambda t: .3 * math.sin(3 * t)), 1, page=D.PAGE_TRACK).d
    for name, every, most in (("50 ms", 50, 20), ("20 ms", 20, 20)):
        n0, t0 = d.frame()[1], d.ticks
        while d.ticks < t0 + 4000:
            d.ticks += every
            if (d.ticks - t0) % 100 == 0: d.quickly(d.ticks, 25.0, 7 * math.sin(d.ticks / 300))
            d.frame()
        n = (d.frame()[1] - n0) / 4
        check("asked every %s the track page gives %.0f pictures a second, not more than %d" % (name, n, most), 12 <= n <= most + .5, n)


# ---------------------------------------------------------------- only what changed is painted
def drive(pair, scripts, page, demo, step=66, miles=False):
    """the same drive for the painter and for the one that paints every picture from nothing; script(d, ms) before each
    picture says what the car says; one of them for each of the two, as it may keep its own count. Gives: how many pictures differed, and how many were new"""
    ds = [D.Dash(miles, lib) for lib in pair]
    made = [scripts() for _ in ds]
    out = []
    for d in ds:
        d.beat(); d.command(D.CMD_DEMO, demo); d.command(D.CMD_PAGE, page); d.gps = "asked"
    differ, new, last, first = 0, 0, 0, None
    for k in range(10 ** 9):
        got = []
        for d, script in zip(ds, made):
            d.ticks += step
            if not script(d, k * step): got = None; break
            got.append(d.frame())
        if got is None: break
        if got[0][1] != last: new += 1; last = got[0][1]
        if got[0] != got[1]:
            differ += 1
            if first is None: first = k * step
    return differ, new, first


def anything(seed):
    """a car that says all sorts of things: values come and go, the shift strip, a door, a sprint, a gear, other pages"""
    r, now = random.Random(seed), {}

    def script(d, ms):
        if ms > 60000: return False
        if ms % 660 == 0:
            now.clear()
            if r.random() < .85: now.update(side=r.choice((0, .02, -.3, .5, .85, -1.4)) * r.random(), ahead=r.choice((0, .3, -.9, 1.3)) * r.random())
            if r.random() < .8: now.update(speed=r.choice((0, 0, 3, 12, 30)))
            if r.random() < .6: now.update(rpm=r.choice((0, 900, 3000, 5890, 5950, 6900)))
            if r.random() < .5: now.update(gear=r.choice((0, 1, 4, 8)))
            if r.random() < .15: now.update(doors=r.choice((2, 16, 32)))
        if ms % 9900 == 4620: d.command(D.CMD_PAGE, r.choice((D.PAGE_COMPASS, D.PAGE_RANGE, D.PAGE_TRACK, D.PAGE_SPORT)))
        if ms % 9900 == 5280: d.command(D.CMD_PAGE, D.PAGE_SPORT)
        said = dict(now)
        if "side" in said: said["side"] += .004 * (ms // 66 % 7)             # the dot wanders a little between the news
        d.news(**said)
        return True
    return script


def sprint(d, ms):
    d.news(speed=max(0.0, (ms - 4000) / 1000 * 6.0) if ms < 14000 else 0.0, **({"side": .2, "ahead": .4} if ms > 2000 else {}))
    return ms < 30000


def parts():
    print("-- only what changed is painted")
    pair = ("libdash.so", "libdash-whole.so")
    for name, page, miles, step in (("the grip page", D.PAGE_SPORT, False, 66), ("in miles, every 33 ms", D.PAGE_SPORT, True, 33), ("the show, all three pages", D.PAGE_SHOW, False, 66)):
        differ, new, first = drive(pair, lambda: lambda d, ms: ms < 2 * 44000 + 1000, page, 1, step, miles)
        check("the whole made-up drive twice, %s: all %d new pictures are those of painting everything, to the bit" % (name, new), differ == 0 and new > 400, (differ, new, first))
    for seed in range(4):
        differ, new, first = drive(pair, lambda: anything(seed), D.PAGE_SPORT, 0)
        check("a car that says all sorts of things (%d): %d new pictures, the same" % (seed, new), differ == 0 and new > 100, (differ, new, first))
    differ, new, first = drive(pair, lambda: sprint, D.PAGE_SPORT, 0)
    check("standing, a launch, the clock and after it: %d new pictures, the same" % new, differ == 0 and new > 50, (differ, new, first))
    # it does paint only a part: a point that nothing changed stays as it was found, even one that is wrong
    d = D.Dash()
    d.beat(); d.command(D.CMD_PAGE, D.PAGE_SPORT)
    d.news(side=.3, ahead=.1, speed=10, gear=3)
    for _ in range(60): d.ticks += 100; d.frame()
    px_of = lambda: d.c.dash_frame(d.ticks & 0xFFFFFFFF, None).contents
    mark = [(20 * W + 20) * 4, (240 * W + 20) * 4]
    for at in mark: px_of()[at] = 77
    serial = d.frame()[1]
    d.news(side=-.3, ahead=.1, speed=10, gear=3); d.ticks += 100
    data, after = d.frame()
    check("a dot that has moved: the page is new, and its far corners were left alone", after > serial and all(data[at] == 77 for at in mark), (serial, after, [data[at] for at in mark]))


if __name__ == "__main__":
    for part in [p for p in (pictures, sport, motion, quick, track, pages, parts) if len(sys.argv) < 2 or p.__name__ in sys.argv[1:]]: part()
    print("\n%d checks hold" % GOOD if not BAD else "\n%d of %d checks FAIL" % (BAD, GOOD + BAD))
    sys.exit(1 if BAD else 0)
