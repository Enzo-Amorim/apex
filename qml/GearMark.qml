// SPDX-License-Identifier: GPL-2.0-only
// A gear, in thin lines: a ring with eight teeth and its hole. 36 px.
import QtQuick 2.0
import "Look.js" as Look

Item {
    id: mark
    property color ink: Look.WHITE
    width: 36; height: 36

    Repeater {
        model: 8
        Item {
            width: 36; height: 36; rotation: index * 45
            Rectangle { x: 16; y: 1; width: 4; height: 6; color: mark.ink; antialiasing: true }
        }
    }
    Rectangle { x: 6; y: 6; width: 24; height: 24; radius: 12; color: "transparent"; border.width: 2; border.color: mark.ink; antialiasing: true }
    Rectangle { x: 13; y: 13; width: 10; height: 10; radius: 5; color: "transparent"; border.width: 2; border.color: mark.ink; antialiasing: true }
}
