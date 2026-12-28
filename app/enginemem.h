/* SPDX-License-Identifier: MIT */
#pragma once
#include "engine.h"
/* what engine.c asks of the unit: PhysicalMemory.dll to map and to give back, ReadProcessMemory on our own process to copy. log is left to the caller */
void engine_memory(engine_env *env);
