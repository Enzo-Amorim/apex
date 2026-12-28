#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Splits a list of Qt names (app/qt.imports) for the build.

    late.py app/qt.imports --plain OUT.imports --asm OUT.s

"@dll NAME" groups go to --plain, for vendor/openihu-sdk/tools/ihu-cxximports.py. "@late NAME" groups are DLLs that the program loads itself while it
runs: for each of their names --asm gets a function of that name that jumps through a slot, and late_<NAME>, a table of {slot, name} that ends
with two zeros. A plain line may end in " data": the tool of the SDK gives every name an __imp_ slot anyway, so the word is dropped."""
import argparse
import os

ap = argparse.ArgumentParser()
ap.add_argument("list")
ap.add_argument("--plain", required=True)
ap.add_argument("--asm", required=True)
o = ap.parse_args()

plain, late, to = [], {}, None
for line in open(o.list, encoding="utf-8"):
    line = line.strip()
    if not line or line.startswith("#"): continue
    if line.startswith("@late "): to = late.setdefault(line.split()[1], []); continue
    if line.startswith("@dll "): to = plain
    to.append(line[:-5] if line.endswith(" data") else line)

s = [".syntax unified", ".thumb"]
for dll, names in late.items():
    tag = "late_" + os.path.splitext(dll)[0]
    s.append(".text")
    for i, n in enumerate(names):
        s += ['.globl "%s"' % n, ".p2align 2", ".thumb_func", '"%s":' % n, "  ldr.w r12, 1f", "  ldr.w pc, [r12]", "  .p2align 2", "1: .word %s_slot%d" % (tag, i)]
    s += [".data", ".p2align 2"]
    s += ["%s_slot%d: .word 0" % (tag, i) for i in range(len(names))]
    s += [".globl " + tag, tag + ":"]
    s += ["  .word %s_slot%d, %s_name%d" % (tag, i, tag, i) for i in range(len(names))] + ["  .word 0, 0"]
    s += ['%s_name%d: .asciz "%s"' % (tag, i, n) for i, n in enumerate(names)]
for path, lines in ((o.plain, plain), (o.asm, s)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
