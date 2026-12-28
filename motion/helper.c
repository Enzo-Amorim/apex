/* SPDX-License-Identifier: MIT
 * apexmotion.exe - how the car turns, pulls and how fast it is, about ten times a second, for Apex's pages behind the wheel.
 *
 * The unit's navigation sends these to any of the unit's programs that asks for them; it was made for Android Auto. That is a message between programs:
 * nothing is asked of the car, and nothing is sent to it. The names are those that the unit's libraries export; what they do and the layout of the
 * message were read in the code of an IHU 3.2. Nothing in this file has been seen working in a car yet.
 *
 * Why it is a program of its own: whoever asks has a queue that he must empty. ONE THAT IS LEFT OPEN AND UNREAD STALLS THE CAR'S NAVIGATION, up to three
 * seconds for each message, until the unit restarts. An app may be closed, killed or crash at any moment. This program is small, reads all that comes
 * whatever Apex does, waits for nothing of Apex's, and gives the queue back however Apex ends, and also if it fails itself. */
#include <ihu/ihu.h>
#include "memory.h"

enum { QUEUE = 0x40000, WAIT_MS = 200, DRAIN_MS = 500, ANOTHER_MS = 10000 };      /* room for about seven minutes */
enum { CAME = 0, NOTHING = 3 };                          /* what ReceiveMsg gives; all else is an error */
enum { MESSAGE = 0x10C7, LENGTH = 46 };
static unsigned char queue[0x80] __attribute__((aligned(8))), ipi[0x800] __attribute__((aligned(8)));      /* two C++ objects of the unit's, larger than they need */
static unsigned char message[QUEUE];                     /* as large as the queue: one that did not fit would stay at its head, and nothing behind it could be read */

static struct {
  HANDLE (*open)(DWORD, BOOL, DWORD);
  void *(*handler)(DWORD, void *);
  unsigned (*id)(void *);
  void *(*make)(void *);
  int (*create)(void *, const wchar_t *, unsigned, int), (*get)(void *, unsigned char *, unsigned, unsigned *, unsigned), (*destroy)(void *);
  void *(*have)(void);
  void (*construct)(void *);
  int (*ask)(void), (*leave)(void);
} f;
static struct { motion_memory *memory; unsigned run, detail; HANDLE apex; int asked, unread, open; } is;      /* detail: to why it ends; the last three: what has to be undone */

static int find(void)                                    /* 0, or the number of the first that is not there */
{
  static const struct { const wchar_t *dll, *name; void *to; } WANT[] = {
    { L"coredll.dll", L"OpenProcess", &f.open }, { L"coredll.dll", L"AddVectoredExceptionHandler", &f.handler },
    { L"NStandardLib.dll", L"?GetCurrentProcessID@NProcessManager@@QAAKXZ", &f.id },
    { L"NStandardLib.dll", L"??0NProcMsgReceiver@@QAA@XZ", &f.make }, { L"NStandardLib.dll", L"?Create@NProcMsgReceiver@@QAAHPB_WKG@Z", &f.create },
    { L"NStandardLib.dll", L"?ReceiveMsg@NProcMsgReceiver@@QAA?AW4NPROC_MSG_RESULT@@PAEKPAKK@Z", &f.get }, { L"NStandardLib.dll", L"?Destroy@NProcMsgReceiver@@QAAHXZ", &f.destroy },
    { L"IPILib.dll", L"?GetInstance@IPI_ExternalInterface@@KAPAV1@XZ", &f.have }, { L"IPILib.dll", L"??_FIPI_ExternalInterface@@QAAXXZ", &f.construct },
    { L"IPILib.dll", L"?SubscribeVehicleDataInformation@IPI_Navi@@SA?AW4IPI_RESULT@@XZ", &f.ask },
    { L"IPILib.dll", L"?UnsubscribeVehicleDataInformation@IPI_Navi@@SA?AW4IPI_RESULT@@XZ", &f.leave } };
  for (unsigned i = 0; i < sizeof WANT / sizeof *WANT; i++) {
    HANDLE dll = LoadLibraryW(WANT[i].dll);
    if (!dll || !(*(void **)WANT[i].to = GetProcAddressW(dll, WANT[i].name))) return (int)i + 1;
  }
  return 0;
}

static void say(int what)
{
  MOTION_PUT(&is.memory->detail, is.detail);
  MOTION_PUT(&is.memory->state, is.run << 8 | (unsigned)what);
}
static int because(int what, unsigned detail) { is.detail = detail; return what; }      /* it is said once all is undone */

/* ---- the way back. Each step is crossed off before it is taken: if one fails, on_failure comes here again, and the next one is taken ---- */
static void drain(void)
{
  unsigned began = GetTickCount(), gone, got;
  while ((gone = GetTickCount() - began) < DRAIN_MS) {
    int r = f.get(queue, message, sizeof message, &got, DRAIN_MS - gone);
    if (r != CAME && r != NOTHING) return;               /* it cannot be read any more: closing it is all that is left */
  }
}
static void undo(void)
{
  if (is.asked) { is.asked = 0; f.leave(); }
  if (is.unread) { is.unread = 0; drain(); }             /* the navigation may be busy, and still send some */
  if (is.open) { is.open = 0; f.destroy(queue); }        /* from here on it is closed for the navigation too, which costs that nothing */
}

/* A failure in here or in the unit's libraries. Also one that they would have caught themselves: then we end for nothing, which does no harm. */
static LONG on_failure(void **info)
{
  static int times;
  const DWORD *r = info[0];                              /* EXCEPTION_RECORD */
  if (r[0] >> 30 != 3 || r[0] == 0xE06D7363) return 0;   /* not an error, or a C++ throw, which is caught */
  if (!times++) { is.detail = r[0]; MOTION_PUT(&is.memory->where, r[3]); }
  if (times < 6) undo();
  say(MOTION_FELL);
  TerminateProcess((HANDLE)0x42, MOTION_FELL);           /* 0x42: this process, on Windows CE */
  return 0;
}

static int over(void)                                    /* is it time to end? Never waits */
{
  unsigned beat = MOTION_GET(&is.memory->beat);          /* before the clock is read */
  if (MOTION_GET(&is.memory->run) != is.run) return MOTION_TOLD;
  if (WaitForSingleObject(is.apex, 0) != WAIT_TIMEOUT) return MOTION_GONE;
  if ((int)(GetTickCount() - beat) > MOTION_BEATS) return MOTION_SILENT;
  return 0;
}

static int word(const unsigned char *p) { return (int)(p[0] | p[1] << 8 | p[2] << 16 | (unsigned)p[3] << 24); }
static void keep(const unsigned char *p, unsigned n)
{
  motion_memory *m = is.memory;
  unsigned at = MOTION_GET(&m->written), flags = 0;
  motion_entry *e = &m->ring[at % MOTION_RING];
  if (n != LENGTH || word(p) != MESSAGE) { MOTION_PUT(&m->others, m->others + 1); return; }
  for (int i = 0; i < 3; i++) flags |= (unsigned)(p[22 + i] == 1) << i | (unsigned)(p[38 + i] == 1) << (3 + i);
  MOTION_PUT(&e->number, 0);
  MOTION_PUT(&e->run, is.run); MOTION_PUT(&e->ticks, GetTickCount());
  MOTION_PUT(&e->turn, word(p + 18)); MOTION_PUT(&e->ahead, word(p + 30)); MOTION_PUT(&e->speed, word(p + 42)); MOTION_PUT(&e->flags, flags);
  MOTION_PUT(&e->number, at + 1);
  MOTION_PUT(&m->written, at + 1);
  MOTION_PUT(&m->came, m->came + 1);
}

static int ask_once(void)                                /* twice would give two of each message */
{
  static int before;
  if (before++) return -1;
  is.asked = is.unread = 1;                              /* before the call: it may have been taken even if this fails */
  return f.ask();
}

static int listen(void)
{
  wchar_t name[40];
  unsigned got;
  int why, r;
  f.make(queue);
  wsprintfW(name, L"ipi_server_%X", f.id(queue));        /* the navigation looks for the queue under this name, with the number that IPILib tells it: from the same function */
  is.open = 1;
  if (!f.create(queue, name, QUEUE, 1)) return because(MOTION_NO_QUEUE, GetLastError());
  if (!f.have()) f.construct(ipi);                       /* IPILib needs its one object in the process, and does not look whether it is there */
  if (!f.have()) return MOTION_NO_IPI;
  if ((why = over())) return why;                        /* Apex may have changed its mind meanwhile */
  if ((r = ask_once())) return because(MOTION_REFUSED, (unsigned)r);
  say(MOTION_LISTENS);
  for (;;) {
    if ((why = over())) return why;
    r = f.get(queue, message, sizeof message, &got, WAIT_MS);
    if (r == CAME) keep(message, got);
    else if (r != NOTHING) return because(MOTION_ERROR, (unsigned)r);
  }
}

/* the two numbers that Apex gives, in hexadecimal: its process and this run. CE leaves the program's name out */
static const wchar_t *number(const wchar_t *c, unsigned *to)
{
  int digits = 0;
  while (c && *c == ' ') c++;
  for (*to = 0; c && *c && *c != ' '; c++, digits++) {
    unsigned d = *c >= '0' && *c <= '9' ? *c - '0' : (*c | 32) >= 'a' && (*c | 32) <= 'f' ? (*c | 32) - 'a' + 10 : 16;
    if (d > 15 || digits > 7) return 0;
    *to = *to << 4 | d;
  }
  return digits ? c : 0;
}

/* the only one of its kind. One that an earlier Apex has left behind reads another number in the memory, ends and lets go */
static int alone(HANDLE once)
{
  DWORD began = GetTickCount(), r;
  int why;
  if (!once) return MOTION_ANOTHER;
  while ((r = WaitForSingleObject(once, 50)) != WAIT_OBJECT_0 && r != 0x80) {      /* 0x80: the last one ended without letting go */
    if (r != WAIT_TIMEOUT || GetTickCount() - began > ANOTHER_MS) return MOTION_ANOTHER;
    if ((why = over())) return why;
  }
  return 0;
}

static int watch(unsigned id)                            /* Apex's process, in the way that this unit lets us wait for it */
{
  static const DWORD HOW[2] = { 0, 0x1F0FFF };
  for (int i = 0; i < 2 && f.open; i++) {
    is.apex = f.open(HOW[i], 0, id);
    if (is.apex && WaitForSingleObject(is.apex, 0) == WAIT_TIMEOUT) return 1;
  }
  return 0;
}

int ihu_main(void)
{
  unsigned id;
  int why, missing;
  if (!number(number(ihu_cmdline, &id), &is.run)) return MOTION_NO_NUMBERS;
  HANDLE h = CreateFileMappingW(INVALID_HANDLE_VALUE, 0, PAGE_READWRITE, 0, sizeof *is.memory, MOTION_MEMORY);
  is.memory = h ? MapViewOfFile(h, 2, 0, 0, 0) : 0;
  if (!is.memory) return MOTION_NO_MEMORY;
  missing = find();
  if (!watch(id)) return MOTION_NO_APEX;                 /* it is gone, or nobody would tell us when it is: then not at all */
  HANDLE once = CreateMutexW(0, 0, MOTION_ONCE);
  if ((why = alone(once))) return why;                   /* only the one that has it writes into the memory; the others say it with their exit code */
  MOTION_PUT(&is.memory->came, 0); MOTION_PUT(&is.memory->others, 0);
  say(MOTION_BEGINS);
  if (missing) why = because(MOTION_MISSING, (unsigned)missing);
  else if (!f.handler(1, on_failure)) why = MOTION_MISSING;
  else why = listen();
  undo();
  say(why);
  ReleaseMutex(once);
  return why;
}
