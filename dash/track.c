/* SPDX-License-Identifier: MIT
 * The track-day pages. See track.h. What never changes on a page (frames, names) is painted once and kept; after that
 * each part that looks different gets its piece of that ground back and is painted alone. */
#include "track.h"
#include "look.h"

enum { ON_FREE, ON_LAPS, ON_ENDED, ON_BEST, OVER_TRIP, OVER_LAP };         /* the grounds */
enum { WIDE = 640, FIRST = 56, ROWS = 360, PARTS = 10 };                    /* the rows that are kept: nobody sees the others */
enum { UNLIT = 0xff201340, VEIL = 0xc0000000 };

typedef u32 __attribute__((may_alias)) point;
static struct { point ground[WIDE * ROWS]; int kind, fresh, painted; u32 tenth, slot, sign[PARTS]; } t;

/* ---- the ground, and the parts on it ---- */
static void copy(point *to, const point *from, int x, int y, int w, int h)
{
  int i;
  for (; h > 0; h--, y++) { point *a = to + y * WIDE + x; const point *b = from + y * WIDE + x; for (i = 0; i < w; i++) a[i] = b[i]; }
}
static point *rows(canvas *c) { return (point *)(void *)c->px + FIRST * WIDE; }
static u32 stir(u32 k, u32 v) { return (k ^ v) * 16777619u; }
static u32 steps(float v, float most) { return (u32)(i32)m_round(v * most); }
/* Will this part look different? Then its place is made clean first. */
static int part(canvas *c, int which, u32 sign, int x, int y, int w, int h)
{
  if (!t.fresh && t.sign[which] == sign) return 0;
  t.sign[which] = sign;
  if (!t.fresh) copy(rows(c), t.ground, x, y - FIRST, w, h);
  t.painted = 1;
  return 1;
}

/* ---- numbers ---- */
static void lap_text(char *o, u32 n)                 /* tenths of a second: 1:02.4 */
{
  if (n > 59999) n = 59999;
  o = digits(o, n / 600, 1); *o++ = ':';
  o = digits(o, n / 10 % 60, 2); *o++ = '.';
  digits(o, n % 10, 1);
}
static u32 near_tenth(u32 ms) { return (ms + 50) / 100; }
static int apart(float s) { return m_round((s > 99.9f ? 99.9f : s < -99.9f ? -99.9f : s) * 10); }      /* a difference, in tenths */
static u32 hue(int d) { return d < 0 ? LIVE : d > 0 ? HOT : INK; }
static void sign_seg(canvas *c, int d, float right, float y, float h, u32 off)      /* the difference with its sign, in the segments' manner */
{
  float k = h * 0.135f, w = h * 0.42f, x, lean = h * 0.018f;
  char o[16];
  tenths(o, (float)(d < 0 ? -d : d) / 10);
  seg(c, o, right, y, h, hue(d), off, CV_RIGHT);
  if (!d) return;
  x = right - seg_width(o, h) - w - h * 0.1f;
  rect(c, x, y - h / 2 - k / 2, w, k, hue(d));
  if (d > 0) {
    float m = x + w / 2, q[8] = { m - k / 2 - lean, y - h * 0.29f, m + k / 2 - lean, y - h * 0.29f, m + k / 2 + lean, y - h * 0.71f, m - k / 2 + lean, y - h * 0.71f };
    cv_poly(c, q, 4, hue(d));
  }
}

/* ---- the field of G ---- */
static float corner(const lap_state *l) { return l->right > l->left ? l->right : l->left; }
static float most_of(float v, float field) { return v > field ? field : (float)m_round(v); }
/* g: points for one G; field: how far out the dot may go. Whole points only, so that g_sign says all there is to see */
static void dot(canvas *c, const dash_car *v, float x, float y, float g, float field, float r)
{
  float dx = -(float)m_round(v->side * g), dy = (float)m_round(v->ahead * g), out = hyp(dx, dy), q = r * 1.5f;
  if (out > field) { dx *= field / out; dy *= field / out; }
  x += dx; y += dy;
  { float a[8] = { x, y - q, x + q, y, x, y + q, x - q, y }, b[8] = { x, y - r, x + r, y, x, y + r, x - r, y }; cv_poly(c, a, 4, BLACK); cv_poly(c, b, 4, INK); }
}
/* how far the car has been pushed each way: a corner to the right pushes to the left */
static void reach(canvas *c, const lap_state *l, float x, float y, float g, float field, float line)
{
  float p[8] = { x, y - most_of(l->brake * g, field), x + most_of(l->left * g, field), y, x, y + most_of(l->pull * g, field), x - most_of(l->right * g, field), y };
  if (!l->has_most) return;
  cv_poly(c, p, 4, 0x3097ff4a);
  cv_poly_line(c, p, 4, line, LIVE);
}
static u32 g_sign(const dash_car *v, const lap_state *l, float g)
{
  u32 k = stir(2166136261u, v->has & CAR_G);
  if (v->has & CAR_G) k = stir(stir(k, steps(v->side, g)), steps(v->ahead, g));
  return stir(stir(stir(stir(k, steps(l->right, g)), steps(l->left, g)), steps(l->brake, g)), steps(l->pull, g));
}
static float g_now(const dash_car *v) { return v->has & CAR_QUICK ? v->grip : hyp(v->side, v->ahead); }
static void g_number(canvas *c, const dash_car *v, float right, float y, float h, u32 off)
{
  char o[16];
  tenths(o, g_now(v));
  seg(c, v->has & CAR_G ? o : "-.-", right, y, h, v->has & CAR_G ? LIVE : DEEP, off, CV_RIGHT);
}
static u32 g_tenth(const dash_car *v) { return v->has & CAR_G ? whole(g_now(v) * 10) : 9999; }

/* ---- 1. before there is a line: the field of G, large, and what to do ---- */
#define FY 172.0f
static void ground_free(canvas *c)
{
  static const char *const NAME[4] = { "BRAKE", "ACCEL", "LEFT", "RIGHT" };
  float p[12];
  int i, j;
  for (j = -4; j <= 4; j++) for (i = -5; i <= 5; i++) {
    float x = ((float)i + (float)(j & 1) / 2) * 22.863f, y = (float)j * 19.8f, a = m_abs(x) * 0.866f + m_abs(y) * 0.5f;
    if ((m_abs(y) > a ? m_abs(y) : a) >= 80) continue;
    hexagon(p, CX + x, FY + y, 11.6f, 0);
    cv_poly(c, p, 6, NIGHT);
    cv_poly_line(c, p, 6, 1, DEEP);
  }
  hexagon(p, CX, FY, 106, 1);
  cv_poly_line(c, p, 6, 3, ACCENT);
  hexagon(p, CX, FY, 99, 1);
  cv_poly_line(c, p, 6, 1, ACCENT);
  for (i = 0; i < 4; i++) sans(c, NAME[i], i & 1 ? 510 : 130, i & 2 ? 212 : 122, LABEL, i & 1 ? CV_RIGHT : CV_LEFT);
  sans(c, "G NOW", 252, 308, LABEL, CV_LEFT);
}
static void page_free(canvas *c, const dash_car *v, const lap_state *l)
{
  const float most[4] = { l->brake, l->pull, l->left, l->right };
  char o[16];
  int i;
  if (part(c, 0, g_sign(v, l, 80), 222, 84, 196, 176)) {
    reach(c, l, CX, FY, 80, 80, 2);
    if (v->has & CAR_G) dot(c, v, CX, FY, 80, 80, 11);
  }
  if (part(c, 1, g_tenth(v), 320, 270, 90, 50)) g_number(c, v, 392, 316, 42, NIGHT);
  for (i = 0; i < 4; i++) {
    int right = i & 1, y = i & 2 ? 218 : 128;
    if (!part(c, 2 + i, stir((u32)l->has_most, whole(most[i] * 10)), right ? 440 : 118, y, 82, 40)) continue;
    tenths(o, most[i]);
    seg(c, l->has_most ? o : "-.-", right ? 508 : 130, (float)y + 36, 34, l->has_most ? INK : DEEP, NIGHT, right ? CV_RIGHT : CV_LEFT);
  }
  if (part(c, 6, (u32)(l->lost ? 2 : l->can), 120, 334, 400, 70)) {
    cv_text(c, &SPORT_SERIF, CX, 368, CV_CENTRE, LABEL, l->lost ? "NO  POSITION" : "SET  THE  LINE");
    sans(c, l->lost ? "SO NO LINE CAN BE SET" : l->can ? "ON THE CENTRE SCREEN" : "DRIVE A LITTLE FIRST", CX, 396, INK, CV_CENTRE);
  }
}

/* ---- 2. laps ---- */
static void ground_laps(canvas *c)
{
  static const float OUT[12] = { 150, 84, 510, 84, 510, 214, 488, 236, 130, 236, 130, 106 }, IN[12] = { 154, 92, 502, 92, 502, 210, 484, 228, 138, 228, 138, 110 };
  float p[12];
  cv_poly(c, OUT, 6, PLATE);
  cv_poly_line(c, OUT, 6, 5, LABEL);
  cv_poly_line(c, IN, 6, 1.5f, LABEL);
  cv_text(c, &SPORT_KANJI, 156, 128, CV_LEFT, LABEL, "\xe6\x99\x82\xe5\xb7\xae");      /* 時差, the difference in time */
  sans(c, "TO BEST", 490, 114, LABEL, CV_RIGHT);
  rect(c, 118, 317, 404, 2, DEEP);
  sans(c, "BEST", 114, 392, LABEL, CV_LEFT);
  hexagon(p, 294, 361, 36, 1);
  cv_poly(c, p, 6, NIGHT);
  cv_poly_line(c, p, 6, 2, ACCENT);
  sans(c, "G", 386, 377, LABEL, CV_LEFT);
  sans(c, "CORNER", 410, 350, LABEL, CV_LEFT);
  sans(c, "BRAKE", 410, 392, LABEL, CV_LEFT);
}
static void page_laps(canvas *c, const dash_car *v, const lap_state *l)
{
  static const char *const WHY[5] = { "", "NO POSITION", "CROSS THE LINE TO BEGIN", "A GAP IN THE POSITIONS", "NO BEST LAP YET" };
  int d = l->has_diff ? apart(l->diff) : 9999, i, why = l->has_diff ? 0 : l->lost ? 1 : !l->runs ? 2 : l->doubt ? 3 : 4;
  char o[16];
  if (part(c, 0, (u32)d, 160, 112, 336, 90)) { if (l->has_diff) sign_seg(c, d, 394, 200, 84, NIGHT); else seg(c, "-.-", 394, 200, 84, DEEP, NIGHT, CV_RIGHT); }
  if (part(c, 1, stir((u32)d, (u32)why), 142, 204, 340, 22)) {
    if (why) sans(c, WHY[why], CX, 222, INK, CV_CENTRE);
    else for (i = 0; i < 10; i++) {                  /* a light for each tenth, up to a second: to the right when faster */
      rect(c, 322 + (float)i * 16, 208, 13, 13, d < 0 && -d > i ? LIVE : UNLIT);
      rect(c, 305 - (float)i * 16, 208, 13, 13, d > i ? HOT : UNLIT);
    }
  }
  if (part(c, 2, l->runs ? l->now_ms / 100 : 99999, 304, 244, 214, 64)) { lap_text(o, l->now_ms / 100); seg(c, l->runs ? o : "-:--.-", 508, 304, 58, l->runs ? INK : DEEP, NIGHT, CV_RIGHT); }
  if (part(c, 3, l->runs ? (u32)l->laps : 99999, 120, 264, 170, 46)) {
    char *e = o;
    *e++ = 'L'; *e++ = 'A'; *e++ = 'P'; *e++ = ' ';
    digits(e, (u32)l->laps + 1, 1);
    cv_text(c, &SPORT_SERIF, 126, 300, CV_LEFT, INK, l->runs ? o : "OUT LAP");
  }
  if (part(c, 4, stir(near_tenth(l->last_ms), (u32)l->last_doubt), 112, 324, 142, 32)) {
    sans(c, l->last_doubt ? "LAST?" : "LAST", 114, 350, LABEL, CV_LEFT);
    lap_text(o, near_tenth(l->last_ms));
    seg(c, l->last_ms ? o : "-:--.-", 246, 350, 24, l->last_ms ? INK : DEEP, 0, CV_RIGHT);
  }
  if (part(c, 5, near_tenth(l->best_ms), 157, 366, 97, 32)) { lap_text(o, near_tenth(l->best_ms)); seg(c, l->best_ms ? o : "-:--.-", 246, 392, 24, l->best_ms ? INK : DEEP, 0, CV_RIGHT); }
  if (part(c, 6, g_sign(v, l, 26), 255, 326, 77, 70)) { reach(c, l, 294, 361, 26, 27, 1.5f); if (v->has & CAR_G) dot(c, v, 294, 361, 26, 27, 5); }
  if (part(c, 7, g_tenth(v), 332, 340, 52, 40)) g_number(c, v, 378, 377, 32, NIGHT);
  for (i = 0; i < 2; i++) {
    float m = i ? l->brake : corner(l);
    if (!part(c, 8 + i, stir((u32)l->has_most, whole(m * 10)), 482, i ? 366 : 324, 48, 32)) continue;
    tenths(o, m);
    seg(c, l->has_most ? o : "-.-", 522, i ? 392 : 350, 24, l->has_most ? INK : DEEP, 0, CV_RIGHT);
  }
}

/* ---- 3. a lap has ended: its time, large ---- */
static void ground_ended(canvas *c, const lap_state *l)
{
  char o[24] = "LAP ";
  digits(o + 4, (u32)l->laps, 1);
  if (l->new_best) {
    cv_text(c, &SPORT_KANJI_L, 216, 191, CV_CENTRE, LABEL, "\xe6\x9c\x80\xe9\x80\x9f");      /* 最速, the fastest */
    cv_text(c, &SPORT_SERIF, 312, 150, CV_LEFT, LIVE, "NEW  BEST");
    cv_text(c, &SPORT_SANS_M, 312, 187, CV_LEFT, INK, o);
  } else {
    static const float OUT[12] = { 150, 100, 510, 100, 510, 342, 488, 364, 130, 364, 130, 122 }, IN[12] = { 154, 108, 502, 108, 502, 338, 484, 356, 138, 356, 138, 126 };
    cv_poly_line(c, OUT, 6, 5, ACCENT);
    cv_poly_line(c, IN, 6, 1.5f, ACCENT);
    cv_text(c, &SPORT_SERIF, CX, 176, CV_CENTRE, INK, o);
  }
  lap_text(o, near_tenth(l->last_ms));
  seg(c, o, CX - 4, l->new_best ? 302 : 298, 90, l->new_best ? LIVE : INK, NIGHT, CV_CENTRE);
  if (l->has_gain) { sign_seg(c, apart(l->gain), l->new_best ? 292 : 306, 342, 30, 0); sans(c, l->new_best ? "TO THE OLD BEST" : "TO THE BEST", l->new_best ? 306 : 320, 338, LABEL, CV_LEFT); }
  else sans(c, l->last_doubt ? "A GAP IN THE POSITIONS" : l->new_best ? "THE FIRST ONE" : "ANOTHER WAY THAN THE BEST", CX, 338, LABEL, CV_CENTRE);
}
static void page_ended(canvas *c, const lap_state *l)
{
  if (!l->new_best || !part(c, 0, t.tenth, 110, 80, 420, 20)) return;
  stripes(c, 110, 80, 420, 20, LABEL, (float)(t.tenth % 1000) * 5);
  stripes(c, 110, 366, 420, 20, LABEL, (float)(t.tenth % 1000) * 5);
}

/* ---- 4. the band over the navigation's map ---- */
static void ground_over(canvas *c, int lap, int miles, int demo)
{
  static const float BAND[12] = { 112, 372, 540, 372, 540, 400, 528, 412, 100, 412, 100, 384 };
  int i;
  cv_poly(c, BAND, 6, VEIL);
  cv_poly_line(c, BAND, 6, 1.5f, ACCENT);
  cv_text(c, &SPORT_SANS_S, 161, 406, CV_LEFT, LABEL, miles ? "MPH" : "KM/H");
  for (i = 0; i < 3; i++) rect(c, i == 0 ? 196 : i == 1 ? 275 : 436, 378, 1.5f, 28, ACCENT);
  if (!lap) { cv_text(c, &SPORT_SANS_S, 304, 389, CV_LEFT, LABEL, "TRIP"); cv_text(c, &SPORT_SANS_S, 304, 406, CV_LEFT, LABEL, miles ? "MILES" : "KM"); }
  if (demo) demo_tag(c, 488, 400);
  else { cv_text(c, &SPORT_SANS_S, 443, 389, CV_LEFT, LABEL, "RANGE"); cv_text(c, &SPORT_SANS_S, 443, 406, CV_LEFT, LABEL, miles ? "MILES" : "KM"); }
}
static void page_over(canvas *c, const dash_car *v, const lap_state *l, int miles)
{
  int ended = l->ended_ms < LAP_SHOWN_MS, has = ended ? l->has_gain : l->has_diff, d = has ? apart(ended ? l->gain : l->diff) : 9999;
  u32 n = v->has & CAR_SPEED ? whole((v->has & CAR_QUICK ? v->pace : v->speed) * (miles ? 2.236936f : 3.6f)) : 9999, k;
  float p[12];
  char o[16];
  if (part(c, 0, n, 104, 376, 56, 32)) { digits(o, n, 1); seg(c, n < 1000 ? o : "--", 157, 406, 28, n < 1000 ? INK : DEEP, 0, CV_RIGHT); }
  if (part(c, 1, stir(g_sign(v, l, 11), g_tenth(v)), 200, 375, 74, 34)) {
    hexagon(p, 218, 392, 16, 1);
    cv_poly_line(c, p, 6, 1.5f, ACCENT);
    if (v->has & CAR_G) dot(c, v, 218, 392, 11, 11, 4);
    g_number(c, v, 268, 404, 24, 0);
  }
  if (l->line) {
    u32 m = ended ? near_tenth(l->last_ms) : l->runs ? l->now_ms / 100 : 99999;
    if (part(c, 2, stir(m, (u32)(ended && l->new_best)), 278, 376, 102, 32)) { lap_text(o, m); seg(c, m < 99999 ? o : "-:--.-", 281, 406, 28, m == 99999 ? DEEP : ended && l->new_best ? LIVE : INK, 0, CV_LEFT); }
    if (part(c, 3, (u32)d, 381, 376, 54, 32) && has) sign_seg(c, d, 432, 404, 20, 0);
  } else {
    k = v->has & CAR_TRIP ? whole((miles ? v->trip_km / 1.609344f : v->trip_km) * 10) : 99999999;
    if (part(c, 2, k, 340, 376, 94, 32)) { tenths(o, (float)k / 10); seg(c, v->has & CAR_TRIP ? o : "--", 424, 406, 28, v->has & CAR_TRIP ? INK : DEEP, 0, CV_RIGHT); }
  }
  if (v->demo) return;
  n = v->has & CAR_RANGE ? whole(miles ? v->range_km / 1.609344f : v->range_km) : 99999;
  if (part(c, 4, stir(n, (u32)(v->range_km < 60)), 483, 376, 54, 32)) { digits(o, n, 1); seg(c, n < 10000 ? o : "--", 531, 406, n > 999 ? 20 : 27, n > 9999 ? DEEP : v->range_km < 60 ? HOT : INK, 0, CV_RIGHT); }
}

int track_paint(canvas *c, int over, const dash_car *v, const lap_state *l, u32 ticks, int miles, int anew)
{
  int kind = over ? l->line ? OVER_LAP : OVER_TRIP : !l->line ? ON_FREE : l->ended_ms >= LAP_SHOWN_MS ? ON_LAPS : l->new_best ? ON_BEST : ON_ENDED;
  int whole_kind = kind * 4 + (miles ? 2 : 0) + (v->demo ? 1 : 0) + (kind == ON_ENDED || kind == ON_BEST ? l->laps * 32 : 0);
  u32 now = l->runs ? l->now_ms : ticks, slot = now / (v->has & CAR_QUICK ? 50 : 100);       /* ten pictures a second; twenty, if somebody asks for so many and there is something new for them */
  t.fresh = anew || whole_kind != t.kind;
  if (!t.fresh && slot == t.slot) return 0;
  t.slot = slot; t.tenth = now / 100; t.kind = whole_kind;
  t.painted = t.fresh;
  if (t.fresh) {
    cv_clear(c, over ? 0 : BLACK);
    if (over) ground_over(c, l->line, miles, v->demo);
    else if (kind == ON_FREE) ground_free(c);
    else if (kind == ON_LAPS) ground_laps(c);
    else ground_ended(c, l);
    if (v->demo && !over) demo_tag(c, kind == ON_LAPS ? 459 : CX, kind == ON_FREE ? 338 : kind == ON_LAPS ? 142 : 408);
    copy(t.ground, rows(c), 0, 0, WIDE, ROWS);
  }
  if (over) page_over(c, v, l, miles);
  else if (kind == ON_FREE) page_free(c, v, l);
  else if (kind == ON_LAPS) page_laps(c, v, l);
  else page_ended(c, l);
  return t.painted;
}
