#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""What the painter asks of others once it is compiled for the unit: python3 tools/calls.py <folder with its .o files>
Only memcpy and memset may be left open (the unit's system has both). A name for a division of 64 bits, a number of
double length or a libc function means that something got in that the unit's program cannot link."""
import glob
import os
import subprocess
import sys

files = sorted(glob.glob(os.path.join(sys.argv[1], "*.o")))
lines = subprocess.run(["llvm-nm", *files], capture_output=True, text=True, check=True).stdout.splitlines()
names = [ln.split()[-2:] for ln in lines if len(ln.split()) >= 2]
have, need = {n for kind, n in names if kind not in "Uw"}, {n for kind, n in names if kind == "U"}
left = sorted(need - have - {"memcpy", "memset", "_fltused"})
print("%d files, open calls that must not be there: %s" % (len(files), ", ".join(left) or "none"))
sys.exit(1 if left or not files else 0)
