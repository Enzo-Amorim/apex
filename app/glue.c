/* SPDX-License-Identifier: MIT
 * What is on the driver display and what feeds it. Two threads: the window's, which must never wait, as CarPlay's pictures are drawn from it; and the
 * painter's (core/page.c calls paint() below), which alone touches the dashboard's own code in dash/. They share a few numbers under a lock that
 * neither keeps for longer than it takes to copy them.
 *
 * The engine speed is read by engine.c out of the unit's own memory, reading only; enginemem.c maps it.
 *
 * The app writes five files in its own data folder besides the log: `settings` (what was chosen), `line` (the start line for the lap timer; it is a
 * position, so it is in no log), car.on (there only while the first of the car's numbers are being asked for), motion.on (the same for the helper: motion.c), and
 * the marks of the core. */
#include "carplay_core.h"
#include "dash.h"
#include "lap.h"
#include "gps.h"
#include "car.h"
#include "motion.h"
#include "engine.h"
#include "enginemem.h"
#include "glue.h"

int glue_show = SHOW_CHOSEN_CAR, glue_page = 0, glue_button = 1;
volatile int glue_line, glue_laps;
static wchar_t settings_path[320], line_path[320], car_path[320];
static struct { int cs[8]; } between;
#define IN EnterCriticalSection(&between)
#define OUT LeaveCriticalSection(&between)

/* ---- files ---- */
static int put_file(const wchar_t *path, const void *what, DWORD n)
{
  DWORD put = 0;
  HANDLE h = CreateFileW(path, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE || !h) { LOG("[glue] a file: error %u", GetLastError()); return 0; }
  int good = WriteFile(h, what, n, &put, 0) && put == n && FlushFileBuffers(h);
  CloseHandle(h);
  if (!good) DeleteFileW(path);
  return good;
}
static DWORD get_file(const wchar_t *path, void *to, DWORD most)
{
  DWORD got = 0;
  HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE || !h) return 0;
  if (!ReadFile(h, to, most, &got, 0)) got = 0;
  CloseHandle(h);
  return got;
}
static int is_there(const wchar_t *path) { return GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES; }
static void remember(void)
{
  char t[4] = { (char)('0' + glue_show), (char)('0' + glue_page), (char)('0' + glue_button), '\n' };
  put_file(settings_path, t, sizeof t);
}
static void remembered(void)
{
  char t[4];
  if (get_file(settings_path, t, sizeof t) != sizeof t) return;
  if (t[0] >= '0' && t[0] <= '4') glue_show = t[0] - '0';
  if (t[1] >= '0' && t[1] <= '4') glue_page = t[1] - '0';
  glue_button = t[2] != '0';
}

/* ---- what goes from the window's thread to the painter's ---- */
static struct {
  int page, page_new, line, clear, miles, miles_new;                     /* asked for */
  int gps; i32 lat, lon; u32 fix_s, fix_ms, fix_n;                       /* the newest position */
  u32 speed_n, ticks; float speed, course;                               /* the newest speed */
  dash_car news; int news_new;
} pass;

/* Seconds since 1970 of the unit's UTC; 0 if it gives no date */
static u32 seconds_of(const unsigned short *t)
{
  static const unsigned short before[12] = { 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334 };
  u32 y = t[0], m = t[1], p = y - 1, leap = (y % 4 == 0 && y % 100) || y % 400 == 0;
  if (y < 1970 || y > 2105 || m < 1 || m > 12 || t[3] < 1 || t[3] > 31 || t[4] > 23 || t[5] > 59 || t[6] > 60) return 0;
  return ((y - 1970) * 365 + (p / 4 - p / 100 + p / 400 - 477) + before[m - 1] + (m > 2 && leap) + t[3] - 1) * 86400 + t[4] * 3600u + t[5] * 60u + t[6];
}
static void clock_now(u32 *s, u32 *ms)
{
  unsigned short t[8] = { 0 };
  DWORD ticks = GetTickCount();
  *s = net_clock(t) ? seconds_of(t) : 0;
  *ms = t[7] % 1000;
  if (*s) return;
  *s = ticks / 1000;                                     /* without a clock, time counts from the unit's start */
  *ms = ticks % 1000;
}
/* thousandths of an arcsecond to millionths of a degree: divided by 3.6, to the nearest */
static i32 millionths(int v)
{
  u32 a = v < 0 ? 0u - (u32)v : (u32)v, d = (a * 5 + 9) / 18;
  return v < 0 ? -(i32)d : (i32)d;
}
static int fits(int x, int y) { return (x || y) && x >= -648000000 && x <= 648000000 && y >= -324000000 && y <= 324000000; }

/* The sources run for as long as a page of ours is asked for */
static int wants_data(void) { return glue_show == SHOW_CHOSEN_AUTO || glue_show == SHOW_CHOSEN_PAGE || glue_show == SHOW_CHOSEN_BOTH; }

static struct { int asked, running, state; unsigned seen; } pos;
static void position(void)
{
  static int odd;
  int x = 0, y = 0;
  unsigned n;
  if (!wants_data()) {
    if (pos.running) gps_stop();
    if (pos.asked) { pos.asked = pos.running = 0; pos.state = DASH_GPS_OFF; IN; pass.gps = pos.state; OUT; }
    return;
  }
  if (!pos.asked) {
    pos.asked = 1; pos.seen = 0;
    pos.running = gps_start() == 1;
    pos.state = pos.running ? DASH_GPS_ASKED : DASH_GPS_MISSING;
    IN; pass.gps = pos.state; OUT;
  }
  if (!pos.running || (n = gps_read(&x, &y)) == pos.seen) return;       /* longitude first */
  pos.seen = n;
  if (!fits(x, y)) { if (!odd++) LOG("[gps] numbers came that are no position"); return; }
  if (pos.state != DASH_GPS_FIX) LOG("[gps] a position came");
  pos.state = DASH_GPS_FIX;
  u32 s, ms;
  clock_now(&s, &ms);
  IN; pass.gps = pos.state; pass.lon = millionths(x); pass.lat = millionths(y); pass.fix_s = s; pass.fix_ms = ms; pass.fix_n++; OUT;
}

/* Speed, direction and range, as the car tells them (car.c). Nobody has seen these calls in a car yet. While they are new in a run, a file says so;
 * if the app ends in that time, the next start does without them, and speed and heading come from the positions. */
static struct { int asked, got, off, guarded, told; unsigned seen, lines; DWORD read_at; car_record was; } car;
static void car_off(void)
{
  if (car.got & 1) car_stop();
  if (car.guarded) { DeleteFileW(car_path); car.guarded = 0; }
  car.asked = car.got = 0;
}
static void record(void)
{
  car_record n;
  dash_car say = { 0 };
  if (!car_read(&n)) return;
  int k, new_ = !car.told || n.range_unit != car.was.range_unit || n.fuel_unit != car.was.fuel_unit || n.roof != car.was.roof;
  for (k = 0; k < 5; k++) new_ |= n.door[k] != car.was.door[k];
  for (k = 0; k < 4; k++) new_ |= n.tyre[k] != car.was.tyre[k];
  if (new_ && car.lines < 60) {                          /* to learn what the codes mean: a line when one changes */
    car.lines++;
    LOG("[car] doors %u %u %u %u %u roof %u, tyres %u %u %u %u, range %d (%d), consumption %d now %d (%d)", n.door[0], n.door[1], n.door[2], n.door[3], n.door[4], n.roof,
        n.tyre[0], n.tyre[1], n.tyre[2], n.tyre[3], n.range, n.range_unit, n.fuel_avg, n.fuel_now, n.fuel_unit);
  }
  int known = n.range_unit == 0 || n.range_unit == 1;
  if (known && n.range > 0 && n.range < 3000) {          /* 0 is also what comes before the car has said anything */
    say.has = CAR_RANGE;
    say.range_km = n.range_unit ? (float)n.range * 1.609344f : (float)n.range;
  }
  IN;
  if (known && (!car.told || n.range_unit != car.was.range_unit)) { pass.miles = n.range_unit; pass.miles_new = 1; }
  pass.news = say; pass.news_new = 1;
  OUT;
  car.told = 1;
  car.was = n;
}
static void numbers(void)
{
  unsigned ticks, speed, direction, n;
  if (car.off || !wants_data()) { if (car.asked) car_off(); return; }
  if (!car.asked) {
    car.asked = 1; car.seen = 0;
    car.read_at = GetTickCount() - 1000;
    car.guarded = put_file(car_path, "1", 1);
    car.got = car_start();
  }
  if (car.got & 1 && (n = car_motion(&ticks, &speed, &direction)) != car.seen) {
    if (!car.seen) LOG("[car] a speed came");
    car.seen = n;
    IN; pass.speed_n++; pass.ticks = ticks; pass.speed = (float)speed / 3.6f; pass.course = (float)direction / 10; OUT;
  }
  if (GetTickCount() - car.read_at < 1000) return;
  car.read_at += 1000;
  if (car.got & 2) record();
  if (car.guarded && ++car.guarded > 15) { DeleteFileW(car_path); car.guarded = 0; }                  /* fifteen seconds went well */
}

/* ---- the engine speed (engine.c): mapped and read on the painter's thread, and only while the page that shows it is on the driver display.
 * The window's thread gives it back when that page goes, as the painter may then not run any more. ---- */
static engine motor;
static struct { int cs[8]; } motor_lock;
static volatile int motor_wanted, motor_over;
#define MOTOR EnterCriticalSection(&motor_lock)
#define MOTOR_DONE LeaveCriticalSection(&motor_lock)
static void motor_say(void *ctx, const char *line) { (void)ctx; LOG("%s", line); }
static void motor_want(int on, const char *why)          /* the window's thread; never waits for a painting */
{
  motor_wanted = on;
  if (on) return;
  MOTOR;
  engine_stop(&motor, why);
  MOTOR_DONE;
}
/* The painter's, once a picture. What the car told (said) goes to the pages as before, with the rpm beside it. anew: said is new */
static void motor_look(u32 ticks, const dash_car *said, int anew)
{
  static dash_car told;
  dash_car now = *said, shown;
  engine_values v;
  v.has = 0;
  MOTOR;
  if (motor_wanted && !motor_over) {
    dash_shown(&shown);                                   /* the speed that Apex knows from elsewhere, for engine.c's sums */
    engine_look(&motor, ticks, shown.has & CAR_SPEED && !shown.demo ? shown.speed : -1, &v);
  }
  MOTOR_DONE;
  if (v.has & ENGINE_RPM) { now.has |= CAR_RPM; now.rpm = v.rpm; }
  if (!anew && !((now.has ^ told.has) & CAR_RPM) && now.rpm == told.rpm) return;
  told = now;
  dash_news(&now);
}

/* ---- the painter's thread ---- */
static void line_changed(void)
{
  lap_line l;
  if (dash_line_get(&l) && l.set) { if (!put_file(line_path, &l, sizeof l)) LOG("[lap] the start line could not be kept"); }
  LOG("[lap] a start line: %d", dash_line_state());
}
static const unsigned char *paint(unsigned ticks, unsigned *serial)
{
  static u32 speed_n, beat_at;
  static int begun;
  dash_moment m = { 0 };
  IN;
  __typeof__(pass) p = pass;
  pass.page_new = pass.line = pass.clear = pass.miles_new = pass.news_new = 0;
  OUT;
  if (!begun) {
    static lap_line l;
    begun = 1;
    if (get_file(line_path, &l, sizeof l) == sizeof l && l.set == 1) dash_line_set(&l);
    p.page_new = 1;
  }
  if (p.miles_new) dash_command(DASH_CMD_MILES, p.miles);
  static dash_car said;                                   /* what the car told last */
  if (p.news_new) said = p.news;
  if (p.page_new) dash_command(DASH_CMD_PAGE, p.page);
  if (p.speed_n != speed_n) { speed_n = p.speed_n; dash_motion(p.ticks, p.speed, p.course); }
  motion_read();
  static u32 fix_n;
  if (ticks - beat_at >= 500 || p.fix_n != fix_n || p.line) {
    beat_at = ticks; fix_n = p.fix_n;
    clock_now(&m.now_s, &m.now_ms);
    m.ticks = ticks; m.gps = p.gps; m.lat = p.lat; m.lon = p.lon; m.fix_s = p.fix_s; m.fix_ms = p.fix_ms;
    dash_beat(&m);
  }
  if (p.line) { dash_command(DASH_CMD_LINE, 0); line_changed(); }
  if (p.clear) dash_command(DASH_CMD_LAPS_CLEAR, 0);
  motor_look(ticks, &said, p.news_new);
  glue_line = dash_line_state();
  glue_laps = dash_laps();
  return dash_frame(ticks, serial);
}

/* ---- what is on the driver display ---- */
static int quick;                                       /* the page has G on it: the helper is wanted */
static int revs;                                        /* the page shows the engine speed */
static void choose(void)
{
  static const int PAGE[5] = { DASH_PAGE_SPORT, DASH_PAGE_TRACK, DASH_PAGE_RANGE, DASH_PAGE_TRIP, DASH_PAGE_COMPASS };
  static int source = -1, page = -1;
  int map = dim_state == DIM_LIVE, to = SHOW_CAR, on = PAGE[glue_page];
  switch (glue_show) {
    case SHOW_CHOSEN_AUTO: to = carplay_route == 2 ? SHOW_CAR : carplay_route == 1 && map ? SHOW_PHONE : SHOW_PAGE; break;      /* whoever guides a route has it */
    case SHOW_CHOSEN_MAP: to = SHOW_PHONE; break;
    case SHOW_CHOSEN_PAGE: to = SHOW_PAGE; break;
    case SHOW_CHOSEN_BOTH: to = map ? SHOW_BOTH : SHOW_PAGE; if (map) on = DASH_PAGE_OVER; break;
  }
  revs = to == SHOW_PAGE && on == DASH_PAGE_SPORT;
  quick = to >= SHOW_PAGE && (on == DASH_PAGE_SPORT || on == DASH_PAGE_TRACK || on == DASH_PAGE_OVER);
  if (on != page) { page = on; IN; pass.page = on; pass.page_new = 1; OUT; }
  if (to != source) { source = to; dim_source(to); LOG("[glue] behind the wheel: %s", to == SHOW_CAR ? "the car's own" : to == SHOW_PHONE ? "the iPhone's map" : to == SHOW_PAGE ? "our page" : "our numbers over the iPhone's map"); }
}

/* ---- what host.cpp calls ---- */
static void no_log(const char *line) { (void)line; }     /* the painter's own lines can name places: they stay out of the log */
static int no_load(char *t, u32 cap) { (void)t; (void)cap; return -1; }
static int no_save(const char *t, u32 n) { (void)t; (void)n; return 1; }

void glue_start(const wchar_t *data)
{
  static const dash_env painter = { no_log, no_load, no_save };
  static engine_env env;
  InitializeCriticalSection(&between);
  InitializeCriticalSection(&motor_lock);
  engine_memory(&env);
  env.log = motor_say;
  engine_init(&motor, &env);
  wsprintfW(settings_path, L"%ssettings", data);
  wsprintfW(line_path, L"%sline", data);
  wsprintfW(car_path, L"%scar.on", data);
  remembered();
  motion_start(data);
  if (is_there(car_path)) {
    LOG("[car] the app ended while it asked for the car's numbers: not asked in this start");
    car.off = 1;
    DeleteFileW(car_path);
  }
  if (dim_bad) glue_show = SHOW_CHOSEN_CAR;              /* the first time it comes back with the next start; the second time it has to be chosen anew */
  if (dim_bad > 1) remember();
  glue_line = is_there(line_path);
  dash_init(&painter, 0);
  dim_paint = paint;
  choose();
}
static void motor_beat(void)
{
  if (carplay_lent) motor_want(0, "the camera or a call has the screen");
  else motor_want(revs && dim_shown == SHOW_PAGE, "no page shows it");
}
void glue_beat(void) { position(); numbers(); choose(); motor_beat(); motion_beat(quick && dim_shown >= SHOW_PAGE); }
void glue_command(int what, int value)
{
  switch (what) {
    case 6: if (value < 0 || value > 4) return; glue_show = value; break;
    case 7: if (value < 0 || value > 4) return; glue_page = value; break;
    case 8: if (dim_shown >= SHOW_PAGE) { IN; pass.line = 1; OUT; } return;      /* only while our pages are painted: not some time later, at another place */
    case 9: IN; pass.clear = 1; OUT; return;
    case 10: glue_button = value != 0; break;
    default: return;
  }
  remember();
  choose();
}
void glue_end(void)
{
  motor_over = 1;                                         /* the painter maps nothing from here on */
  motor_want(0, "the app ends");
  motion_end();
  if (pos.running) gps_stop();
  car_off();
}
