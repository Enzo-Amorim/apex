#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Draws the app's own pictures: assets/*.png.        python3 tools/make-icons.py        needs: pip install pillow

A bend of a track with its outside and inside edge, the line through it and a mark at the apex: thin white lines on nothing, as the unit's own icons."""
import math
import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FINE = 8


def arc(cx, cy, r, a, b, n=60): return [(cx + r * math.cos(math.radians(a + (b - a) * i / n)), cy + r * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)]


def curve(p, n=60): return [tuple(sum(k * q[d] for k, q in zip(((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3), p)) for d in (0, 1)) for t in [i / n for i in range(n + 1)]]


def app_icon(size):
    s = size * FINE / 84
    im = Image.new("L", (size * FINE, size * FINE))
    d = ImageDraw.Draw(im)

    def line(pts, w=2.0):
        pts = [(x * s, y * s) for x, y in pts]
        d.line(pts, fill=255, width=round(w * s), joint="curve")
        for x, y in (pts[0], pts[-1]): d.ellipse([x - w * s / 2, y - w * s / 2, x + w * s / 2, y + w * s / 2], fill=255)
    line([(20, 65)] + arc(42, 42, 22, 180, 360) + [(64, 65)])                                # the outside
    line([(35, 65)] + arc(42, 46, 7, 180, 360) + [(49, 65)])                                 # the inside
    way = curve([(27.5, 64), (27.5, 45), (32, 31), (42, 31)]) + curve([(42, 31), (52, 31), (56.5, 45), (56.5, 64)])[1:]
    for i in range(0, len(way) - 5, 12): line(way[i:i + 6], 1.6)                             # the line
    d.ellipse([(42 - 3.4) * s, (31 - 3.4) * s, (42 + 3.4) * s, (31 + 3.4) * s], fill=255)    # the apex
    mask = im.resize((size, size), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    out.putalpha(mask)
    return out


def main():
    assets = os.path.join(HERE, "assets")
    os.makedirs(assets, exist_ok=True)
    for name, size in (("app_pane", 84), ("icon", 84), ("mini", 80), ("tile_icon", 176)): app_icon(size).save(os.path.join(assets, name + ".png"))
    print("drew 4 app pictures")


if __name__ == "__main__":
    main()
