/* SPDX-License-Identifier: MIT
 * The sport look. See sport.h. Everything that has to be read lies where the picture was seen in a car (2020 S60 T8,
 * 28 Dec 2026, about 3 points exact): y 80 to 404, between the round cut-outs of the car's own dials (edge() below). */
#include "sport.h"
#include "look.h"

#define GY 214.0f
enum { CELLS_MOST = 120, PAST = 44, PAST_EVERY = 13636, PAST_EVERY_DEMO = 400, SHIFT_RPM = 5900, RPM_MOST = 7000, OPENING_MS = 2600, DONE_SHOWN_MS = 8000 };
enum { BEGIN_MS = 100 };                             /* the two speeds that tell when a sprint began are so far apart */
enum { SPRINT_NONE, SPRINT_READY, SPRINT_RUNS, SPRINT_DONE };

static struct {
  dash_car car;
  u32 ticks, begun; int opening, had;
  struct { float x, y, m, heat; } cell[CELLS_MOST];
  int cells;
  float best;                                        /* the hardest corner so far */
  int sprint, begins, known; u32 sprint_from, sprint_ms, sprint_done, stood, speed_at, first_at; float speed_was, first, fastest;
  float past[PAST], sum, sum_s; int pasts; u32 past_at;                /* the speed of the last ten minutes; below 0: not known then */
  int miles;
} s;

/* ---- small things ---- */
static u32 far(float km) { return whole(s.miles ? km / 1.609344f : km); }
static const char *point_of(float degrees)
{
  static const char *const NAMES[8] = { "N", "NE", "E", "SE", "S", "SW", "W", "NW" };
  return NAMES[(int)((degrees + 22.5f) / 45) & 7];
}

/* ---- light bars along that edge: k 0..1 from the foot up, or from the top down ---- */
enum { RAIL_LIVE, RAIL_HOT, RAIL_RPM };
static void rails(canvas *c, float k, int kind, int down)
{
  int i;
  for (i = 0; i < RAILS; i++) {
    float up = ((float)i + 0.5f) / RAILS;
    int on = down ? 1 - up <= k : up <= k;
    rail(c, i, !on ? 0xff201340 : kind == RAIL_LIVE ? LIVE : kind == RAIL_HOT || k * RPM_MOST > SHIFT_RPM || up > 0.84f ? HOT : up > 0.62f ? LABEL : LIVE);
  }
}
static void demo_mark(canvas *c, float x, float y) { if (s.car.demo) demo_tag(c, x, y); }

/* ---- 1. the field of grip: every cell that the dot has crossed glows for a while ---- */
static void page_grip(canvas *c, const dash_car *v, u32 ticks)
{
  int i, shift = (v->has & CAR_RPM) && v->rpm > SHIFT_RPM, g_known = (v->has & CAR_G) != 0, geared = (v->has & CAR_GEAR) && v->gear > 0;
  float x = -v->side * 100, y = v->ahead * 100, g = hyp(v->side, v->ahead), p[12], out = hyp(x, y);
  char t[16];
  if (out > 112) { x *= 112 / out; y *= 112 / out; }                   /* the dot stays on the field; the number goes on */
  for (i = 0; i < s.cells; i++) {
    float h = s.cell[i].heat;
    hexagon(p, CX + s.cell[i].x, GY + s.cell[i].y, 11.6f, 0);
    if (shift) cv_poly(c, p, 6, mix(NIGHT, HOT, 0.5f));
    else if (h > 0.03f) cv_poly(c, p, 6, mix(BLACK, g > 0.8f ? HOT : LIVE, 0.2f + 0.8f * h));
    else { cv_poly(c, p, 6, NIGHT); cv_poly_line(c, p, 6, s.cell[i].m > 88 ? 1.8f : 1, DEEP); }
  }
  hexagon(p, CX, GY, 138, 1);
  cv_poly_line(c, p, 6, 3, shift ? HOT : ACCENT);
  hexagon(p, CX, GY, 131, 1);
  cv_poly_line(c, p, 6, 1, shift ? HOT : ACCENT);
  if (geared) { t[0] = (char)('0' + v->gear % 10); t[1] = 0; cv_text(c, &SPORT_GEAR, CX, GY + 62, CV_CENTRE, INK, t); }
  if (g_known && (g > 0.1f || !geared)) {
    float d1[8] = { CX + x, GY + y - 17, CX + x + 17, GY + y, CX + x, GY + y + 17, CX + x - 17, GY + y }, d2[8] = { CX + x, GY + y - 11, CX + x + 11, GY + y, CX + x, GY + y + 11, CX + x - 11, GY + y };
    if (!geared) {                                   /* with no gear in the way: hairlines through the dot */
      cv_line(c, CX - 128 + m_abs(y) * 0.577f, GY + y, CX + 128 - m_abs(y) * 0.577f, GY + y, 1.6f, 0x90f6f1e4);
      cv_line(c, CX + x, GY - 112, CX + x, GY + 112, 1.6f, 0x90f6f1e4);
    }
    cv_poly(c, d1, 4, BLACK);
    cv_poly(c, d2, 4, INK);
  }
  if (!g_known) cv_text(c, &SPORT_SERIF, CX, GY + 12, CV_CENTRE, LABEL, s.car.has & CAR_SPEED ? "DRIVE" : "WAITING");
  if (v->has & CAR_RPM) rails(c, v->rpm / RPM_MOST, RAIL_RPM, 0);
  else if (v->ahead >= 0) rails(c, g_known ? v->ahead / 0.75f : 0, RAIL_LIVE, 0);
  else rails(c, g_known ? -v->ahead / 0.8f : 0, RAIL_HOT, 1);
  /* below: the clock of a sprint, or the grip. One decimal: the numbers are worked out from speed and heading */
  if (s.sprint == SPRINT_READY || s.sprint == SPRINT_RUNS || (s.sprint == SPRINT_DONE && since(ticks, s.sprint_done) < DONE_SHOWN_MS)) {
    u32 ms = s.sprint == SPRINT_RUNS ? since(ticks, s.sprint_from) : s.sprint == SPRINT_DONE ? s.sprint_ms : 0;
    tenths(t, (float)(ms > 99000 ? 99000 : ms) / 1000);
    sans(c, s.miles ? "0-60 MPH" : "0-100 KM/H", 122, 377, LABEL, CV_LEFT);
    sans(c, s.sprint == SPRINT_RUNS ? "RUNNING" : s.sprint == SPRINT_DONE ? "ABOUT" : "READY", 122, 399, s.sprint == SPRINT_RUNS ? LIVE : INK, CV_LEFT);
    seg(c, t, 518, 399, 50, s.sprint == SPRINT_DONE ? INK : LIVE, NIGHT, CV_RIGHT);
  } else if (g_known) {
    tenths(t, v->has & CAR_QUICK ? v->grip : g);
    sans(c, "GRIP", 118, 377, LABEL, CV_LEFT);
    sans(c, "NOW", 118, 399, INK, CV_LEFT);
    seg(c, t, 170, 399, 44, LIVE, NIGHT, CV_LEFT);
    tenths(t, s.best);
    sans(c, "BEST", 522, 377, LABEL, CV_RIGHT);
    sans(c, "CORNER", 522, 399, INK, CV_RIGHT);
    seg(c, t, 448, 399, 44, INK, NIGHT, CV_RIGHT);
  }
  if (shift) {
    stripes(c, 108, 62, 424, 30, HOT, (float)(ticks % 100000) * 0.06f);
    rect(c, 232, 62, 176, 30, BLACK);
    cv_text(c, &SPORT_KANJI, 242, 89, CV_LEFT, HOT, "\xe5\xa4\x89\xe9\x80\x9f");
    cv_text(c, &SPORT_SERIF, 400, 90, CV_RIGHT, HOT, "SHIFT");
  }
  demo_mark(c, CX, 112);
}

/* ---- 2. the countdown ---- */
static void page_range(canvas *c, const dash_car *v)
{
  static const float OUT[12] = { 150, 82, 510, 82, 510, 228, 488, 250, 130, 250, 130, 104 }, IN[12] = { 154, 90, 502, 90, 502, 224, 484, 242, 138, 242, 138, 108 };
  static const char *const STATE[3] = { "CHARGE", "LOW", "NORMAL" };
  int battery = (v->has & CAR_LEFT) != 0, known = battery || (v->has & CAR_RANGE), i, n = 0, state = battery ? (v->left_s < 300 ? 0 : v->left_s < 900 ? 1 : 2) : v->range_km < 30 ? 0 : v->range_km < 60 ? 1 : 2;
  float sum = 0, most = 22;                          /* metres a second: 80 km/h at the least, so that a slow trip is not blown up */
  u32 colour = state < 2 && known ? HOT : LIVE;
  char t[16], *e;
  cv_poly(c, OUT, 6, PLATE);
  cv_poly_line(c, OUT, 6, 5, LABEL);
  cv_poly_line(c, IN, 6, 1.5f, LABEL);
  /* 活動可能時間, the time left to act; 航続可能距離, the distance left to drive */
  cv_text(c, &SPORT_KANJI, 156, 126, CV_LEFT, LABEL, battery ? "\xe6\xb4\xbb\xe5\x8b\x95\xe5\x8f\xaf\xe8\x83\xbd\xe6\x99\x82\xe9\x96\x93" : "\xe8\x88\xaa\xe7\xb6\x9a\xe5\x8f\xaf\xe8\x83\xbd\xe8\xb7\x9d\xe9\x9b\xa2");
  sans(c, battery ? "ELECTRIC DRIVE" : "RANGE LEFT", 490, 112, LABEL, CV_RIGHT);
  sans(c, battery ? "TIME REMAINING" : s.miles ? "MILES" : "KILOMETRES", 490, 133, mix(NIGHT, LABEL, 0.75f), CV_RIGHT);
  if (battery) {
    u32 hundredths = v->left_s > 0 ? v->left_s < 5999 ? (u32)(v->left_s * 100) : 599999 : 0;      /* 99:59.99 at the most; no number gives 0 */
    e = digits(t, hundredths / 6000, 2);
    *e++ = ':';
    e = digits(e, hundredths / 100 % 60, 2);
    *e++ = ':';
    digits(e, hundredths % 100, 2);
    seg(c, t, CX - 4, 234, 84, colour, NIGHT, CV_CENTRE);
  } else if (known) { digits(t, far(v->range_km), 1); seg(c, t, CX, 235, far(v->range_km) > 999 ? 84 : 94, colour, NIGHT, CV_CENTRE); }
  else seg(c, "---", CX, 235, 94, DEEP, NIGHT, CV_CENTRE);
  for (i = 0; i < 3; i++) {
    float x = 130 + (float)i * 129;
    int on = known && state == i;
    rect(c, x, 259, 122, 28, on ? (i < 2 ? HOT : LABEL) : NIGHT);
    if (!on) { float p[8] = { x, 259, x + 122, 259, x + 122, 287, x, 287 }; cv_poly_line(c, p, 4, 2, DEEP); }
    sans(c, i == 0 && !battery ? "REFUEL" : STATE[i], x + 61, 281, on ? BLACK : 0xff6a3d42, CV_CENTRE);
  }
  /* how it was driven: a bar for every 14 seconds of the last ten minutes */
  sans(c, s.miles ? "MPH, LAST 10 MIN" : "KM/H, LAST 10 MIN", 130, 314, LABEL, CV_LEFT);
  rect(c, 126, 397, 388, 2, DEEP);
  for (i = 0; i < s.pasts; i++) if (s.past[i] >= 0) { sum += s.past[i]; n++; if (s.past[i] > most) most = s.past[i]; }
  if (n) sum /= (float)n;
  for (i = 0; i < s.pasts; i++) if (s.past[i] >= 0) {
    float w = 388.0f / PAST, h = s.past[i] / most * 70;
    if (h < 3) h = 3;
    rect(c, 126 + (float)(PAST - s.pasts + i) * w, 396 - h, w - 2.4f, h, s.past[i] < 0.5f ? DEEP : s.past[i] > sum ? LIVE : ACCENT);
  }
  if (n > 1) {
    float x, y = 396 - sum / most * 70;
    int w;
    for (x = 126; x < 514; x += 12) rect(c, x, y, 6, 2, INK);
    digits(t, whole(sum * (s.miles ? 2.236936f : 3.6f)), 1);
    w = cv_text(c, &SPORT_SANS, 510, 314, CV_RIGHT, INK, t);
    sans(c, "AVERAGE ", 510 - (float)w, 314, INK, CV_RIGHT);
  }
  demo_mark(c, CX, 314);
}

/* ---- 3. the trip, in four cells ---- */
static void cell(canvas *c, float x, float y, u32 colour, const char *name, const char *unit)
{
  float p[12];
  hexagon(p, x, y, 72, 1);
  cv_poly(c, p, 6, NIGHT);
  cv_poly_line(c, p, 6, 4, colour);
  hexagon(p, x, y, 65, 1);
  cv_poly_line(c, p, 6, 1.2f, colour);
  sans(c, name, x, y - 30, LABEL, CV_CENTRE);
  sans(c, unit, x, y + 46, LABEL, CV_CENTRE);
}
static void number(canvas *c, float x, float y, const char *t, u32 colour) { seg(c, t ? t : "---", x, y + 19, 40, t ? colour : DEEP, NIGHT, CV_CENTRE); }
static void page_trip(canvas *c, const dash_car *v)
{
  static const signed char AROUND[6][2] = { { -1, -2 }, { 1, -2 }, { -2, -1 }, { 2, -1 }, { -2, 1 }, { 2, 1 } };
  const float cy = 214, dx = 118, dy = 68, speed = s.miles ? 1 / 1.609344f : 1;
  int known = (v->has & CAR_TRIP) != 0, i;
  const char *hour = s.miles ? "MPH" : "KM/H", *unit = s.miles ? "MILES" : "KM";
  char t[24], *e;
  float p[12];
  for (i = 0; i < 6; i++) { hexagon(p, CX + (float)AROUND[i][0] * dx, cy + (float)AROUND[i][1] * dy, 69, 1); cv_poly_line(c, p, 6, 2, DEEP); }
  t[0] = 0;
  if (v->has & CAR_HEADING) {
    float h = v->heading;
    e = digits(t, h >= 0 && h < 360 ? (u32)m_round(h) % 360 : 0, 1);
    *e++ = (char)0xc2; *e++ = (char)0xb0; *e = 0;
    cell(c, CX, cy - dy, LABEL, "HEADING", t);
    cv_text(c, &SPORT_SERIF_M, CX, cy - dy + 19, CV_CENTRE, INK, point_of(h >= 0 && h < 360 ? h : 0));
  } else { cell(c, CX, cy - dy, LABEL, "HEADING", ""); number(c, CX, cy - dy, 0, 0); }
  cell(c, CX - dx, cy, ACCENT, "TRIP", unit);
  if (known) tenths(t, s.miles ? v->trip_km / 1.609344f : v->trip_km);
  number(c, CX - dx, cy, known ? t : 0, LIVE);
  cell(c, CX + dx, cy, ACCENT, "AVERAGE", hour);
  if (known && v->average >= 0) digits(t, whole(v->average * speed), 1);
  number(c, CX + dx, cy, known && v->average >= 0 ? t : 0, LIVE);
  cell(c, CX, cy + dy, LABEL, "RANGE", unit);
  if (v->has & CAR_RANGE) digits(t, far(v->range_km), 1);
  number(c, CX, cy + dy, v->has & CAR_RANGE ? t : 0, v->range_km < 60 ? HOT : LIVE);
  if (known && !((v->has & CAR_DOORS) && v->doors)) {
    e = digits(t, v->moving_s / 3600, 1);
    *e++ = ':';
    digits(e, v->moving_s / 60 % 60, 2);
    sans(c, "DRIVING", 126, 367, LABEL, CV_LEFT);
    seg(c, t, 126, 401, 28, INK, 0, CV_LEFT);
    sans(c, "TOP ", 514 - (float)cv_text_width(&SPORT_SANS, hour), 367, LABEL, CV_RIGHT);
    sans(c, hour, 514, 367, LABEL, CV_RIGHT);
    digits(t, whole(v->top * speed), 1);
    seg(c, v->top >= 0 ? t : "--", 514, 401, 28, INK, 0, CV_RIGHT);
  }
  demo_mark(c, CX, 372);
}

/* ---- the opening: the cells light up from the middle, then two words ---- */
static void opening(canvas *c, u32 ms)
{
  float k = (float)ms / 1500, p[12];
  int i, j;
  for (i = -7; i <= 7; i++) for (j = -9; j <= 9; j++) {
    float x = CX + (float)i * 51, y = 222 + (float)j * 29.444f, a = k * 1.5f - hyp(x - CX, y - 222) / 330;
    if ((i + j) & 1 || a < 0 || y < -30 || y > 510) continue;
    hexagon(p, x, y, 31.5f, 1);
    cv_poly(c, p, 6, a < 0.12f ? LIVE : a < 0.5f ? mix(LIVE, NIGHT, (a - 0.12f) / 0.38f) : NIGHT);
    cv_poly_line(c, p, 6, 1.5f, a < 0.5f ? LIVE : ACCENT);
  }
  if (ms < 700) return;
  rect(c, 150, 148, 340, 148, BLACK);
  stripes(c, 150, 140, 340, 14, LABEL, (float)ms * 0.06f);
  stripes(c, 150, 290, 340, 14, LABEL, (float)ms * 0.06f);
  cv_text(c, &SPORT_KANJI_L, CX, 240, CV_CENTRE, LABEL, "\xe8\xb5\xb7\xe5\x8b\x95");
  if (ms > 1000) cv_text(c, &SPORT_SERIF, CX, 280, CV_CENTRE, LIVE, "DASH READY");
  demo_mark(c, CX, 325);
}

/* ---- what dash.c calls ---- */
void sport_init(void)
{
  int i, j;
  u32 k;
  for (k = 0; k < sizeof s; k++) ((u8 *)&s)[k] = 0;
  for (j = -8; j <= 8; j++) for (i = -9; i <= 9; i++) {
    float x = ((float)i + (float)(j & 1) / 2) * 22.863f, y = (float)j * 19.8f, a = m_abs(x) * 0.866f + m_abs(y) * 0.5f, m = m_abs(y) > a ? m_abs(y) : a;
    if (m >= 103 || s.cells >= CELLS_MOST) continue;
    s.cell[s.cells].x = x; s.cell[s.cells].y = y; s.cell[s.cells].m = m;
    s.cells++;
  }
}

void sport_miles(int miles) { s.miles = miles; }

/* ---- the sprint: from standing still to 100 km/h, or 60 mph ----
 * The car tells its speed about twice a second. The moment it set off lies between two of these, and is worked out
 * from the first two speeds after it; so is the moment it passed the goal. A start that is no sprint is left alone. */
static float goal(void) { return s.miles ? 26.8224f : 27.7778f; }
u32 sport_sprint_ms(void) { return s.sprint == SPRINT_DONE ? s.sprint_ms : 0; }
void sport_sets_off(u32 ticks)
{
  if (s.sprint != SPRINT_READY) return;
  s.sprint = SPRINT_RUNS; s.sprint_from = ticks; s.begins = 0; s.known = 1; s.fastest = 0;
}
void sport_other_speed(void) { if (s.sprint == SPRINT_RUNS) s.sprint = SPRINT_NONE; }
void sport_speed(u32 ticks, float v)
{
  u32 gap = since(ticks, s.speed_at);
  float was = s.speed_was, dt = (float)gap / 1000;
  s.speed_at = ticks; s.speed_was = v;
  if (gap > 2500) { s.sprint = v < 0.3f ? SPRINT_READY : SPRINT_NONE; s.stood = ticks; return; }
  if (v < 0.3f && s.sprint == SPRINT_RUNS && s.known && since(ticks, s.sprint_from) < 1500) return;       /* it has set off, and the speed is on its way */
  if (v < 0.3f) { if (s.sprint != SPRINT_DONE || since(ticks, s.sprint_done) > DONE_SHOWN_MS) s.sprint = SPRINT_READY; s.stood = ticks; return; }
  if (s.sprint == SPRINT_READY) { s.sprint = SPRINT_RUNS; s.sprint_from = s.stood; s.begins = 1; s.known = 0; s.first = s.fastest = v; s.first_at = ticks; return; }
  if (s.sprint != SPRINT_RUNS) return;
  if (s.begins && since(ticks, s.first_at) >= BEGIN_MS) {
    s.begins = 0;
    if (v > s.first) {                               /* back along the line through both to where it stood */
      float back = s.first * (float)since(ticks, s.first_at) / (v - s.first), most = (float)(s.first_at - s.stood);
      s.sprint_from = s.first_at - (u32)(back < most ? back : most);
    }
  }
  if (v > s.fastest) s.fastest = v;
  if (v >= goal()) {
    float over = v > was ? (v - goal()) / (v - was) : 0;
    s.sprint = SPRINT_DONE;
    s.sprint_done = ticks;
    s.sprint_ms = ticks - (u32)(over * dt * 1000) - s.sprint_from;
  } else if (v < s.fastest - 1.4f || (since(ticks, s.sprint_from) > 3000 && v < goal() * (float)(since(ticks, s.sprint_from)) / 16000)) s.sprint = SPRINT_NONE;
}

void sport_begin(u32 ticks) { s.opening = 1; s.begun = ticks; }

static void push(float v)
{
  int i;
  if (s.pasts == PAST) { for (i = 1; i < PAST; i++) s.past[i - 1] = s.past[i]; s.pasts--; }
  s.past[s.pasts++] = v;
}
void sport_beat(const dash_car *now, u32 ticks)
{
  float dt = (float)(since(ticks, s.ticks)) / 1000, x = -now->side * 100, y = now->ahead * 100;
  u32 every = now->demo ? PAST_EVERY_DEMO : PAST_EVERY;
  int i, fresh;
  if (now->demo != s.car.demo) { s.best = 0; s.pasts = 0; s.sprint = SPRINT_NONE; s.had = 0; }         /* nothing made up stays behind */
  fresh = !s.had || dt < 0 || dt >= 1;               /* after a gap nothing glows on */
  if (fresh) dt = 0;
  if (!s.had) { s.past_at = ticks; s.sum = s.sum_s = 0; }
  s.car = *now;
  s.ticks = ticks;
  s.had = 1;
  for (i = 0; i < s.cells; i++) {
    float away = hyp(s.cell[i].x - x, s.cell[i].y - y), h = s.cell[i].heat * (fresh || dt > 0.55f ? 0 : 1 - dt * 1.8f);
    if (now->has & CAR_G && hyp(x, y) > 10) { if (away < 17) h = 1; else if (away < 34 && h < 0.4f) h = 0.4f; }
    s.cell[i].heat = h;
  }
  if (now->has & CAR_G) { float corner = now->has & CAR_QUICK ? now->corner : m_abs(now->side); if (corner > s.best) s.best = corner; }
  /* the last ten minutes: the newest bar grows into the mean of its time */
  if (!s.pasts) push(-1);
  for (i = 0; since(ticks, s.past_at) >= every && i <= PAST; i++) { s.past_at += every; s.sum = s.sum_s = 0; push(-1); }
  if (since(ticks, s.past_at) >= every) s.past_at = ticks;
  if (now->has & CAR_SPEED && now->speed >= 0) {
    s.sum += now->speed * (dt + 0.001f); s.sum_s += dt + 0.001f;
    s.past[s.pasts - 1] = s.sum / s.sum_s;
  }
}

/* What a page shows, as one number: a picture that would be the same is not painted again. */
static u32 stir(u32 k, u32 v) { return (k ^ v) * 16777619u; }
static u32 steps(float v, float most) { return (u32)(i32)m_round((v < -9999 ? -9999 : v > 9999 ? 9999 : v) * most); }
u32 sport_sign(int page, u32 ticks)
{
  const dash_car *v = &s.car;
  u32 k = stir(stir(stir(2166136261u, (u32)page), v->has), (u32)v->demo);
  int i;
  if ((s.opening && since(ticks, s.begun) < OPENING_MS + 200) || ((v->has & CAR_DOORS) && v->doors) || ((v->has & CAR_RPM) && v->rpm > SHIFT_RPM)) return stir(k, ticks);
  if (page == SPORT_GRIP) {
    k = stir(stir(stir(k, steps(v->side, 200)), steps(v->ahead, 200)), steps(s.best, 10));
    if (v->has & CAR_QUICK) k = stir(k, steps(v->grip, 10));
    for (i = 0; i < s.cells; i++) k = stir(k, steps(s.cell[i].heat, 16));
    k = stir(stir(k, (u32)s.sprint), s.sprint == SPRINT_RUNS ? (since(ticks, s.sprint_from)) / 100 : s.sprint == SPRINT_DONE ? (u32)(since(ticks, s.sprint_done) < DONE_SHOWN_MS) : 0);
    return stir(stir(k, steps(v->rpm, 0.01f)), (u32)v->gear);
  }
  k = stir(k, v->has & CAR_RANGE ? far(v->range_km) : 0);
  if (page == SPORT_RANGE) { for (i = 0; i < s.pasts; i++) k = stir(k, steps(s.past[i], 3)); return stir(k, steps(v->left_s, 100)); }
  k = stir(stir(stir(k, steps(v->heading, 1)), steps(v->trip_km, 10)), steps(v->average, 1));
  return stir(stir(k, steps(v->top, 1)), v->moving_s / 60);
}

void sport_paint(canvas *c, int page, u32 ticks)
{
  const dash_car *v = &s.car;
  cv_clear(c, BLACK);
  if (s.opening) { if (since(ticks, s.begun) < OPENING_MS) { opening(c, since(ticks, s.begun)); return; } s.opening = 0; }
  if (page == SPORT_RANGE) page_range(c, v);
  else if (page == SPORT_TRIP) page_trip(c, v);
  else page_grip(c, v, ticks);
  if ((v->has & CAR_DOORS) && v->doors) {            /* whichever page is shown */
    stripes(c, 104, 372, 432, 34, HOT, (float)(ticks % 100000) * 0.04f);
    rect(c, 176, 372, 288, 34, BLACK);
    cv_text(c, &SPORT_KANJI, 190, 401, CV_LEFT, HOT, "\xe8\xad\xa6\xe5\x91\x8a");
    cv_text(c, &SPORT_SERIF, 450, 402, CV_RIGHT, HOT, v->doors == 16 ? "BOOT OPEN" : v->doors == 32 ? "BONNET OPEN" : "DOOR OPEN");
  }
}
