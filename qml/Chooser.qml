// SPDX-License-Identifier: GPL-2.0-only
// What is behind the wheel, and the choice of it. The same on the home screen and over CarPlay in full view. Five columns: maps and the car's
// own above, our pages below, and the settings in the tenth place.
import QtQuick 2.0
import "Look.js" as Look
import "Say.js" as Say

Item {
    id: chooser
    property Item app                             // main.qml: what the program has set, and command()
    property bool small: height < 384             // too low for the choices: they are in full view then
    property int edge: 24
    property int gap: 10
    property int col: Math.floor((width - 2 * edge - 4 * gap) / 5)
    property int above: height > 405 ? 10 : 6
    property int cell: Math.min(96, Math.floor((height - 2 * above - 72 - 76 - 3 * gap) / 2))
    property int between: Math.floor((height - 2 * above - 72 - 76 - 2 * cell - gap) / 2)
    property bool track: app.show === 3 && app.page === 1
    property var choice: Say.choice(app.show, app.page, app.now, app.dim, app.route, app.bad)
    property bool brief: app.tile && !app.showing && app.pictureRoom === 0        // no room above: how CarPlay stands is told here
    property bool retry: app.tile && !app.showing && app.waits.act !== ""

    function spot(n) { return edge + n * (col + gap) }
    function wide(n) { return n * col + (n - 1) * gap }
    function choose(show) {
        if (Say.needsMap(show) && app.dim === 0) app.command(4, 30)
        app.command(6, show)
    }

    Rectangle { visible: app.pictureRoom > 0; width: parent.width; height: 1; color: Look.LINE }

    // ---- the title, and the way to CarPlay in its full size
    Item {
        id: title
        x: chooser.edge; y: chooser.above
        width: chooser.width - 2 * chooser.edge - chooser.gap - (chooser.retry ? chooser.wide(2) : side.visible ? chooser.col : 0); height: 72
        Column {
            width: parent.width
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Words { width: parent.width; level: "heading"; text: app.setting ? "Settings \u00b7 " + Say.NAME + " " + app.appVersion : "Behind the wheel" }
            Words {
                objectName: "now"
                width: parent.width; level: "fine"
                text: app.setting ? "Not affiliated with Volvo or Apple"
                    : chooser.brief ? app.waits.brief : Say.there(app.now, app.page)
            }
        }
    }
    Tap {
        id: side
        objectName: app.setting ? "back" : app.tile ? "wider" : "close"
        visible: app.setting || (app.tile ? !chooser.retry : app.showing && app.opened)
        x: chooser.spot(4); y: chooser.above; width: chooser.col
        text: app.setting ? "Back" : app.tile ? "Full view" : "Close"
        onClicked: if (app.setting) app.setting = false; else if (app.tile) app.fullScreenAsked(); else app.opened = false
    }
    Tap {
        objectName: "again"
        visible: chooser.retry && !app.setting
        main: true
        x: chooser.spot(3); y: chooser.above; width: chooser.wide(2)
        text: app.waits.act
        onClicked: app.again()
    }

    // ---- the choices
    Item {
        visible: !chooser.small && !app.setting
        width: parent.width; height: parent.height
        Repeater {
            model: ["Auto", "iPhone's\nmap", "Map +\nnumbers", "Car's\nown"]
            Tap {
                property int show: index === 0 ? 1 : index === 1 ? 2 : index === 2 ? 4 : 0
                objectName: "show" + show
                x: chooser.spot(index); y: title.y + 72 + chooser.between
                width: chooser.col; height: chooser.cell
                text: modelData
                chosen: app.show === show
                onClicked: chooser.choose(show)
            }
        }
        Item {
            id: gear
            objectName: "gear"
            x: chooser.spot(4); y: title.y + 72 + chooser.between
            width: chooser.col; height: chooser.cell
            Rectangle { anchors.fill: parent; radius: 2; visible: gearFinger.pressed; color: Look.PRESSED }
            GearMark { anchors.centerIn: parent; ink: Look.GREY }
            MouseArea { id: gearFinger; anchors.fill: parent; onClicked: app.setting = true }
        }
        Repeater {
            model: Say.PAGES
            Tap {
                objectName: "page" + index
                x: chooser.spot(index); y: gear.y + chooser.cell + chooser.gap
                width: chooser.col; height: chooser.cell
                text: modelData
                chosen: app.show === 3 && app.page === index
                onClicked: { app.command(7, index); app.command(6, 3) }
            }
        }

        // ---- under them: what the choice needs, or the start line of the Track page
        Item {
            id: foot
            y: gear.y + 2 * chooser.cell + chooser.gap + chooser.between
            width: parent.width; height: 76
            Words {
                objectName: "need"
                visible: !chooser.track || app.now < 0
                x: chooser.edge; width: chooser.width - 2 * chooser.edge
                anchors.verticalCenter: parent.verticalCenter
                wraps: true; maximumLineCount: 2
                font.pixelSize: 24
                color: chooser.choice.todo ? Look.WHITE : Look.GREY
                text: chooser.choice.text
            }
            Item {
                visible: chooser.track && app.now >= 0
                width: parent.width; height: parent.height
                Tap {
                    objectName: "line"
                    main: true
                    ready: app.lineState !== 2
                    x: chooser.spot(0); width: chooser.wide(2); height: 76
                    text: "Set start line here"
                    onClicked: app.command(8, 1)
                }
                Tap {
                    objectName: "clear"
                    ready: app.laps > 0
                    x: chooser.spot(2); width: chooser.col; height: 76
                    text: "Clear laps"
                    onClicked: app.command(9, 1)
                }
                Words { objectName: "laps"; x: chooser.spot(3) + 6; y: 38 - height; width: chooser.wide(2) - 6; level: "cell"; text: Say.laps(app.laps) }
                Words { objectName: "lineSays"; x: chooser.spot(3) + 6; y: 40; width: chooser.wide(2) - 6; level: "fine"; text: Say.line(app.lineState) }
            }
        }
    }

    // ---- too low for the choices
    Words {
        visible: chooser.small && chooser.height >= 118 && !app.setting
        x: chooser.edge; width: chooser.width - 2 * chooser.edge
        y: title.y + 72 + 4
        level: "fine"; wraps: true; maximumLineCount: 1
        text: "The choices are in full view."
    }

    Settings {
        app: chooser.app
        visible: app.setting && !chooser.small
        anchors.fill: parent
        edge: chooser.edge; gap: chooser.gap; col: chooser.col; above: chooser.above
    }
}
