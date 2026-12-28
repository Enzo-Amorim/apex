/* SPDX-License-Identifier: MIT
 * The engine speed, and what else the same message holds, read where the noise control core keeps the latest one. Reading only.
 *
 * This file and engine.c include nothing of the program that they are in, and call nothing but the functions of engine_env: they can go
 * into another program as they are. The addresses and what stands there are of one build of the core (29 Aug 2019); two gates see to it
 * that nothing is read on another. A car with Apex has not shown any of it yet. One thread at a time. */
#pragma once

typedef struct {
  void *ctx;
  void *(*map)(void *ctx, unsigned address);                     /* one page of 4,096 bytes at this physical address, or 0. What is given is never followed here */
  int (*copy)(void *ctx, void *page, unsigned off, void *to, unsigned n);      /* 1: all n bytes were copied */
  int (*give)(void *ctx, void *page);                            /* 1: the page is given back */
  void (*log)(void *ctx, const char *line);                      /* a line says on, off or why: never one for a look */
} engine_env;

/* a bit for each value that is known */
enum { ENGINE_RPM = 1, ENGINE_TORQUE_A = 2, ENGINE_TORQUE_B = 4, ENGINE_SHAFT = 8, ENGINE_IN_DRIVE = 16, ENGINE_WINDOWS = 32, ENGINE_DOORS = 64 };
typedef struct {
  unsigned has;                /* ENGINE_ bits */
  float rpm;                   /* 0: the engine is off */
  int torque_a;                /* bytes 7, 8 less 1,024: as it comes, the unit of it is not known */
  int torque_b;                /* bytes 0Eh, 0Fh less 2,047, times 4: the unit is not known (Nm, as far as can be told) */
  int shaft;                   /* bytes 0Ch, 0Dh less 4000h, with its sign: some shaft or motor, NOT the car's speed as it is */
  int in_drive;                /* 1: D; 0: P or N */
  unsigned char windows[5];    /* driver, passenger, two at the back, roof: 1 shut, 1Fh moving, others part open */
  unsigned char doors[5];      /* 1 open, 2 shut, others not known */
} engine_values;

/* what was seen beside the car's own speed while it ran, for one line when it stops: sums only, nothing in the order of time */
typedef struct {
  unsigned looks, n;           /* n: looks with a speed above 3 m/s, for the fit of the shaft */
  double mx, my, sxx, sxy, syy;
  int low_a, high_a, low_b, high_b;
  float rpm_a, rpm_b;          /* the rpm at the highest of each */
} engine_sums;

typedef struct {
  const engine_env *env;
  void *page;                  /* 0: nothing is mapped */
  int state, gates;
  int have, live;              /* a good message was seen since the page was mapped; and it has changed not long ago */
  unsigned changed_at;
  unsigned char was[3];        /* bytes 4, 5 and 6 of the last good one */
  engine_values last;
  engine_sums sums;
} engine;

void engine_init(engine *e, const engine_env *env);
/* One look, about once a picture while the values are wanted; the first one maps the page. speed: the car's own from another source,
 * metres a second, below 0: not known; only for the sums. Gives to->has. */
unsigned engine_look(engine *e, unsigned now_ms, float speed, engine_values *to);
/* The values are not wanted any more: the page is given back, once. why: for the log. A page that could not be read is tried again after this. */
void engine_stop(engine *e, const char *why);
