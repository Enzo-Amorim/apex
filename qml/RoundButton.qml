// SPDX-License-Identifier: GPL-2.0-only
// The small round button over CarPlay: a dial in thin lines. The program leaves a round place out of the picture for it, radius 30, around 34, 38
// of this item, which is larger for the finger's sake. It is drawn again with every picture of CarPlay, so it is few things.
import QtQuick 2.0
import "Look.js" as Look

Item {
    id: button
    signal clicked()
    width: 72; height: 76

    Item {
        x: 34 - 31; y: 38 - 31
        width: 62; height: 62                     // the edge lies half under the picture, so that nothing shines through between the two
        Rectangle { anchors.fill: parent; radius: 31; color: finger.pressed ? Look.PRESSED : Look.PANEL; border.width: 3; border.color: Look.GREY; antialiasing: true }
        Rectangle { x: 7; y: 30; width: 6; height: 2; color: Look.WHITE }
        Rectangle { x: 30; y: 7; width: 2; height: 6; color: Look.WHITE }
        Rectangle { x: 49; y: 30; width: 6; height: 2; color: Look.WHITE }
        Rectangle { x: 30; y: 13; width: 2; height: 18; color: Look.WHITE; antialiasing: true; rotation: 45; transformOrigin: Item.Bottom }
        Rectangle { x: 27; y: 27; width: 8; height: 8; radius: 4; color: Look.WHITE; antialiasing: true }
    }
    MouseArea { id: finger; anchors.fill: parent; onClicked: button.clicked() }
}
