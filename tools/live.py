#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Apex on a Mac or PC, to try with the mouse: the page on the centre screen in one window, what it puts behind the wheel in the other.

    make -C dash pc; python tools/live.py [seconds [show]]      with a number: closes by itself after so long, and leaves pictures in build/

Click as you would tap. Keys, in either window: H home screen or full view, U unplug the iPhone and plug it in, G the iPhone guides a route or not,
Space the car stops or goes on. The page and the pictures behind the wheel are the app's own. The car (an invented circuit), CarPlay's picture, the
iPhone's map and the dials are stand-ins. APEX_FONTS: a folder with the unit's typeface, as for preview.py. Needs PySide6."""
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_SCALE_FACTOR", "0.8")
if sys.platform == "darwin": os.environ.setdefault("QT_QPA_PLATFORM", "cocoa")      # test_page.py would hide the windows
sys.path[:0] = [os.path.join(HERE, "tests"), os.path.join(HERE, "dash", "tools")]
import dash as D  # noqa: E402
from test_page import START, Page  # noqa: E402
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QRasterWindow  # noqa: E402
from PySide6.QtQml import QQmlComponent  # noqa: E402

PAGES = [D.PAGE_SPORT, D.PAGE_TRACK, D.PAGE_RANGE, D.PAGE_TRIP, D.PAGE_COMPASS]
CAR, PHONE, PAGE, BOTH = range(4)                      # as in core/carplay_core.h
CARPLAY = b"""import QtQuick 2.0
Item { property Item page; z: page.whole ? -1 : 1; x: page.safeX; y: page.safeY; width: page.safeWidth; clip: true
  height: page.told > 0 ? page.told : page.safeHeight; visible: page.live === 2 && (page.layoutState === 3 || page.layoutState === 4)
  Item { width: 748; height: 856; anchors.bottom: parent.bottom
    Rectangle { anchors.fill: parent; color: "#4a4d50" }
    Rectangle { x: 330; y: -80; width: 26; height: 900; rotation: 24; color: "#6f7478"; antialiasing: true }
    Rectangle { x: -60; y: 330; width: 900; height: 16; rotation: -12; color: "#5f6468"; antialiasing: true }
    Text { anchors.centerIn: parent; text: "CarPlay (a stand-in)"; color: "#c0c4c8"; font.pixelSize: 26 }
    Rectangle { y: 752; width: 748; height: 104; color: "#3a3d40"
      Row { x: 74; y: 18; spacing: 66; Repeater { model: 5; Rectangle { width: 68; height: 68; radius: 15; color: "#5c6064" } } } } } }"""


class Wheel(QRasterWindow):
    """the driver display"""
    def __init__(self, app):
        super().__init__(); self.app = app; self.setTitle("Behind the wheel (the picture in the middle is Apex's, the dials are not)"); self.resize(1240, 500)

    def keyPressEvent(self, e): self.app.key(e.key())

    def paintEvent(self, _): self.draw(QPainter(self))

    def draw(self, p):
        a = self.app; p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height(); p.fillRect(0, 0, w, h, QColor("#020304")); box = QRectF((w - 640) / 2, (h - 480) / 2, 640, 480)
        p.save(); p.setClipRect(box)
        if a.now != PAGE:
            p.fillRect(box, QColor("#15191d" if a.now == CAR else "#74787c")); p.translate(box.center()); p.rotate(-a.course % 360)
            for k, (wide, tone) in enumerate(((14, "#22282d"), (9, "#22282d"), (24, "#30383f")) if a.now == CAR else ((12, "#94989c"), (10, "#94989c"), (26, "#c8ccd0"))):
                p.setPen(QPen(QColor(tone), wide)); p.drawLine(QPointF(-500, -190 + 170 * k), QPointF(500, 60 + 90 * k)); p.drawLine(QPointF(-150 + 140 * k, -500), QPointF(-60 + 40 * k, 500))
            p.resetTransform(); p.setPen(QColor("#6b747c" if a.now == CAR else "#1d2023")); p.setFont(QFont("VolvoSansGlobal Light", 15))
            p.drawText(QRectF(box.x(), box.y() + 80, 640, 30), Qt.AlignmentFlag.AlignCenter, "the car's own map" if a.now == CAR else "the iPhone's map (a stand-in)")
        if a.now in (PAGE, BOTH): p.drawImage(box, QImage(a.d.frame()[0], 640, 480, 2560, QImage.Format.Format_RGBA8888_Premultiplied))
        p.restore()
        for x, big, small in ((150, "%d" % round(a.speed * 3.6), "km/h (made up)"), (w - 150, "D" if a.speed > .5 else "P", "the car's own dial")):
            p.setPen(QPen(QColor("#4a4f55"), 3)); p.setBrush(QColor("#07090b")); p.drawEllipse(QPointF(x, h / 2), 165, 165)
            p.setPen(QColor("#c8ccd0")); p.setFont(QFont("VolvoSansGlobal Light", 48)); p.drawText(QRectF(x - 150, h / 2 - 60, 300, 80), Qt.AlignmentFlag.AlignCenter, big)
            p.setPen(QColor("#7d848c")); p.setFont(QFont("VolvoSansGlobal Light", 13)); p.drawText(QRectF(x - 150, h / 2 + 30, 300, 30), Qt.AlignmentFlag.AlignCenter, small)


class Keys(QObject):
    def __init__(self, app): super().__init__(); self.app = app

    def eventFilter(self, _, e):
        if e.type() == QEvent.Type.KeyPress: self.app.key(e.key()); return True
        return False


class Live:
    def __init__(self):
        random.seed(3)
        self.page = p = Page(); p.sent = self; p.view.setColor(QColor("#1b2733")); p.view.setTitle("Apex, the centre screen")
        self.part = QQmlComponent(p.view.engine()); self.part.setData(CARPLAY, QUrl()); self.stand_in = self.part.createWithInitialProperties({"page": p.root})
        assert self.stand_in, self.part.errors()
        self.stand_in.setParentItem(p.root)
        self.d = D.Dash(); self.d.beat(); self.d.command(D.CMD_DEMO, 0)
        self.track = D.Circuit(paces=[.88, .95, .93] + [round(random.uniform(.93, 1), 3) for _ in range(40)])
        self.speed = self.course = 0.0; self.at, self.last, self.goes, self.begun = 0.0, time.monotonic(), True, self.d.ticks
        self.show, self.which, self.now, self.route, self.phone, self.where, self.seen = 3, 1, CAR, 0, True, "full", set()
        p.tell(**dict(START, show=3, page=1, came=60, drawn=60, delay=24)); p.place("full")
        self.keys = Keys(self); p.view.installEventFilter(self.keys)
        self.wheel = Wheel(self); self.wheel.setPosition(640, 60); p.view.setPosition(10, 40); self.wheel.show(); p.view.raise_()
        self.timer = QTimer(); self.timer.timeout.connect(self.tick); self.timer.start(50)
        self.choose()

    def append(self, said):                            # Page hands every command here
        if said == "full": self.where = "full"; QTimer.singleShot(0, lambda: self.page.place("full")); return
        what, value = said
        if what == 6: self.show = value
        elif what == 7: self.which = value
        elif what == 8: self.d.command(D.CMD_LINE)
        elif what == 9: self.d.command(D.CMD_CLEAR)
        elif what == 10: self.page.tell(button=value)
        elif what == 4: self.page.tell(dimRate=value, dim=5 if value and self.phone else 0)
        elif what == 5: self.page.tell(dimChip=value)
        self.choose()

    def key(self, k):
        if k == Qt.Key.Key_H: self.where = "tile" if self.where == "full" else "full"; self.page.place(self.where)
        elif k == Qt.Key.Key_U: self.phone = not self.phone; self.page.tell(car=2 if self.phone else 1, live=2 if self.phone else 0, pictureHeight=856 if self.phone else 0, dim=5 if self.phone else 1)
        elif k == Qt.Key.Key_G: self.route = 1 - self.route; self.page.tell(route=self.route)
        elif k == Qt.Key.Key_Space: self.goes = not self.goes
        self.choose()

    def choose(self):                                  # as choose() in app/glue.c
        there = self.phone and self.page.root.property("dim") == 5
        self.now = {0: CAR, 1: PHONE if self.route and there else PAGE, 2: PHONE if there else CAR, 3: PAGE, 4: BOTH if there else PAGE}[self.show]
        self.d.command(D.CMD_PAGE, D.PAGE_OVER if self.now == BOTH else PAGES[self.which])
        self.page.tell(show=self.show, page=self.which, now=self.now, lineState=self.d.c.dash_line_state(), laps=self.d.c.dash_laps())
        self.seen.add((self.now, self.which))

    def tick(self):
        t = time.monotonic(); gone, self.last = min(.5, t - self.last), t
        if self.goes and self.at < self.track.times[-1] - 1:
            self.at += gone; self.track.drive(self.d, self.at, self.begun, frames=0); _, _, self.speed, self.course, _ = self.track.at(self.at)
        else: self.speed = 0.0
        self.d.news(range_km=287.0, use=18.4, doors=0, tyres=0)
        self.page.tell(lineState=self.d.c.dash_line_state(), laps=self.d.c.dash_laps()); self.wheel.update()


if __name__ == "__main__":
    live = Live()
    if len(sys.argv) > 1:
        def end():
            live.page.view.grabWindow().save(os.path.join(HERE, "build", "live-centre.png")); shot = QImage(live.wheel.size(), QImage.Format.Format_RGB32)
            live.wheel.draw(QPainter(shot)); shot.save(os.path.join(HERE, "build", "live-wheel.png"))
            print("saw", sorted(live.seen), live.page.warnings[:3]); sys.stdout.flush(); os._exit(0)
        for ms, do in ((4200, lambda: live.append((8, 0))), (2500, lambda: live.append((6, 4))), (3500, lambda: live.append((6, 0))), (4500, lambda: live.key(Qt.Key.Key_H)), (5200, lambda: live.append((6, 3 if len(sys.argv) < 3 else int(sys.argv[2]))))): QTimer.singleShot(ms, do)
        QTimer.singleShot(int(float(sys.argv[1]) * 1000), end)
    sys.exit(live.page.qt.exec())
