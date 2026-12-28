/* SPDX-License-Identifier: MIT
 * The memory and text functions that vendor/openihu-sdk/crt/crt0.c has. The program is built without a C library. */
#pragma once
#include <stddef.h>
void *memcpy(void *to, const void *from, size_t n);
void *memmove(void *to, const void *from, size_t n);
void *memset(void *to, int byte, size_t n);
int memcmp(const void *a, const void *b, size_t n);
size_t strlen(const char *s);
