# SPDX-License-Identifier: MIT
"""THE POT FELL - a wordless deadpan gag: smug cat, obvious mess.

Pure-stdlib flat-cartoon renderer (no PIL in the grading sandbox): shapes
are rasterised by scanline spans at 2x supersampling, box-downsampled to
1024x1024 and written as a PNG with zlib+struct. No text anywhere in the
image. Composition: cat huge and immaculate on the left, overturned pot
and soil explosion on the right, a trail of soil pawprints connecting the
two - the joke reads in two seconds (top-games presentation lessons).
"""
import math
import os
import struct
import zlib

SS = 2
W = H = 1024


def hx(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))


class Canvas:
    def __init__(self):
        self.w = self.h = W * SS
        self.px = bytearray(self.w * self.h * 3)

    def span(self, y, x0, x1, col, alpha=255):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0)); x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(col) * n
        else:
            a = alpha / 255.0; ia = 1.0 - a
            r, g, b = col
            for i in range(base, base + n * 3, 3):
                self.px[i] = int(r * a + self.px[i] * ia)
                self.px[i + 1] = int(g * a + self.px[i + 1] * ia)
                self.px[i + 2] = int(b * a + self.px[i + 2] * ia)

    def vgrad(self, top, bottom, y0=0, y1=1024):
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, (y1 - y0))
            col = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.span(yy, 0, self.w - 1, col)

    def rect(self, x, y, w, h, col, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            fy = yy / SS
            dy = 0.0
            if fy < y + r:
                dy = (y + r) - fy
            elif fy > y + h - r:
                dy = fy - (y + h - r)
            inset = r - math.sqrt(max(0.0, r * r - dy * dy)) if dy else 0.0
            self.span(yy, (x + inset) * SS, (x + w - inset) * SS - 1, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            fy = (yy / SS - cy) / ry
            if abs(fy) > 1:
                continue
            dx = rx * math.sqrt(1 - fy * fy)
            self.span(yy, (cx - dx) * SS, (cx + dx) * SS, col, alpha)

    def poly(self, pts, col, alpha=255):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            fy = yy / SS
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= fy < y2) or (y2 <= fy < y1):
                    xs.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i] * SS, xs[i + 1] * SS, col, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, col, alpha=255):
        a = math.radians(deg)
        pts = []
        for i in range(48):
            t = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(a) - ey * math.sin(a),
                        cy + ex * math.sin(a) + ey * math.cos(a)))
        self.poly(pts, col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=255):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / max(2.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         width / 2, width / 2, col, alpha)

    def bezier(self, p0, p1, p2, width, col, alpha=255):
        prev = p0
        for i in range(1, 41):
            t = i / 40
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            self.line(prev[0], prev[1], x, y, width, col, alpha)
            prev = (x, y)

    def blob(self, cx, cy, r, col, seed=0, alpha=255):
        for i in range(9):
            a = seed + i * 2.39996
            d = r * 0.55 * (0.4 + 0.6 * ((i * 37 % 10) / 10))
            rr = r * (0.42 + 0.3 * ((i * 53 % 10) / 10))
            self.ellipse(cx + d * math.cos(a), cy + d * math.sin(a) * 0.8,
                         rr, rr * 0.85, col, alpha)
        self.ellipse(cx, cy, r * 0.62, r * 0.52, col, alpha)

    def save(self, path):
        out = bytearray()
        src, sw = self.px, self.w
        for y in range(H):
            out.append(0)
            r0 = (2 * y) * sw * 3
            r1 = (2 * y + 1) * sw * 3
            for x in range(W):
                i0 = r0 + 6 * x; i1 = r1 + 6 * x
                out.append((src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2)
                out.append((src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2)
                out.append((src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2)
        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(out), 9))
               + chunk(b"IEND", b""))
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)
        return len(png)


# palette: peach wall, deep teal floor, slate cat, terracotta crime scene
WALL_T, WALL_B = hx("#FFC46B"), hx("#FF9E57")
FLOOR, FLOOR_D = hx("#14666B"), hx("#0D4A4F")
CAT, CAT_D, CAT_L = hx("#4A5D8F"), hx("#33436B"), hx("#7186B8")
CREAM = hx("#FFF3DC")
POT, POT_D, POT_L = hx("#D95D39"), hx("#A63E22"), hx("#F0835A")
SOIL, SOIL_L = hx("#4A2C1A"), hx("#6B4429")
LEAF, LEAF_D = hx("#2E9E5B"), hx("#1F7340")
INK = hx("#241A2E")
PINK = hx("#F28BA8")


def leaf(c, cx, cy, length, width, deg, col):
    a = math.radians(deg)
    tip = (cx + length * math.cos(a), cy + length * math.sin(a))
    side = a + math.pi / 2
    pts = [(cx, cy),
           (cx + length * 0.45 * math.cos(a) + width * math.cos(side),
            cy + length * 0.45 * math.sin(a) + width * math.sin(side)),
           tip,
           (cx + length * 0.45 * math.cos(a) - width * math.cos(side),
            cy + length * 0.45 * math.sin(a) - width * math.sin(side))]
    c.poly(pts, col)
    c.line(cx, cy, tip[0], tip[1], 5, LEAF_D, 160)


def draw_room(c):
    c.vgrad(WALL_T, WALL_B, 0, 760)
    c.rect(0, 760, 1024, 264, FLOOR)
    for i in range(5):
        c.line(0, 806 + i * 48, 1024, 806 + i * 48, 5, FLOOR_D, 150)
    # big arched window, sun disc: calm backdrop that does not compete
    c.rrect(596, 70, 330, 470, 150, hx("#FFF3DC"))
    c.rrect(622, 96, 278, 418, 128, hx("#7FD4E8"))
    c.ellipse(761, 250, 74, 74, hx("#FFD166"))
    c.line(761, 96, 761, 514, 12, hx("#FFF3DC"))
    c.line(622, 320, 900, 320, 12, hx("#FFF3DC"))
    # one surviving hanging plant, top left, pointedly intact
    c.line(150, 0, 150, 120, 6, INK)
    c.poly([(96, 120), (204, 120), (186, 196), (114, 196)], POT)
    c.rrect(88, 104, 124, 30, 12, POT_D)
    for deg in (-70, -40, -12, 18, 48, 76):
        leaf(c, 150, 112, 92, 26, deg - 90, LEAF)
    # neat round rug under the cat: order versus chaos
    c.ellipse(372, 918, 330, 86, hx("#E8483F"))
    c.ellipse(372, 918, 272, 66, hx("#FFD166"))
    c.ellipse(372, 918, 210, 48, hx("#E8483F"))


def draw_mess(c):
    # soil explosion first, spilling from the pot mouth toward the cat
    c.ellipse(742, 884, 252, 74, SOIL)
    c.ellipse(668, 862, 168, 58, SOIL_L)
    c.blob(612, 884, 66, SOIL, 3)
    c.blob(830, 908, 72, SOIL, 7)
    c.blob(706, 922, 58, SOIL_L, 5)
    for i, (x, y, r) in enumerate([(560, 918, 20), (900, 852, 18),
                                   (952, 916, 22), (640, 946, 16),
                                   (796, 952, 18), (516, 872, 14)]):
        c.blob(x, y, r, SOIL if i % 2 else SOIL_L, i)
    # the fallen plant sprawled out of the pot, leaves everywhere
    c.bezier((800, 800), (700, 760), (606, 806), 14, LEAF_D)
    c.bezier((812, 824), (900, 780), (962, 830), 14, LEAF_D)
    for (x, y, ln, deg) in [(640, 796, 130, 168), (700, 762, 118, 205),
                            (606, 830, 108, 140), (922, 806, 124, 18),
                            (962, 856, 104, 52), (884, 764, 110, -24),
                            (756, 730, 104, 238)]:
        leaf(c, x, y, ln, 34, deg, LEAF)
    # overturned terracotta pot on its side, mouth facing the cat
    c.poly([(806, 668), (952, 700), (940, 862), (792, 838)], POT_D)
    c.poly([(822, 688), (934, 714), (926, 842), (806, 822)], POT)
    c.rot_ellipse(806, 754, 46, 96, 8, POT_L)          # rim
    c.rot_ellipse(800, 754, 30, 76, 8, SOIL)           # dark soil mouth
    c.line(884, 706, 876, 846, 10, POT_D, 170)         # pot band
    c.line(916, 716, 908, 840, 8, POT_L, 200)
    # broken shard + a lone root ball
    c.poly([(636, 940), (712, 924), (728, 966), (656, 980)], POT)
    c.poly([(656, 946), (700, 936), (712, 960), (668, 968)], POT_L)
    c.blob(938, 946, 38, SOIL_L, 9)
    # THE TRAIL: soil pawprints walking away from the mess to the cat
    prints = [(612, 962, -18), (548, 982, 14), (492, 958, -14)]
    for (x, y, tilt) in prints:
        c.rot_ellipse(x, y, 21, 17, tilt, SOIL)
        for dx, dy in [(-20, -20), (-7, -27), (7, -27), (20, -20)]:
            c.ellipse(x + dx, y + dy, 7, 9, SOIL)


def draw_cat(c):
    # immaculate, enormous, chest out: a cat who has done nothing wrong
    c.ellipse(372, 924, 238, 38, hx("#000000"), 70)
    c.rot_ellipse(196, 838, 108, 64, -16, CAT_D)       # haunches
    c.rot_ellipse(548, 838, 108, 64, 16, CAT_D)
    c.ellipse(372, 688, 208, 248, CAT)                 # body
    c.ellipse(372, 716, 128, 196, CREAM)               # chest bib
    for i in range(4):                                 # chest fluff zigzag
        c.poly([(306 + i * 44, 566), (328 + i * 44, 622), (350 + i * 44, 566)], CREAM)
    # front legs ramrod straight, paws placed with legal precision
    c.rrect(296, 706, 66, 206, 30, CAT)
    c.rrect(382, 706, 66, 206, 30, CAT)
    c.ellipse(329, 920, 52, 32, CAT_L)
    c.ellipse(415, 920, 52, 32, CAT_L)
    for px in (329, 415):
        for dx in (-18, 0, 18):
            c.line(px + dx, 902, px + dx, 926, 6, CAT_D)
    c.ellipse(430, 912, 20, 11, SOIL, 170)             # soil on one "clean" paw
    # tail curled in a perfect neat ring around the paws, striped tip up
    c.bezier((540, 856), (596, 940), (470, 972), 46, CAT_D)
    c.bezier((470, 972), (300, 986), (196, 946), 46, CAT)
    c.bezier((196, 946), (140, 900), (168, 838), 44, CAT)
    for (x, y) in [(560, 906), (500, 952), (392, 968), (272, 958), (188, 912)]:
        c.ellipse(x, y, 15, 22, CAT_D, 190)
    c.ellipse(172, 824, 30, 36, CREAM)                 # tail tip
    # ears: tall triangles, pink inners, utterly unbothered
    c.poly([(214, 330), (238, 128), (366, 252)], CAT_D)
    c.poly([(530, 330), (506, 128), (378, 252)], CAT_D)
    c.poly([(244, 300), (256, 178), (330, 254)], PINK)
    c.poly([(500, 300), (488, 178), (414, 254)], PINK)
    # head held high
    c.ellipse(372, 382, 198, 176, CAT)
    c.ellipse(372, 316, 146, 92, CAT_L)
    for dx in (-64, 0, 64):                            # forehead stripes
        c.line(372 + dx, 238, 372 + dx, 292, 15, CAT_D, 200)
    c.ellipse(372, 468, 112, 78, CREAM)                # muzzle
    c.poly([(352, 440), (392, 440), (372, 464)], PINK)  # nose
    c.bezier((372, 464), (356, 492), (322, 488), 8, INK)
    c.bezier((372, 464), (392, 494), (428, 484), 8, INK)  # one-sided smug curl
    # half-lidded eyes gazing up and AWAY from the mess: deadpan supreme
    for ex in (292, 452):
        c.ellipse(ex, 392, 46, 42, hx("#FFFFFF"))
        c.ellipse(ex - 18, 398, 16, 22, INK)           # pupils slid away+down
        c.ellipse(ex - 23, 390, 6, 8, hx("#FFFFFF"))
        c.ellipse(ex, 356, 52, 34, CAT_L)              # heavy rounded lid
        c.bezier((ex - 50, 384), (ex, 400), (ex + 50, 380), 9, CAT_D)
    # whiskers, perfectly horizontal, not one out of place
    for dy, tilt in [(-14, -10), (4, 0), (22, 10)]:
        c.line(268, 452 + dy, 140, 440 + dy + tilt, 6, hx("#FFFFFF"), 220)
        c.line(476, 452 + dy, 604, 440 + dy + tilt, 6, hx("#FFFFFF"), 220)
    c.ellipse(262, 470, 30, 18, PINK, 110)
    c.ellipse(482, 470, 30, 18, PINK, 110)
    # one incriminating leaf resting on the head like a tiny hat
    leaf(c, 372, 216, 96, 30, -38, LEAF)
    c.blob(486, 268, 20, SOIL, 4)                      # soil smudge on cheek fur


def main():
    c = Canvas()
    draw_room(c)
    draw_mess(c)
    draw_cat(c)
    path = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    size = c.save(path)
    print(f"wrote {path} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
