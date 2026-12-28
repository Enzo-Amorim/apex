// SPDX-License-Identifier: GPL-2.0-only
// Where CarPlay's picture would be, while there is none: one sentence, what to do, and in full view the button that tries again.
import QtQuick 2.0
import "Look.js" as Look

Item {
    id: waiting
    property var words: null                      // Say.waiting()
    property bool tile: false                     // on the home screen: smaller, and without the button, as the unit takes the touches here
    signal again()

    Item {
        x: 24; width: parent.width - 48
        y: Math.floor((parent.height - height) / 2)
        height: help.y + help.height + (retry.visible ? 28 + retry.height : 0)
        Words {
            id: says
            objectName: "says"
            width: parent.width
            level: waiting.tile ? "heading" : "title"
            wraps: true; maximumLineCount: 2
            text: waiting.words.head
        }
        Words {
            id: help
            objectName: "help"
            y: says.height + (waiting.tile ? 6 : 12); width: parent.width
            level: waiting.tile ? "fine" : "text"
            color: Look.GREY
            wraps: true; maximumLineCount: 3
            text: waiting.words.help
        }
        Tap {
            id: retry
            objectName: "again"
            visible: !waiting.tile && waiting.words.act !== ""
            main: true
            y: help.y + help.height + 28; width: 274; height: 92
            text: waiting.words.act
            onClicked: waiting.again()
        }
    }
}
