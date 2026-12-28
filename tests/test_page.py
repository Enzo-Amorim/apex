#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Drives qml/main.qml on a PC the way the program does on the unit: sets the same numbers, listens to the same two signals, and puts a finger on
what can be seen. Off the screen, without CarPlay and without the program itself.

    python tests/test_page.py          with PySide6, or with PySide2 5.15, which is nearer to the unit's Qt 5.1

APEX_FONTS: a folder with the unit's own typeface (*.ttf), if you have it. Without it the PC's usual one is measured."""
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false")
try:
    from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer, QUrl, qInstallMessageHandler, qVersion
    from PySide6.QtGui import QColor, QFontDatabase, QGuiApplication
    from PySide6.QtQml import QQmlComponent
    from PySide6.QtQuick import QQuickView
    from PySide6.QtTest import QTest
except ImportError:
    from PySide2.QtCore import QEventLoop, QPoint, Qt, QTimer, QUrl, qInstallMessageHandler, qVersion
    from PySide2.QtGui import QColor, QFontDatabase, QGuiApplication
    from PySide2.QtQml import QQmlComponent
    from PySide2.QtQuick import QQuickView
    from PySide2.QtTest import QTest
import lint51  # noqa: E402

# All that can be seen, read in QML: from Python this goes wrong with PySide2, and here the same code serves Qt 5 and Qt 6. "of" is the button that
# a thing belongs to, by its number in the list.
EYES = b"""
import QtQuick 2.0
QtObject {
    property Item root
    property int ask: 0
    property string answer
    function walk(i, of, out) {
        if (!i.visible || i.opacity <= 0) return
        var p = i.mapToItem(root, 0, 0), it = { name: i.objectName, x: p.x, y: p.y, w: i.width, h: i.height, of: of, kind: "item" }
        if (typeof i.text === "string" && i.font !== undefined) {
            it.kind = "text"; it.text = i.text; it.cw = i.contentWidth; it.ch = i.contentHeight; it.cut = i.truncated
            if (i.horizontalAlignment === Text.AlignHCenter) it.x += (i.width - i.contentWidth) / 2
        }
        else if (i.pressed !== undefined && i.containsMouse !== undefined) { it.kind = "mouse"; it.on = i.enabled }
        else if (i.radius !== undefined && i.border !== undefined) it.kind = "rect"
        else if (i.chosen !== undefined && i.ready !== undefined) { it.kind = "tap"; it.chosen = i.chosen; it.ready = i.ready; it.main = i.main }
        out.push(it)
        if (it.kind === "tap" || it.name === "gear" || it.name === "round") of = out.length - 1
        var c = i.children
        for (var k = 0; k < c.length; k++) walk(c[k], of, out)
    }
    onAskChanged: { var out = []; walk(root, -1, out); answer = JSON.stringify(out) }
}
"""

# the app's place, as the unit gives it: x, y, w, h, where the unit's own strip ends, state
PLACES = {"tile": (10, 320, 748, 576, 499, 3), "low tile": (10, 499, 748, 397, 499, 3), "low tile 390": (10, 506, 748, 390, 506, 3),
          "low tile, strip": (10, 320, 748, 397, 499, 3), "tile, no strip": (10, 320, 748, 576, 320, 3), "full": (10, 56, 748, 856, 56, 4),
          "closed": (10, 320, 748, 179, 320, 2)}
START = dict(car=2, size=2, live=2, pictureHeight=856, lent=0, dim=5, dimRate=30, dimChip=0, route=0, show=1, page=0, now=1, bad=0, lineState=0, laps=0, button=1,
             came=0, drawn=0, delay=0, opened=False, setting=False)


class Page:
    def __init__(self):
        self.qt = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
        fonts = os.environ.get("APEX_FONTS")
        for f in sorted(os.listdir(fonts)) if fonts else []:
            if f.lower().endswith(".ttf"): QFontDatabase.addApplicationFont(os.path.join(fonts, f))
        self.warnings, self.sent = [], []
        qInstallMessageHandler(lambda kind, where, text: self.warnings.append(text))
        self.view = QQuickView()
        self.view.setColor(QColor("#ff00ff"))              # what the page leaves free shows in this colour
        self.view.setSource(QUrl.fromLocalFile(os.path.join(HERE, "qml", "main.qml")))
        self.root = self.view.rootObject()
        if self.root is None: raise SystemExit("\n".join(e.toString() for e in self.view.errors()))
        self.part = QQmlComponent(self.view.engine())
        self.part.setData(EYES, QUrl())
        self.eyes = self.part.create()
        if self.eyes is None: raise SystemExit("\n".join(e.toString() for e in self.part.errors()))
        self.eyes.setProperty("root", self.root)
        self.root.command.connect(lambda what, value: self.sent.append((what, value)))
        self.root.fullScreenAsked.connect(lambda: self.sent.append("full"))
        self.view.resize(768, 1024)
        self.view.show()
        self.asked, self.where = 0, None
        self.tell(appVersion="0.1.0-beta", **START)

    def wait(self, ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        (loop.exec if hasattr(loop, "exec") else loop.exec_)()

    def tell(self, **values):
        for k, v in values.items(): self.root.setProperty(k, v)

    def place(self, name):
        """in the program's order: the state comes last"""
        x, y, w, h, free, state = PLACES[name]
        self.where = name
        self.tell(safeX=x, safeY=y, safeWidth=w, safeHeight=h, freeY=free)
        self.tell(layoutState=state)
        self.wait(40)                                          # where the state is the same as before, the page waits a moment for all of the place

    def see(self):
        self.asked += 1
        self.eyes.setProperty("ask", self.asked)
        return json.loads(self.eyes.property("answer"))

    def texts(self): return [i["text"] for i in self.see() if i["kind"] == "text" and i["text"]]
    def find(self, name): return next((i for i in self.see() if i["name"] == name), None)

    def press(self, x, y):
        QTest.mouseClick(self.view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(x), int(y)))
        self.wait(5)

    def tap(self, name):
        i = self.find(name)
        if i is None: self.sent.append("no " + name); return
        self.press(i["x"] + i["w"] / 2, i["y"] + i["h"] / 2)

    def took(self):
        got, self.sent[:] = list(self.sent), []
        return got

    def rows(self):
        """how much of our place CarPlay's picture gets, from what the page last said (12)"""
        n = self.root.property("told")
        return self.root.property("safeHeight") if n <= 0 else n

    def wrong(self):
        """What must hold for every screen: [] or what is wrong."""
        found, all_ = [], self.see()
        x, y, w, h, free, state = PLACES[self.where]
        if state == 2: return ["something is seen in the closed tile"] if [i for i in all_ if i["kind"] in ("text", "rect", "mouse")] else []
        picture = self.root.property("live") == 2
        whole = picture and self.root.property("told") == 0
        top = y + (self.rows() if picture else 0)
        box = lambda i: (i["x"], i["y"], i["x"] + (i["cw"] if i["kind"] == "text" else i["w"]), i["y"] + (i["ch"] if i["kind"] == "text" else i["h"]))
        inside = lambda a, b: a[0] >= b[0] - .6 and a[1] >= b[1] - .6 and a[2] <= b[2] + .6 and a[3] <= b[3] + .6
        apart = lambda a, b: a[2] <= b[0] + .6 or b[2] <= a[0] + .6 or a[3] <= b[1] + .6 or b[3] <= a[1] + .6
        round_ = next((n for n, i in enumerate(all_) if i["name"] == "round"), -2)
        seen = [i for i in all_ if i["kind"] != "item" and i["name"] not in ("ground", "touch") and i["of"] != round_]
        if (round_ >= 0) != (picture and state == 4 and self.root.property("button") == 1): found.append("the round button")
        if whole:
            if seen: found.append("under the whole picture: %s" % [i.get("text") or i["name"] or i["kind"] for i in seen][:5])
            if any(i["name"] == "ground" for i in all_) != (self.root.property("pictureHeight") < h): found.append("the ground under the whole picture")
            return found
        texts, taps = [i for i in seen if i["kind"] == "text" and i["text"]], [(n, i) for n, i in enumerate(all_) if i["kind"] == "tap" or i["name"] == "gear"]
        for i in seen:
            if not inside(box(i), (x, top, x + w, y + h)): found.append("outside its place: %s" % (i.get("text") or i["kind"]))
        for i in texts:
            if i["cut"]: found.append("cut: " + i["text"])
            if i["of"] >= 0 and not inside(box(i), box(all_[i["of"]])): found.append("wider than its button: " + i["text"])
            if i["of"] < 0 and not (i["x"] >= x + 24 - .6 and i["x"] + i["cw"] <= x + w - 24 + .6): found.append("in the margin: " + i["text"])
            for n, t in taps:
                if i["of"] != n and not apart(box(i), box(t)): found.append("'%s' touches the button %s" % (i["text"], t["name"]))
        for n, i in enumerate(texts):
            for j in texts[n + 1:]:
                if not apart(box(i), box(j)): found.append("'%s' lies on '%s'" % (i["text"], j["text"]))
        for n, (_, i) in enumerate(taps):
            if min(i["w"], i["h"]) < 72: found.append("%s is %d x %d" % (i["name"], i["w"], i["h"]))
            if i["y"] < max(y, free): found.append("%s is where the unit takes the touches" % i["name"])
            for _, j in taps[n + 1:]:
                if not apart(box(i), box(j)): found.append("%s lies on %s" % (i["name"], j["name"]))
        for i in seen:
            if i["kind"] == "mouse" and i["of"] < 0: found.append("a place that takes touches without being a button")
        if not texts: found.append("no words at all")
        return found


failed, count = [], 0


def check(what, ok, seen=""):
    global count
    count += 1
    if not ok: failed.append(what); print("FAILED " + what + ("" if seen == "" else "   <- " + str(seen)[:600]))


def broken(*what):                                             # else Qt keeps the program alive after an error
    traceback.print_exception(*what); sys.stdout.flush(); os._exit(1)


def main():
    sys.excepthook = broken
    found = lint51.lint()
    check("nothing in qml/ that the unit's Qt 5.1 lacks", not found, found)
    p, began = Page(), time.time()

    def did(what, *expected):
        p.wait(5)
        got = p.took()
        check(what, got == list(expected), "%s instead of %s" % (got, list(expected)))

    def says(words): check("%s: it says '%s'" % (p.where, words), any(words in t.replace("\n", " ") for t in p.texts()), p.texts())

    def fine(**now):
        p.tell(**now)
        bad = p.wrong()
        check("%s %s" % (p.where, now), not bad, bad[:4])

    # ---- the rules between the page and the program
    p.tell(**dict(START, car=0, live=0, pictureHeight=0)); did("nothing is asked for before there is a place")
    p.place("tile"); did("the tile opens: the picture's rows first, then CarPlay", (12, 179), (2, 1)); says("Looking for the car's CarPlay")
    p.tell(car=1); says("Connect the iPhone"); did("no iPhone: nothing to ask")
    p.tell(car=2); did("an iPhone comes: once more", (2, 1)); p.tell(live=1); says("Opening CarPlay"); p.tell(live=2, pictureHeight=179)
    did("the picture comes: nothing more to say")
    p.press(400, 420); did("a tap on the picture in the tile leads to full view, and is no press on CarPlay", "full")
    p.tap("wider"); did("so does the button below the unit's strip", "full")
    p.place("full"); did("full view: all of the place is CarPlay's", (12, 0)); p.tell(pictureHeight=856); p.press(400, 700); did("there a finger on the picture is told", (3, 1))
    p.press(400, 100); p.press(90, 420); p.press(44, 350); did("wherever it comes down", (3, 1), (3, 1), (3, 1))
    p.tap("round"); did("the round button opens the chooser and is no press on CarPlay", (12, 436)); says("Behind the wheel")
    p.press(400, 200); did("a tap on the picture above it closes it", (12, 0))
    p.press(15, 385); did("the whole 72 x 76 of the round button counts", (12, 436)); p.tap("close"); did("Close closes it", (12, 0))
    p.tap("round"); p.tap("round"); did("the round button closes it too", (12, 436), (12, 0)); p.press(400, 700); did("and CarPlay has the finger again", (3, 1))
    p.tap("round"); p.tap("gear"); says("Settings"); p.tap("back"); says("Behind the wheel"); p.tap("gear"); did("the settings leave the picture as it is", (12, 436))
    p.press(400, 200); did("a tap on the picture closes them", (12, 0)); p.tap("round"); check("the chooser comes first again", p.find("gear") is not None); p.took()
    p.place("tile"); did("back on the home screen", (12, 179)); p.place("full"); did("full view starts with CarPlay alone", (12, 0))
    p.place("low tile"); did("a tile without room for a picture: a single row of it", (12, 1)); p.place("closed"); did("the tile closes: no more CarPlay", (2, 0))
    p.place("tile"); did("it opens: the rows are told anew, as the program forgot them", (12, 179), (2, 1))
    p.tell(safeX=8, safeWidth=750); p.wait(40); did("each new place, also where the rows are the same", (12, 179)); p.place("tile"); p.took()
    p.tell(safeY=499, safeHeight=397); p.wait(40); did("only the place changes: once, when all of it is there", (12, 1)); p.place("tile"); did("and back", (12, 179))
    p.tell(car=1, live=0); p.tell(car=2); did("unplugged and plugged in again", (2, 1)); p.place("closed"); p.tell(car=1); p.tell(car=2); did("not while the tile is closed", (2, 0))

    # ---- the choices, in the tile and in full view
    for where in ("tile", "low tile", "full"):
        p.tell(**START); p.place(where)
        if where == "full": p.tap("round")
        p.took()
        for show in (1, 2, 4, 0): p.tap("show%d" % show); did("%s: choice %d" % (where, show), (6, show))
        p.tell(dim=0)
        for show in (1, 2, 4): p.tap("show%d" % show); did("%s: choice %d turns the iPhone's map on first" % (where, show), (4, 30), (6, show))
        p.tap("show0"); did("the car's own needs no map", (6, 0))
        for page in range(5): p.tap("page%d" % page); did("%s: page %d" % (where, page), (7, page), (6, 3))
        for show in (1, 2, 4, 0, 3):
            for page in range(5):
                p.tell(show=show, page=page)
                chosen = [i["name"] for i in p.see() if i["kind"] == "tap" and i["chosen"]]
                check("%s: one is chosen, %d %d" % (where, show, page), chosen == ["page%d" % page if show == 3 else "show%d" % show], chosen)
                check("the start line is there for Track alone", (p.find("line") is not None) == (show == 3 and page == 1))
        p.tell(show=3, page=1, now=2, lineState=0, laps=0); says("Behind the wheel"); says("Now: Track"); says("No start line yet"); says("0 laps")
        p.tap("line"); did("%s: the start line" % where, (8, 1)); p.tap("clear"); did("no laps to clear")
        p.tell(lineState=1, laps=1); says("1 lap"); says("Start line set"); p.tap("clear"); did("%s: clear the laps" % where, (9, 1)); p.tap("line"); did("set anew", (8, 1))
        p.tell(lineState=2); says("Waiting for a position"); p.tap("line"); did("no line without a position")
        p.tell(show=2, dim=2, now=0); says("Unplug the iPhone and plug it in again"); says("the car's own")
        # the settings
        p.tell(show=1, dim=5); p.tap("gear"); did("%s: the settings" % where); says("Settings"); says("0.1.0-beta"); says("Not affiliated with Volvo or Apple")
        for name, sent in (("button0", (10, 0)), ("button1", (10, 1)), ("rate0", (4, 0)), ("rate30", (4, 30)), ("rate60", (4, 60)), ("chip0", (5, 0)), ("chip1", (5, 1))):
            p.tap(name); did("%s: %s" % (where, name), sent)
        for now, want in ((dict(button=1, dim=5, dimRate=60, dimChip=0), ["button1", "rate60", "chip0"]), (dict(button=0, dim=0, dimRate=30, dimChip=1), ["button0", "rate0", "chip1"]),
                          (dict(button=1, dim=-1, dimRate=30, dimChip=1), ["button1", "rate30", "chip1"])):
            p.tell(**now)
            chosen = sorted(i["name"] for i in p.see() if i["kind"] == "tap" and i["chosen"])
            check("%s: what is set is marked %s" % (where, now), chosen == sorted(want), chosen)
        p.tell(came=60, drawn=58, delay=41); says("60 came, 58 drawn a second, 41 ms"); check("large already: nothing to ask", p.find("large") is None)
        p.tell(size=0); p.tap("large"); did("%s: ask for the large size" % where, (1, 1)); p.tap("back"); says("Behind the wheel")

    # ---- no picture: try again where that helps, and only there
    for where in ("tile", "low tile", "full"):
        p.tell(**START); p.place(where); p.took()
        for live in (-4, -3, -2, -1, 0):
            for size in (0, 1, 2, 3):
                p.tell(live=live, size=size); says("CarPlay did not come" if live else "CarPlay is closed"); p.tap("again")
                did("%s: again, live %d size %d" % (where, live, size), *(((1, 1), (2, 1)) if size == 0 else ((2, 1),)))
        for now in (dict(live=1), dict(live=0, lent=1), dict(live=0, lent=2), dict(car=1), dict(car=0), dict(car=-1), dict(car=-2), dict(car=-3)):
            p.tell(**dict(dict(live=0, lent=0, car=2), **now)); p.took()
            check("%s: nothing to try again %s" % (where, now), p.find("again") is None)
            check("%s: the choices are there all the same %s" % (where, now), p.find("show1") is not None and p.find("gear") is not None)
            if where != "full": p.tap("wider"); did("full view can be had", "full")
            p.press(400, 340); check("a press where CarPlay is not is not told", not [c for c in p.took() if c != "full"])
    p.tell(**START); p.tell(live=0); p.place("tile"); p.place("full"); p.took()
    p.tap("gear"); p.tell(live=2); did("CarPlay comes while the settings are open: they stay", (12, 436)); says("Settings"); p.tap("back"); says("Behind the wheel"); p.tap("close")
    did("until they are closed", (12, 0)); p.tell(live=0); p.tell(live=2); did("else it comes whole"); check("alone", not p.texts(), p.texts())
    p.place("low tile, strip"); says("The choices are in full view"); p.took(); p.tap("wider"); did("much too low: full view can still be had", "full")

    # ---- every state, everywhere: nothing cut, nothing over another, every button large enough and where the app gets the touches
    for where in PLACES:
        p.tell(**START); p.place(where)
        for car in (-3, -2, -1, 0, 1):
            for size in (0, 2): fine(car=car, live=0, size=size)
        for live in range(-4, 3):
            for size in range(4):
                for lent in range(3): fine(car=2, live=live, size=size, lent=lent, pictureHeight=480 if size == 0 else 856)
        for button in (0, 1): fine(live=2, button=button, pictureHeight=856, size=2, lent=0)
    for where, state in (("tile", {}), ("low tile", {}), ("low tile 390", {}), ("tile, no strip", {}), ("full", dict(opened=True)), ("full", dict(live=0)), ("low tile", dict(live=-4)), ("tile", dict(live=-4))):
        p.tell(**START); p.place(where); p.tell(**state)
        for dim in range(-5, 6):
            for now in range(-1, 4):
                for show in (0, 1, 2, 4): fine(show=show, dim=dim, now=now, route=(dim + 5) - (dim + 5) // 3 * 3)
        for page in range(5):
            for now in range(-1, 4): fine(show=3, page=page, now=now)
            fine(show=1, page=page, now=2, dim=5, route=1)
        fine(show=0, bad=1); p.tell(bad=0)
        for line in range(3):
            for laps in (0, 1, 12, 128): fine(show=3, page=1, now=2, lineState=line, laps=laps)
        p.tell(setting=True)
        for size in range(4):
            for chip in (0, 1):
                for numbers in ((0, 0, 0), (60, 58, 41), (60, 0, 0), (60, 60, 1288)): fine(size=size, dimChip=chip, came=numbers[0], drawn=numbers[1], delay=numbers[2])
        for dim in (0, 5): fine(dim=dim, dimRate=60, button=dim // 5)

    # ---- in points of colour, which only Qt 6 gives here: under a whole picture the page draws the round button and nothing else
    if qVersion().startswith("6"):
        p.tell(**START); p.place("full"); p.wait(60)
        def drawn():
            shot = p.view.grabWindow().toImage() if hasattr(p.view.grabWindow(), "toImage") else p.view.grabWindow()
            return [(x, y) for y in range(0, 1024, 2) for x in range(0, 768, 2) if shot.pixelColor(x, y) != QColor("#ff00ff")]
        spots = drawn()
        check("only the round button is drawn", spots and all((x + .5 - 44) ** 2 + (y + .5 - 420) ** 2 <= 32 ** 2 for x, y in spots), spots[:5])
        hole = [(x, y) for y in range(390, 451, 2) for x in range(14, 75, 2) if (x - 44) ** 2 + (y - 420) ** 2 <= 30 ** 2]
        check("and it fills the place that is left out of the picture", set(hole) <= set(spots), sorted(set(hole) - set(spots))[:5])
        p.tell(button=0); p.wait(60); check("without it nothing at all", not drawn())

    check("the page complains of nothing", not p.warnings, p.warnings[:5])
    print("%s: %d checks, %d failed, Qt %s, %s, %.0f s" % (os.path.basename(__file__), count, len(failed), qVersion(),
                                                            "the unit's typeface" if os.environ.get("APEX_FONTS") else "the PC's typeface", time.time() - began))
    sys.stdout.flush()
    os._exit(1 if failed else 0)                               # PySide2 may fall over its own feet on the way out


if __name__ == "__main__": main()
