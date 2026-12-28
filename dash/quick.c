/* SPDX-License-Identifier: MIT
 * G from the quick messages. See quick.h. */
#include "quick.h"

/* The car counts its wheels' pulses for 100 ms and puts them through a low-pass of the second order, 0.363 Hz with a
 * damping of 0.704, before it tells the speed: 0.62 s late when it changes evenly. LAG0 and LAG1 are that low-pass:
 * y'' = LAG0 * (speed - y) - LAG1 * y'. */
#define LAG0 5.191f
#define LAG1 3.208f
#define LATE_S (LAG1 / LAG0)
/* How fast our idea of the car follows, in radians a second: the four roots lie as in a Butterworth filter of this
 * size, which makes it 2.61 / size seconds late. Faster is noisier, with the third power. So it is slow as long as the
 * car says what was expected, where all that is left is noise, and fast when it says something else. */
#define FOLLOW 8.0f
#define FASTEST 12.0f
#define FASTER 150.0f          /* so much more for each metre a second that it is off */
#define CALM 0.04f             /* g: changes well below it are mostly noise, and are followed slowly */
#define ODD_SPEED 0.25f        /* metres a second: what the told speed may be away from what was expected after 100 ms. At the hardest braking it is 0.24 */
#define MOST 15.0f             /* metres a second, each second: no car on tyres does more */
#define SET_OFF_MS 230         /* the pulses of a car that sets off need 0.28 s through the low-pass before the told speed is no longer 0, give or take 0.05; and all speeds here are those of 0.05 s ago */
#define ODD_SIDE 0.5f          /* the same for sideways, in g */
#define SLOW 1.39f             /* 5 km/h */
#define STANDS 0.6f            /* metres a second: the slow way tells whole km/h, and positions wander */
#define G 9.81f
#define RAD 0.0174533f
enum { GAPS = 24, PROOF = 5, HOPE_MS = 1200, SETTLE_MS = 600 };

typedef struct { float a, x, u, y; } car;            /* how fast its speed changes, its speed, and the low-pass: y is what it should tell */
typedef struct { float v[5]; int n; } last;                    /* the last ones, the newest first */
static struct {
  int on; u32 heard;                         /* the last message that came at all */
  /* the even clock of the speed */
  u32 at, said; float every, gap[GAPS]; int gaps, other;
  /* the speed */
  int moving, odd, zero, off, stopped, ran; u32 begun, speed_at, odd_at, zero_at; float told, ahead; car c;
  /* the turn */
  int turning, odd_turn; u32 turn_at, turn_odd_at; float side;
  last sides, aheads;
  /* the record of ahead: what it could be, and what of it the told speed bears out */
  struct { float v; u32 t; } old[PROOF]; int olds; float hope[2], proven; u32 hope_at[2];
  /* which sign is right */
  int sign, votes, sure, has_course; float course, by_turn, by_course; u32 course_at;
} q;

static void keep(last *l, float v) { int i; for (i = 4; i > 0; i--) l->v[i] = l->v[i - 1]; l->v[0] = v; if (l->n < 5) l->n++; }
static float middle(const last *l, int of)             /* the middle one of so many; 0 as long as there are not so many */
{
  float m[5];
  int i, j;
  if (l->n < of) return 0;
  for (i = 0; i < of; i++) { for (j = i; j > 0 && m[j - 1] > l->v[i]; j--) m[j] = m[j - 1]; m[j] = l->v[i]; }
  return m[of / 2];
}
static int sound(float v, float most) { return v > -most && v < most; }        /* no number is not sound either */

void quick_init(void) { u32 i; for (i = 0; i < sizeof q; i++) ((u8 *)&q)[i] = 0; q.sign = 1; }
int quick_side(void) { return q.sure ? q.sign : 0; }

/* ---- the even clock: the car works at an even pace and the messages come a little early or late. Taken as they come,
 * 10 ms make a tenth of the braking; so it is asked how many paces it was, and the pace is learned. ---- */
static float pace(void)                                /* of which pace are the last gaps whole numbers? Each of them is tried */
{
  float best = 0, off = 9;
  int i, j;
  for (j = 0; j < q.gaps; j++) {
    float sum = 0, all = 0, p, r = 0;
    for (i = 0; i < q.gaps; i++) { int k = m_round(q.gap[i] / q.gap[j]); sum += q.gap[i]; all += (float)(k > 0 ? k : 1); }
    p = sum / all;
    for (i = 0; i < q.gaps; i++) { int k = m_round(q.gap[i] / p); r += m_abs(q.gap[i] - (float)(k > 0 ? k : 1) * p) / p; }
    if (r < off) { off = r; best = p; }
  }
  return best;
}
static float paces(u32 ticks)                          /* how long since the last one that was taken, in ms; 0: no pace at all */
{
  float gap = (float)(ticks - q.at), step;
  int i, n;
  if (since(ticks, q.said) >= 30) {                  /* less is the same one twice, and no pace */
    for (i = GAPS - 1; i > 0; i--) q.gap[i] = q.gap[i - 1];
    q.gap[0] = (float)since(ticks, q.said);
    if (q.gaps < GAPS) q.gaps++;
    q.said = ticks;
    if (q.gaps > 3) {
      float p = pace();
      q.other = p > 1.12f * q.every || p < 0.89f * q.every ? q.other + 1 : 0;
      if (q.other >= (q.gaps < GAPS ? 1 : 9)) { q.other = 0; q.every = p; }       /* another pace: at the beginning it is believed at once, later when it was said nine times in a row */
      if (!q.other) q.every += (p - q.every) * (q.gaps < GAPS ? 1 : 0.05f);
    }
  }
  n = m_round(gap / q.every);
  if (n < 1) return 0;
  step = (float)n * q.every;
  return step + (gap - step) / 10;                   /* should the pace be a little wrong, it does not add up */
}

/* ---- the speed ---- */
static void go(car *c, float dt, float from, float to, int mend)     /* dt seconds on; from and to: what the car told before and after */
{
  int i, n = 1 + (int)(dt / 0.0125f);
  float h = dt / (float)n, to_y;
  for (i = 1; i <= n; i++) {
    float e = mend ? from + (to - from) * (float)i / (float)n - c->y : 0, a = c->a, u = c->u;
    float w = FOLLOW + FASTER * m_abs(e), cube;
    if (w > FASTEST) w = FASTEST;
    cube = w * w * w * e; to_y = 2.6131f * w - LAG1;
    c->a += h * cube * w / LAG0;
    if (c->a > MOST) c->a = MOST; else if (c->a < -MOST) c->a = -MOST;
    c->x += h * (a + 2.6131f * cube / LAG0);
    c->u += h * (LAG0 * (c->x - c->y) - LAG1 * u + (3.4142f * w * w - LAG0 - LAG1 * to_y) * e);
    c->y += h * (c->u + to_y * e);
  }
}
static void start(float told, float a)
{
  q.c.a = q.c.u = a; q.c.y = told; q.c.x = told + LATE_S * a;
  q.told = told; q.odd = q.stopped = 0;
}
static float pressed(float g) { return g > 1.5f ? 1.5f : g < -1.5f ? -1.5f : g; }

/* A record has to be borne out by the told speed itself: one wild message moves our idea of the car for half a second,
 * but the told speed does not stay away. It is late, and in a short braking it changes by two thirds of what the car did. */
static void prove(u32 ticks)
{
  float m = middle(&q.aheads, 5), slope = 0, most;
  int i, way;
  if (q.olds == PROOF) slope = (q.told - q.old[PROOF - 1].v) / ((float)(ticks - q.old[PROOF - 1].t) / 1000 * G);
  for (i = PROOF - 1; i > 0; i--) q.old[i] = q.old[i - 1];
  q.old[0].v = q.told; q.old[0].t = ticks;
  if (q.olds < PROOF) q.olds++;
  for (i = 0; i < 2; i++) {
    float v = i ? -m : m;
    if (v >= q.hope[i] || since(ticks, q.hope_at[i]) > HOPE_MS) { q.hope[i] = v > 0 ? v : 0; q.hope_at[i] = ticks; }
  }
  way = slope < 0;
  most = m_abs(slope) * 1.5f;
  if (most > q.hope[way]) most = q.hope[way];
  q.proven = way ? -most : most;
}

/* A speed that was told. 0: not taken, because it is no speed, or an odd one that nobody has said a second time. */
static int take_speed(u32 ticks, float speed, float told)
{
  float dt, d, s;
  int stood;
  car c;
  if (!sound(speed, 100)) return 0;
  if (speed == 0) {                                  /* 0 is also what the car says when it does not know */
    if (!q.zero) q.zero_at = ticks;
    q.zero = 1;
    if (q.moving && m_abs(q.told) > 1) return 0;
    /* A unit that has not learned its sensors yet says 0 all the time. So somebody else has to say that the car stands, or its speed has come down to 0 before our eyes */
    if (q.moving ? (told < 0 ? !q.ran : told > (q.ran ? 2 : STANDS) && since(ticks, q.zero_at) > (q.ran ? 1500 : 0)) : told < 0 || told > STANDS) { q.moving = 0; return 0; }
  }
  stood = q.moving && q.zero && speed > 0 && since(ticks, q.zero_at) >= 500;
  q.zero = speed == 0;
  if (speed != 0) q.ran = 1;
  if (!q.moving) {                                   /* the first one. It begins as if the speed were even; what is wrong in that is gone after SETTLE_MS */
    q.moving = 1; q.begun = q.at = q.said = q.speed_at = ticks;
    q.gaps = q.other = 0;
    if (q.every < 1) q.every = 100;
    q.aheads.n = q.olds = 0; q.hope[0] = q.hope[1] = q.proven = q.ahead = 0;
    start(speed, 0);
    return 1;
  }
  dt = paces(ticks) / 1000;
  if (dt <= 0) return 0;                             /* the same one twice */
  c = q.c;
  go(&c, dt, 0, 0, 0);
  if (m_abs(speed - c.y) > ODD_SPEED * (dt < 0.1f ? 1 : dt * dt * 100) && !(speed == 0 && m_abs(q.told) < 0.5f)) {
    if (!q.odd) { q.odd = 1; q.odd_at = ticks; return 0; }
    if ((float)since(ticks, q.odd_at) < 0.3f * q.every) return 0;
    d = (speed - q.told) / dt;                       /* the next one says so too: it is believed, and all begins from there */
    if (!sound(d, MOST)) { d = 0; q.begun = ticks; }          /* no car does that: the speed has another source now */
    start(speed, d);
  } else go(&q.c, dt, q.told, speed, 1);
  q.odd = 0; q.off = stood;
  if (speed == 0) start(0, 0);                       /* the car empties its own low-pass when it stands */
  else if ((speed > 0 ? q.c.x < 0 : q.c.x > 0) || (q.stopped && m_abs(speed) <= m_abs(q.told))) { q.stopped = 1; q.c.x = q.c.a = 0; }      /* the brakes stop a car, they do not drive it back; the told speed still runs out, which is no pull */
  else q.stopped = 0;
  q.told = speed; q.speed_at = ticks;
  q.at = ticks;
  d = pressed(q.c.a / G) - q.ahead; s = m_abs(d);
  q.ahead += d * (dt > 0.1f ? 1 : dt * 10) * s * s / (s * s + CALM * CALM);
  keep(&q.aheads, q.ahead);
  prove(ticks);
  return 1;
}

static int take_turn(u32 ticks, float turn, float told)
{
  float v = q.moving ? q.c.x : told, side;
  u32 gap = since(ticks, q.turn_at);
  if (!sound(turn, 200) || (!q.moving && told < 0)) return 0;
  side = v < SLOW && v > -SLOW ? 0 : pressed(v * turn * RAD / G);
  if (q.turning && (float)gap < 0.3f * q.every) return 0;                  /* the same one twice */
  if (q.turning && m_abs(side - q.side) > ODD_SIDE) {                      /* a bump, or nonsense: the next one will tell */
    if (!q.odd_turn) { q.odd_turn = 1; q.turn_odd_at = ticks; return 0; }
    if ((float)since(ticks, q.turn_odd_at) < 0.3f * q.every) return 0;
  }
  q.odd_turn = 0;
  if (!q.turning) q.sides.n = 0;
  else if (since(q.course_at, ticks) < 500) q.by_turn += turn * (float)gap / 1000;       /* what the direction has already behind it is no evidence of what comes */
  q.turning = 1; q.side = side; q.turn_at = ticks;
  keep(&q.sides, side);
  return 1;
}

int quick_take(const dash_quick *m, float told)
{
  i32 gap = (i32)(m->ticks - q.heard);
  int taken = 0;
  q.off = 0;
  if (!(m->has & (DASH_HAS_TURN | DASH_HAS_SPEED)) || (q.on && gap <= 0 && gap > -60000)) return 0;      /* nothing in it, or the same again, or an older one: a queue holds 13 s of them */
  if (!q.on || gap <= 0 || gap >= QUICK_QUIET_MS) { q.moving = q.turning = q.has_course = q.odd = q.odd_turn = 0; q.by_turn = q.by_course = 0; }
  if (q.moving && since(m->ticks, q.speed_at) >= QUICK_QUIET_MS) q.moving = 0;
  if (q.turning && since(m->ticks, q.turn_at) >= QUICK_QUIET_MS) q.turning = 0;
  q.on = 1; q.heard = m->ticks;
  if (m->has & DASH_HAS_SPEED) taken |= take_speed(m->ticks, m->speed, told);
  if (m->has & DASH_HAS_SPEED && m->speed == 0 && m->turn == 0 && !taken) { if (!q.moving) q.turning = 0; return 0; }       /* and if it does not stand, a turn rate of exactly 0 is no more true than the speed */
  if (m->has & DASH_HAS_TURN) taken |= take_turn(m->ticks, m->turn, told);
  return taken;
}

/* ---- which sign is right: the direction grows in a turn to the right. Both are added up and fade in ten seconds; 45
 * degrees in both, and not twice as many in one as in the other, is a vote: a street corner has two of them. A direction
 * that comes a second late does not vote for the wrong one: for that the car had to swing by 90 degrees within that
 * second. Two votes ahead, and it is settled for good. ---- */
int quick_heading(u32 ticks, float speed, float course)
{
  float d = course - q.course, a, b;
  int was = q.has_course && since(ticks, q.course_at) < 1500;
  q.course = course; q.course_at = ticks; q.has_course = 1;
  if (q.sure || !q.on) return 0;
  if (!was || speed < 3 || since(ticks, q.turn_at) >= QUICK_QUIET_MS) { q.by_turn = q.by_course = 0; return 0; }
  while (d > 180) d -= 360;
  while (d < -180) d += 360;
  q.by_course = q.by_course * 0.95f + d; q.by_turn *= 0.95f;
  a = m_abs(q.by_course); b = m_abs(q.by_turn);
  if (a < 45 || b < 45 || a > 2 * b || b > 2 * a) return 0;
  q.votes += q.by_course * q.by_turn > 0 ? 1 : -1;
  q.by_course = q.by_turn = 0;
  if (q.votes < 2 && q.votes > -2) return 0;
  q.sure = 1;
  if (q.votes > 0) return 0;
  q.sign = -1;
  return 1;
}

void quick_read(u32 ticks, quick_now *o)
{
  int moving = q.moving && since(ticks, q.begun) >= SETTLE_MS && since(ticks, q.speed_at) < QUICK_QUIET_MS,       /* what it takes its beginning from is not yet good enough to be shown */
      turning = q.turning && since(ticks, q.turn_at) < QUICK_QUIET_MS;
  o->has = (turning ? QUICK_SIDE : 0) | (moving ? QUICK_AHEAD | QUICK_SPEED : 0);
  o->side = (float)q.sign * q.side; o->ahead = q.ahead;
  o->most_side = (float)q.sign * middle(&q.sides, 3); o->most_ahead = q.proven;
  o->speed = q.c.x;
  o->at = q.at;
  o->off = q.off; o->off_at = o->at - SET_OFF_MS;
}
