// SPDX-License-Identifier: GPL-2.0-only
// Apex - the page on the centre screen: CarPlay wherever the app is, the choice of what is behind the wheel, and how things stand while there is no
// CarPlay. After the example page of CarPlay Core (GPL 2).
//
// The window covers all 768 x 1024 pixels, see-through. app/ sets the properties below, and the core draws CarPlay's picture over this page. So what
// lies under the picture is not drawn here at all: it would only cost time.
import QtQuick 2.0
import "Look.js" as Look
import "Say.js" as Say

Item {
    id: plane
    width: 768; height: 1024

    // ---- set by the program
    property int safeX: 0                         // the app's place on the screen
    property int safeY: 0
    property int safeWidth: 0
    property int safeHeight: 0
    property int freeY: 0                         // on the home screen the unit takes the touches above this
    property int layoutState: 0                   // 2: closed on the home screen, 3: open there, 4: full view. Set last
    property int car: 0                           // carplay_link in core/carplay_core.h
    property int size: 0                          // carplay_size
    property int live: 0                          // carplay_live
    property int pictureHeight: 0                 // of the iPhone's picture while it is on the screen
    property int lent: 0                          // carplay_lent
    property int dim: 0                           // dim_state
    property int dimRate: 0
    property int dimChip: 0
    property int route: 0                         // carplay_route
    property int show: 0                          // chosen for the driver display: 0 the car's own, 1 Auto, 2 the iPhone's map, 3 our page, 4 map and numbers
    property int page: 0                          // 0 Sport, 1 Track, 2 Range, 3 Trip, 4 Compass
    property int now: 0                           // what is on it: -1 cannot be drawn, 0 the car's own, 1 the iPhone's map, 2 our page, 3 both
    property int bad: 0                           // 1: the last start ended soon after our page came up there, so the car's own was chosen for now
    property int lineState: 0                     // 0 no start line, 1 set, 2 no position yet
    property int laps: 0
    property int button: 1                        // the round button over CarPlay
    property int came: 0                          // pictures a second from the iPhone, drawn, and ms from the one to the other; 0: not measured yet
    property int drawn: 0
    property int delay: 0
    property string appVersion: ""

    // ---- heard by the program
    signal fullScreenAsked()
    // 1 ask for the large size again   2 CarPlay on the screen 1/0   3 a press on CarPlay   4 the iPhone's map: 0, 30, 60   5 its decoder: 0 processor, 1 chip
    // 6 show   7 page   8 start line here   9 clear the laps   10 the round button 1/0   12 rows that CarPlay's picture gets at the top of our place, 0: all
    signal command(int what, int value)

    // ---- how the page stands
    property bool tile: layoutState === 3
    property bool full: layoutState === 4
    property bool shown: (tile || full) && safeWidth > 0
    property bool showing: shown && live === 2
    property bool opened: false                   // the chooser, by the round button
    property bool setting: false                  // the settings, in the chooser's place
    property bool whole: full && showing && !opened && !setting
    property int chooserRoom: chooserNow()
    property int pictureRoom: safeHeight - chooserRoom
    property var waits: Say.waiting(car, live, size, lent)

    // These read only what the program sets, so that they are right within onLayoutStateChanged too, before the properties above have followed.
    function usable() { return layoutState === 3 && freeY > safeY ? safeY + safeHeight - freeY : safeHeight }
    function chooserNow() {
        var room = usable()
        if (layoutState === 4 && room > 800) return 420
        var high = Math.min(room, room >= 384 ? 397 : 118)
        return safeHeight - high < 40 ? safeHeight : high          // a strip of the picture that is lower than that is no use
    }
    // 12 with 0 means all of the place, so "none of it" is a single row
    function pictureNow() { return layoutState === 4 && !opened && !setting ? 0 : Math.max(1, safeHeight - chooserNow()) }

    property int told: -1                         // what 12 said last; -1: to be said anew, as the program forgets it with each new place
    property bool wanted: false
    function tell() {
        later.stop()
        if (layoutState !== 3 && layoutState !== 4) return
        var rows = pictureNow()
        if (rows !== told) { told = rows; command(12, rows) }
    }
    function again() { if (size === 0) command(1, 1); command(2, 1) }

    onLayoutStateChanged: {
        told = -1
        opened = false; setting = false
        tell()                                    // the rows first: then CarPlay does not come over the chooser
        var want = layoutState === 3 || layoutState === 4
        if (want !== wanted) { wanted = want; command(2, want ? 1 : 0) }
    }
    onOpenedChanged: { if (!opened) setting = false; tell() }
    onSettingChanged: tell()
    onShowingChanged: if (showing && full && setting) opened = true      // CarPlay comes while the settings are open: they stay
    onSafeXChanged: later.restart()               // the place alone has changed: when all the numbers of it are there
    onSafeYChanged: later.restart()
    onSafeWidthChanged: later.restart()
    onSafeHeightChanged: later.restart()
    onFreeYChanged: later.restart()
    Timer { id: later; interval: 1; onTriggered: { plane.told = -1; plane.tell() } }
    onCarChanged: if (car === 2 && wanted) command(2, 1)      // after an iPhone was unplugged

    // ---- the ground; not under a picture that covers all of it
    Rectangle {
        objectName: "ground"
        visible: plane.shown && !(plane.whole && plane.pictureHeight >= plane.safeHeight)
        x: plane.safeX; y: plane.safeY; width: plane.safeWidth; height: plane.safeHeight
        color: Look.GROUND
    }

    // ---- where CarPlay is
    MouseArea {
        objectName: "touch"
        visible: plane.showing && (plane.whole || plane.pictureRoom > 0)
        x: plane.safeX; y: plane.safeY; width: plane.safeWidth; height: plane.whole ? plane.safeHeight : plane.pictureRoom
        onPressed: if (plane.whole) plane.command(3, 1)
        onClicked: if (plane.tile) plane.fullScreenAsked(); else plane.opened = false
    }
    Waiting {
        visible: plane.shown && !plane.showing && plane.pictureRoom > 0
        x: plane.safeX; y: plane.safeY; width: plane.safeWidth; height: plane.pictureRoom
        words: plane.waits
        tile: plane.tile
        onAgain: plane.again()
    }

    // ---- what is behind the wheel
    Chooser {
        app: plane
        visible: plane.shown && !plane.whole
        x: plane.safeX; y: plane.safeY + plane.safeHeight - height; width: plane.safeWidth; height: plane.chooserRoom
    }

    // ---- the round button, in the place that the program leaves out of the picture: x 44, y 420, radius 30
    RoundButton {
        objectName: "round"
        visible: plane.full && plane.showing && plane.button === 1
        x: 44 - 34; y: 420 - 38
        onClicked: plane.opened = !plane.opened
    }
}
