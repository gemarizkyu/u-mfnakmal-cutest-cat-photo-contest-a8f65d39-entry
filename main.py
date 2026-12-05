#!/usr/bin/env python3
"""Cutest Cat Photo Contest — entry program.

Draws one cute kitten portrait ("Mochi") and writes it to
/output/entry.png.

The picture is generated entirely in code with the Python standard
library only (no network, no model calls, no input files, no random
numbers), so the program is deterministic: every run produces the
exact same PNG bytes.

Gate limits (from the competition kit):
  * PNG, at most 1 MiB (1,048,576 bytes)
  * at most 1024 x 1024 pixels

Run:
    python3 main.py            # writes /output/entry.png
    OUTPUT_PATH=out.png python3 main.py
"""

import math
import os
import struct
import zlib

W = H = 1024

# ---------------------------------------------------------------- palette
CREAM_TOP = (255, 233, 214)      # warm background, top
CREAM_BOTTOM = (255, 213, 188)   # warm background, bottom
GLOW = (255, 250, 240)           # soft light behind the kitten
FUR = (246, 168, 92)             # ginger tabby orange
FUR_DARK = (224, 138, 60)        # darker tabby stripe orange
FUR_LIGHT = (255, 243, 226)      # cream chest / muzzle
INNER_EAR = (245, 150, 160)      # pink inner ear
EYE_AMBER = (232, 163, 61)
EYE_AMBER_LIGHT = (244, 190, 96)
PUPIL = (42, 26, 18)
OUTLINE = (91, 58, 41)           # dark brown outlines / whiskers
NOSE = (232, 122, 138)           # pink nose
BLUSH = (242, 160, 168)
BOW = (232, 122, 138)
BOW_DARK = (205, 92, 110)
BANNER = (255, 250, 244)
TEXT = (91, 58, 41)
SHADOW = (120, 70, 40)

buf = bytearray(W * H * 3)


def _idx(x, y):
    return (y * W + x) * 3


def set_px(x, y, rgb, a=1.0):
    """Blend one pixel (x, y) with colour rgb at opacity a (0..1)."""
    if x < 0 or x >= W or y < 0 or y >= H:
        return
    i = _idx(x, y)
    if a >= 1.0:
        buf[i] = rgb[0]
        buf[i + 1] = rgb[1]
        buf[i + 2] = rgb[2]
    elif a > 0.0:
        buf[i] = int(buf[i] * (1.0 - a) + rgb[0] * a + 0.5)
        buf[i + 1] = int(buf[i + 1] * (1.0 - a) + rgb[1] * a + 0.5)
        buf[i + 2] = int(buf[i + 2] * (1.0 - a) + rgb[2] * a + 0.5)


def fill_span(x0, x1, y, rgb, a=1.0):
    """Fill the horizontal span [x0, x1] on row y (inclusive)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = _idx(x0, y)
    n = x1 - x0 + 1
    if a >= 1.0:
        buf[i:i + n * 3] = bytes(rgb) * n
    elif a > 0.0:
        ia = 1.0 - a
        r, g, b = rgb
        for k in range(n):
            j = i + k * 3
            buf[j] = int(buf[j] * ia + r * a + 0.5)
            buf[j + 1] = int(buf[j + 1] * ia + g * a + 0.5)
            buf[j + 2] = int(buf[j + 2] * ia + b * a + 0.5)


def span_aa(y, x0f, x1f, rgb, a=1.0):
    """Fill a fractional horizontal span with anti-aliased edges."""
    if y < 0 or y >= H or a <= 0.0:
        return
    xl = math.floor(x0f)
    xr = math.floor(x1f)
    if xr < xl:
        return
    if xr == xl:
        set_px(xl, y, rgb, a * max(0.0, min(1.0, x1f - x0f)))
        return
    set_px(xl, y, rgb, a * max(0.0, min(1.0, (xl + 1) - x0f)))
    set_px(xr, y, rgb, a * max(0.0, min(1.0, x1f - xr)))
    fill_span(xl + 1, xr - 1, y, rgb, a)


def disc(cx, cy, r, rgb, a=1.0):
    """Anti-aliased filled circle."""
    y0 = max(0, int(math.floor(cy - r - 1)))
    y1 = min(H - 1, int(math.ceil(cy + r + 1)))
    for y in range(y0, y1 + 1):
        dy = y - cy
        q = r * r - dy * dy
        if q <= 0:
            continue
        dx = math.sqrt(q)
        span_aa(y, cx - dx, cx + dx, rgb, a)


def ellipse(cx, cy, rx, ry, rgb, a=1.0):
    """Anti-aliased filled ellipse."""
    y0 = max(0, int(math.floor(cy - ry - 1)))
    y1 = min(H - 1, int(math.ceil(cy + ry + 1)))
    for y in range(y0, y1 + 1):
        t = (y - cy) / ry
        q = 1.0 - t * t
        if q <= 0:
            continue
        dx = rx * math.sqrt(q)
        span_aa(y, cx - dx, cx + dx, rgb, a)


def _edge(ax, ay, bx, by, px, py):
    return (bx - ax) * (py - ay) - (by - ay) * (px - ax)


def triangle(p1, p2, p3, rgb, a=1.0):
    """Anti-aliased filled triangle (vertices are (x, y) tuples)."""
    (x1, y1), (x2, y2), (x3, y3) = p1, p2, p3
    area = _edge(x1, y1, x2, y2, x3, y3)
    if area == 0:
        return
    sign = 1.0 if area > 0 else -1.0
    minx = max(0, int(min(x1, x2, x3)) - 1)
    maxx = min(W - 1, int(max(x1, x2, x3)) + 1)
    miny = max(0, int(min(y1, y2, y3)) - 1)
    maxy = min(H - 1, int(max(y1, y2, y3)) + 1)
    l12 = math.hypot(x2 - x1, y2 - y1) or 1.0
    l23 = math.hypot(x3 - x2, y3 - y2) or 1.0
    l31 = math.hypot(x1 - x3, y1 - y3) or 1.0
    for y in range(miny, maxy + 1):
        for x in range(minx, maxx + 1):
            cx, cy = x + 0.5, y + 0.5
            d1 = sign * _edge(x1, y1, x2, y2, cx, cy) / l12
            d2 = sign * _edge(x2, y2, x3, y3, cx, cy) / l23
            d3 = sign * _edge(x3, y3, x1, y1, cx, cy) / l31
            if d1 >= 0 and d2 >= 0 and d3 >= 0:
                dmin = min(d1, d2, d3)
                cov = 1.0 if dmin >= 0.75 else (dmin + 0.5) / 1.25
                set_px(x, y, rgb, a * max(0.0, min(1.0, cov)))


def thick_line(x0, y0, x1, y1, w, rgb, a=1.0):
    """A line with round caps, drawn as a chain of small discs."""
    length = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(length / max(1.0, w * 0.15)))
    r = w / 2.0
    for s in range(steps + 1):
        t = s / steps
        disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, rgb, a)


def arc(cx, cy, r, a0_deg, a1_deg, w, rgb, a=1.0):
    """A circular arc (angles in degrees, 0 = east, positive = clockwise
    in screen coordinates), drawn as a chain of small discs."""
    steps = max(4, int(abs(a1_deg - a0_deg) / 4))
    for s in range(steps + 1):
        ang = math.radians(a0_deg + (a1_deg - a0_deg) * s / steps)
        disc(cx + r * math.cos(ang), cy + r * math.sin(ang), w / 2.0,
             rgb, a)


def rounded_rect(x0, y0, x1, y1, rad, rgb, a=1.0):
    """Anti-aliased filled rounded rectangle."""
    for y in range(max(0, int(y0)), min(H, int(y1) + 1)):
        for x in range(max(0, int(x0)), min(W, int(x1) + 1)):
            dx = max(x0 + rad - (x + 0.5), 0.0,
                     (x + 0.5) - (x1 - rad))
            dy = max(y0 + rad - (y + 0.5), 0.0,
                     (y + 0.5) - (y1 - rad))
            d = math.hypot(dx, dy) - rad
            if d <= 0:
                cov = 1.0
            elif d >= 1.0:
                continue
            else:
                cov = 1.0 - d
            set_px(x, y, rgb, a * cov)


# ------------------------------------------------------------------- font
# Minimal 5x7 bitmap font (rows of 5 bits) for the caption text.
FONT = {
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "i": ("00100", "00000", "01100", "00100", "00100", "00100", "01110"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "'": ("00100", "00100", "01000", "00000", "00000", "00000", "00000"),
    "m": ("00000", "00000", "11010", "10101", "10101", "10101", "10101"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "o": ("00000", "00000", "01110", "10001", "10001", "10001", "01110"),
    "c": ("00000", "00000", "01110", "10000", "10000", "10000", "01110"),
    "h": ("10000", "10000", "10110", "11001", "10001", "10001", "10001"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}


def draw_text(text, x, y, scale, rgb):
    """Draw text with the 5x7 bitmap font; returns the text width."""
    cx = x
    for ch in text:
        glyph = FONT.get(ch, FONT[" "])
        for row, bits in enumerate(glyph):
            for col, bit in enumerate(bits):
                if bit == "1":
                    for dy in range(scale):
                        fill_span(cx + col * scale,
                                  cx + col * scale + scale - 1,
                                  y + row * scale + dy, rgb)
        cx += 6 * scale
    return cx - x - scale


def text_width(text, scale):
    return len(text) * 6 * scale - scale


# ------------------------------------------------------------------ scene
def draw_background():
    # Vertical warm gradient, one solid row at a time.
    for y in range(H):
        t = y / (H - 1)
        r = int(CREAM_TOP[0] + (CREAM_BOTTOM[0] - CREAM_TOP[0]) * t + 0.5)
        g = int(CREAM_TOP[1] + (CREAM_BOTTOM[1] - CREAM_TOP[1]) * t + 0.5)
        b = int(CREAM_TOP[2] + (CREAM_BOTTOM[2] - CREAM_TOP[2]) * t + 0.5)
        fill_span(0, W - 1, y, (r, g, b))
    # Soft glow behind the kitten's head.
    for ring in range(6, 0, -1):
        disc(512, 420, 120 + ring * 55, GLOW, a=0.055)
    # Dreamy bokeh dots, fixed positions (deterministic).
    bokeh = [
        (120, 180, 34, (255, 255, 255), 0.30),
        (200, 90, 22, (255, 220, 200), 0.35),
        (880, 140, 28, (255, 255, 255), 0.30),
        (940, 320, 18, (255, 220, 200), 0.35),
        (90, 420, 20, (255, 240, 220), 0.30),
        (920, 560, 26, (255, 255, 255), 0.25),
        (150, 700, 24, (255, 220, 200), 0.30),
        (860, 760, 20, (255, 240, 220), 0.30),
        (700, 90, 16, (255, 255, 255), 0.35),
        (330, 120, 14, (255, 220, 200), 0.35),
    ]
    for (bx, by, br, col, al) in bokeh:
        disc(bx, by, br, col, a=al)


def draw_paw_print(cx, cy, s, rgb, a):
    """A tiny paw print: one pad ellipse and four toe beans."""
    ellipse(cx, cy, 16 * s, 12 * s, rgb, a)
    for dx, dy in ((-20, -16), (-7, -21), (7, -21), (20, -16)):
        disc(cx + dx * s, cy + dy * s, 6.5 * s, rgb, a)


def draw_tail():
    # Curled tail on the right, a chain of discs along a curve.
    pts = [(742, 830), (790, 800), (838, 750), (868, 690),
           (880, 625), (868, 565), (838, 525)]
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        thick_line(x0, y0, x1, y1, 80, FUR)
    # Darker tabby bands across the tail.
    thick_line(822, 762, 872, 720, 80, FUR_DARK, a=0.4)
    thick_line(862, 648, 894, 606, 80, FUR_DARK, a=0.4)
    # Cream tail tip.
    disc(838, 525, 34, FUR_LIGHT)


def draw_body():
    # Soft ground shadow, then the sitting body, cream chest, stripes.
    ellipse(512, 928, 300, 30, SHADOW, a=0.16)
    ellipse(512, 740, 255, 195, FUR)
    ellipse(512, 800, 150, 120, FUR_LIGHT)
    # Tabby stripes on the flanks.
    thick_line(300, 700, 330, 770, 20, FUR_DARK, a=0.7)
    thick_line(724, 700, 694, 770, 20, FUR_DARK, a=0.7)
    thick_line(285, 760, 320, 820, 18, FUR_DARK, a=0.55)
    thick_line(739, 760, 704, 820, 18, FUR_DARK, a=0.55)
    # Front paws with toe lines.
    ellipse(415, 895, 88, 48, FUR_LIGHT)
    ellipse(609, 895, 88, 48, FUR_LIGHT)
    for px in (392, 415, 438):
        thick_line(px, 880, px, 920, 4, OUTLINE, a=0.45)
    for px in (586, 609, 632):
        thick_line(px, 880, px, 920, 4, OUTLINE, a=0.45)


def draw_head():
    # Ears (behind the head), then the head, then the face.
    triangle((300, 150), (395, 320), (205, 320), FUR)
    triangle((724, 150), (629, 320), (819, 320), FUR)
    triangle((300, 190), (360, 300), (240, 300), INNER_EAR)
    triangle((724, 190), (664, 300), (784, 300), INNER_EAR)
    # Head with soft cheek patches and muzzle.
    ellipse(512, 420, 295, 275, FUR)
    ellipse(512, 600, 150, 95, FUR_LIGHT)
    # Forehead tabby stripes.
    for sx in (462, 512, 562):
        thick_line(sx, 205, sx, 275, 22, FUR_DARK, a=0.75)
    # Pink bow on the right ear.
    triangle((700, 300), (652, 262), (652, 338), BOW)
    triangle((700, 300), (748, 262), (748, 338), BOW)
    disc(700, 300, 14, BOW_DARK)


def draw_eye(cx, cy):
    # Big glossy amber eyes: dark outline, amber iris, pupil, catchlights.
    disc(cx, cy, 66, OUTLINE)
    disc(cx, cy, 58, EYE_AMBER)
    disc(cx, cy, 44, EYE_AMBER_LIGHT)
    disc(cx, cy, 27, PUPIL)
    disc(cx - 18, cy - 20, 15, (255, 255, 255))
    disc(cx + 16, cy + 14, 6, (255, 255, 255))


def draw_face():
    draw_eye(405, 440)
    draw_eye(619, 440)
    # Blush cheeks.
    ellipse(345, 585, 42, 26, BLUSH, a=0.5)
    ellipse(679, 585, 42, 26, BLUSH, a=0.5)
    # Pink triangle nose with a highlight.
    triangle((492, 575), (532, 575), (512, 598), NOSE)
    disc(506, 582, 5, (255, 255, 255), a=0.8)
    # Little "w" mouth under the nose.
    arc(493, 608, 24, 15, 165, 5, OUTLINE)
    arc(531, 608, 24, 15, 165, 5, OUTLINE)
    # Whiskers.
    for (x0, y0, x1, y1) in (
            (385, 590, 245, 560), (385, 612, 248, 615),
            (385, 632, 252, 668)):
        thick_line(x0, y0, x1, y1, 3, OUTLINE, a=0.7)
    for (x0, y0, x1, y1) in (
            (639, 590, 779, 560), (639, 612, 776, 615),
            (639, 632, 772, 668)):
        thick_line(x0, y0, x1, y1, 3, OUTLINE, a=0.7)


def draw_caption():
    # Caption strip with the kitten's name, like a little name tag.
    rounded_rect(290, 950, 734, 1010, 18, BANNER, a=0.95)
    text = "Hi! I'm Mochi"
    scale = 4
    tw = text_width(text, scale)
    draw_text(text, 512 - tw // 2, 966, scale, TEXT)


def build():
    draw_background()
    draw_paw_print(92, 96, 1.0, (245, 150, 160), 0.35)
    draw_paw_print(932, 116, 0.9, (245, 150, 160), 0.35)
    draw_tail()
    draw_body()
    draw_head()
    draw_face()
    draw_caption()


# --------------------------------------------------------------------- png
def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)  # filter: none
        raw += buf[y * W * 3:(y + 1) * W * 3]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(ctype, data):
        out = struct.pack(">I", len(data)) + ctype + data
        out += struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
        return out

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR",
                 struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    out = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    build()
    size = write_png(out)
    print(f"wrote {out}: {W}x{H} PNG, {size} bytes "
          f"({size / 1048576:.2f} MiB, limit 1 MiB)")


if __name__ == "__main__":
    main()
