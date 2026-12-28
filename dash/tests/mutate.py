#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Breaks the lap timer and the track-day pages on purpose, one way at a time, each in a scratch copy, and runs the tests
on it: every line of the output must say that the break was NOTICED. A line that says MISSED is a hole in the tests.

    python3 tests/mutate.py [word]         JOBS=n: so many at once (4 without it); word: only the breaks whose text has it

Each entry of BREAKS names a file, the text that is replaced, what stands there then, and what is broken by that.
Noticed means: checks of tests/test_core.py fail, or it ends badly, or the compiler refuses the file."""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAP, TRACK, DASH = "lap.c", "track.c", "dash.c"
PARTS = {LAP: "track", TRACK: "pages", DASH: "track pages", "look.h": "pages sport"}

BREAKS = [
    # ---- the line and the crossing
    (LAP, "u32 when = was_at + (u32)(-a0 / k * (float)gap + 0.5f);", "u32 when = ticks;", "a crossing is timed at the position after it"),
    (LAP, "u32 when = was_at + (u32)(-a0 / k * (float)gap + 0.5f);", "u32 when = was_at + (u32)gap / 2;", "a crossing is timed in the middle between two positions"),
    (LAP, "#define HALF_LINE 25.0f", "#define HALF_LINE 45.0f", "passing 40 m beside the line counts"),
    (LAP, "#define HALF_LINE 25.0f", "#define HALF_LINE 15.0f", "20 m from the middle does not count"),
    (LAP, "k >= 0.5f * hyp(k, l.across - c0)", "k >= 0.2f * hyp(k, l.across - c0)", "70 degrees across the direction counts"),
    (LAP, "a0 <= 0 && l.along > 0 && (k >= 0.5f * hyp(k, l.across - c0) || (heading >= 0 && m_cos(heading - l.line.heading) >= 0.5f))", "(a0 <= 0) != (l.along <= 0)", "the line counts both ways"),
    (LAP, "|| (heading >= 0 && m_cos(heading - l.line.heading) >= 0.5f)", "", "a position 2 m off at a walk loses the crossing"),
    (LAP, "* 0.111195f * m_cos((float)(lat0 / 2 + lat / 2) / 1e6f);", "* 0.111195f;", "east and west are as long at 60 degrees as at the equator"),
    (LAP, "if (d > 180000000) d -= 360000000; else if (d < -180000000) d += 360000000;", "", "180 degrees east is the end of the world"),
    (LAP, "l.along = n * c + e * s; l.across = e * c - n * s;", "l.along = n * c - e * s; l.across = e * c + n * s;", "the line lies mirrored"),
    # ---- which laps count
    (LAP, "if (when - l.from >= SHORTEST_MS && l.away)", "if (when - l.from >= SHORTEST_MS)", "a car that stands on the line drives laps"),
    (LAP, "if (when - l.from >= SHORTEST_MS && l.away)", "if (l.away)", "laps under 20 s count"),
    (LAP, "  if (late) l.doubt = 1;", "", "a lap with a gap is called certain"),
    (LAP, "    begin(when, late); ", "    begin(when, 0); ", "the lap after a gap across the line is called certain"),
    (LAP, "  if (l.doubt) return;\n", "", "an uncertain lap becomes the best"),
    (LAP, "|| gap > GIVEN_UP_MS) {", ") {", "a lap with half a minute missing goes on"),
    (LAP, "      if (gap <= GAP_MS) return;\n", "", "one wild position ends the lap"),
    (LAP, "if (l.have && gap <= 0 && gap > -5000) return;", "", "an older position starts it anew"),
    (LAP, "o->runs = l.runs && old <= GIVEN_UP_MS;", "o->runs = l.runs;", "the time runs on for ever without positions"),
    (LAP, "o->has_diff = o->runs && l.has_diff && !o->lost;", "o->has_diff = o->runs && l.has_diff;", "an old difference stays"),
    # ---- the best lap and the difference to it
    (LAP, "#define ALIKE 0.05f", "#define ALIKE 0.15f", "a lap that is 8 % shorter becomes the best"),
    (LAP, "#define ALIKE 0.05f", "#define ALIKE 0.01f", "a lap that is 2 % shorter does not"),
    (LAP, "l.odd_m = alike ? 0 : l.m;", "l.odd_m = 0;", "an odd first lap stays the best for ever"),
    (LAP, "  l.mine = !l.mine;\n", "", "the best lap's times are written over by the next one's"),
    (LAP, "l.best_ms && ms >= l.best_ms : !again) return;", "0 : !again) return;", "every lap is the best"),
    (LAP, "float k = far > 0 ? ((float)(l.steps * STEP_M) - l.m) / far : 0;", "float k = 1;", "the 10 metres are timed at the next position"),
    (LAP, "t = (float)b[i] + (float)(b[i + 1] - b[i]) * (l.m / STEP_M - (float)i);", "t = (float)b[i];", "the best lap's time comes in steps of 10 m"),
    (LAP, "    drive(far - before, when, ticks);\n", "", "the way after the line is not counted"),
    (LAP, "else if (l.best_m - last > STEP_M + 1) return;", "", "beyond 20 km a difference is made up"),
    (LAP, "while (l.steps < STEPS && ", "while (", "a long lap writes past its table"),
    # ---- the most G, the line, the clock
    (LAP, "if (-side > l.left) l.left = -side;", "if (side > l.left) l.left = side;", "a corner to the left is told as one to the right"),
    (LAP, "l.heading >= 0; }", "1; }", "the line is set without a direction"),
    (LAP, "|| !(n->heading >= 0 && n->heading <= 360)) return 0;", ") return 0;", "a line with a heading that is no number is taken"),
    (LAP, "void lap_clear(void) { forget(); l.has_most = 0;", "void lap_clear(void) { forget(); l.line.set = 0; l.has_most = 0;", "clearing takes the line away"),
    (LAP, "u32 old = l.have ? since(ticks, l.at) : GIVEN_UP_MS + 1;", "u32 old = l.have ? (ticks > l.at ? ticks - l.at : 0) : 0;", "with no position ever, none is missed"),
    (DASH, "    lap_position(at, now.lat, now.lon,", "    lap_position(now.ticks, now.lat, now.lon,", "a position is timed when the host tells it"),
    (DASH, "* (v + sv / (float)n) / 9.81f;", "* v / 9.81f;", "a corner that is left on the throttle is told too hard"),
    (DASH, "g.now.gps == DASH_GPS_FIX && lap_can(g.now.ticks) ? DASH_LINE_NONE : DASH_LINE_CANNOT;", "DASH_LINE_NONE;", "the host is not told that the line cannot be set"),
    (DASH, "{ if (g.page != value) g.anew = 1; g.page = value; }", "g.page = value;", "a page that has not changed does not come back"),
    (DASH, "g.laps = lap_count(); g.lap_ended = now.ticks;", "g.laps = lap_count();", "the end of a lap is not shown"),
    (DASH, "if (made_up) { demo_car", "if (0) { demo_car", "the demo shows nothing"),
    # ---- the pages
    (TRACK, "static u32 hue(int d) { return d < 0 ? LIVE : d > 0 ? HOT : INK; }", "static u32 hue(int d) { return d > 0 ? LIVE : d < 0 ? HOT : INK; }", "faster is red"),
    (TRACK, "  if (d > 0) {\n", "  if (0) {\n", "slower has the sign of faster"),
    (TRACK, "if (!t.fresh) copy(rows(c), t.ground, x, y - FIRST, w, h);", "", "numbers are painted over each other"),
    (TRACK, "  if (!t.fresh && slot == t.slot) return 0;\n", "", "it paints as often as it is asked"),
    (TRACK, "if (!t.fresh && t.sign[which] == sign) return 0;", "", "every part is painted each time"),
    (TRACK, "cv_clear(c, over ? 0 : BLACK);", "cv_clear(c, BLACK);", "the band hides the map"),
    (TRACK, "VEIL = 0xc0000000", "VEIL = 0x60000000", "the band is too light to read on"),
    (TRACK, "stir((u32)d, (u32)why)", "(u32)d", "the reason why there is no difference stays the old one"),
    (TRACK, "part(c, 5, near_tenth(l->best_ms), 157, 366, 97, 32)", "part(c, 5, near_tenth(l->best_ms), 175, 366, 79, 32)", "the place of the best time is cleared too narrow"),
    (TRACK, "seg(c, l->runs ? o : \"-:--.-\", 508, 304, 58, l->runs ? INK : DEEP,", "seg(c, o, 508, 304, 58, INK,", "a time is shown that nobody measured"),
    (TRACK, "if (v->demo && !over)", "if (0)", "the made-up drive does not say DEMO"),
    (TRACK, "if (demo) demo_tag(c, 488, 400);\n  else", "", "nor does the band"),
    (TRACK, "rect(c, 118, 317, 404, 2, DEEP);", "rect(c, 100, 317, 440, 2, DEEP);", "a line runs under the dials"),
    (TRACK, "(miles ? 2.236936f : 3.6f)", "3.6f", "the band tells miles in kilometres"),
    ("track.h", "LAP_SHOWN_MS = 4000", "LAP_SHOWN_MS = 9000", "the end of a lap stands there too long"),
]


def one(entry):
    path, old, new, what = entry
    with tempfile.TemporaryDirectory(prefix="track-mutate-") as t:
        for name in ("pc", "tests", "tools"): shutil.copytree(os.path.join(HERE, name), os.path.join(t, name), ignore=shutil.ignore_patterns("__pycache__"))
        for name in os.listdir(HERE):
            if name == "Makefile" or name.endswith((".c", ".h")): shutil.copy(os.path.join(HERE, name), t)
        p = os.path.join(t, path)
        with open(p, encoding="utf-8") as f: text = f.read()
        if text.count(old) != 1: return False, "NOT APPLIED (the source has changed, mend this entry): " + what
        with open(p, "w", encoding="utf-8") as f: f.write(text.replace(old, new))
        # an unused name is no fault that the tests are for: the compiler may not refuse the break for that alone
        made = subprocess.run(["make", "pc", "PC_EXTRA=-Wno-unused -Wno-unused-parameter"], cwd=t, capture_output=True, text=True)
        if made.returncode: return False, "REFUSED by the compiler, so it says nothing about the tests: %s\n%s" % (what, made.stderr[-600:])
        for parts in (PARTS.get(path, "pages").split(), []):
            try: r = subprocess.run([sys.executable, "tests/test_core.py", *parts], cwd=t, capture_output=True, text=True, timeout=120)
            except subprocess.TimeoutExpired: return True, "NOTICED (the tests do not end): " + what
            n = sum(ln.startswith("FAIL") for ln in r.stdout.splitlines())
            if n or r.returncode: return True, "NOTICED (%s): %s" % ("%d checks fail" % n if n else "the tests end badly", what)
        return False, "MISSED: " + what


def main():
    wanted = [b for b in BREAKS if len(sys.argv) < 2 or any(w in b[0] + " " + b[3] for w in sys.argv[1:])]
    missed = 0
    with ThreadPoolExecutor(int(os.environ.get("JOBS") or 4)) as pool:
        for good, line in pool.map(one, wanted):
            print(line, flush=True)
            missed += not good
    print("\nall %d breaks were noticed" % len(wanted) if not missed else "\n%d of %d breaks were MISSED or could not be made" % (missed, len(wanted)))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
