#!/usr/bin/env python3
"""COFFEE LAKE — a wordless deadpan gag, drawn from scratch.

Scene (v2, a total recomposition of the flowerpot v1): one enormous
saturated-orange tabby sits bolt upright in the middle of a glossy coffee
lake on a kitchen table, chin high, eyelids half lowered, gazing serenely
past the viewer as if nothing at all has happened. Beside the cat lies a
giant overturned coral mug, still dribbling. The evidence convicts in
layers, all readable in two seconds with no caption:

  * the coffee pool spreads from the fallen mug straight under both of
    the cat's front paws, which stand planted in it;
  * a dotted trail of coffee pawprints leads from the mug, circles the
    pool, and ends at the cat;
  * one perfect coffee pawprint is stamped on the cat's cream chest;
  * the cat's tail tip is dipped brown, and coffee drips off the table
    edge in a slow waterfall.

Everything is Python standard library only: shapes are rasterised by
scanline spans on a 2x supersampled canvas, box-downsampled for clean
edges, and written with a hand-rolled PNG encoder (zlib + struct).
The program writes /output/entry.png (1024x1024) when that directory
exists, and ./entry.png otherwise, so it also runs on a laptop.
"""

import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
W = H = 1024
CW = W * SS            # canvas width in device pixels


def C(hexs):
    """'#rrggbb' -> (r, g, b) tuple of ints."""
    return (int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16))


# --- palette: saturated subject, bright room, near-black kept tiny -------
INK      = C("#263238")   # outlines (soft slate, never pure black fields)
WALL     = C("#ffe3b3")   # warm cream wall
WALL_LO  = C("#ffd08a")   # lower wall band
TEAL     = C("#0e7c86")   # wainscot / picture frame
TEAL_DK  = C("#0a5a63")
TABLE    = C("#b5651d")   # wooden tabletop
TABLE_DK = C("#8f4c12")
TABLE_LT = C("#d17f33")
CAT      = C("#f2762e")   # saturated orange tabby (the subject)
CAT_DK   = C("#c6531a")   # stripes / shading
CAT_LT   = C("#ff9a4d")
CREAM    = C("#fff3e0")   # muzzle, chest, paw socks
PINK     = C("#ff8fa3")   # inner ear, nose
MUG      = C("#e63946")   # coral-red mug
MUG_DK   = C("#b81f30")
COFFEE   = C("#5a3220")   # the lake
COFFEE_DK = C("#3f2113")
COFFEE_LT = C("#8a5a34")  # glossy highlight on the pool
WHITE    = C("#ffffff")


class Canvas:
    """RGB bytearray canvas with scanline-span shape fills."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def fill_all(self, col):
        self.px[:] = bytes(col) * (self.w * self.h)

    def span(self, y, x0, x1, col):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, col):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0):
        """Filled ellipse, optionally rotated (radians)."""
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        cr, sr = math.cos(rot), math.sin(rot)
        ext = math.sqrt((rx * cr) ** 2 + (ry * sr) ** 2)
        exty = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2)
        for yy in range(int(cy - exty), int(cy + exty) + 1):
            dy = yy - cy
            # solve quadratic for x extent of this scanline
            # ((x cr + dy sr)/rx)^2 + ((-x sr + dy cr)/ry)^2 = 1
            a = (cr / rx) ** 2 + (sr / ry) ** 2
            b = 2 * dy * (cr * sr / rx ** 2 - sr * cr / ry ** 2)
            c0 = (dy * sr / rx) ** 2 + (dy * cr / ry) ** 2 - 1
            disc = b * b - 4 * a * c0
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            self.span(yy, cx + (-b - sq) / (2 * a), cx + (-b + sq) / (2 * a), col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def poly(self, pts, col):
        """Filled polygon from [(x, y), ...] in image coordinates."""
        P = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in P]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(P)
            for i in range(n):
                x0, y0 = P[i]; x1, y1 = P[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i], xs[i + 1], col)

    def line(self, x0, y0, x1, y1, width, col):
        """Thick round-capped segment, stamped along its length."""
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width / 2, col)

    def polyline(self, pts, width, col, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for (x0, y0), (x1, y1) in zip(seq, seq[1:]):
            self.line(x0, y0, x1, y1, width, col)

    def bezier(self, p0, p1, p2, p3, width, col):
        """Cubic bezier stroke (tails, mug handle, drip curves)."""
        prev = p0
        for i in range(1, 41):
            t = i / 40
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
            self.line(prev[0], prev[1], x, y, width, col)
            prev = (x, y)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col):
        """Elliptical arc stroke, angles in degrees (0 = east, CW)."""
        steps = max(8, int(abs(a1 - a0) / 3))
        prev = None
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, col)
            prev = p

    def outlined_ellipse(self, cx, cy, rx, ry, col, ow=5, rot=0.0):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
        self.ellipse(cx, cy, rx, ry, col, rot)

    def outlined_poly(self, pts, col, ow=5):
        self.poly(pts, col)
        self.polyline(pts, ow, INK, closed=True)

    def downsample(self):
        """Box-filter SS x SS blocks down to the final W x H RGB bytes."""
        src, sw = self.px, self.w
        out = bytearray(W * H * 3)
        for y in range(H):
            r0 = (2 * y) * sw * 3
            r1 = (2 * y + 1) * sw * 3
            o = y * W * 3
            for x in range(W):
                i = x * 6
                j = o + x * 3
                out[j]     = (src[r0 + i]     + src[r0 + i + 3] + src[r1 + i]     + src[r1 + i + 3]) >> 2
                out[j + 1] = (src[r0 + i + 1] + src[r0 + i + 4] + src[r1 + i + 1] + src[r1 + i + 4]) >> 2
                out[j + 2] = (src[r0 + i + 2] + src[r0 + i + 5] + src[r1 + i + 2] + src[r1 + i + 5]) >> 2
        return bytes(out)


def write_png(path, rgb, w=W, h=H):
    """Minimal PNG writer: 8-bit RGB, filter 0, zlib-compressed IDAT."""
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# --- scene pieces ----------------------------------------------------------

def pawprint(cv, cx, cy, s, col, rot=0.0):
    """One coffee pawprint: main pad plus four toe beans, rotated."""
    cr, sr = math.cos(rot), math.sin(rot)

    def place(dx, dy):
        return (cx + dx * cr - dy * sr, cy + dx * sr + dy * cr)

    x, y = place(0, s * 0.25)
    cv.ellipse(x, y, s * 0.62, s * 0.5, col, rot)
    for dx, dy in ((-0.72, -0.42), (-0.26, -0.66), (0.26, -0.66), (0.72, -0.42)):
        x, y = place(dx * s, dy * s)
        cv.ellipse(x, y, s * 0.24, s * 0.32, col, rot)


def room(cv):
    """Bright kitchen wall, teal wainscot, wooden table filling the base."""
    cv.fill_all(WALL)
    # soft sun disc high left, kept pale so the cat stays the subject
    cv.circle(150, 140, 120, C("#ffedb8"))
    cv.circle(150, 140, 88, C("#fff6d8"))
    # simple framed picture (a fish silhouette — wordless, on-theme)
    cv.rect(782, 92, 168, 128, TEAL)
    cv.rect(796, 106, 140, 100, C("#fff8ec"))
    cv.ellipse(862, 156, 44, 24, TEAL)
    cv.poly([(900, 156), (930, 132), (930, 180)], TEAL)
    cv.circle(840, 148, 5, WHITE)
    # wall band + wainscot line behind the table
    cv.rect(0, 560, 1024, 92, WALL_LO)
    cv.rect(0, 644, 1024, 10, TEAL)
    # tabletop: warm planks with darker seams, front edge below
    cv.rect(0, 654, 1024, 300, TABLE)
    for i, y in enumerate((706, 766, 828, 890)):
        cv.rect(0, y, 1024, 5, TABLE_DK)
    for x, y, ln in ((60, 682, 300), (560, 738, 360), (120, 800, 260),
                     (640, 862, 300), (80, 922, 340)):
        cv.line(x, y, x + ln, y, 4, TABLE_LT)
    cv.rect(0, 954, 1024, 70, TABLE_DK)
    cv.rect(0, 954, 1024, 8, C("#6f3a0c"))


def coffee_lake(cv):
    """The glossy spill: a wide pool from the mug to under the cat's paws."""
    # main pool (overlapping ellipses make an organic shoreline)
    for cx, cy, rx, ry in ((520, 872, 430, 96), (300, 838, 240, 66),
                           (740, 846, 270, 74), (470, 912, 330, 62),
                           (150, 884, 130, 44), (880, 900, 150, 48)):
        cv.ellipse(cx, cy, rx, ry, COFFEE)
    # darker heart + glossy light streaks so it reads as liquid, not dirt
    cv.ellipse(520, 874, 340, 66, COFFEE_DK)
    cv.ellipse(430, 852, 190, 26, COFFEE_LT, rot=-0.06)
    cv.ellipse(700, 892, 150, 20, COFFEE_LT, rot=0.05)
    cv.ellipse(250, 884, 90, 15, COFFEE_LT, rot=-0.04)
    cv.arc(520, 872, 400, 82, 15, 165, 5, COFFEE_LT)
    # splash droplets flung clear of the pool
    for x, y, r in ((96, 806, 13), (150, 772, 9), (905, 796, 12),
                    (952, 842, 8), (660, 762, 8), (210, 742, 7)):
        cv.circle(x, y, r, COFFEE)
        cv.circle(x - r * 0.3, y - r * 0.3, r * 0.35, COFFEE_LT)
    # drip waterfall off the front table edge
    cv.poly([(596, 948), (636, 948), (628, 1024), (604, 1024)], COFFEE)
    cv.line(612, 956, 610, 1018, 5, COFFEE_LT)
    cv.circle(616, 1012, 9, COFFEE)


def fallen_mug(cv):
    """Giant coral mug on its side at right, mouth toward the cat."""
    # handle first (behind the body): a fat C ring
    cv.arc(918, 716, 62, 74, -95, 95, 30, INK)
    cv.arc(918, 716, 62, 74, -95, 95, 19, MUG_DK)
    # body: a tapered barrel lying sideways, mouth ellipse at left
    cv.outlined_poly([(742, 622), (906, 646), (906, 792), (742, 820)], MUG, 6)
    cv.poly([(742, 622), (906, 646), (906, 690), (742, 672)], C("#f2546a"))
    cv.poly([(742, 778), (906, 756), (906, 792), (742, 820)], MUG_DK)
    # cream stripe band near the base
    cv.poly([(856, 640), (884, 644), (884, 794), (856, 798)], CREAM)
    # open mouth: dark coffee interior with a glossy crescent
    cv.outlined_ellipse(742, 721, 40, 99, COFFEE_DK, 6)
    cv.ellipse(736, 721, 26, 78, COFFEE)
    cv.arc(742, 721, 30, 86, 100, 255, 7, COFFEE_LT)
    # last dribble from the lip into the pool
    cv.bezier((716, 792), (700, 830), (712, 852), (700, 884), 9, COFFEE)
    cv.circle(700, 892, 8, COFFEE)
    # saucer flipped upside down nearby, untouched and innocent-looking
    cv.outlined_ellipse(838, 876, 86, 24, CREAM, 5)
    cv.ellipse(838, 866, 52, 15, C("#f3e2c7"))


def paw_trail(cv):
    """Coffee pawprints on the bare wood in FRONT of the pool (dark prints
    on dark coffee would vanish): a dotted route from the mug, looping
    around the shoreline, and ending right at the cat's planted paws."""
    # glossy light prints stamped through the lake itself, mug -> paws
    trail = [(668, 856, 19, -0.9), (596, 894, 20, -1.4), (520, 868, 19, -1.9),
             (452, 900, 19, -2.3)]
    for x, y, s, r in trail:
        pawprint(cv, x, y, s, COFFEE_LT, r)
    # then dark wet prints escaping across the bare wood in front
    escape = [(300, 968, 18, 2.7), (212, 946, 17, 2.4), (128, 968, 16, 2.1),
              (66, 940, 15, 1.8)]
    for x, y, s, r in escape:
        pawprint(cv, x, y, s, COFFEE_DK, r)


def cat(cv):
    """The accused: huge, upright, smug, front paws planted in the lake."""
    cx = 430  # cat centre line; mug occupies the right third
    # tail curls around the LEFT side (the mug owns the right), sweeping
    # across the foreground with its tip dipped brown in the lake
    cv.bezier((cx - 170, 820), (cx - 330, 880), (cx - 340, 770),
              (cx - 252, 724), 54, INK)
    cv.bezier((cx - 170, 820), (cx - 330, 880), (cx - 340, 770),
              (cx - 252, 724), 42, CAT)
    for x, y in ((cx - 262, 856), (cx - 308, 812), (cx - 300, 762)):
        cv.line(x - 12, y - 16, x + 16, y + 12, 13, CAT_DK)  # tail stripes
    cv.circle(cx - 252, 724, 22, COFFEE)       # dipped tip
    cv.circle(cx - 258, 716, 7, COFFEE_LT)
    # haunches + pear-shaped sitting body
    cv.outlined_ellipse(cx - 150, 806, 104, 96, CAT, 6, rot=0.35)
    cv.outlined_ellipse(cx + 150, 806, 104, 96, CAT, 6, rot=-0.35)
    cv.outlined_ellipse(cx, 700, 196, 238, CAT, 7)
    cv.ellipse(cx - 92, 640, 86, 150, CAT_LT, rot=0.25)   # lit flank
    # cream chest bib
    cv.ellipse(cx, 716, 104, 168, CREAM)
    cv.ellipse(cx, 596, 78, 66, CREAM)
    # body stripes: short curved dashes kept INSIDE the flank silhouette
    for sx in (-1, 1):
        for y in (612, 684, 756):
            cv.arc(cx + sx * 150, y, 30, 44,
                   150 if sx < 0 else -30, 235 if sx < 0 else 55, 13, CAT_DK)
    # front legs: two straight columns ending in cream socks IN the pool
    for sx in (-1, 1):
        lx = cx + sx * 72
        cv.outlined_poly([(lx - 34, 716), (lx + 34, 716),
                          (lx + 38, 884), (lx - 38, 884)], CAT, 6)
        cv.ellipse(lx, 886, 46, 30, CREAM)                 # sock paw
        cv.polyline([(lx - 46, 886), (lx - 30, 904), (lx + 30, 904),
                     (lx + 46, 886)], 5, INK)
        for tx in (-16, 0, 16):                            # toe lines
            cv.line(lx + tx, 892, lx + tx, 906, 4, INK)
        cv.ellipse(lx, 902, 40, 12, COFFEE)                # coffee ring
    # the smoking gun: one perfect coffee pawprint on the cream chest
    pawprint(cv, cx + 6, 700, 34, COFFEE, rot=0.15)
    # ears (behind head): tall triangles, pink inners
    cv.outlined_poly([(cx - 178, 330), (cx - 196, 128), (cx - 62, 238)], CAT, 7)
    cv.outlined_poly([(cx + 178, 330), (cx + 196, 128), (cx + 62, 238)], CAT, 7)
    cv.poly([(cx - 162, 300), (cx - 174, 176), (cx - 92, 246)], PINK)
    cv.poly([(cx + 162, 300), (cx + 174, 176), (cx + 92, 246)], PINK)
    # head: one big round saturated disc filling the upper frame
    cv.outlined_ellipse(cx, 386, 212, 188, CAT, 7)
    cv.ellipse(cx - 104, 322, 92, 96, CAT_LT, rot=0.4)
    # forehead tabby stripes
    for dx, ln in ((-72, 58), (-26, 74), (26, 74), (72, 58)):
        cv.line(cx + dx, 216, cx + dx * 1.12, 216 + ln, 15, CAT_DK)
    # cheek stripes
    for sx in (-1, 1):
        cv.line(cx + sx * 196, 420, cx + sx * 140, 436, 13, CAT_DK)
        cv.line(cx + sx * 192, 472, cx + sx * 142, 478, 13, CAT_DK)
    # cream muzzle
    cv.ellipse(cx, 500, 118, 78, CREAM)
    cv.ellipse(cx - 56, 486, 58, 46, CREAM)
    cv.ellipse(cx + 56, 486, 58, 46, CREAM)
    # smug half-lidded eyes, glancing sideways away from the mug
    for sx in (-1, 1):
        ex = cx + sx * 88
        cv.ellipse(ex, 404, 40, 34, WHITE)
        cv.circle(ex - 14, 408, 17, C("#2e7d4f"))          # iris, looking left
        cv.ellipse(ex - 14, 408, 6, 15, INK)               # slit pupil
        cv.circle(ex - 20, 400, 5, WHITE)
        cv.ellipse(ex, 380, 44, 26, CAT)                   # heavy lid
        cv.arc(ex, 392, 42, 30, 180, 360, 7, INK)          # lid line
        cv.arc(ex, 352, 40, 20, 200, 335, 8, CAT_DK)       # raised brow
    # nose + tiny self-satisfied smile, chin high
    cv.outlined_poly([(cx - 22, 478), (cx + 22, 478), (cx, 502)], PINK, 4)
    cv.line(cx, 502, cx, 516, 5, INK)
    cv.arc(cx - 26, 510, 27, 20, 15, 130, 6, INK)
    cv.arc(cx + 26, 510, 27, 20, 50, 165, 6, INK)
    # whiskers, fanned wide and unbothered
    for sx in (-1, 1):
        for dy, tilt in ((-16, -26), (2, -4), (20, 20)):
            cv.line(cx + sx * 96, 492 + dy, cx + sx * 268, 492 + dy + tilt,
                    4, C("#fff8ec"))
    # a single coffee droplet on one cheek — the last piece of evidence
    cv.circle(cx + 150, 512, 10, COFFEE)
    cv.bezier((cx + 150, 516), (cx + 154, 538), (cx + 148, 552),
              (cx + 152, 566), 6, COFFEE)


def render():
    cv = Canvas(CW, CW)
    room(cv)
    coffee_lake(cv)
    fallen_mug(cv)
    cat(cv)
    # redraw an irregular near shoreline over the paw socks so they sit
    # IN the lake (overlapping lobes, not one plate-like ellipse)
    for cx, cy, rx, ry in ((300, 916, 170, 34), (470, 928, 200, 36),
                           (620, 912, 150, 30), (430, 906, 240, 26)):
        cv.ellipse(cx, cy, rx, ry, COFFEE)
    cv.ellipse(400, 912, 150, 13, COFFEE_LT, rot=-0.03)
    cv.ellipse(590, 926, 90, 10, COFFEE_LT, rot=0.04)
    for sx in (-1, 1):  # sock tops peek above the redrawn shoreline
        cv.ellipse(430 + sx * 72, 884, 40, 20, CREAM)
        cv.ellipse(430 + sx * 72, 898, 38, 10, COFFEE)
    paw_trail(cv)  # last, so no shoreline lobe can bury the evidence
    return cv.downsample()


def main():
    rgb = render()
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    n = write_png(out, rgb)
    print(f"wrote {out}: {W}x{H}, {n} bytes")


if __name__ == "__main__":
    main()
