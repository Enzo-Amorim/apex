/* SPDX-License-Identifier: MIT
 * See engine.h. */
#include "engine.h"

#define GATE_WORDS_PAGE 0xE8080000u     /* the start of the core's program: two words that Windows' own driver reads */
#define GATE_CODE_PAGE  0xE809C000u     /* a page of its code */
#define VALUES_PAGE     0xE80AF000u     /* where it keeps what the car tells it */
enum { PAGE = 0x1000, WORDS_AT = 0xB20, CODE_AT = 0x132, CODE_N = 17, MSG_AT = 0x380, MSG_N = 0x28, MSG_LENGTH = 0x23, QUIET_MS = 500, MOST_RAW = 9000 * 2 };
#define WORD_B20 0xE63A0000u
#define WORD_B24 0x00002000u
#define CODE_HASH 0x7567C013u           /* FNV-1a of the 17 bytes that stand there: the bytes are Volvo's program, only this is kept */
enum { IDLE, MAPPED, FAILED, NEVER };   /* FAILED: until engine_stop. NEVER: another build, for as long as the program runs */

static unsigned le32(const unsigned char *p) { return (unsigned)p[0] | (unsigned)p[1] << 8 | (unsigned)p[2] << 16 | (unsigned)p[3] << 24; }
static int le16(const unsigned char *p) { return p[0] | p[1] << 8; }

/* every read of a mapped page goes through here */
static int copy(engine *e, void *page, unsigned off, unsigned char *to, unsigned n)
{
  if (!n || off > PAGE || n > PAGE - off) return 0;
  return e->env->copy(e->env->ctx, page, off, to, n) == 1;
}
static void say(engine *e, const char *line) { e->env->log(e->env->ctx, line); }
static void give(engine *e, void *page) { if (e->env->give(e->env->ctx, page) != 1) say(e, "[engine] a page could not be given back"); }

/* one gate: mapped, read, given back at once */
static int look_at(engine *e, unsigned address, unsigned off, unsigned char *to, unsigned n)
{
  void *page = e->env->map(e->env->ctx, address);
  int got;
  if (!page) return 0;
  got = copy(e, page, off, to, n);
  give(e, page);
  return got;
}
static const char *gates(engine *e)     /* 0: this is the build that was studied */
{
  unsigned char w[8], code[CODE_N];
  unsigned h = 0x811C9DC5u;
  int i;
  if (!look_at(e, GATE_WORDS_PAGE, WORDS_AT, w, sizeof w)) return "[engine] the first page cannot be read: no engine speed in this run";
  if (le32(w) != WORD_B20 || le32(w + 4) != WORD_B24) return "[engine] another build (words): no engine speed in this run";
  if (!look_at(e, GATE_CODE_PAGE, CODE_AT, code, CODE_N)) return "[engine] the second page cannot be read: no engine speed in this run";
  for (i = 0; i < CODE_N; i++) h = (h ^ code[i]) * 0x01000193u;
  return h == CODE_HASH ? 0 : "[engine] another build (code): no engine speed in this run";
}

void engine_init(engine *e, const engine_env *env)
{
  unsigned char *p = (unsigned char *)e;
  unsigned i;
  for (i = 0; i < sizeof *e; i++) p[i] = 0;
  e->env = env;
}

/* ---- the sums, and their line ---- */
static void add(engine *e, const engine_values *v, float speed)
{
  engine_sums *s = &e->sums;
  if (!s->looks || v->torque_a < s->low_a) s->low_a = v->torque_a;
  if (!s->looks || v->torque_a > s->high_a) { s->high_a = v->torque_a; s->rpm_a = v->rpm; }
  if (!s->looks || v->torque_b < s->low_b) s->low_b = v->torque_b;
  if (!s->looks || v->torque_b > s->high_b) { s->high_b = v->torque_b; s->rpm_b = v->rpm; }
  s->looks++;
  if (speed > 3) {                      /* a line through them, mended with each: nothing grows large */
    double x = speed, y = v->shaft, dx, dy;
    s->n++;
    dx = x - s->mx; dy = y - s->my;
    s->mx += dx / s->n; s->my += dy / s->n;
    s->sxx += dx * (x - s->mx); s->sxy += dx * (y - s->my); s->syy += dy * (y - s->my);
  }
}
static char *text(char *to, const char *s) { while (*s) *to++ = *s++; return to; }
static char *number(char *to, int v)
{
  char d[12];
  unsigned u = v < 0 ? 0u - (unsigned)v : (unsigned)v, n = 0;
  if (v < 0) *to++ = '-';
  do { d[n++] = (char)('0' + u % 10); u /= 10; } while (u);
  while (n) *to++ = d[--n];
  return to;
}
static char *decimal(char *to, double v, int places)
{
  int scale = places == 2 ? 100 : 10, i;
  double a = v < 0 ? -v : v;
  int whole, part;
  if (a > 1e7) a = 1e7;
  a = a * scale + 0.5;
  whole = (int)(a / scale);
  part = (int)(a - (double)whole * scale);
  if (v < 0 && (whole || part)) *to++ = '-';
  to = number(to, whole);
  *to++ = '.';
  for (i = scale / 10; i; i /= 10) *to++ = (char)('0' + part / i % 10);
  return to;
}
static double root(double v)
{
  double r = v > 1 ? v : 1;
  int i;
  if (!(v > 0)) return 0;
  for (i = 0; i < 40; i++) r = 0.5 * (r + v / r);
  return r;
}
static void off(engine *e, const char *why)
{
  const engine_sums *s = &e->sums;
  char line[320], *to = text(line, "[engine] off (");
  to = text(to, why);
  to = text(to, ")");
  if (s->looks) {
    to = text(to, ": "); to = number(to, (int)s->looks);
    to = text(to, " looks; shaft over 3 m/s: n="); to = number(to, (int)s->n);
    if (s->n > 1 && s->sxx > 0) {
      double b = s->sxy / s->sxx, left = (s->syy - b * s->sxy) / s->n;
      to = text(to, ", shaft = "); to = decimal(to, s->my - b * s->mx, 1);
      to = text(to, " + "); to = decimal(to, b, 2);
      to = text(to, " x m/s, spread "); to = decimal(to, root(left), 1);
    }
    to = text(to, "; torque_a "); to = number(to, s->low_a); to = text(to, ".."); to = number(to, s->high_a);
    to = text(to, " at "); to = number(to, (int)s->rpm_a); to = text(to, " rpm; torque_b ");
    to = number(to, s->low_b); to = text(to, ".."); to = number(to, s->high_b);
    to = text(to, " at "); to = number(to, (int)s->rpm_b); to = text(to, " rpm");
  }
  *to = 0;
  say(e, line);
}

/* the page is given back and the line of this showing is written */
static void shut(engine *e, const char *why)
{
  unsigned char *p = (unsigned char *)&e->sums;
  unsigned i;
  if (!e->page) return;
  give(e, e->page);
  e->page = 0;
  off(e, why);
  for (i = 0; i < sizeof e->sums; i++) p[i] = 0;
}
void engine_stop(engine *e, const char *why)
{
  shut(e, why);
  if (e->state != NEVER) e->state = IDLE;
}

static int open_page(engine *e)
{
  const char *no;
  if (!e->gates) {
    if ((no = gates(e)) != 0) { e->state = NEVER; say(e, no); return 0; }
    e->gates = 1;
  }
  e->page = e->env->map(e->env->ctx, VALUES_PAGE);
  if (!e->page) { e->state = FAILED; say(e, "[engine] the page of the values cannot be mapped"); return 0; }
  e->state = MAPPED; e->have = e->live = 0;
  say(e, "[engine] on");
  return 1;
}

unsigned engine_look(engine *e, unsigned now, float speed, engine_values *to)
{
  unsigned char a[MSG_N], b[MSG_N], *m = a + 4;
  unsigned i;
  int good;
  for (i = 0; i < sizeof *to; i++) ((unsigned char *)to)[i] = 0;
  if (e->state == FAILED || e->state == NEVER || (e->state == IDLE && !open_page(e))) return 0;
  if (!copy(e, e->page, MSG_AT, a, MSG_N) || !copy(e, e->page, MSG_AT, b, MSG_N)) {
    shut(e, "a copy failed");
    e->state = FAILED;
    return 0;
  }
  /* whole: the same twice; ours: its length and its first bytes; another message stands there about one look in sixteen */
  for (i = 0, good = 1; i < MSG_N; i++) if (a[i] != b[i]) good = 0;
  good = good && le32(a) == MSG_LENGTH && m[0] == 0x30 && m[1] == 0x00 && m[2] == 0x0F && le16(m + 5) <= MOST_RAW;
  if (good) {
    int changed = e->have && (m[4] != e->was[0] || m[5] != e->was[1] || m[6] != e->was[2]);
    engine_values *v = &e->last;
    e->have = 1; e->was[0] = m[4]; e->was[1] = m[5]; e->was[2] = m[6];
    if (changed) { e->live = 1; e->changed_at = now; }
    v->rpm = (float)le16(m + 5) / 2;
    v->torque_a = le16(m + 7) - 1024;
    v->torque_b = (le16(m + 0x0E) - 2047) * 4;
    v->shaft = le16(m + 0x0C) - 0x4000;
    v->in_drive = m[0x13] == 1;
    v->has = ENGINE_RPM | ENGINE_TORQUE_A | ENGINE_TORQUE_B | ENGINE_SHAFT | ENGINE_WINDOWS | ENGINE_DOORS | (m[0x13] <= 1 ? ENGINE_IN_DRIVE : 0);
    for (i = 0; i < 5; i++) { v->windows[i] = m[0x14 + i]; v->doors[i] = m[0x19 + i]; }
  }
  if (e->live && now - e->changed_at >= QUIET_MS) e->live = 0;          /* nothing has moved: it is not known any more, not frozen */
  if (!e->live) return 0;
  *to = e->last;
  if (good) add(e, to, speed);
  return to->has;
}
