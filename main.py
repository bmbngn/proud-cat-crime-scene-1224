#!/usr/bin/env python3
"""TROPHY POT -- a wordless proud-cat illustration, drawn from scratch.

Scene: a fat orange tabby sits bolt upright beside a big flowerpot he has
flipped upside down like a trophy, one paw planted on its base, an uprooted
plant's leaves worn as a crown, soil pawprints trailing across the rug
straight to him.  No text anywhere; the gag has to read in two seconds.

Everything is Python standard library only.  The picture is rasterised by
hand on a 2x supersampled canvas (scanline spans for ellipses and polygons,
stamped discs for thick strokes), box-downsampled to 1024x1024 for clean
edges, and written with a small hand-rolled PNG encoder.  Fully
deterministic: no randomness, no clock, no external assets.
"""

import math
import os
import struct
import zlib

SS = 2                      # supersample factor
W = H = 1024                # final image size
INK = (74, 44, 26)          # warm dark-brown outline used throughout


# --------------------------------------------------------------------------
# Canvas: rows of RGB bytes, painted with horizontal spans.
# Coordinates are given in final-image units and scaled by SS internally.
# --------------------------------------------------------------------------

class Canvas:
    def __init__(self, width, height, colour):
        self.w = width * SS
        self.h = height * SS
        row = bytes(colour) * self.w
        self.rows = [bytearray(row) for _ in range(self.h)]

    def span(self, y, x0, x1, colour):
        """Fill one supersampled scanline segment, clipped to the canvas."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        self.rows[y][x0 * 3:(x1 + 1) * 3] = bytes(colour) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, colour):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, int(x * SS), int((x + w) * SS) - 1, colour)

    def ellipse(self, cx, cy, rx, ry, colour, outline=None, ow=7):
        if outline is not None:
            self.ellipse(cx, cy, rx + ow / 2, ry + ow / 2, outline)
            rx, ry = rx - ow / 2, ry - ow / 2
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            t = ((yy / SS) - cy) / ry
            if abs(t) >= 1.0:
                continue
            half = rx * math.sqrt(1.0 - t * t)
            self.span(yy, int((cx - half) * SS), int((cx + half) * SS), colour)

    def rellipse(self, cx, cy, rx, ry, angle, colour, outline=None, ow=6):
        """Ellipse rotated by `angle` radians (petals, toes, paw pads)."""
        if outline is not None:
            self.rellipse(cx, cy, rx + ow / 2, ry + ow / 2, angle, outline)
            rx, ry = rx - ow / 2, ry - ow / 2
        ca, sa = math.cos(angle), math.sin(angle)
        reach = math.hypot(rx, ry)
        for yy in range(int((cy - reach) * SS), int((cy + reach) * SS) + 1):
            dy = yy / SS - cy
            # Solve ((dx*ca + dy*sa)/rx)^2 + ((dy*ca - dx*sa)/ry)^2 = 1
            a = (ca / rx) ** 2 + (sa / ry) ** 2
            b = 2 * dy * ca * sa * (1 / rx ** 2 - 1 / ry ** 2)
            c = (dy * sa / rx) ** 2 + (dy * ca / ry) ** 2 - 1
            disc = b * b - 4 * a * c
            if disc < 0:
                continue
            root = math.sqrt(disc)
            self.span(yy, int((cx + (-b - root) / (2 * a)) * SS),
                      int((cx + (-b + root) / (2 * a)) * SS), colour)

    def polygon(self, points, colour, outline=None, ow=7):
        ys = [p[1] for p in points]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            hits = []
            for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
                if (y1 <= y < y2) or (y2 <= y < y1):
                    hits.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            hits.sort()
            for i in range(0, len(hits) - 1, 2):
                self.span(yy, int(hits[i] * SS), int(hits[i + 1] * SS), colour)
        if outline is not None:
            self.stroke(points + points[:1], ow, outline)

    def stroke(self, points, width, colour):
        """Thick polyline: stamp a disc every few pixels along each segment."""
        r = width / 2
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            steps = max(1, int(math.hypot(x2 - x1, y2 - y1) / 3))
            for i in range(steps + 1):
                t = i / steps
                self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                             r, r, colour)


def bezier(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                    + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                    + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return pts


def leaf(cv, cx, cy, length, width, angle, colour):
    """Pointed leaf: two quadratic edges meeting at the tip, plus a vein."""
    ca, sa = math.cos(angle), math.sin(angle)
    pts = []
    for i in range(21):
        t = i / 20
        bulge = width * math.sin(math.pi * t) ** 0.8
        pts.append((cx + (length * t) * ca - bulge * sa,
                    cy + (length * t) * sa + bulge * ca))
    for i in range(20, -1, -1):
        t = i / 20
        bulge = width * math.sin(math.pi * t) ** 0.8
        pts.append((cx + (length * t) * ca + bulge * sa,
                    cy + (length * t) * sa - bulge * ca))
    cv.polygon(pts, colour, outline=INK, ow=5)
    tip = (cx + length * ca, cy + length * sa)
    cv.stroke([(cx, cy), tip], 4, (27, 94, 52))


def flower(cv, cx, cy, r, petal, centre):
    """Big saturated daisy: eight rotated petals around a dotted centre."""
    for k in range(8):
        a = k * math.pi / 4 + 0.2
        cv.rellipse(cx + r * 0.62 * math.cos(a), cy + r * 0.62 * math.sin(a),
                    r * 0.55, r * 0.34, a, petal, outline=INK, ow=5)
    cv.ellipse(cx, cy, r * 0.42, r * 0.42, centre, outline=INK, ow=5)
    for dx, dy in ((-0.16, -0.1), (0.14, -0.16), (0.0, 0.12), (-0.18, 0.14),
                   (0.18, 0.1)):
        cv.ellipse(cx + dx * r, cy + dy * r, r * 0.07, r * 0.07, (146, 90, 16))


def pawprint(cv, cx, cy, scale, angle, colour):
    """One soil pawprint: a broad pad with four toes fanned ahead of it."""
    ca, sa = math.cos(angle), math.sin(angle)

    def place(dx, dy):
        return (cx + (dx * ca - dy * sa) * scale,
                cy + (dx * sa + dy * ca) * scale)

    px, py = place(0, 14)
    cv.rellipse(px, py, 30 * scale, 24 * scale, angle, colour)
    for dx, dy, tilt in ((-34, -16, -0.5), (-12, -30, -0.18),
                         (12, -30, 0.18), (34, -16, 0.5)):
        tx, ty = place(dx, dy)
        cv.rellipse(tx, ty, 11 * scale, 15 * scale, angle + tilt, colour)


# --------------------------------------------------------------------------
# Setting: sunny wall, wooden floor, one big teal rug.  Clean and quiet so
# the orange cat and the red pot own the frame.
# --------------------------------------------------------------------------

def paint_setting(cv):
    cv.rect(0, 0, W, 700, (255, 227, 163))            # warm cream wall
    cv.ellipse(655, 370, 330, 330, (255, 243, 205))   # pale halo behind cat
    cv.rect(0, 664, W, 36, (244, 197, 120))           # skirting board
    cv.rect(0, 700, W, H - 700, (201, 123, 74))       # wooden floor
    for y in (760, 828, 896, 964):                    # plank seams
        cv.rect(0, y, W, 5, (172, 99, 55))
    for x, y in ((180, 700), (620, 700), (390, 828), (830, 828),
                 (140, 896), (700, 896)):
        cv.rect(x, y, 5, 62, (172, 99, 55))
    # a picture frame knocked crooked on the wall -- another victim, and it
    # fills the quiet corner without competing with the heroes
    frame = [(96, 196), (292, 150), (330, 356), (134, 402)]
    cv.polygon(frame, (146, 84, 44), outline=INK, ow=8)
    cv.polygon([(122, 212), (276, 176), (304, 340), (150, 376)],
               (255, 248, 226))
    flower(cv, 214, 268, 44, (255, 92, 168), (255, 205, 66))
    leaf(cv, 214, 306, 52, 14, 1.35, (46, 168, 82))
    cv.ellipse(512, 872, 478, 152, (13, 116, 115), outline=INK, ow=8)
    cv.ellipse(512, 872, 428, 124, (18, 148, 145))    # rug inner field
    cv.ellipse(512, 872, 428, 124, (18, 148, 145))
    # soft contact shadows under the two heroes
    cv.ellipse(650, 945, 265, 52, (10, 94, 94))
    cv.ellipse(330, 918, 225, 44, (10, 94, 94))


def paint_soil_and_flowers(cv):
    soil = (91, 58, 41)
    dark = (66, 40, 27)
    # soil burst out from under the flipped pot's rim
    for cx, cy, rx, ry in ((215, 898, 150, 34), (360, 910, 185, 36),
                           (120, 878, 80, 28), (475, 896, 95, 30)):
        cv.ellipse(cx, cy, rx, ry, soil)
    for cx, cy, r in ((150, 890, 17), (255, 925, 14), (420, 930, 16),
                      (505, 895, 12), (95, 915, 13), (330, 900, 11)):
        cv.ellipse(cx, cy, r, r * 0.75, dark)
    # the evidence trail: clear prints marching from the pot to the cat,
    # kept small and high on the teal so pad and toes stay readable
    pawprint(cv, 238, 968, 0.66, 1.78, dark)
    pawprint(cv, 362, 984, 0.70, 1.48, dark)
    pawprint(cv, 492, 970, 0.74, 1.72, dark)
    # a terracotta shard from the flip, lying in the soil
    cv.polygon([(98, 942), (192, 916), (176, 964)], (228, 84, 44),
               outline=INK, ow=6)
    cv.stroke([(126, 938), (166, 948)], 5, (255, 238, 196))
    # uprooted plant spraying out from under the rim, leaves splayed
    for ang, ln in ((-2.75, 150), (-2.35, 175), (-1.95, 140), (-3.05, 120)):
        leaf(cv, 185, 862, ln, 30, ang, (46, 168, 82))
    leaf(cv, 470, 862, 130, 27, -0.55, (35, 146, 72))
    leaf(cv, 485, 878, 105, 24, -0.15, (62, 186, 96))
    # big saturated flowers knocked loose across the rug
    flower(cv, 118, 748, 62, (236, 64, 122), (255, 205, 66))
    flower(cv, 948, 946, 58, (255, 176, 32), (146, 64, 14))
    flower(cv, 95, 968, 48, (255, 92, 168), (255, 238, 150))
    leaf(cv, 150, 800, 95, 22, 0.7, (46, 168, 82))
    leaf(cv, 862, 945, 90, 21, 2.6, (35, 146, 72))


# --------------------------------------------------------------------------
# The trophy: a big terracotta flowerpot flipped mouth-down, rim on the rug,
# flat base on top where the winner's paw will rest.
# --------------------------------------------------------------------------

def paint_pot(cv):
    body = [(212, 566), (448, 566), (512, 898), (148, 898)]
    cv.polygon(body, (228, 84, 44), outline=INK, ow=9)
    # sunlit left facet and shaded right facet keep the cone readable
    cv.polygon([(212, 566), (292, 566), (262, 898), (148, 898)],
               (245, 116, 62))
    cv.polygon([(392, 566), (448, 566), (512, 898), (448, 898)],
               (196, 62, 30))
    cv.stroke(body + body[:1], 9, INK)
    # cream zigzag band painted round the pot's belly
    zig = []
    for i in range(9):
        x = 196 + i * 34
        zig.append((x, 724 if i % 2 == 0 else 682))
    cv.stroke(zig, 13, (255, 238, 196))
    for i in range(8):
        cv.ellipse(213 + i * 34, 758, 9, 9, (255, 238, 196))
    # the rim, now the foot: darker band with a cream stripe
    cv.polygon([(163, 812), (497, 812), (512, 898), (148, 898)],
               (190, 56, 26), outline=INK, ow=8)
    cv.polygon([(168, 838), (492, 838), (498, 866), (162, 866)],
               (255, 222, 168))
    # flat base on top -- the trophy's podium surface
    cv.ellipse(330, 566, 122, 30, (168, 48, 22), outline=INK, ow=8)
    cv.ellipse(330, 560, 104, 21, (205, 70, 34))
    # one honest crack from the flip
    cv.stroke([(452, 640), (430, 690), (446, 726), (424, 766)], 6, INK)


# --------------------------------------------------------------------------
# The champion: fat orange tabby, chest out, chin high, eyelids at half
# mast, one paw on the trophy, leaf crown worn at a victorious tilt.
# --------------------------------------------------------------------------

ORANGE = (247, 140, 32)
ORANGE_D = (214, 102, 18)
CREAM = (255, 240, 214)
PINK = (244, 114, 140)


def paint_tail(cv):
    path = bezier((830, 880), (985, 860), (985, 640), (905, 545))
    cv.stroke(path, 86, INK)
    cv.stroke(path, 70, ORANGE)
    # tabby bands across the tail, cream tip held high
    for t in (0.45, 0.62, 0.79):
        i = int(t * (len(path) - 1))
        x, y = path[i]
        cv.stroke([(x - 34, y + 16), (x + 30, y - 20)], 20, ORANGE_D)
    cv.ellipse(905, 540, 40, 44, CREAM, outline=INK, ow=7)


def paint_cat(cv):
    paint_tail(cv)
    # hind paws planted wide at the base, toes forward
    for cx in (478, 822):
        cv.ellipse(cx, 918, 86, 46, ORANGE, outline=INK, ow=8)
        for dx in (-30, 0, 30):
            cv.stroke([(cx + dx, 892), (cx + dx, 922)], 6, INK)
    # the great pear of a body, chest thrust out
    cv.ellipse(650, 688, 238, 268, ORANGE, outline=INK, ow=9)
    cv.ellipse(662, 742, 142, 196, CREAM)             # cream belly bib
    for side in (-1, 1):                             # flank tabby stripes
        for i, y in enumerate((600, 668, 736)):
            x = 650 + side * (196 - i * 14)
            cv.stroke([(x, y), (x - side * 52, y + 26)], 17, ORANGE_D)
    # ears first so the head circle overlaps their bases
    for cx, tilt in ((512, -1), (788, 1)):
        cv.polygon([(cx - 78, 300), (cx + tilt * 30, 128), (cx + 86, 268)],
                   ORANGE, outline=INK, ow=9)
        cv.polygon([(cx - 38, 282), (cx + tilt * 22, 182), (cx + 44, 256)],
                   PINK)
    cv.ellipse(650, 372, 196, 188, ORANGE, outline=INK, ow=9)
    for dx in (-52, 0, 52):                          # forehead stripes
        cv.stroke([(650 + dx, 196), (650 + dx, 244)], 15, ORANGE_D)
    cv.ellipse(650, 468, 112, 78, CREAM)              # muzzle
    # smug face: brows up, eyelids half lowered, chin-high smirk
    for cx in (572, 728):
        cv.stroke(bezier((cx - 52, 316), (cx - 20, 292), (cx + 26, 292),
                         (cx + 54, 312)), 11, INK)   # raised brow
        cv.ellipse(cx, 366, 40, 30, (255, 252, 244), outline=INK, ow=6)
        cv.ellipse(cx + 8, 374, 15, 19, (43, 30, 22))  # pupil glancing aside
        cv.ellipse(cx + 13, 366, 5, 6, (255, 255, 255))
        # heavy lid pressing down over the top half of the eye
        cv.polygon([(cx - 46, 330), (cx + 46, 330), (cx + 42, 364),
                    (cx - 42, 364)], ORANGE)
        cv.stroke(bezier((cx - 44, 364), (cx - 14, 376), (cx + 18, 376),
                         (cx + 44, 362)), 10, INK)   # lid line
    for cx in (512, 788):                            # blush of pure pride
        cv.ellipse(cx, 452, 34, 20, (252, 168, 140))
    cv.polygon([(626, 434), (674, 434), (650, 462)], PINK, outline=INK, ow=6)
    cv.stroke(bezier((650, 462), (650, 482), (618, 492), (592, 478)), 8, INK)
    cv.stroke(bezier((650, 462), (656, 488), (694, 496), (722, 472)), 8, INK)
    for side in (-1, 1):                             # whiskers, unbothered
        for dy, lift in ((-16, -26), (4, 0), (24, 30)):
            x0 = 650 + side * 96
            cv.stroke(bezier((x0, 452 + dy), (x0 + side * 70, 448 + dy),
                             (x0 + side * 130, 444 + dy + lift),
                             (x0 + side * 178, 440 + dy + lift * 1.6)),
                      5, (166, 104, 58))
    # right front leg straight down, paw flat on the rug
    cv.stroke([(762, 700), (762, 896)], 92, INK)
    cv.stroke([(762, 700), (762, 896)], 76, ORANGE)
    cv.ellipse(762, 912, 58, 36, ORANGE, outline=INK, ow=8)
    for dx in (-24, 0, 24):
        cv.stroke([(762 + dx, 892), (762 + dx, 916)], 6, INK)
    # left front leg reaching out to claim the trophy
    cv.stroke([(516, 640), (404, 572)], 92, INK)
    cv.stroke([(516, 640), (404, 572)], 76, ORANGE)
    cv.stroke([(462, 612), (448, 576)], 16, ORANGE_D)  # leg stripe
    cv.ellipse(368, 556, 66, 40, ORANGE, outline=INK, ow=8)  # paw on base
    for dx in (-34, -6, 22):
        cv.stroke([(368 + dx, 532), (368 + dx, 562)], 6, INK)
    paint_crown(cv)


def paint_crown(cv):
    """Uprooted plant worn as a laurel: green leaves fanned over one ear,
    one pink flower pinned at the front, tilted like a champion's wreath."""
    base = (566, 208)
    for ang, ln in ((-2.55, 128), (-2.15, 152), (-1.75, 158),
                    (-1.35, 146), (-0.98, 124)):
        leaf(cv, base[0], base[1], ln, 27, ang, (46, 168, 82))
    leaf(cv, base[0], base[1], 108, 23, -1.95, (82, 204, 110))
    flower(cv, 548, 196, 46, (236, 64, 122), (255, 205, 66))


# --------------------------------------------------------------------------
# Downsample + PNG writing (stdlib zlib, filter 0 rows, RGB8).
# --------------------------------------------------------------------------

def downsample(cv):
    rows = []
    for y in range(H):
        top, bot = cv.rows[y * SS], cv.rows[y * SS + 1]
        out = bytearray(W * 3)
        for x in range(W):
            i, j = x * SS * 3, x * 3
            for c in range(3):
                out[j + c] = (top[i + c] + top[i + 3 + c]
                              + bot[i + c] + bot[i + 3 + c] + 2) // 4
        rows.append(bytes(out))
    return rows


def write_png(path, rows):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + row for row in rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    cv = Canvas(W, H, (255, 227, 163))
    paint_setting(cv)
    paint_soil_and_flowers(cv)
    paint_pot(cv)
    paint_cat(cv)
    rows = downsample(cv)
    if os.path.isdir("/output"):
        target = "/output/entry.png"
    else:
        target = os.path.join(os.getcwd(), "entry.png")
    size = write_png(target, rows)
    print("wrote %s (%d bytes, %dx%d)" % (target, size, W, H))


if __name__ == "__main__":
    main()
