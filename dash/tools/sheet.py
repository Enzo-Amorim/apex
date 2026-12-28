#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""build/track-sheet.jpg: the track-day pages as the driver sees them, the car's own dials before them (python3 tools/sheet.py,
after `make pc`; needs pillow). The drive and the map are made up."""
import os

from PIL import Image, ImageDraw

import dash as D

W, H, TOP, FOOT = D.W, D.H, 46, 426


def at(when, page=D.PAGE_TRACK, line=True):
    c, d = D.Circuit((0.9, 0.96, 0.94, 0.95)), D.Dash()
    d.command(D.CMD_PAGE, page)
    d.news(range_km=287)
    begun = d.ticks
    if line: c.drive(d, c.crossings[0], begun); d.command(D.CMD_LINE)
    c.drive(d, when(c), begun)
    return D.picture(d)


def dials(im):
    """dark grey where the dials and the warning icons stand before the picture (measured in a car, 28 Dec 2026)"""
    draw = ImageDraw.Draw(im)
    for y in range(H):
        e = max(80, -156 + (278 ** 2 - (y - 255) ** 2) ** .5) if 60 <= y <= 415 else W // 2
        draw.line((0, y, e, y), fill=(34, 34, 39)); draw.line((W - e, y, W, y), fill=(34, 34, 39))
        if 60 <= y < 78: draw.line((220, y, 420, y), fill=(34, 34, 39))
    return im


def over_a_map(im):
    ground = Image.new("RGBA", (W * 2, H * 2), (118, 122, 126, 255))
    draw = ImageDraw.Draw(ground)
    for x, y, a, b in ((-40, 700, 1320, 380), (300, -20, 520, 980), (820, -20, 1010, 980), (-40, 250, 1320, 130), (40, 980, 640, 420), (640, 420, 1300, 760)): draw.line((x, y, a, b), fill=(150, 154, 158), width=22)
    draw.line((560, 980, 610, 640, 690, 420, 960, 190, 1000, -20), fill=(196, 200, 204), width=34, joint="curve")
    ground = ground.resize((W, H), Image.LANCZOS)
    ground.alpha_composite(im)
    return ground.convert("RGB")


def main():
    pictures = [dials(at(lambda c: 21, line=False).convert("RGB")), dials(at(lambda c: c.crossings[1] + 24).convert("RGB")), dials(at(lambda c: c.crossings[2] + 22).convert("RGB")),
                dials(at(lambda c: c.crossings[2] + 1.6).convert("RGB")), dials(over_a_map(at(lambda c: c.crossings[2] + 22, D.PAGE_OVER))), dials(at(lambda c: c.crossings[3] + 1.6).convert("RGB"))]
    w, h = 446, 446 * (FOOT - TOP) // W
    sheet = Image.new("RGB", (2 * w + 8, 3 * h + 16), (34, 34, 39))
    for i, im in enumerate(pictures): sheet.paste(im.crop((0, TOP, W, FOOT)).resize((w, h), Image.LANCZOS), (i % 2 * (w + 8), i // 2 * (h + 8)))
    to = os.path.join(D.HERE, "build", "track-sheet.jpg")
    sheet.save(to, quality=45)
    print(to, sheet.size, os.path.getsize(to), "bytes")


if __name__ == "__main__":
    main()
