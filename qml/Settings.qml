// SPDX-License-Identifier: GPL-2.0-only
// The settings, in the chooser's place and on its five columns: the round button, the iPhone's map, its decoder, and how CarPlay runs. The title
// row belongs to the chooser.
import QtQuick 2.0
import "Look.js" as Look
import "Say.js" as Say

Item {
    id: settings
    property Item app
    property int edge: 0
    property int gap: 0
    property int col: 0
    property int above: 0
    property int step: 72 + Math.min(12, Math.floor((height - 2 * above - 5 * 72) / 4))
    property bool small: app.size === 0 || app.size === 3

    function spot(n) { return edge + n * (col + gap) }
    function wide(n) { return n * col + (n - 1) * gap }

    Repeater {
        model: ["Round button", "iPhone's map", "Map decoder"]
        Column {
            x: settings.edge; y: settings.above + (index + 1) * settings.step + 36 - height / 2
            width: settings.wide(index === 1 ? 2 : 3)
            Words { width: parent.width; text: modelData }
            Words { width: parent.width; level: "fine"; text: index === 0 ? "Over CarPlay in full view" : index === 1 ? "Pictures a second" : "From the next connection on" }
        }
    }

    Tap {
        objectName: "button1"
        x: settings.spot(3); y: settings.above + settings.step; width: settings.col
        text: "On"; chosen: app.button === 1; onClicked: app.command(10, 1)
    }
    Tap {
        objectName: "button0"
        x: settings.spot(4); y: settings.above + settings.step; width: settings.col
        text: "Off"; chosen: app.button !== 1; onClicked: app.command(10, 0)
    }
    Repeater {
        model: [0, 30, 60]
        Tap {
            objectName: "rate" + modelData
            x: settings.spot(2 + index); y: settings.above + 2 * settings.step; width: settings.col
            text: modelData === 0 ? "Off" : "" + modelData
            chosen: (app.dim === 0 ? 0 : app.dimRate) === modelData
            onClicked: app.command(4, modelData)
        }
    }
    Tap {
        objectName: "chip0"
        x: settings.spot(3); y: settings.above + 3 * settings.step; width: settings.col
        text: "Processor"; chosen: app.dimChip === 0; onClicked: app.command(5, 0)
    }
    Tap {
        objectName: "chip1"
        x: settings.spot(4); y: settings.above + 3 * settings.step; width: settings.col
        text: "Video chip"; chosen: app.dimChip !== 0; onClicked: app.command(5, 1)
    }

    Column {
        x: settings.edge; y: settings.above + 4 * settings.step + 36 - height / 2
        width: settings.wide(settings.small ? 3 : 5)
        Words { objectName: "size"; width: parent.width; level: "fine"; text: Say.size(app.size) }
        Words { objectName: "measured"; width: parent.width; level: "fine"; text: Say.measured(app.came, app.drawn, app.delay) }
    }
    Tap {
        objectName: "large"
        visible: settings.small
        x: settings.spot(3); y: settings.above + 4 * settings.step; width: settings.wide(2)
        text: "Ask for large"; onClicked: app.command(1, 1)
    }
}
