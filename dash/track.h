/* SPDX-License-Identifier: MIT
 * The two pages for a track day: TRACK, the lap timer or, before there is a line, the field of G; and OVER, a slim band
 * to lie over the navigation's map, see-through everywhere else. dash.c calls it. */
#pragma once
#include "lap.h"
#include "sport.h"

void demo_laps(u32 ms, lap_state *to);                     /* demo.c: the laps of the made-up drive */
enum { LAP_SHOWN_MS = 4000 };                              /* how long the time of a lap that has just ended stands there large */
/* Paints what has changed since the last call, ten times a second at the most; 1: something has. anew: the picture was
 * somebody else's before, so all of it is painted. */
int track_paint(canvas *c, int over, const dash_car *v, const lap_state *l, u32 ticks, int miles, int anew);
