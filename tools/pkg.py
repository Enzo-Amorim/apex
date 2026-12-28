#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""build/pkg: the app's folder as it sits on the unit.        python3 tools/pkg.py"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(HERE)
out = "build/pkg"
shutil.rmtree(out, ignore_errors=True)
shutil.copytree("qml", out + "/qml", ignore=shutil.ignore_patterns(".DS_Store", "._*"))
exe = sorted(f for f in os.listdir("build/unit") if f.endswith(".exe"))
assert exe == ["apex.exe", "apexmotion.exe"], exe      # the app, and the helper that it starts itself: the manifest names only the first
for f in exe: shutil.copy("build/unit/" + f, out)
for name in ("app_pane", "icon", "mini", "tile_icon"): shutil.copy("assets/%s.png" % name, out)
os.makedirs(out + "/licenses")
for source, name in (("LICENSE", "GPL-2.0.txt"), ("NOTICE.txt", "NOTICE.txt"), ("NOTICE-carplay-core.txt", "carplay-core.txt"), ("vendor/openihu-sdk/LICENSE", "openihu.txt"),
                     ("third_party/ffmpeg/COPYING.LGPLv2.1", "ffmpeg-COPYING.LGPLv2.1"), ("third_party/ffmpeg/CREDITS", "ffmpeg-CREDITS"), ("dash/LICENSE", "dash-MIT.txt"), ("app/LICENSE-sensus-slint", "sensus-slint-MIT.txt"), ("licenses/fonts-OFL.txt", "fonts-OFL.txt")):
    shutil.copy(source, out + "/licenses/" + name)
subprocess.check_call([sys.executable, "tools/manifest.py", "app.conf", out])
