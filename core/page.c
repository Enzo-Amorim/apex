/* page.c - the app's own page for the driver display: painted by the app (dim_paint) on a thread of its own, kept here as the display chip wants it,
 * and laid over the iPhone's map or put in its place by display.c. New in Apex, 28 Dec 2026.
 *
 * The middle screen comes first: this thread is less urgent than any of CarPlay's, takes at most a third of one processor, and paints less
 * often as long as the middle screen falls behind (page_slower). Each row is noted with the number of the picture that it last changed in, so that
 * only those go into the display's memory, which is not cached and slow to write. */
#include "internal.h"

const u8 *(*volatile dim_paint)(u32 ticks, u32 *serial);
volatile unsigned page_number;                         /* goes up with each new picture; 0: none yet */
unsigned page_ms, page_most;                           /* for the log: all the time that painting took, and the longest */
static volatile int asked, runs;
static volatile u32 gap = PAGE_GAP;
static u32 *page, changed[PAGE_H];
static struct { u16 first, end; } used[PAGE_H];        /* where a row has something in it, in steps of 16 dots */
static u8 solid[PAGE_H];                               /* nothing below it is seen anywhere in this row */
static lock page_lock;

void page_init(void) { lock_init(&page_lock); }
void page_hold(void) { lock_in(&page_lock); }
void page_free(void) { lock_out(&page_lock); }

static void keep(const u8 *p)                          /* red, green, blue -> blue, green, red, and what is new in it */
{
  u32 n = page_number + 1;
  if (!n) n = 1;
  lock_in(&page_lock);
  for (int j = 0; j < PAGE_H; j++) {
    int first, end, all;
    if (!row_swapped(page + j * PAGE_W, p + j * PAGE_W * 4, PAGE_W, &first, &end, &all) && page_number) continue;
    changed[j] = n; used[j].first = (u16)first; used[j].end = (u16)end; solid[j] = (u8)all;
  }
  page_number = n;
  lock_out(&page_lock);
}
int page_changed(int j, u32 since) { return j < PAGE_H && (int)(changed[j] - since) > 0; }
/* row j over what is there already: the map, or black */
void page_row(u32 *row, int j, int w, int below)
{
  const u32 *from = page + j * PAGE_W;
  if (w > PAGE_W) w = PAGE_W;
  if (j >= PAGE_H) return;
  if (solid[j]) { memcpy(row, from, (u32)w * 4); return; }
  int a = used[j].first, e = used[j].end < (w & ~15) ? used[j].end : w & ~15;
  (void)below;
  if (a < e) row_over(row + a, from + a, e - a);
}

static DWORD painter(void *unused)
{
  u32 was = 0, pictures = 0, began = GetTickCount();
  (void)unused;
  touch_stack(8);
  while (asked) {
    const u8 *(*paint)(u32, u32 *) = dim_paint;
    u32 t = GetTickCount(), serial = was, cost;
    const u8 *p = paint ? paint(t, &serial) : 0;
    if (p && (serial != was || !page_number)) { was = serial; keep(p); pictures++; }
    cost = GetTickCount() - t;
    if (carplay_live != LIVE_YES) gap = PAGE_GAP;          /* nothing to give way to */
    page_ms += cost;
    if (cost > page_most) page_most = cost;
    u32 rest = cost * 3 < gap ? gap - cost : cost * 2;
    for (int i = 0; i < 20 && asked && carplay_live == LIVE_YES && video_room() <= 14; i++) Sleep(50);      /* pictures of the middle screen wait: not now */
    Sleep(rest > 1000 ? 1000 : rest);
  }
  LOG("[page] over: %u pictures in %u ms, painting took %u ms, the longest %u", pictures, GetTickCount() - began, page_ms, page_most);
  page_ms = page_most = 0;
  runs = 0;
  return 0;
}

int page_want(int on)                                  /* display.c's thread only. 1: there is a picture */
{
  asked = on;
  if (!on || !dim_paint) return 0;
  if (!page && !(page = ihu_alloc(PAGE_W * PAGE_H * 4))) return 0;
  if (!runs) { runs = 1; if (!thread_start("page", painter, 0, 128 * 1024, 253)) { runs = 0; return 0; } }
  return page_number != 0;
}
void page_wait(void) { for (int i = 0; i < 100 && runs; i++) Sleep(10); }
/* every five seconds: does the middle screen keep up? */
void page_pace(int bad)
{
  static int good;
  if (!runs) { good = 0; gap = PAGE_GAP; return; }
  if (bad) { good = 0; if (gap < 800) { gap *= 2; LOG("[page] the middle screen falls behind: a picture every %u ms from now on", gap); } return; }
  if (gap > PAGE_GAP && ++good >= 6) { good = 0; gap /= 2; LOG("[page] a picture every %u ms again", gap); }
}
