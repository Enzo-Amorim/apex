/* SPDX-License-Identifier: MIT
 * G from the quick messages: turn rate and fine speed, about ten times a second (dash_quick in dash.h). No drawing and
 * no call to any system. dash.c feeds it and asks it; while it knows nothing, dash.c goes on as it does without it.
 *
 * Sideways is speed times turn rate, at once. Forward is how the speed changes, and the car tells its speed late, from
 * a low-pass that is known: so a copy of that low-pass runs here on our own idea of the car, and the idea is mended by
 * what the copy says too much or too little (quick.c). The third number, ahead, is not used: it is a second late and feels
 * every slope. */
#pragma once
#include "dash.h"

enum { QUICK_SIDE = 1, QUICK_AHEAD = 2, QUICK_SPEED = 4, QUICK_QUIET_MS = 700 };
typedef struct {
  int has;                     /* QUICK_ bits; nothing at all when no message came for QUICK_QUIET_MS */
  float side, ahead;           /* in g, as in dash_car */
  float most_side, most_ahead; /* what may become a record: the middle one of the last three, and what the told speed bears out */
  float speed;                 /* metres a second, below 0 backwards: as it is now, not as late as it was told */
  u32 at;                      /* when that was */
  int off; u32 off_at;         /* 1: the car stood and has set off, and when */
} quick_now;

void quick_init(void);
/* One message, of the time that it says: one that comes late is kept for what it was then, and never shown as now.
 * told: the speed by the slow way at that time, below 0: not known. 1: it was taken */
int quick_take(const dash_quick *m, float told);
/* The direction as the slow way tells it: from this it learns which sign a turn to the right has. 1: it has just learned that it is the other one */
int quick_heading(u32 ticks, float speed, float course);
int quick_side(void);                                      /* the sign of a right turn: 0 as long as plus is only taken for granted, else 1 or -1 */
void quick_read(u32 ticks, quick_now *to);
