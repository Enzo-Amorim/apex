/* SPDX-License-Identifier: MIT
 * The lap timer: a start and finish line, the laps over it, and the difference to the best one. No drawing and no call
 * to any system. dash.c feeds it; it keeps the car's last position in memory and tells it to nobody.
 *
 * Positions come about twice a second. The moment of a crossing is worked out between two of them, so a time is good
 * to about a tenth of a second, and no page shows more than tenths. */
#pragma once
#include "canvas.h"

typedef struct { i32 lat, lon; float heading; int set; } lap_line;       /* its middle in millionths of a degree, and the direction it is driven over, 0 to 360 */

typedef struct {
  int line, can, runs;         /* a line is set; it could be set now; a lap is being timed */
  int lost, doubt;             /* no position for 3 seconds; there was such a gap in this lap */
  int laps;                    /* finished */
  u32 now_ms, last_ms, best_ms;                      /* last and best: 0 as long as there is none */
  int last_doubt;              /* the last lap had a gap: it is told, and never becomes the best */
  float metres;                /* of this lap */
  int has_diff; float diff;    /* seconds behind the best lap at the same distance, below 0: ahead. As of the last position */
  int new_best, has_gain; float gain;                /* the last lap: it is the best now; how much slower than the best before it */
  u32 ended_ms;                /* how long ago the last lap was told (dash.c sets it) */
  int has_most; float right, left, brake, pull;      /* the most G so far, each 0 or above */
  float top;                   /* metres a second */
} lap_state;

void lap_init(void);
int lap_can(u32 ticks);                                    /* 1: the line could be set now: there is a position, and a direction */
int lap_line_here(u32 ticks);                              /* across the way at the last position; 1: set. The laps so far are forgotten */
int lap_line_set(const lap_line *line);                    /* one that was kept (set 0: none); 1: taken */
int lap_line_get(lap_line *to);                            /* 1: there is one */
void lap_clear(void);                                      /* laps, best and peaks; the line stays */
void lap_position(u32 ticks, i32 lat, i32 lon, float heading);           /* each new position, when it was taken, and the direction (below 0: not known) */
void lap_most(int has_g, float side, float ahead, float speed);          /* each new value; speed below 0: not known */
void lap_mirror(void);                                     /* right was left: the most of each is changed round */
void lap_read(u32 ticks, lap_state *to);
int lap_count(void);
