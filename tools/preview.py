#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Draws the pages of qml/ into one sheet, build/screens.jpg, with a grey stand-in where CarPlay's picture would be.

    python tools/preview.py [name ...]      all of them, or those whose name has one of these words in it

Needs PySide6. APEX_FONTS: a folder with the unit's own typeface (*.ttf), if you have it. Nothing of it goes into the repository: build/ is not in it."""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tests"))
from test_page import PLACES, START, Page  # noqa: E402
from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen  # noqa: E402

NONE = dict(live=0, pictureHeight=0)
SCREENS = [
    ("Tile, CarPlay", "tile", {}),
    ("Tile, Track", "tile", dict(show=3, page=1, now=2, lineState=1, laps=4)),
    ("Tile, no iPhone", "tile", dict(NONE, car=1, dim=1, now=2)),
    ("Tile, it did not come", "tile", dict(NONE, live=-2, show=4, dim=2, now=2)),
    ("Tile, settings", "tile", dict(setting=True, came=60, drawn=58, delay=41)),
    ("Tile, settings, the car's size", "tile", dict(setting=True, size=0, dim=0)),
    ("Low tile", "low tile", dict(show=3, page=0, now=2)),
    ("Low tile, again", "low tile", dict(NONE, show=3, page=1, now=2, lineState=2)),
    ("Full view", "full", {}),
    ("Full view, chooser", "full", dict(opened=True)),
    ("Full view, Track", "full", dict(opened=True, show=3, page=1, now=2, lineState=0)),
    ("Full view, settings", "full", dict(opened=True, setting=True, came=60, drawn=58, delay=41)),
    ("Full view, no iPhone", "full", dict(NONE, car=1, dim=1, show=3, page=3, now=2)),
    ("Full view, it did not come", "full", dict(NONE, live=-3, dim=3)),
    ("Full view, closed", "full", dict(NONE, dim=-1, now=0)),
    ("Full view, another CarPlay", "full", dict(NONE, car=-3, dim=-3, show=0, now=0)),
    ("Full view, a call", "full", dict(NONE, lent=1, show=2, now=-1)),
    ("Much too low", "low tile, strip", {}),
]


def carplay(q, x, y, w, rows, whole, hole):
    """the stand-in: rows of the lower part of a picture of 748 x 856, or all of it"""
    q.save()
    area = QPainterPath(); area.addRect(QRectF(x, y, w, rows))
    if whole and hole: gap = QPainterPath(); gap.addEllipse(QRectF(14, 390, 60, 60)); area = area.subtracted(gap)
    q.setClipPath(area)
    q.fillRect(QRectF(x, y, w, rows), QColor("#4a4d50"))
    low = y + rows - 856
    q.fillRect(QRectF(x, low + 856 - 104, w, 104), QColor("#3a3d40"))
    q.setPen(Qt.PenStyle.NoPen); q.setBrush(QColor("#5c6064"))
    for i in range(5): q.drawRoundedRect(QRectF(x + 74 + i * 134, low + 856 - 86, 68, 68), 15, 15)
    q.setPen(QPen(QColor("#6f7478"), 10)); q.drawLine(x + 250, low + 740, x + 420, low + 330); q.drawLine(x + 420, low + 330, x + 330, low + 60)
    if rows > 60:
        q.setPen(QColor("#a0a4a8")); f = QFont("VolvoSansGlobal Light"); f.setPixelSize(26); q.setFont(f)
        q.drawText(QRectF(x, y, w, rows - (104 if rows > 160 else 0)), Qt.AlignmentFlag.AlignCenter, "CarPlay")
    q.restore()


def main():
    p, done = Page(), []
    p.view.setColor(QColor("#1b2733"))                         # the car's own home screen shines through where we draw nothing
    for name, where, state in SCREENS:
        if sys.argv[1:] and not any(a in name for a in sys.argv[1:]): continue
        p.tell(**START); p.place("closed"); p.place(where); p.tell(**state); p.wait(60)
        x, y, w, h = PLACES[where][:4]
        bad = p.wrong()
        if bad: print(name, bad)
        shot = p.view.grabWindow().convertToFormat(QImage.Format.Format_RGB32)
        if dict(START, **state)["live"] == 2:
            q = QPainter(shot); q.setRenderHint(QPainter.RenderHint.Antialiasing)
            carplay(q, x, y, w, p.rows(), p.root.property("told") == 0, p.root.property("button") == 1); q.end()
        done.append((name, shot.copy(x - 10, y - 10, w + 20, h + 20)))
    across = min(3, len(done))
    wide, rows = 768, [done[i:i + across] for i in range(0, len(done), across)]
    high = [max(s.height() for _, s in r) + 44 for r in rows]
    sheet = QImage(wide * across, sum(high), QImage.Format.Format_RGB32); sheet.fill(QColor("#1b2733"))
    q = QPainter(sheet); f = QFont("VolvoSansGlobal Light"); f.setPixelSize(28); q.setFont(f); q.setPen(QColor("#d0d4d8"))
    top = 0
    for r, tall in zip(rows, high):
        for i, (name, s) in enumerate(r):
            q.drawText(i * wide + 14, top + 34, name); q.drawImage(i * wide, top + 44, s)
        top += tall
    q.end()
    out = os.path.join(HERE, "build", "screens.jpg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if sheet.width() > 1000: sheet = sheet.scaledToWidth(1000, Qt.TransformationMode.SmoothTransformation)
    sheet.save(out, "JPG", 50)
    print(out, sheet.width(), "x", sheet.height(), os.path.getsize(out) // 1024, "KB", p.warnings[:3])
    sys.stdout.flush(); os._exit(0)


if __name__ == "__main__": main()
