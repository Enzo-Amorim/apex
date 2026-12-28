/* SPDX-License-Identifier: MIT
 * The lap timer. See lap.h. */
#include "lap.h"

enum { STEP_M = 10, STEPS = 2000, SHORTEST_MS = 20000, GAP_MS = 3000, GIVEN_UP_MS = 30000 };
#define HALF_LINE 25.0f        /* metres to each side of its middle */
#define AWAY 50.0f             /* a lap has been so far from the line at least: a car that stands on it drives none */
#define ALIKE 0.05f            /* two laps are of the same way if their lengths differ by no more than this part */

static struct {
  lap_line line;
  int have; u32 at; i32 lat, lon; float heading, along, across;      /* the last position, and how many metres it is from the line */
  int runs, doubt, away, steps; u32 from; float m;                         /* the lap that is driven */
  int has_diff; float diff;
  int laps, last_doubt, new_best, has_gain; float gain; u32 last_ms, best_ms;
  float best_m, odd_m; int best_steps;                                     /* odd_m: the length of the last lap if it was another than the best one's */
  u32 mark[2][STEPS]; int mine;                                            /* when each 10 metres were passed: mark[mine] in this lap, the other in the best one */
  int has_most; float right, left, brake, pull, top;
} l;

static float hyp(float x, float y) { return m_sqrt(x * x + y * y); }
/* From one place to another, in metres. A millionth of a degree is 0.111 m; the difference is taken in whole numbers, so nothing is lost. */
static void way(i32 lat0, i32 lon0, i32 lat, i32 lon, float *north, float *east)
{
  i32 d = lon - lon0;
  if (d > 180000000) d -= 360000000; else if (d < -180000000) d += 360000000;
  *north = (float)(lat - lat0) * 0.111195f;
  *east = (float)d * 0.111195f * m_cos((float)(lat0 / 2 + lat / 2) / 1e6f);
}
/* where it is from the line: along its direction (below 0: before it), and across */
static void place(void)
{
  float n, e, c = m_cos(l.line.heading), s = m_sin(l.line.heading);
  way(l.line.lat, l.line.lon, l.lat, l.lon, &n, &e);
  l.along = n * c + e * s; l.across = e * c - n * s;
}

static void forget(void)
{
  l.runs = l.doubt = l.away = l.steps = l.has_diff = l.laps = l.last_doubt = l.new_best = l.has_gain = l.best_steps = 0;
  l.last_ms = l.best_ms = 0;
  l.m = l.best_m = l.odd_m = l.diff = l.gain = 0;
}
void lap_init(void) { u32 i; for (i = 0; i < sizeof l; i++) ((u8 *)&l)[i] = 0; }
void lap_clear(void) { forget(); l.has_most = 0; l.right = l.left = l.brake = l.pull = l.top = 0; }
int lap_count(void) { return l.laps; }

/* ---- the line ---- */
int lap_can(u32 ticks) { return l.have && since(ticks, l.at) <= GAP_MS && l.heading >= 0; }
int lap_line_set(const lap_line *n)
{
  if (!n->set) { l.line.set = 0; forget(); return 1; }
  if (n->lat < -90000000 || n->lat > 90000000 || n->lon < -180000000 || n->lon > 180000000 || !(n->heading >= 0 && n->heading <= 360)) return 0;
  if (l.line.set && l.line.lat == n->lat && l.line.lon == n->lon && l.line.heading == n->heading) return 1;
  l.line = *n; l.line.set = 1;
  forget();
  if (l.have) place();
  return 1;
}
int lap_line_here(u32 ticks)
{
  lap_line n;
  if (!lap_can(ticks)) return 0;
  n.lat = l.lat; n.lon = l.lon; n.heading = l.heading; n.set = 1;
  return lap_line_set(&n);
}
int lap_line_get(lap_line *to) { *to = l.line; return l.line.set; }

/* ---- the lap that is driven ---- */
/* so many metres further, between two moments: every 10 metres get their time */
static void drive(float far, u32 t0, u32 t1)
{
  float m = l.m + far;
  while (l.steps < STEPS && (float)(l.steps * STEP_M) <= m) {
    float k = far > 0 ? ((float)(l.steps * STEP_M) - l.m) / far : 0;
    l.mark[l.mine][l.steps++] = t0 - l.from + (u32)(k * (float)(t1 - t0) + 0.5f);
  }
  l.m = m;
}
static void begin(u32 ticks, int doubt) { l.runs = 1; l.doubt = doubt; l.away = l.steps = l.has_diff = 0; l.from = ticks; l.m = 0; drive(0, ticks, ticks); }

/* The best lap is the one the others are measured against, so it has to be the same way without a gap. Is the best one
 * itself of another length than two laps one after the other, then that one was odd (a way through the pits), and the newer of the two is taken. */
static void finish(u32 ms)
{
  int alike = !l.best_ms || m_abs(l.m - l.best_m) <= ALIKE * l.best_m, again = l.odd_m > 0 && m_abs(l.m - l.odd_m) <= ALIKE * l.odd_m;
  l.laps++;
  l.last_ms = ms; l.last_doubt = l.doubt;
  l.new_best = 0;
  l.has_gain = l.best_ms && alike && !l.doubt;
  l.gain = l.has_gain ? (float)(i32)(ms - l.best_ms) / 1000 : 0;
  if (l.doubt) return;
  l.odd_m = alike ? 0 : l.m;
  if (alike ? l.best_ms && ms >= l.best_ms : !again) return;
  l.new_best = 1;
  l.best_ms = ms; l.best_m = l.m; l.best_steps = l.steps; l.odd_m = 0;
  l.mine = !l.mine;
}

/* the best lap's time at the same distance */
static void compare(void)
{
  const u32 *b = l.mark[!l.mine];
  int i = (int)(l.m / STEP_M), n = l.best_steps;
  float t, last = (float)((n - 1) * STEP_M);
  l.has_diff = 0;
  if (!l.runs || l.doubt || !l.best_ms || !n) return;
  if (i + 1 < n) t = (float)b[i] + (float)(b[i + 1] - b[i]) * (l.m / STEP_M - (float)i);
  else if (l.best_m - last > STEP_M + 1) return;                           /* longer than the table */
  else if (l.m < l.best_m) t = (float)b[n - 1] + (float)(l.best_ms - b[n - 1]) * (l.m - last) / (l.best_m - last);
  else if (l.m <= l.best_m * (1 + ALIKE)) t = (float)l.best_ms;
  else return;
  l.diff = ((float)(l.at - l.from) - t) / 1000;
  l.has_diff = 1;
}

void lap_position(u32 ticks, i32 lat, i32 lon, float heading)
{
  i32 gap = (i32)(ticks - l.at);
  u32 was_at = l.at;
  float n = 0, e = 0, far = 0, a0 = l.along, c0 = l.across, k, pace;
  int late;
  if (l.have && gap <= 0 && gap > -5000) return;                           /* the same again, or an older one */
  if (l.have && gap > 0) {
    way(l.lat, l.lon, lat, lon, &n, &e);
    far = hyp(n, e);
    if (far > (float)gap * 0.1f) {                                         /* over 100 metres a second: no car came that way. It is left out; if it lasts, the lap is given up */
      if (gap <= GAP_MS) return;
      gap = 0;
    }
  }
  if (!l.have || gap <= 0 || gap > GIVEN_UP_MS) {                          /* begin again from here */
    l.have = 1; l.runs = l.has_diff = 0;
    l.at = ticks; l.lat = lat; l.lon = lon; l.heading = heading;
    if (l.line.set) place();
    return;
  }
  late = gap > GAP_MS;
  pace = far / ((float)gap / 1000);
  if (heading < 0 && pace > 3) { heading = m_atan2(e, n); if (heading < 0) heading += 360; }       /* nobody told the direction: it is the way just driven */
  l.at = ticks; l.lat = lat; l.lon = lon; l.heading = heading;
  if (!l.line.set) return;
  place();
  if (late) l.doubt = 1;
  if (pace < 0.5f) far = 0;                                               /* standing, the positions wander: that is no way driven */
  k = l.along - a0;                                                        /* so far in the line's direction. Within 60 degrees of it: that is half of the way at least, or the car says it heads there (at a walk a position 2 m off turns the way) */
  if (a0 <= 0 && l.along > 0 && (k >= 0.5f * hyp(k, l.across - c0) || (heading >= 0 && m_cos(heading - l.line.heading) >= 0.5f)) && m_abs(c0 + (l.across - c0) * (-a0 / k)) <= HALF_LINE) {
    u32 when = was_at + (u32)(-a0 / k * (float)gap + 0.5f);
    float before = far * (-a0 / k);
    if (l.runs) {
      drive(before, was_at, when);
      if (when - l.from >= SHORTEST_MS && l.away) finish(when - l.from);
    }
    begin(when, late);                                                     /* also after a lap that does not count: the last time over the line is the one the lap began with */
    drive(far - before, when, ticks);
  } else if (l.runs) drive(far, was_at, ticks);
  if (hyp(l.along, l.across) > AWAY) l.away = 1;
  compare();
}

void lap_most(int has_g, float side, float ahead, float speed)
{
  if (has_g) {
    l.has_most = 1;
    if (side > l.right) l.right = side;
    if (-side > l.left) l.left = -side;
    if (ahead > l.pull) l.pull = ahead;
    if (-ahead > l.brake) l.brake = -ahead;
  }
  if (speed > l.top) l.top = speed;
}

void lap_mirror(void) { float r = l.right; l.right = l.left; l.left = r; }

void lap_read(u32 ticks, lap_state *o)
{
  u32 old = l.have ? since(ticks, l.at) : GIVEN_UP_MS + 1;
  o->line = l.line.set; o->can = lap_can(ticks);
  o->lost = old > GAP_MS;
  o->runs = l.runs && old <= GIVEN_UP_MS;            /* so long without a position, nobody knows if the line was passed */
  o->doubt = l.doubt; o->laps = l.laps;
  o->now_ms = o->runs ? since(ticks, l.from) : 0;
  o->last_ms = l.last_ms; o->best_ms = l.best_ms; o->last_doubt = l.last_doubt;
  o->metres = l.m;
  o->has_diff = o->runs && l.has_diff && !o->lost; o->diff = o->has_diff ? l.diff : 0;
  o->new_best = l.new_best; o->has_gain = l.has_gain; o->gain = l.gain;
  o->ended_ms = 0xffffffff;
  o->has_most = l.has_most; o->right = l.right; o->left = l.left; o->brake = l.brake; o->pull = l.pull; o->top = l.top;
}
