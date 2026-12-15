#!/usr/bin/env python3
"""Deny Everything: The Golden Retriever Sofa Cushion Contest.

Stdlib-only editorial cartoon renderer. Draws one 1024x1024 PNG:
a smug golden retriever sitting proudly in the crater of an exploded
sofa cushion, covered in fluff, insisting nothing happened.
Supersampled 2x rasterizer + hand-written PNG encoder (zlib/struct).
Deterministic: fixed seed, no clocks, no environment-dependent output.
"""

import math
import os
import random
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor for anti-aliased edges

# ---- palette: limited, punchy editorial colours ---------------------------
WALL_TOP = (250, 231, 199)
WALL_BOT = (244, 210, 164)
FLOOR = (176, 118, 72)
FLOOR_DK = (146, 94, 54)
RUG = (201, 79, 66)
RUG_EDGE = (240, 214, 170)
SOFA = (31, 122, 125)
SOFA_LT = (42, 152, 155)
SOFA_DK = (20, 92, 98)
SOFA_XDK = (13, 66, 72)
CRATER = (10, 48, 54)
CRATER_IN = (6, 34, 40)
FLAP_UNDER = (216, 232, 221)
GOLD = (240, 173, 69)
GOLD_LT = (250, 196, 102)
GOLD_DK = (201, 126, 36)
GOLD_XDK = (166, 98, 26)
CREAM = (251, 227, 184)
FLUFF = (255, 255, 255)
FLUFF_SH = (213, 224, 232)
FLUFF_MID = (238, 244, 248)
INK = (42, 32, 40)
NOSE = (58, 36, 24)
PINK = (244, 164, 150)


class Canvas:
    """RGB raster at SS resolution; coordinates given in logical pixels."""

    def __init__(self):
        self.w = W * SS
        self.h = H * SS
        self.px = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(color) * n

    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            self._span(y, int(x0 * SS), int(x1 * SS), color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(y, int(cx - dx), int(cx + dx), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def rrect(self, x0, y0, x1, y1, r, color):
        self.rect(x0 + r, y0, x1 - r, y1, color)
        self.rect(x0, y0 + r, x1, y1 - r, color)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color)

    def poly(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(nodes[i]), int(nodes[i + 1]), color)

    def line(self, x0, y0, x1, y1, w, color):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * 2))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, w / 2, color)

    def polyline(self, pts, w, color):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      w, color)

    def arc(self, cx, cy, rx, ry, a0, a1, w, color):
        pts = []
        steps = 40
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, w, color)

    def downsample(self):
        """Box-filter SSxSS -> final RGB rows."""
        out = bytearray(W * H * 3)
        src, sw = self.px, self.w
        for y in range(H):
            r0 = (2 * y) * sw * 3
            r1 = (2 * y + 1) * sw * 3
            o = y * W * 3
            for x in range(W):
                i = x * 6
                j = o + x * 3
                out[j] = (src[r0 + i] + src[r0 + i + 3] +
                          src[r1 + i] + src[r1 + i + 3]) >> 2
                out[j + 1] = (src[r0 + i + 1] + src[r0 + i + 4] +
                              src[r1 + i + 1] + src[r1 + i + 4]) >> 2
                out[j + 2] = (src[r0 + i + 2] + src[r0 + i + 5] +
                              src[r1 + i + 2] + src[r1 + i + 5]) >> 2
        return bytes(out)


def puff(c, cx, cy, r, rng):
    """One shaded fluff clump: shadow base, mid tone, white lobes."""
    lobes = [(0, 0, 1.0), (-0.62, 0.18, 0.66), (0.62, 0.15, 0.7),
             (-0.3, -0.42, 0.62), (0.34, -0.4, 0.6), (0, 0.34, 0.72)]
    for dx, dy, s in lobes:
        c.circle(cx + dx * r, cy + dy * r + r * 0.16, r * s, FLUFF_SH)
    for dx, dy, s in lobes:
        c.circle(cx + dx * r, cy + dy * r, r * s, FLUFF_MID)
    for dx, dy, s in lobes[:5]:
        c.circle(cx + dx * r - r * 0.1, cy + dy * r - r * 0.14,
                 r * s * 0.72, FLUFF)
    # two short stray fibres only (long ones read as rain streaks)
    for _ in range(2):
        a = rng.uniform(0, 6.283)
        c.line(cx + math.cos(a) * r * 0.8, cy + math.sin(a) * r * 0.8,
               cx + math.cos(a) * r * 1.12, cy + math.sin(a) * r * 1.12,
               3, FLUFF)


# ---- tiny 5x7 bitmap font (only the glyphs the bubble needs) --------------
FONT = {
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "h": ["10000", "10000", "10110", "11001", "10001", "10001", "10001"],
    "a": ["00000", "00000", "01110", "00001", "01111", "10001", "01111"],
    "t": ["00100", "00100", "01110", "00100", "00100", "00101", "00010"],
    "e": ["00000", "00000", "01110", "10001", "11111", "10000", "01110"],
    "x": ["00000", "00000", "10001", "01010", "00100", "01010", "10001"],
    "p": ["00000", "00000", "11110", "10001", "11110", "10000", "10000"],
    "l": ["01100", "00100", "00100", "00100", "00100", "00100", "01110"],
    "o": ["00000", "00000", "01110", "10001", "10001", "10001", "01110"],
    "s": ["00000", "00000", "01111", "10000", "01110", "00001", "11110"],
    "i": ["00100", "00000", "01100", "00100", "00100", "00100", "01110"],
    "n": ["00000", "00000", "10110", "11001", "10001", "10001", "10001"],
    "?": ["01110", "10001", "00001", "00010", "00100", "00000", "00100"],
    " ": ["00000"] * 7,
}


def draw_text(c, text, x, y, scale, color):
    cx = x
    for ch in text:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    c.rect(cx + gx * scale, y + gy * scale,
                           cx + (gx + 1) * scale - 1,
                           y + (gy + 1) * scale - 1, color)
        cx += 6 * scale
    return cx - x - scale


def scene():
    c = Canvas()
    rng = random.Random(20261215)

    # wall gradient + floor
    for y in range(0, 800, 8):
        t = y / 800
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        c.rect(0, y, W, y + 8, col)
    c.rect(0, 800, W, H, FLOOR)
    for x in range(60, W, 150):
        c.line(x, 806, x - 46, H, 5, FLOOR_DK)
    c.line(0, 800, W, 800, 6, FLOOR_DK)
    # rug
    c.ellipse(512, 946, 452, 96, RUG_EDGE)
    c.ellipse(512, 946, 424, 82, RUG)
    c.ellipse(512, 946, 330, 56, (214, 96, 80))

    # ---- sofa -------------------------------------------------------------
    c.ellipse(512, 884, 462, 44, (140, 88, 50))          # ground shadow
    c.rrect(96, 322, 928, 672, 64, SOFA_DK)               # backrest shell
    c.rrect(120, 344, 496, 620, 48, SOFA)                 # left back cushion
    c.rrect(528, 344, 904, 620, 48, SOFA)                 # right back cushion
    c.rrect(140, 362, 476, 470, 40, SOFA_LT)              # cushion sheen
    c.rrect(548, 362, 884, 470, 40, SOFA_LT)
    c.rrect(104, 636, 920, 856, 42, SOFA_DK)              # seat base
    c.rrect(128, 612, 430, 716, 36, SOFA_LT)              # left seat cushion
    c.rrect(594, 612, 896, 716, 36, SOFA_LT)              # right seat cushion
    c.line(150, 700, 408, 700, 6, SOFA_DK)                 # piping
    c.line(616, 700, 874, 700, 6, SOFA_DK)
    # arms
    c.rrect(52, 500, 216, 852, 58, SOFA_DK)
    c.rrect(808, 500, 972, 852, 58, SOFA_DK)
    c.ellipse(134, 522, 80, 42, SOFA)
    c.ellipse(890, 522, 80, 42, SOFA)
    c.ellipse(134, 510, 62, 30, SOFA_LT)
    c.ellipse(890, 510, 62, 30, SOFA_LT)
    # little wooden feet
    c.rect(150, 850, 196, 892, FLOOR_DK)
    c.rect(828, 850, 874, 892, FLOOR_DK)

    # ---- exploded centre cushion: the crater ------------------------------
    c.ellipse(512, 714, 288, 140, SOFA_XDK)
    c.ellipse(512, 706, 266, 126, CRATER)
    c.ellipse(512, 712, 186, 86, CRATER_IN)
    # torn fabric flaps around the rim, pale underside showing
    flap_angles = [i * 0.52 + 0.2 for i in range(12)]
    for a in flap_angles:
        bx = 512 + 262 * math.cos(a)
        by = 706 + 122 * math.sin(a)
        tipx = 512 + 330 * math.cos(a)
        tipy = 706 + 162 * math.sin(a) - 14
        px, py = -math.sin(a) * 34, math.cos(a) * 20
        c.poly([(bx - px, by - py), (bx + px, by + py), (tipx, tipy)],
               FLAP_UNDER)
        c.poly([(bx - px * 0.55, by - py * 0.55),
                (bx + px * 0.55, by + py * 0.55),
                (512 + 298 * math.cos(a), 706 + 142 * math.sin(a) - 10)],
               SOFA_LT)
    # burst stitching: dashed white seam along the torn edge
    for i in range(44):
        if i % 2:
            continue
        a0 = i / 44 * 6.283
        a1 = (i + 0.8) / 44 * 6.283
        c.line(512 + 276 * math.cos(a0), 706 + 132 * math.sin(a0),
               512 + 276 * math.cos(a1), 706 + 132 * math.sin(a1),
               6, (255, 246, 220))

    # fluff erupting behind / around the dog
    for cx, cy, r in [(300, 640, 62), (724, 640, 62), (262, 716, 54),
                      (762, 716, 54), (338, 572, 48), (686, 572, 48),
                      (512, 800, 66), (392, 796, 52), (632, 796, 52)]:
        puff(c, cx, cy, r, rng)

    # ---- the dog ----------------------------------------------------------
    # tail curling out of the crater, cream tip
    c.polyline([(656, 764), (744, 754), (798, 720)], 44, GOLD_DK)
    # body: proud, chest out
    c.ellipse(528, 618, 192, 216, GOLD_DK)
    c.ellipse(502, 606, 186, 212, GOLD)
    c.ellipse(512, 648, 112, 158, CREAM)                  # chest
    c.ellipse(512, 612, 84, 112, (253, 238, 205))
    # soft fur shading low on the flanks (kept subtle: no tiger stripes)
    c.ellipse(368, 668, 40, 96, GOLD_DK)
    c.ellipse(656, 668, 40, 96, GOLD_DK)
    c.ellipse(384, 650, 34, 88, GOLD)
    c.ellipse(640, 650, 34, 88, GOLD)
    # hind paws planted either side of the crater
    c.ellipse(356, 792, 62, 36, GOLD)
    c.ellipse(668, 792, 62, 36, GOLD)
    for px in (322, 352, 382, 642, 672, 702):
        c.line(px, 766, px, 800, 6, GOLD_XDK)
    # front legs, prim and parallel, paws neatly together
    c.rrect(424, 636, 496, 824, 34, GOLD_LT)
    c.rrect(528, 636, 600, 824, 34, GOLD_LT)
    c.line(512, 660, 512, 806, 7, GOLD_DK)
    c.ellipse(460, 830, 46, 28, GOLD_LT)
    c.ellipse(564, 830, 46, 28, GOLD_LT)
    for px in (438, 460, 482, 542, 564, 586):
        c.line(px, 812, px, 840, 6, GOLD_XDK)

    # head
    c.ellipse(512, 368, 176, 160, GOLD)
    c.ellipse(486, 330, 136, 114, GOLD_LT)
    # ears: long floppy retriever ears framing the face, drawn OVER the
    # head sides so they read instantly; wavy feathered tips
    for sx in (-1, 1):
        ex = 512 + sx * 168
        c.ellipse(ex, 392, 62, 132, GOLD_XDK)
        c.ellipse(ex - sx * 8, 402, 43, 108, GOLD_DK)
    c.ellipse(512, 452, 102, 72, CREAM)                   # muzzle
    c.ellipse(512, 470, 66, 42, (253, 238, 205))
    c.ellipse(512, 420, 40, 28, NOSE)                     # nose
    c.ellipse(498, 410, 13, 8, (140, 104, 84))
    # smug mouth: short, tight, one corner curling up in a smirk
    c.line(512, 448, 512, 470, 7, INK)
    c.polyline([(470, 482), (506, 488), (540, 486), (568, 470)], 9, INK)
    c.ellipse(400, 458, 26, 15, PINK)                     # cheeks
    c.ellipse(624, 458, 26, 15, PINK)

    # eyes: heavy-lidded side-eye toward the viewer / bubble. A gold lid
    # covers the top of each eye so the look is unimpressed, not cute.
    for ex in (440, 584):
        c.ellipse(ex, 360, 37, 38, (255, 255, 255))
        c.circle(ex + 16, 366, 16, INK)                   # pupil, hard right
        c.circle(ex + 21, 359, 6, (255, 255, 255))
        c.ellipse(ex, 330, 40, 26, GOLD)                  # drooping lid
        c.line(ex - 38, 344, ex + 38, 338, 11, INK)       # lid edge, slanted
        c.arc(ex, 372, 33, 30, 0.5, 2.6, 6, GOLD_XDK)     # lower lid
    # brows: left one raised high, right one low and flat = pure denial
    c.arc(438, 292, 48, 32, 3.5, 5.9, 14, GOLD_XDK)
    c.line(548, 316, 624, 308, 14, GOLD_XDK)

    # ---- front rim of the crater, drawn OVER the paws so the dog is
    # unmistakably sitting INSIDE the exploded cushion ---------------------
    outer = [(512 + 292 * math.cos(a), 716 + 146 * math.sin(a))
             for a in [0.12 + i * (math.pi - 0.24) / 28 for i in range(29)]]
    inner = [(512 + 244 * math.cos(a), 716 + 100 * math.sin(a))
             for a in [math.pi - 0.12 - i * (math.pi - 0.24) / 28
                       for i in range(29)]]
    c.poly(outer + inner, SOFA_XDK)
    # torn flaps hanging off the front rim, pale underside out
    for a in (0.45, 0.95, 1.45, 1.95, 2.45, 2.85):
        bx = 512 + 272 * math.cos(a)
        by = 716 + 130 * math.sin(a)
        px, py = -math.sin(a) * 40, math.cos(a) * 18
        c.poly([(bx - px, by - py), (bx + px, by + py),
                (512 + 330 * math.cos(a), 716 + 192 * math.sin(a))],
               FLAP_UNDER)
        c.poly([(bx - px * 0.5, by - py * 0.5), (bx + px * 0.5, by + py * 0.5),
                (512 + 300 * math.cos(a), 716 + 158 * math.sin(a))], SOFA_LT)
    # burst stitching along the front torn edge
    for i in range(22):
        if i % 2:
            continue
        a0 = 0.18 + i / 22 * (math.pi - 0.36)
        a1 = 0.18 + (i + 0.75) / 22 * (math.pi - 0.36)
        c.line(512 + 268 * math.cos(a0), 716 + 124 * math.sin(a0),
               512 + 268 * math.cos(a1), 716 + 124 * math.sin(a1),
               9, (255, 246, 220))
    # fluff spilling over the front rim
    puff(c, 282, 796, 38, rng)
    puff(c, 742, 796, 38, rng)

    # ---- evidence ON the dog ----------------------------------------------
    puff(c, 446, 206, 44, rng)                            # fluff crown
    puff(c, 532, 192, 34, rng)
    puff(c, 660, 300, 40, rng)                            # stuck to right ear
    puff(c, 348, 496, 34, rng)                            # stuck to left ear tip
    puff(c, 548, 408, 22, rng)                            # on the nose
    puff(c, 512, 586, 34, rng)                            # on the chest
    puff(c, 428, 742, 30, rng)                            # on a front leg

    # ---- fluff everywhere else --------------------------------------------
    puff(c, 138, 492, 46, rng)                            # left arm drift
    puff(c, 886, 492, 46, rng)                            # right arm drift
    puff(c, 196, 700, 40, rng)
    puff(c, 828, 700, 40, rng)
    puff(c, 168, 902, 58, rng)                            # floor drifts
    puff(c, 300, 940, 46, rng)
    puff(c, 856, 902, 58, rng)
    puff(c, 724, 940, 46, rng)
    puff(c, 512, 952, 40, rng)
    # floating puffs still in the air
    for cx, cy, r in [(150, 180, 34), (262, 108, 26), (96, 330, 28),
                      (330, 240, 22), (716, 268, 24), (928, 300, 30),
                      (196, 452, 20), (838, 420, 20)]:
        puff(c, cx, cy, r, rng)
    # tiny stray bits
    for _ in range(46):
        x = rng.uniform(40, 984)
        y = rng.uniform(60, 980)
        if 330 < x < 694 and 180 < y < 560:
            continue
        c.circle(x, y, rng.uniform(4, 9), FLUFF)

    # ---- speech bubble: the denial ----------------------------------------
    c.poly([(648, 178), (596, 252), (706, 190)], INK)     # tail outline
    c.poly([(650, 172), (610, 238), (700, 184)], FLUFF)
    c.rrect(552, 28, 992, 196, 44, INK)
    c.rrect(562, 38, 982, 186, 38, FLUFF)
    draw_text(c, "What", 602, 58, 6.6, INK)
    draw_text(c, "explosion?", 578, 118, 6.6, INK)

    return c


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    rgb = scene().downsample()
    write_png(os.path.join(out_dir, "entry.png"), rgb)


if __name__ == "__main__":
    main()
