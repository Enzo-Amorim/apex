/* SPDX-License-Identifier: MIT */
#pragma once
/* How the car moves, about ten times a second, by way of a small program of its own (motion/helper.c says why). It runs only while it is wanted. */
void motion_start(const wchar_t *data);  /* data: the app's own folder, with a \ at its end */
void motion_beat(int wanted);            /* every 40 ms, on the window's thread: never waits. When this stops, the helper ends */
void motion_read(void);                  /* on the painter's thread: gives dash_quickly each message that has come since */
void motion_end(void);                   /* the app ends */
