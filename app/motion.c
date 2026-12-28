/* SPDX-License-Identifier: MIT
 * Starts and ends the helper apexmotion.exe, and reads what it writes into their memory (motion/memory.h).
 *
 * The window's thread decides and never waits: a program is started on a thread of its own, as reading it from the disk takes a while. The painter's
 * thread reads. The helper ends by itself when this app is gone, or gives no sign for five seconds; nothing here has to work for that.
 *
 * While the helper is new, a file says so (motion.on): until it has run for half a minute, or was ended in good order. If the app or the unit ends in that time, the next
 * start does without it, and the pages have what the car tells twice a second (car.c). Nothing in this file has been seen working in a car yet. */
#include "carplay_core.h"
#include "dash.h"
#include "motion.h"
#include "../motion/memory.h"

enum { OFF, STARTS, RUNS };
enum { STILL_RUNS = 259, NEW_MS = 30000, AGAIN_MS = 10000, TRIES = 3, LINE_MS = 10000 };
static motion_memory *memory;
static unsigned mine, started;                           /* the run that the painter's thread reads, 0: none; and when it began */
static wchar_t guard[320], program[320];
static struct { int step, told, off, tries, guarded, late; unsigned run; DWORD began, told_at, failed_at; } is;      /* the window's thread only */
static struct { int done; unsigned me, run, id, error; HANDLE program; } first;      /* `starter` fills the last three, then `done` */

static void mark(int on)
{
  if (!on) { DeleteFileW(guard); return; }
  HANDLE h = CreateFileW(guard, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
  if (h == INVALID_HANDLE_VALUE || !h) return;
  FlushFileBuffers(h);
  CloseHandle(h);
}
void motion_start(const wchar_t *data)
{
  int n = (int)GetModuleFileNameW(0, program, 280);
  while (n > 0 && program[n - 1] != L'\\') n--;
  wsprintfW(program + n, L"%s", MOTION_PROGRAM);
  wsprintfW(guard, L"%smotion.on", data);
  if (GetFileAttributesW(guard) == INVALID_FILE_ATTRIBUTES) return;
  LOG("[motion] the app ended while the helper was new: not used in this start");
  is.off = 1;
  mark(0);
}

static DWORD starter(void *unused)
{
  PROCESS_INFORMATION p = { 0 };
  wchar_t numbers[40];
  (void)unused;
  mark(1);                                               /* on the disk before anything can go wrong */
  wsprintfW(numbers, L"%x %x", first.me, first.run);
  if (CreateProcessW(program, numbers, 0, 0, 0, 0, 0, 0, 0, &p)) { CloseHandle(p.hThread); first.program = p.hProcess; first.id = p.dwProcessId; }
  else first.error = GetLastError();
  MOTION_PUT(&first.done, 1);
  return 0;
}
static void begin(DWORD now)
{
  if (!memory) {
    HANDLE unit = LoadLibraryW(L"coredll.dll"), h = CreateFileMappingW(INVALID_HANDLE_VALUE, 0, PAGE_READWRITE, 0, sizeof *memory, MOTION_MEMORY);
    unsigned (*kernel)(int) = unit ? GetProcAddressW(unit, L"__GetUserKData") : 0;
    motion_memory *m = h ? MapViewOfFile(h, 2, 0, 0, 0) : 0;
    if (!m || !kernel) { LOG("[motion] not to be had: memory %d, kernel data %d, error %u", m != 0, kernel != 0, GetLastError()); is.off = 1; return; }
    first.me = kernel(12);                               /* this process's number: as NStandardLib.dll asks for it */
    MOTION_PUT(&memory, m);
  }
  is.run = MOTION_GET(&memory->run) + 1;
  if (!(is.run & 0xFFFFFF)) is.run++;
  is.began = now; is.told = is.late = 0; is.step = STARTS; is.guarded = 1;
  first.done = 0; first.program = 0; first.run = is.run;
  MOTION_PUT(&memory->beat, now);                        /* before the number: one that reads the new number finds a living app */
  MOTION_PUT(&memory->run, is.run);
  MOTION_PUT(&started, now);
  MOTION_PUT(&mine, is.run);
  DWORD id;
  HANDLE th = CreateThread(0, 0, starter, 0, 0, &id);
  if (th) CloseHandle(th); else { first.error = GetLastError(); first.done = 1; }
}
static void tell(DWORD now)                              /* it ends at once, whatever it is doing, also if it has not begun */
{
  MOTION_PUT(&mine, 0);
  MOTION_PUT(&memory->run, is.run + 1);
  is.told = 1; is.told_at = now;
}
static void unguard(void) { if (is.guarded) { mark(0); is.guarded = 0; } }
static void failed(DWORD now)
{
  is.failed_at = now;
  if (++is.tries >= TRIES) { is.off = 1; LOG("[motion] not tried again in this start"); }
}

static void ended(DWORD now, DWORD code)
{
  static const char *const WHY[] = { "it was told to", "the app was gone", "no sign of the app for five seconds", "the queue cannot be read", "the navigation refused", "a function is missing",
    "no queue", "IPILib has no object", "another helper does not end", "it failed", "the app's process cannot be watched", "no memory", "no numbers" };
  _Static_assert(sizeof WHY / sizeof *WHY == MOTION_LAST - MOTION_TOLD + 1, "one for each");
  unsigned state = MOTION_GET(&memory->state), said = state >> 8 == (is.run & 0xFFFFFF), what = said ? state & 0xFF : 0, detail = said ? MOTION_GET(&memory->detail) : 0;
  if (!said && code >= MOTION_TOLD && code <= MOTION_LAST) what = code;      /* it ended before it had the memory to itself */
  MOTION_PUT(&mine, 0);
  CloseHandle(first.program);
  is.step = OFF;
  if (what < MOTION_TOLD) {                              /* then nobody has given the queue back, and the navigation may stall: never again in this start, nor in the next */
    LOGE("[motion] the helper ended without a word after %u ms: state %u, code %x. Its queue may still be open: if the navigation stalls, restart the unit", now - is.began, what, code);
    is.off = 1;
    return;
  }
  if (what == MOTION_FELL) LOG("[motion] the helper failed: code %x at %x", detail, MOTION_GET(&memory->where));
  LOG("[motion] ended after %u ms: %s (%u); %u messages, %u others", now - is.began, WHY[what - MOTION_TOLD], detail, said ? MOTION_GET(&memory->came) : 0, said ? MOTION_GET(&memory->others) : 0);
  unguard();
  if (now - is.began > 60000) is.tries = 0;
  if (what == MOTION_MISSING) is.off = 1;                /* it will be missing the next time too */
  else if (what != MOTION_TOLD || !is.told) failed(now);
}

void motion_beat(int wanted)
{
  DWORD now = GetTickCount(), code = STILL_RUNS;
  if (memory) MOTION_PUT(&memory->beat, now);
  if (is.step == OFF) { if (wanted && !is.off && (!is.tries || now - is.failed_at >= AGAIN_MS)) begin(now); return; }
  if (!wanted && !is.told) tell(now);
  if (is.step == STARTS) {
    if (!MOTION_GET(&first.done)) return;
    if (!first.program) {
      LOG("[motion] %S cannot be started, error %u", MOTION_PROGRAM, first.error);
      MOTION_PUT(&mine, 0);
      is.step = OFF; is.off = 1; unguard();
      return;
    }
    is.step = RUNS;
    LOG("[motion] started: %x, in %u ms", first.id, now - is.began);
  }
  if (is.guarded && !is.told && now - is.began >= NEW_MS) unguard();
  if (!GetExitCodeProcess(first.program, &code) || code != STILL_RUNS) { ended(now, code); return; }
  if (is.told && !is.late && now - is.told_at > AGAIN_MS) { is.late = 1; LOGE("[motion] the helper was told to end %u ms ago and still runs", now - is.told_at); }      /* until it has, there is no new one */
}
void motion_end(void)
{
  if (is.step == OFF) return;
  if (!is.told) tell(GetTickCount());
  for (int i = 0; i < 100 && is.step == STARTS && !MOTION_GET(&first.done); i++) Sleep(10);      /* or the file would come after its end */
  LOG("[motion] told to end with the app, after %u ms and %u messages", GetTickCount() - is.began, MOTION_GET(&memory->came));
  unguard();
}

/* ---- the painter's thread ---- */
static struct { unsigned run, seen, from, any, last, n, gaps, least, most, sum, lost, turns, aheads, flags, quiet; int turn, ahead, speed; } got;
static int larger(int a, int than) { return (a < 0 ? -a : a) > (than < 0 ? -than : than); }
static void line(unsigned now)                           /* how it does, every ten seconds: for the first drives. The largest ones with their sign, as they came */
{
  if (got.n) LOG("[motion] %u in %u ms, %u lost; from one to the next %u to %u ms, %u on average; the most: turn %d/1000 degree a second, ahead %d mm/s2, speed %d mm/s; turn was there in %u, ahead in %u, flags %02x",
                 got.n, now - got.from, got.lost, got.gaps ? got.least : 0, got.most, got.gaps ? got.sum / got.gaps : 0, got.turn, got.ahead, got.speed, got.turns, got.aheads, got.flags);
  else if (!got.quiet) LOG("[motion] no message in %u ms", now - got.from);
  got.quiet = !got.n;                                    /* said once, until one comes */
  got.from = now; got.n = got.gaps = got.most = got.sum = got.lost = got.turns = got.aheads = got.flags = 0; got.turn = got.ahead = got.speed = 0;
}
static void one(const motion_entry *e)
{
  dash_quick q = { e->ticks, 0, 0, 0, 0 };
  int turns = (e->flags & MOTION_TURN_Z) != 0;
  if (turns) { q.has |= DASH_HAS_TURN; q.turn = (float)e->turn / 1000; }
  if (e->speed || (turns && !e->turn)) { q.has |= DASH_HAS_SPEED; q.speed = (float)e->speed / 1000; }      /* 0 is also what comes for "not known", but a car that does not turn at all does stand */
  if (e->flags & MOTION_AHEAD_Y) { q.has |= DASH_HAS_AHEAD; q.ahead = (float)e->ahead / 9810; }
  if (!got.any) LOG("[motion] the first message, %u ms after the start: turn %d, ahead %d, speed %d, flags %02x", e->ticks - MOTION_GET(&started), e->turn, e->ahead, e->speed, e->flags);
  else { unsigned gap = e->ticks - got.last; if (!got.gaps++ || gap < got.least) got.least = gap; if (gap > got.most) got.most = gap; got.sum += gap; }
  got.any = 1; got.last = e->ticks;
  got.n++; got.turns += (unsigned)turns; got.aheads += (e->flags & MOTION_AHEAD_Y) != 0; got.flags |= e->flags;
  if (larger(e->turn, got.turn)) got.turn = e->turn;
  if (larger(e->ahead, got.ahead)) got.ahead = e->ahead;
  if (larger(e->speed, got.speed)) got.speed = e->speed;
  dash_quickly(&q);
}
void motion_read(void)
{
  motion_memory *m = MOTION_GET(&memory);
  unsigned run = MOTION_GET(&mine), end, now = GetTickCount();
  if (!m || !run) return;
  if (run != got.run) { unsigned seen = got.seen; got = (__typeof__(got)){ 0 }; got.run = run; got.seen = seen; got.from = now; }
  end = MOTION_GET(&m->written);
  if (end - got.seen > MOTION_RING) { if (got.any) got.lost += end - MOTION_RING - got.seen; got.seen = end - MOTION_RING; }
  for (; got.seen != end; got.seen++) {
    const motion_entry *at = &m->ring[got.seen % MOTION_RING];
    unsigned number = MOTION_GET(&at->number);
    motion_entry e = { number, MOTION_GET(&at->run), MOTION_GET(&at->ticks), MOTION_GET(&at->turn), MOTION_GET(&at->ahead), MOTION_GET(&at->speed), MOTION_GET(&at->flags) };
    if (number != got.seen + 1 || MOTION_GET(&at->number) != number) { got.lost++; continue; }      /* written over just now */
    if (e.run == run) one(&e);                           /* not what is left of an earlier helper */
  }
  if (now - got.from >= LINE_MS) line(now);
}
