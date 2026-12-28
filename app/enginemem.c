/* SPDX-License-Identifier: MIT
 * THE ONLY FILE THAT MAPS MEMORY FOR engine.c. It uses the unit's PhysicalMemory.dll with its codes 1 (map) and 2 (give back) and no
 * other. What is mapped can be written to by the system's own choice, so the pointer is never followed: it is only handed to
 * ReadProcessMemory, on our own process, and to code 2.  Includes nothing of Apex.
 *
 * The forms are those of PhysicalMemory.dll's IOControl:
 *   code 1   in  { address, size }      out  a pointer in our process, 0 if it failed
 *   code 2   in  { that pointer } */
#include <ihu/ihu.h>
#include "enginemem.h"

#define OWN_PROCESS ((HANDLE)0x42)      /* Windows CE's name for "the process that asks" */
enum { MAP = 1, GIVE_BACK = 2, PAGE = 0x1000 };

static BOOL (*ask)(HANDLE, DWORD, void *, DWORD, void *, DWORD, DWORD *);                /* KernelLibIoControl */
static BOOL (*copy_own)(HANDLE, const void *, void *, DWORD, DWORD *);                   /* ReadProcessMemory */
static HANDLE driver;

static int ready(void)
{
  HANDLE core, (*load)(const wchar_t *);
  if (driver) return 1;
  core = LoadLibraryW(L"coredll.dll");
  if (!core) return 0;
  *(void **)&load = (void *)GetProcAddressW(core, L"LoadKernelLibrary");
  *(void **)&ask = (void *)GetProcAddressW(core, L"KernelLibIoControl");
  *(void **)&copy_own = (void *)GetProcAddressW(core, L"ReadProcessMemory");
  if (!load || !ask || !copy_own) return 0;
  driver = load(L"PhysicalMemory.dll");
  if (driver == INVALID_HANDLE_VALUE) driver = 0;
  return driver != 0;
}
static void *map(void *ctx, unsigned address)
{
  unsigned in[2] = { address, PAGE };
  void *page = 0;
  DWORD got = 0;
  (void)ctx;
  if (!ready() || !ask(driver, MAP, in, sizeof in, &page, sizeof page, &got)) return 0;
  return page;
}
static int copy(void *ctx, void *page, unsigned off, void *to, unsigned n)
{
  DWORD got = 0;
  (void)ctx;
  return copy_own(OWN_PROCESS, (const unsigned char *)page + off, to, n, &got) && got == n;
}
static int give(void *ctx, void *page)
{
  void *in = page;
  DWORD got = 0;
  (void)ctx;
  return ask(driver, GIVE_BACK, &in, sizeof in, 0, 0, &got) != 0;
}
void engine_memory(engine_env *env) { env->ctx = 0; env->map = map; env->copy = copy; env->give = give; }
