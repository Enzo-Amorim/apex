/* SPDX-License-Identifier: MIT
 * Between host.cpp, which knows Qt and the unit's home screen, and the dashboard (dash/): what is chosen for the driver
 * display, the car's position, speed and range for the painter, and what is remembered for the next start. */
#pragma once
#ifdef __cplusplus
extern "C" {
#endif
enum { SHOW_CHOSEN_CAR, SHOW_CHOSEN_AUTO, SHOW_CHOSEN_MAP, SHOW_CHOSEN_PAGE, SHOW_CHOSEN_BOTH };      /* main.qml's `show` */
extern int glue_show, glue_page, glue_button;      /* as chosen */
extern volatile int glue_line, glue_laps;          /* start line: 0 none, 1 set, 2 no position yet */
void glue_start(const wchar_t *data);              /* data: the app's own folder, with a \ at its end */
void glue_beat(void);                              /* every 40 ms, on the window's thread: never waits for a picture that is being painted */
void glue_command(int what, int value);            /* 6 to 10 of main.qml's commands */
void glue_end(void);
#ifdef __cplusplus
}
#endif
