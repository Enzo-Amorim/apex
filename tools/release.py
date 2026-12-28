#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""build/release: the app as a Homebrew repository would offer it. It puts nothing online.        python3 tools/release.py

    packages/<id>-<version>.zip    build/pkg, the same bytes for the same files
    spappstore.json                an index with this one app, "discoverable": false
    source-<version>.zip           the source that belongs to that program, as committed (GPL 2, section 3)

The format is that of SPAppstore's docs/repositories.md."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))
import manifest  # noqa: E402

PKG, OUT = "build/pkg", "build/release"
conf = manifest.read_conf("app.conf")
name, version = conf["PackageID"], conf["VersionName"]
problems = []


def files(folder):
    return sorted(os.path.relpath(os.path.join(at, f), folder).replace(os.sep, "/") for at, _, fs in os.walk(folder) for f in fs)


inside = files(PKG)
for f in inside:
    if len(f.encode()) > 180 or re.search(r'[\\:*?"<>|]', f) or any(p in ("", "..") or p[-1] in ". " or p.startswith("._") for p in f.split("/")): problems.append("a name that Homebrew refuses: " + f)
    if os.path.getsize(os.path.join(PKG, f)) == 0: problems.append(f + " is empty")
for f in ["ManifestFile.ini", conf["ViewProcess"], "apexmotion.exe", "qml/main.qml", "licenses/GPL-2.0.txt", "licenses/NOTICE.txt", "licenses/carplay-core.txt", "licenses/openihu.txt",
          "licenses/ffmpeg-COPYING.LGPLv2.1", "licenses/dash-MIT.txt", "licenses/fonts-OFL.txt", "licenses/sensus-slint-MIT.txt"]:
    if f not in inside: problems.append(f + " is missing")
for f in files("qml"):
    if f.startswith(".") or "/." in f: continue
    if "qml/" + f not in inside or open("qml/" + f, "rb").read() != open(PKG + "/qml/" + f, "rb").read(): problems.append("qml/%s is not as in the source: make pkg" % f)
problems += manifest.check_folder(PKG)[0]
for key, limit in (("VersionName", 23), ("Summary", 199), ("Author", 47)):
    if not conf[key] or len(conf[key].encode()) > limit: problems.append("%s is empty or longer than %d bytes" % (key, limit))
for exe, folders in ((conf["ViewProcess"], ("app", "core", "dash", "h264", "motion")), ("apexmotion.exe", ("motion",))):
    newest = max(os.path.getmtime(os.path.join(at, f)) for d in folders for at, _, fs in os.walk(d) if "build" not in at and "__pycache__" not in at for f in fs if f.endswith((".c", ".h", ".cpp", ".S")))
    if os.path.getmtime("build/unit/" + exe) < newest: problems.append("%s is older than its source: make pkg" % exe)
dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
if dirty: problems.append("not committed, so the source would not be that of the program:\n    " + dirty.replace("\n", "\n    "))
if problems:
    print("\n".join("release: " + str(p) for p in problems)); sys.exit("release: nothing written")

shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT + "/packages")
package = "packages/%s-%s.zip" % (name, version)
with zipfile.ZipFile(os.path.join(OUT, package), "w", allowZip64=False) as z:
    for f in inside:
        info = zipfile.ZipInfo(f, date_time=(2026, 1, 1, 0, 0, 0)); info.create_system = 0; info.external_attr = 0o600 << 16
        info.compress_type = zipfile.ZIP_STORED if f.endswith(".png") else zipfile.ZIP_DEFLATED
        z.writestr(info, open(os.path.join(PKG, f), "rb").read(), compresslevel=9)
subprocess.check_call(["git", "archive", "--format=zip", "--prefix=%s-%s/" % (conf["ApplicationName"].lower(), version), "-o", "%s/source-%s.zip" % (OUT, version), "HEAD"])
data = open(os.path.join(OUT, package), "rb").read()
app = {"id": name, "name": conf["ApplicationName"], "version": version, "versionCode": int(conf["Version"]), "summary": conf["Summary"], "author": conf["Author"],
       "url": package, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "ihu": ["3.2"]}
with open(OUT + "/spappstore.json", "w", encoding="utf-8") as f: json.dump({"format": 1, "name": conf["ApplicationName"], "discoverable": False, "apps": [app]}, f, indent=2); f.write("\n")
print("release: %s, %d files, %d bytes. Not published, and not seen in a car by this tool." % (package, len(inside), len(data)))
