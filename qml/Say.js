// SPDX-License-Identifier: GPL-2.0-only
// Say.js - every state in words: numbers in, plain sentences out. Nothing here knows the page.
.pragma library

var NAME = "Apex"
var PAGES = ["Sport", "Track", "Range", "Trip", "Compass"]

// While there is no picture of CarPlay. head: how things stand; help: what to do or what happens; brief: the same in one short line;
// act: the words of the button that tries again, "" where that would not help.
function waiting(car, live, size, lent) {
    function say(head, help, brief, act) { return { head: head, help: help, brief: brief, act: act || "" } }
    if (car === -3) return say("Another CarPlay app is running.", "Close the other one, then this one goes on by itself.", "Another CarPlay app is running")
    if (car === -2) return say("This car has another CarPlay program.", "It is not the one that " + NAME + " knows, so nothing was changed.", "This car has another CarPlay program")
    if (car === -1) return say("The car's CarPlay is out of reach.", "If it stays so: park, and hold the home button for 20 seconds.", "The car's CarPlay is out of reach")
    if (car === 0) return say("Looking for the car's CarPlay.", "After a start of the car this can take a minute.", "Looking for the car's CarPlay")
    if (car === 1) return say("Connect the iPhone.", "With its cable, to the car's USB port.", "Connect the iPhone for CarPlay")
    if (lent === 1) return say("The camera or a call has the screen.", "CarPlay comes back by itself.", "The camera or a call is on")
    if (lent > 1) return say("CarPlay is coming back.", "One moment.", "CarPlay is coming back")
    if (live === 1) return say("Opening CarPlay.", "One moment.", "Opening CarPlay")
    if (live < 0) return say("CarPlay did not come.",
        (live === -4 ? "The picture could not be decoded" : live === -3 ? "The iPhone sent no picture" : live === -2 ? "The iPhone did not answer" : "Its pictures were not found")
        + " (" + live + "). Try again, or unplug the iPhone and plug it in again.", "CarPlay did not come (" + live + ")", "Try again")
    return say("CarPlay is closed.", size === 0 ? "Opening it asks for the large picture again, too." : "The iPhone gave the screen back.", "CarPlay is closed", "Open CarPlay")
}

// what is behind the wheel at this moment
function there(now, page) {
    if (now < 0) return "Now: nothing of ours can be drawn"
    if (now === 1) return "Now: the iPhone's map"
    if (now === 2) return "Now: " + PAGES[page]
    if (now === 3) return "Now: the iPhone's map with our numbers"
    return "Now: the car's own"
}

function needsMap(show) { return show === 1 || show === 2 || show === 4 }

// What the choice needs, or what it is. todo: there is something to do about it, or something is wrong.
function choice(show, page, now, dim, route, bad) {
    function say(text, todo) { return { text: text, todo: todo === true } }
    if (show === 0 && bad === 1) return say("The last start ended soon after our page came up there, so it was left out. Parked, choose it again.", true)
    if (show === 0) return say("The car's own picture. Nothing of ours is drawn.")
    if (now < 0) return say("Look in the car's settings: Driver Display Information has to be on Show map.", true)
    if (show === 3) return say(page === 0 ? "Grip, acceleration and braking, and the clock for 0 to 100." : page === 1 ? "" : page === 2 ? "The distance to empty, and your speed of the last minutes."
        : page === 3 ? "Distance, time and average speed since you set off." : "The direction you drive in.")
    if (dim === -5) return say("The iPhone's map was too much for the car. It comes back when you plug the iPhone in again.", true)
    if (dim === -4) return say("The iPhone's map could not be decoded. Try the other decoder in the settings.", true)
    if (dim === -3) return say("This car has another CarPlay program, so the iPhone's map cannot be had.", true)
    if (dim === -2) return say("The car's CarPlay is out of reach, so there is no iPhone's map now.", true)
    if (dim === -1) return say("The iPhone's map was turned off after bad starts. Choose 30 in the settings to try again.", true)
    if (dim === 0) return say("The iPhone's map is off. Tap your choice again to turn it on.", true)
    if (dim === 1) return say("Connect the iPhone for its map.", true)
    if (dim === 2) return say("Unplug the iPhone and plug it in again.", true)
    if (dim === 3) return say("Asking the iPhone for its map.")
    if (dim === 4) return say("This iPhone sends no map.", true)
    if (show === 2) return say("The map that the iPhone sends for this place.")
    if (show === 4) return say("The iPhone's map, with speed and grip over it.")
    return say("A map while a route is guided, else " + PAGES[page] + ". " + (route === 1 ? "The iPhone guides now." : route === 2 ? "The car guides now." : "Nobody guides now."))
}

// the start line of the Track page
function line(lineState) { return lineState === 2 ? "Waiting for a position" : lineState === 1 ? "Start line set" : "No start line yet" }
function laps(n) { return n === 1 ? "1 lap" : n + " laps" }

function size(size) {
    return size === 2 ? "CarPlay is large." : size === 1 ? "CarPlay is large after you plug in again." : size === 3 ? "Next time CarPlay has the car's size." : "CarPlay has the car's own size."
}
function measured(came, drawn, delay) {
    function n(v) { return v > 0 ? "" + v : "-" }
    if (came <= 0 && drawn <= 0 && delay <= 0) return "Its pictures are not measured yet."
    return n(came) + " came, " + n(drawn) + " drawn a second, " + n(delay) + " ms"
}
