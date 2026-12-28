/* SPDX-License-Identifier: MIT
 * What the pages of the sport look have in common: colours, digits, shapes. sport.c and track.c paint with it. */
#pragma once
#include "canvas.h"

enum { LABEL = 0xffff8a1f, LIVE = 0xff97ff4a, ACCENT = 0xff8a5cf0, DEEP = 0xff2b1a52, NIGHT = 0xff120a24, HOT = 0xffff2d2d, INK = 0xfff6f1e4, BLACK = 0xff000000, PLATE = 0xff070303 };
#define CX 320.0f

/* ---- small things ---- */
static inline u32 mix(u32 a, u32 b, float k)
{
  u32 o = 0xff000000;
  int i;
  if (k <= 0) return a;
  if (k >= 1) return b;
  for (i = 0; i < 24; i += 8) o |= (u32)m_round((float)((a >> i) & 255) + ((float)((b >> i) & 255) - (float)((a >> i) & 255)) * k) << i;
  return o;
}
static inline char *digits(char *t, u32 v, int least)       /* writes v, gives the end */
{
  char d[10];
  int n = 0;
  do { d[n++] = (char)('0' + v % 10); v /= 10; } while (v);
  while (n < least) d[n++] = '0';
  while (n) *t++ = d[--n];
  *t = 0;
  return t;
}
static inline u32 whole(float v) { return !(v > 0) ? 0 : v > 9999999 ? 9999999 : (u32)(v + 0.5f); }
static inline float hyp(float x, float y) { return m_sqrt(x * x + y * y); }
static inline void tenths(char *t, float v) { u32 n = whole(v * 10); char *e = digits(t, n / 10, 1); if (n < 1000) { *e++ = '.'; digits(e, n % 10, 1); } }

/* ---- shapes ---- */
static inline void rect(canvas *c, float x, float y, float w, float h, u32 colour) { cv_box(c, x, y, w, h, 0, colour); }
static inline void hexagon(float *p, float x, float y, float r, int flat)     /* flat: a side at the top, else a corner */
{
  int i;
  for (i = 0; i < 6; i++) { float a = (float)(i * 60 + (flat ? 0 : 30)); p[i * 2] = x + r * m_cos(a); p[i * 2 + 1] = y + r * m_sin(a); }
}
/* the diagonal stripes of a warning; they run with the time */
static inline void stripes(canvas *c, float x, float y, float w, float h, u32 colour, float run)
{
  float step = h * 2.1f, half = h * 1.05f, q;
  run -= step * (float)(int)(run / step);
  rect(c, x, y, w, h, BLACK);
  cv_clip(c, (int)x, (int)y, (int)w, (int)h);
  for (q = x - 2 * step + run; q < x + w; q += step) {
    float p[8] = { q, y + h + 1, q + h, y - 1, q + h + half, y - 1, q + half, y + h + 1 };
    cv_poly(c, p, 4, colour);
  }
  cv_clip(c, 0, 0, c->w, c->h);
}

/* ---- seven segments, leaning a little; the unlit ones show in off, if it is not 0. y is the foot of the digits ---- */
static inline float seg_width(const char *t, float h) { float w = 0; for (; *t; t++) w += *t == '.' || *t == ':' ? h * 0.2f : h * 0.62f; return w - h * 0.1f; }
static inline void seg_poly(canvas *c, float ox, float oy, const float *q, u32 colour)
{
  float p[12];
  int i;
  for (i = 0; i < 6; i++) { p[i * 2] = ox + q[i * 2] - 0.09f * q[i * 2 + 1]; p[i * 2 + 1] = oy + q[i * 2 + 1]; }
  cv_poly(c, p, 6, colour);
}
static inline void seg(canvas *c, const char *t, float x, float y, float h, u32 on, u32 off, int align)
{
  /* bits, from the lowest: a top, b upper right, c lower right, d foot, e lower left, f upper left, g middle */
  static const u8 LIT[10] = { 0x3f, 0x06, 0x5b, 0x4f, 0x66, 0x6d, 0x7d, 0x07, 0x7f, 0x6f };
  float w = h * 0.5f, k = h * 0.135f, g = h * 0.018f, e = k / 2, full = w - k, half = h / 2 - e, total = seg_width(t, h);
  x -= align == CV_CENTRE ? total / 2 : align == CV_RIGHT ? total : 0;
  for (; *t; t++) {
    int i, lit = *t >= '0' && *t <= '9' ? LIT[*t - '0'] : *t == '-' ? 0x40 : 0;
    if (*t == '.' || *t == ':') {
      if (*t == '.') rect(c, x - h * 0.03f, y - k, k, k, on);
      else { rect(c, x, y - h * 0.34f, k, k, on); rect(c, x + h * 0.03f, y - h * 0.72f, k, k, on); }
      x += h * 0.2f;
      continue;
    }
    for (i = 0; i < 7; i++) {
      static const signed char AT[7][3] = { { 0, 0, 0 }, { 1, 1, 0 }, { 1, 1, 1 }, { 0, 0, 2 }, { 1, 0, 1 }, { 1, 0, 0 }, { 0, 0, 1 } };      /* upright, right, from which level down */
      float level = AT[i][2] == 0 ? -h + e : AT[i][2] == 1 ? -h / 2 : -e, X = e + (AT[i][1] ? full : 0);
      u32 colour = lit >> i & 1 ? on : off;
      if (!colour) continue;
      if (AT[i][0]) { float q[12] = { X, level + g, X + e, level + e + g, X + e, level + half - e - g, X, level + half - g, X - e, level + half - e - g, X - e, level + e + g }; seg_poly(c, x, y, q, colour); }
      else { float q[12] = { X + g, level, X + e + g, level - e, X + full - e - g, level - e, X + full - g, level, X + full - e - g, level + e, X + e + g, level + e }; seg_poly(c, x, y, q, colour); }
    }
    x += h * 0.62f;
  }
}

static inline void sans(canvas *c, const char *t, float x, float y, u32 colour, int align) { cv_text(c, &SPORT_SANS, x, y, align, colour, t); }

/* ---- the car's dials cut a round piece out of each side: the first point of a line that can be seen ---- */
static inline float edge(float y) { float d = y - 255, x = -156 + m_sqrt(278.0f * 278 - d * d); return x < 80 ? 80 : x; }
/* one of the light bars along that edge, on both sides: 0 at the foot */
enum { RAILS = 24 };
static inline void rail(canvas *c, int i, u32 colour)
{
  float a = 342 - 258.0f * (float)i / RAILS, b = 342 - 258.0f * ((float)i + 0.7f) / RAILS, wa = CX - 5 - edge(a), wb = CX - 5 - edge(b), f;
  for (f = -1; f <= 1; f += 2) {
    float p[8] = { CX + f * wa, a, CX + f * wb, b, CX + f * (wb - 17), b, CX + f * (wa - 17), a };
    cv_poly(c, p, 4, colour);
  }
}

/* every picture of a made-up drive says so */
static inline void demo_tag(canvas *c, float x, float y)
{
  float w = (float)cv_text_width(&SPORT_SANS, "DEMO") + 16;
  rect(c, x - w / 2, y - 19, w, 23, INK);
  sans(c, "DEMO", x, y, BLACK, CV_CENTRE);
}
