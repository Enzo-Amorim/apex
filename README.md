# Apex

CarPlay in full size on the centre screen of a Volvo Sensus head unit (IHU 3.2), and what you choose behind the wheel: the
iPhone's own map, a sport page, a lap timer for track days, or the map with numbers over it.

**Version 0.1.2-beta. It has not run in a car yet.** 0.1.1-beta has: the iPhone's map came with little lag, and the pages of
numbers were far too slow, which is what this version is about. Everything said below about 0.1.2 was seen on a computer only:
the real ARM program in an emulator, against stand-ins for the unit's own programs, its decoder, its display chip and an iPhone.

The *Sport* page also shows the **engine speed**, in its light bars and, high up, as a shift sign. Apex reads it out of the unit's
own memory, where one of its processors keeps the latest message about it: reading only, nothing is sent and nothing is written.
That this works was seen on one car, with a separate test app; it has not been seen in Apex in a car. It works only on a unit with
the same software build as that one, which Apex checks first; on any other there is no engine speed and the rest is as before.

## What it does

- **CarPlay** fills the app's place, by cable. The unit's own CarPlay program goes on talking with the iPhone; Apex asks it for
  a larger picture and draws what comes.
- **Behind the wheel**, chosen on the centre screen:
  - *Auto*: the iPhone's map while a route is guided, else your page. While Volvo's own navigation guides, the car's own map.
  - *iPhone's map*, or *Map + numbers*: a band with our numbers over the lower part of the map.
  - *Sport, Track, Range, Trip, Compass*: pages drawn by us.
  - *Car's own*: nothing of ours. This is how it starts.
- **Track**: the start line goes where you are when you tap *Set start line here*. Laps, best lap, the gap to the best lap, the
  most G so far.

The car's dials, warning lights and speed are drawn by another computer. Apex cannot change or cover them.

## Install

1. In [Homebrew](https://github.com/aaayd/SPAppstore), open **Repositories** and add `Enzo-Amorim/sensus-apps`.
2. Unplug the iPhone. Open **Apps**, install **Apex** and open it.
3. Plug the iPhone in by cable.

The package itself is in [packages/](packages/). It is made for the IHU 3.2 only.

## Before you use it

- Try it parked. On a public road the choice of page is made before you drive.
- The G values are worked out from speed and turn rate, or from the position. They come late, and are no measuring instrument.
- Lap times rest on about two positions a second. How exact they are in a car is not known.
- Use one app of this kind at a time: close Lysview, CarPlay Full and Dash first.
- Driver Display Information has to be on *Show map*.
- If the unit freezes: unplug the iPhone and wait two minutes. If it is still frozen, lock the car, take the key away and wait five minutes.

## What it changes in the unit

Nothing that stays. The larger picture is a change in the memory of the unit's running CarPlay program. The pictures behind the
wheel come from memory of our own, to which two registers of the display chip are pointed; the car's own map is not drawn over.
A restart undoes all of it. No firmware, no settings, and nothing starts with the car.

Until that restart the car's own CarPlay page may show wrong colours after Apex was used: two owners report purple and green
with CarPlay Full, which stands on the same CarPlay Core. Restart the unit to use the car's own page again.

If our page ends badly within its first minute, the next start leaves the driver display alone and says so.

While the *Sport* page is behind the wheel, one page of the memory of the unit's noise control processor is mapped into Apex and
read from, through a driver that the unit has for its own video. It is given back when the page goes, when the app ends, and, while
CarPlay is on, when the camera or a call takes the screen.

While a page with G on it is behind the wheel, a second small program runs, `apexmotion.exe`. It asks the unit's navigation how the car turns, pulls
and how fast it is; nothing is asked of the car itself. It ends with the page or the app, also if the app crashes. If the app ends in the
first half minute of it, the next start does without it.

## Why another CarPlay app

It stands on [CarPlay Core](https://github.com/nis057489/Sensus-CarPlay-Core), which stands on
[Lysview](https://github.com/Zephyre195/lysviewv2.0). Different here:

- **A crash is fixed.** When the iPhone is connected again while a picture is being copied, the decoder's memory went away under
  the copy. Lysview 2.0.2 ended this way in our car. `tests/test_unit.py cut` plays it: the old code fails, this one passes.
- **Less waiting.** A picture goes to the decoder when it comes and not at the second look after that, 4 ms later (counted in
  the emulator, the processor's own time left out), a touch goes on after 4 ms at most instead of 8, and the search for the unit's programs no longer falls between two pictures.
- **Our page gives way.** It is painted on a thread behind CarPlay's, only what is new is written, and it slows down when
  the centre screen falls behind.
- `data\out\view-*.log` says how fast it was: `[speed]` the pictures that came, were decoded and drawn, `[delay]` from coming
  to drawn.

- The log does not say where a finger was: that would tell what was typed on the iPhone's keyboard.

## Not proven

- Anything of 0.1.2 in a car, how smooth it is above all.
- The engine speed in Apex in a car. Beside the engine speed, Apex keeps a few sums to learn what other numbers of the same message
  mean, and writes them in one line of its log when the page goes. None of those numbers is shown.
- `apexmotion.exe` as well: that the navigation sends it anything, how often, and which sign a right turn has. If something ended this one program by force, the
  navigation could stall until the unit restarts; nothing is known to do that.
- After a crash the car's own map comes back at once, and after a forced end at the next start of Apex. The second one needs
  the unit to have kept a note in memory, which only a car can show. Restarting the unit brings the map back in any case.
- The reversing camera comes before CarPlay in every order that was tried in the emulator, but one: when the car's CarPlay program takes more
  than about half a second to notice the camera, just as Apex asks for the screen, CarPlay can stay in front. Whether a car is ever that slow is
  not known. So look behind you, and do not trust the camera alone while this is a beta.
- If our page ends badly within its first minute, the next start leaves the driver display alone. After the second time it
  stays so until a page is chosen again.

## Build and test

    make -j6 pkg                       # clang, lld, python3: build/pkg, the folder as it sits on the unit
    python3 tests/test_unit.py         # the ARM programs in an emulator (unicorn), about three minutes
    python3 tests/test_page.py         # the page on the centre screen (PySide6, or PySide2)
    make -C dash test                  # the pages behind the wheel
    python3 tests/test_engine.py       # the reader of the engine speed, on the computer
    python3 tools/release.py           # the package and an index entry in build/release; it puts nothing online

## Licence

GPL 2, as CarPlay Core and Lysview are. The parts that are ours alone, `app/`, `dash/` and `motion/`, are also under the MIT licence.
[NOTICE.txt](NOTICE.txt) names everyone whose work is in here. Not affiliated with Volvo or Apple.
