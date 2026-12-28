/* SPDX-License-Identifier: MIT
 * What Apex (app/motion.c) and its helper (helper.c) have in common: a piece of named memory. Neither ever waits for the other in it.
 *
 * `run` is the number of the one helper that may run. Apex gives each new one the next number, and to end it, it only counts on: whoever reads another
 * number than its own ends. So one that an earlier Apex left behind is told so by the same step, and no word can be missed or meant for the wrong one. */
#pragma once
#define MOTION_PROGRAM L"apexmotion.exe"
#define MOTION_MEMORY  L"ApexMotion1"                    /* 1: this layout. Another layout needs another name */
#define MOTION_ONCE    L"ApexMotionOnce"                 /* a mutex: there is one helper at a time, of whatever layout */
enum { MOTION_RING = 128, MOTION_BEATS = 5000 };         /* twelve seconds of messages; without a sign of Apex for this long, the helper ends */
enum { MOTION_TURN_Z = 4, MOTION_AHEAD_Y = 16 };         /* of the six flags, turn x y z and then acceleration x y z, those that count here */

typedef struct {
  unsigned number, run, ticks;                           /* number: counted from 1; 0 while the others are written */
  int turn, ahead, speed;                                /* as they come: 1/1000 degree a second; mm/s2; mm/s, minus in reverse, and 0 is also "not known" */
  unsigned flags;
} motion_entry;
typedef struct {
  unsigned run, beat;                                    /* Apex writes these two; beat: when it last did */
  unsigned state, detail, where;                         /* the helper the others. state: its run * 256 + one of those below */
  unsigned came, others, written;                        /* messages in this run; those that were none of ours; entries ever */
  motion_entry ring[MOTION_RING];                        /* entry n is at n % MOTION_RING. The oldest is written over, read or not */
} motion_memory;

enum { MOTION_BEGINS = 1, MOTION_LISTENS,
       MOTION_TOLD = 16, MOTION_GONE, MOTION_SILENT, MOTION_ERROR, MOTION_REFUSED, MOTION_MISSING, MOTION_NO_QUEUE, MOTION_NO_IPI, MOTION_ANOTHER, MOTION_FELL,
       MOTION_NO_APEX, MOTION_NO_MEMORY, MOTION_NO_NUMBERS, MOTION_LAST = MOTION_NO_NUMBERS };      /* from MOTION_TOLD on: it has ended and undone all; its exit code too */

#define MOTION_GET(p) __atomic_load_n(p, __ATOMIC_SEQ_CST)
#define MOTION_PUT(p, v) __atomic_store_n(p, v, __ATOMIC_SEQ_CST)
