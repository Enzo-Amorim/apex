#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Breaks the lap timer, the track-day pages and the quick messages on purpose, one way at a time, each in a scratch copy, and runs the tests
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
LAP, TRACK, DASH, QUICK, SPORT = "lap.c", "track.c", "dash.c", "quick.c", "sport.c"
PARTS = {LAP: "track", TRACK: "pages", DASH: "track pages quick", QUICK: "quick", "quick.h": "quick", SPORT: "sport quick parts", "look.h": "pages sport", "canvas.c": "parts"}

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
    # ---- the quick messages
    (QUICK, "#define LAG0 5.191f", "#define LAG0 10.0f", "the car's low-pass is taken for a faster one"),
    (QUICK, "#define LAG1 3.208f", "#define LAG1 2.0f", "the car's low-pass is taken for one that swings"),
    (QUICK, "#define FASTEST 12.0f", "#define FASTEST 8.0f", "it follows a braking as slowly as noise"),
    (QUICK, "#define FOLLOW 8.0f", "#define FOLLOW 12.0f", "it follows noise as fast as a braking"),
    (QUICK, "#define CALM 0.04f", "#define CALM 0.0f", "small changes are not calmed"),
    (QUICK, "#define CALM 0.04f", "#define CALM 0.4f", "large changes are calmed too"),
    (QUICK, "v < SLOW && v > -SLOW ? 0 :", "", "there is G to the side at a crawl"),
    (QUICK, "#define SLOW 1.39f", "#define SLOW 1.8f", "5 km/h are 6.5"),
    (QUICK, "pressed(v * turn * RAD / G)", "pressed(m_abs(v) * turn * RAD / G)", "in reverse the side is the wrong one"),
    (QUICK, "q.on && gap <= 0 && gap > -60000", "0", "an older message starts all anew"),
    (QUICK, "since(ticks, q.said) >= 30", "1", "the same message twice is a pace of the clock"),
    (QUICK, "  if (n < 1) return 0;\n", "  if (n < 1) n = 1;\n", "the same message twice counts twice"),
    (QUICK, "  return step + (gap - step) / 10;", "  return gap;", "early and late messages are taken as they come"),
    (QUICK, "if (r < off) { off = r; best = p; }", "if (!j) best = p;", "the pace is that of the last gap alone"),
    (QUICK, "if (q.other >= (q.gaps < GAPS ? 1 : 9))", "if (0)", "the pace is always the first one"),
    (QUICK, "if (!q.odd) { q.odd = 1; q.odd_at = ticks; return 0; }", "", "one odd speed is believed"),
    (QUICK, "    if ((float)since(ticks, q.odd_at) < 0.3f * q.every) return 0;\n", "", "an odd speed that comes twice is believed"),
    (QUICK, "if (!sound(d, MOST)) { d = 0;", "if (0) { d = 0;", "a speed from another source is a crash"),
    (QUICK, "#define ODD_SPEED 0.25f", "#define ODD_SPEED 0.08f", "a hard braking is odd"),
    (QUICK, "    if (!q.odd_turn) { q.odd_turn = 1; q.turn_odd_at = ticks; return 0; }\n", "", "one odd turn rate is believed"),
    (QUICK, "    if ((float)since(ticks, q.turn_odd_at) < 0.3f * q.every) return 0;\n", "", "an odd turn rate that comes twice is believed"),
    (QUICK, "middle(&q.sides, 3); o->most_ahead", "q.side; o->most_ahead", "the last G to the side is the record, not the middle one of three"),
    (QUICK, "o->most_ahead = q.proven;", "o->most_ahead = q.ahead;", "what is shown is the record of braking"),
    (QUICK, "if (most > q.hope[way]) most = q.hope[way];", "most = q.hope[way];", "a braking is a record that the told speed does not bear out"),
    (QUICK, "  most = m_abs(slope) * 1.5f;", "  most = m_abs(slope);", "the record of a short braking is too small"),
    (QUICK, "HOPE_MS = 1200", "HOPE_MS = 200", "the record is forgotten before the told speed bears it out"),
    (QUICK, "SETTLE_MS = 600", "SETTLE_MS = 0", "it is shown before it is settled"),
    (QUICK, "gap > -60000", "gap > -5000", "a message that is 13 s old starts all anew"),
    (QUICK, "told > (q.ran ? 2 : STANDS) && since(ticks, q.zero_at) > (q.ran ? 1500 : 0)) : told < 0 || told > STANDS)", "0) : told < 0)", "a speed of 0 is believed although the slow way says that it drives"),
    (QUICK, ": told < 0 || told > STANDS)", ": told > STANDS)", "a speed of 0 is believed although nobody says that it stands"),
    (QUICK, "(told < 0 ? !q.ran :", "(told < 0 ? 0 :", "once it stood, a speed of 0 is believed for ever"),
    (QUICK, "(told < 0 ? !q.ran :", "(told < 0 ? 1 :", "a speed that came down to 0 is not believed"),
    (QUICK, "m->speed == 0 && m->turn == 0 && !taken", "0", "a turn rate of 0 from a unit that has not learned is believed"),
    (QUICK, "  else if (since(q.course_at, ticks) < 500) q.by_turn", "  else q.by_turn", "an old corner is evidence of the sign of the one that is now"),
    (DASH, "    if (g.sprint_has && (i32)(ticks - g.sprint_ticks) < 0) return;", "", "an old message stops the clock of the slow way"),
    (DASH, "  u32 least = OLD_MS;\n", "  u32 least = 0xffffffff;\n", "the slow way's speed counts for ever"),
    (QUICK, "  if (speed == 0) start(0, 0);  ", "  if (speed == 0) {}  ", "standing, the low-pass is not emptied, and it may roll back"),
    (QUICK, "|| (q.stopped && m_abs(speed) <= m_abs(q.told))", "", "after a hard stop the page tells a pull"),
    (QUICK, "since(ticks, q.speed_at) < QUICK_QUIET_MS,", "1,", "the last braking stays when the messages stop"),
    (QUICK, "since(ticks, q.turn_at) < QUICK_QUIET_MS;", "1;", "the last bend stays when the messages stop"),
    ("quick.h", "QUICK_QUIET_MS = 700", "QUICK_QUIET_MS = 300", "a short pause ends the quick way"),
    ("quick.h", "QUICK_QUIET_MS = 700", "QUICK_QUIET_MS = 2500", "a long pause does not"),
    (QUICK, "  q.sign = -1;\n", "", "a right turn that is told with minus is never learned"),
    (QUICK, "q.votes += q.by_course * q.by_turn > 0 ? 1 : -1;", "q.votes += q.by_course * q.by_turn > 0 ? -1 : 1;", "the direction teaches the wrong sign"),
    (QUICK, "  if (q.sure || !q.on) return 0;", "  if (!q.on) return 0;", "the sign is learned again and again"),
    (QUICK, "a < 45 || b < 45 ||", "a < 1 || b < 1 ||", "a degree is evidence of the sign"),
    (QUICK, "  while (d > 180) d -= 360;\n  while (d < -180) d += 360;\n", "", "north is a turn of 360 degrees"),
    (QUICK, "#define SET_OFF_MS 230", "#define SET_OFF_MS 0", "the clock starts when the told speed does"),
    (DASH, "if (quick_heading(ticks, speed, course)) { lap_mirror();", "if (quick_heading(ticks, speed, course)) {", "what was learned does not put the records on their side"),
    (DASH, "  if (q && q->off) sport_sets_off(q->off_at);\n", "", "the clock is not told that the car has set off"),
    (DASH, "    sport_other_speed();\n", "", "the clock runs from the one speed to the other"),
    (DASH, "GLIDE_QUICK_MS = 80", "GLIDE_QUICK_MS = 260", "quick values glide as slowly as the others"),
    (DASH, "HAND_OVER_MS = 500", "HAND_OVER_MS = 0", "from one way to the other the dot jumps"),
    (DASH, "PRINT_MS = 180", "PRINT_MS = 0", "the numbers change with every picture"),
    (DASH, "PRINT_MS = 180", "PRINT_MS = 600", "the numbers stand too long"),
    (DASH, "if (!(g.car.has & CAR_G) && !quick_has(ticks)) lap_most(", "if (!(g.car.has & CAR_G)) lap_most(", "the slow way books records beside the quick one"),
    (DASH, "lap_most(1, q.most_side, q.most_ahead, -1);", "lap_most(1, q.side, q.ahead, -1);", "one wild message is the record of the laps"),
    (DASH, "c->corner = q.has & QUICK_SIDE && !(g.car.has & CAR_G) ? m_abs(q.most_side) : m_abs(c->side);", "c->corner = m_abs(c->side);", "one wild message is the best corner"),
    (DASH, "c->speed = q.has & QUICK_SPEED ? m_abs(q.speed) : g.speed;", "c->speed = q.has & QUICK_SPEED ? q.speed : g.speed;", "in reverse the speed is below 0"),
    (DASH, "c->speed = q.has & QUICK_SPEED ? m_abs(q.speed) : g.speed;", "c->speed = g.speed;", "the speed on the page stays the late one"),
    (LAP, "void lap_mirror(void) {", "void lap_mirror(void) { return;", "left and right are not exchanged"),
    (SPORT, "v->has & CAR_QUICK ? v->grip : g", "g", "the grip of the sport page is not held"),
    (SPORT, "now->has & CAR_QUICK ? now->corner : m_abs(now->side)", "m_abs(now->side)", "the best corner is what is shown"),
    (SPORT, "s.known && since(ticks, s.sprint_from) < 1500", "0", "a start is forgotten until the speed is there"),
    (TRACK, "v->has & CAR_QUICK ? v->grip : hyp(v->side, v->ahead)", "hyp(v->side, v->ahead)", "the G of the track page is not held"),
    (TRACK, "now / (v->has & CAR_QUICK ? 50 : 100)", "now / 100", "the track page is no quicker than before"),
    # ---- painting only what changed
    (SPORT, "if (o.cell[i] != on->cell[i]) place(", "if (o.cell[i] != on->cell[i] && i > 40) place(", "only-what-changed: some cells are not painted again"),
    (SPORT, "if (o.bar[i] != on->bar[i]) place_bar(&p, i);", "", "only-what-changed: the light bars are not painted again"),
    (SPORT, "if (on->dot) place_dot(&p, on->x, on->y, o.geared);", "", "only-what-changed: where the dot was stays painted"),
    (SPORT, "GY + 62 - (float)SPORT_GEAR.ascent - 4", "GY - 30", "only-what-changed: the box of the gear is too low"),
    (SPORT, "if (differs(o.best, on->best)) place(", "if (0) place(", "only-what-changed: the best corner keeps its old number"),
    (SPORT, "if (differs(o.time, on->time)) place(", "if (0) place(", "only-what-changed: the clock of the sprint stands still"),
    (SPORT, "if (o.shift) place(", "if (0) place(", "only-what-changed: the shift strip does not run"),
    (SPORT, "if (doors || on->doors) place(", "if (doors) place(", "only-what-changed: a shut door's warning stays"),
    (SPORT, "| (u32)o.bottom << 4", "", "only-what-changed: the words of the old bottom line stay"),
    (SPORT, "whole_page = anew || on->px != c->px || on->mode != mode;", "whole_page = on->px != c->px || on->mode != mode;", "only-what-changed: another page's picture is not painted over"),
    ("canvas.c", "if (from < c->left) from = c->left;", "if (from < s.x0) from = s.x0;", "only-what-changed: a piece of a shape begins its sums at its own edge"),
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
    sound = subprocess.run(["make", "test"], cwd=HERE, capture_output=True, text=True)
    if sound.returncode: print("the tests fail without any break, so nothing here would mean anything:\n" + "\n".join(ln for ln in sound.stdout.splitlines() if ln.startswith("FAIL"))); return 1
    with ThreadPoolExecutor(int(os.environ.get("JOBS") or 4)) as pool:
        for good, line in pool.map(one, wanted):
            print(line, flush=True)
            missed += not good
    print("\nall %d breaks were noticed" % len(wanted) if not missed else "\n%d of %d breaks were MISSED or could not be made" % (missed, len(wanted)))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
