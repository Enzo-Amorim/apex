// SPDX-License-Identifier: MIT
// Something to press with a fingertip, in a car: 72 px high at the least. The page gives it its place and size.
//
//     Tap { text: "Clear laps"; onClicked: ... }    a dark field with a thin grey edge
//     Tap { ...; chosen: true }                     orange edge: this is what was chosen
//     Tap { ...; main: true }                       orange edge: the one main action
//     Tap { ...; ready: false }                     grey, and deaf to the finger
import QtQuick 2.0
import "Look.js" as Look

Item {
    id: tap
    property string text: ""
    property bool chosen: false
    property bool main: false
    property bool ready: true
    signal clicked()

    width: 132; height: 72

    Rectangle {
        anchors.fill: parent
        radius: 2
        color: finger.pressed ? Look.PRESSED : Look.PANEL
        border.width: 2
        border.color: tap.ready && (tap.chosen || tap.main) ? Look.MARK : tap.ready ? Look.EDGE : Look.LINE
    }
    Words {
        anchors.centerIn: parent
        width: parent.width - 12
        level: "cell"
        horizontalAlignment: Text.AlignHCenter
        text: tap.text
        color: tap.ready ? Look.WHITE : Look.OFF
    }
    MouseArea { id: finger; anchors.fill: parent; enabled: tap.ready; onClicked: tap.clicked() }
}
