// SPDX-License-Identifier: MIT
// A piece of text, in one of five sizes. It is shown as it is written, never read as markup. What does not fit ends in "...".
//
//     Words { text: "..." }                          26 px, light, white
//     Words { level: "title" }                       38 px, light: the one sentence of a page
//     Words { level: "heading" }                     28 px, medium: the name of a part
//     Words { level: "cell" }                        24 px, medium: the words of a button
//     Words { level: "fine" }                        22 px, light, grey: what stands under a heading
//     Words { width: 400; wraps: true }              as many lines as it needs; maximumLineCount limits them
import QtQuick 2.0
import "Look.js" as Look

Text {
    property string level: "text"
    property bool wraps: false

    color: level === "fine" ? Look.GREY : Look.WHITE
    font.family: level === "heading" || level === "cell" ? Look.MEDIUM : Look.LIGHT
    font.pixelSize: level === "title" ? 38 : level === "heading" ? 28 : level === "fine" ? 22 : level === "cell" ? 24 : 26
    textFormat: Text.PlainText
    wrapMode: wraps ? Text.Wrap : Text.NoWrap
    elide: Text.ElideRight
}
