#!/usr/bin/env python3
"""Editorial cartoon: a golden retriever denies everything.

Stdlib-only renderer. Draws at 2x and box-downsamples for anti-aliasing,
then writes a 1024x1024 PNG with a hand-rolled zlib encoder.
"""
import math
import os
import struct
import zlib

SS = 2
W = H = 1024
CW, CH = W * SS, H * SS
px = bytearray(CW * CH * 3)

# palette
INK = (58, 38, 28)
WALL_TOP = (250, 231, 199)
WALL_BOT = (243, 205, 158)
FLOOR = (176, 118, 72)
FLOOR_D = (150, 96, 56)
RUG = (196, 84, 70)
RUG_D = (168, 64, 54)
SOFA = (38, 110, 116)
SOFA_D = (27, 82, 90)
SOFA_L = (62, 138, 142)
CUSH = (52, 128, 132)
FLUFF = (255, 252, 244)
FLUFF_S = (214, 222, 228)
GOLD = (232, 164, 76)
GOLD_D = (196, 124, 48)
GOLD_DD = (160, 94, 36)
CREAM = (252, 226, 178)
NOSE = (52, 34, 30)
PINK = (238, 150, 140)
RED = (196, 58, 48)


class Rng:
    def __init__(self, seed):
        self.s = seed & 0xFFFFFFFF

    def next(self):
        self.s = (self.s * 1664525 + 1013904223) & 0xFFFFFFFF
        return self.s / 4294967296.0

    def range(self, a, b):
        return a + (b - a) * self.next()


rng = Rng(20261215)


def put(x, y, c):
    if 0 <= x < CW and 0 <= y < CH:
        i = (y * CW + x) * 3
        px[i:i + 3] = bytes(c)


def hline(x0, x1, y, c):
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    px[i:i + (x1 - x0 + 1) * 3] = bytes(c) * (x1 - x0 + 1)


def rect(x, y, w, h, c):
    for yy in range(int(y * SS), int((y + h) * SS)):
        hline(int(x * SS), int((x + w) * SS) - 1, yy, c)


def ellipse(cx, cy, rx, ry, c):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry)
    for y in range(y0, y1 + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        hline(int(cx - dx), int(cx + dx), y, c)


def circle(cx, cy, r, c):
    ellipse(cx, cy, r, r, c)


def polygon(pts, c):
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            hline(int(nodes[i]), int(nodes[i + 1]), y, c)


def line(x1, y1, x2, y2, w, c):
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist * SS / 2))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, c)


def polyline(pts, w, c, close=False):
    seq = list(pts) + ([pts[0]] if close else [])
    for a, b in zip(seq, seq[1:]):
        line(a[0], a[1], b[0], b[1], w, c)


def arc(cx, cy, rx, ry, a0, a1, w, c):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 4))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], w, c)
        prev = p


def rrect(x, y, w, h, r, c):
    rect(x + r, y, w - 2 * r, h, c)
    rect(x, y + r, w, h - 2 * r, c)
    for cx, cy in [(x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)]:
        circle(cx, cy, r, c)


def outlined_ellipse(cx, cy, rx, ry, fill, ow=5):
    ellipse(cx, cy, rx + ow, ry + ow, INK)
    ellipse(cx, cy, rx, ry, fill)


def fluff(cx, cy, r, seed_bump=0):
    """One stuffing puff: shadowed cluster of white lobes."""
    local = Rng(9000 + int(cx * 7 + cy * 13) + seed_bump)
    lobes = []
    for _ in range(7):
        a = local.range(0, math.tau)
        d = local.range(0, r * 0.55)
        lobes.append((cx + d * math.cos(a), cy + d * math.sin(a) * 0.7,
                      r * local.range(0.42, 0.62)))
    for x, y, rr in lobes:
        circle(x, y + r * 0.14, rr, FLUFF_S)
    for x, y, rr in lobes:
        circle(x, y, rr, FLUFF)
    # wispy stuffing strands so it reads as filling, not bath foam
    for _ in range(6):
        a = local.range(0, math.tau)
        x = cx + r * 0.5 * math.cos(a)
        y = cy + r * 0.34 * math.sin(a)
        arc(x, y, r * 0.3, r * 0.18, a, a + 1.9, 3, FLUFF_S)
    arc(cx - r * 0.2, cy + r * 0.05, r * 0.45, r * 0.3,
        math.pi * 0.15, math.pi * 0.75, 3, FLUFF_S)


def paw_print(cx, cy, s, c):
    ellipse(cx, cy, 13 * s, 10 * s, c)
    for dx, dy in [(-16, -12), (-6, -17), (6, -17), (16, -12)]:
        ellipse(cx + dx * s, cy + dy * s, 5.5 * s, 7 * s, c)


def background():
    for y in range(H):
        t = y / H
        c = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                  for i in range(3))
        rect(0, y, W, 1, c)
    # skirting + floor
    rect(0, 806, W, 14, (226, 188, 140))
    rect(0, 820, W, 204, FLOOR)
    for i, y in enumerate(range(820, 1024, 42)):
        rect(0, y, W, 4, FLOOR_D)
        for x in range((i * 173) % 340, W, 340):
            rect(x, y, 4, 42, FLOOR_D)
    # rug
    ellipse(512, 946, 470, 86, RUG_D)
    ellipse(512, 940, 452, 78, RUG)
    ellipse(512, 940, 380, 58, (206, 100, 84))
    # tilted picture frame, knocked crooked by the blast
    cx, cy, ang = 158, 168, -0.16
    def rot(x, y):
        return (cx + x * math.cos(ang) - y * math.sin(ang),
                cy + x * math.sin(ang) + y * math.cos(ang))
    polygon([rot(-92, -72), rot(92, -72), rot(92, 72), rot(-92, 72)],
            (122, 78, 44))
    polygon([rot(-76, -56), rot(76, -56), rot(76, 56), rot(-76, 56)],
            (168, 214, 220))
    polygon([rot(-76, 56), rot(-20, -6), rot(22, 30), rot(48, 2),
             rot(76, 56)], (96, 156, 104))
    p = rot(44, -34)
    circle(p[0], p[1], 17, (250, 206, 92))
    # wall clock, hands at the moment of the crime
    outlined_ellipse(922, 292, 50, 50, (255, 250, 238), 6)
    for a in range(12):
        t = a * math.tau / 12
        line(922 + 38 * math.cos(t), 292 + 38 * math.sin(t),
             922 + 45 * math.cos(t), 292 + 45 * math.sin(t), 4, INK)
    line(922, 292, 922, 260, 6, INK)
    line(922, 292, 948, 306, 6, INK)
    circle(922, 292, 6, RED)


def sofa():
    # legs
    for x in (150, 836):
        polygon([(x, 812), (x + 34, 812), (x + 28, 884), (x + 6, 884)],
                (96, 58, 34))
    # backrest
    rrect(104, 318, 816, 356, 64, INK)
    rrect(112, 326, 800, 340, 58, SOFA)
    # back cushions: two intact, middle one burst
    for x in (150, 618):
        rrect(x, 356, 256, 268, 40, INK)
        rrect(x + 6, 362, 244, 256, 38, SOFA_D)
        rrect(x + 14, 370, 228, 240, 34, CUSH)
        arc(x + 128, 490, 92, 92, math.pi * 1.15, math.pi * 1.85, 5, SOFA_L)
        circle(x + 128, 496, 9, SOFA_D)
    # burst middle back cushion: dark cavity + torn flaps
    rrect(414, 356, 196, 268, 40, SOFA_D)
    ellipse(512, 492, 92, 118, (18, 52, 58))
    # seat base
    rrect(104, 636, 816, 196, 44, INK)
    rrect(112, 644, 800, 180, 40, SOFA)
    # seat cushions left/right intact
    for x in (150, 640):
        rrect(x, 628, 234, 108, 34, SOFA_D)
        rrect(x + 8, 636, 218, 92, 30, CUSH)
    # exploded seat cushion crater under the dog
    ellipse(512, 700, 196, 74, (18, 52, 58))
    ellipse(512, 692, 178, 62, (24, 66, 72))
    # torn fabric flaps around crater, wide enough to peek past the dog
    flap = [(262, 690), (330, 612), (356, 682), (420, 606), (438, 680),
            (512, 618), (580, 682), (640, 608), (664, 684), (728, 620),
            (762, 700), (680, 748), (560, 720), (452, 750), (340, 730)]
    polygon(flap, SOFA_L)
    polyline(flap, 6, INK, close=True)
    # pale lining inside the tear
    lining = [(300, 688), (356, 640), (380, 690), (448, 640), (470, 692),
              (548, 692), (596, 644), (628, 694), (700, 648), (722, 696),
              (640, 724), (452, 726), (356, 716)]
    polygon(lining, (238, 226, 196))
    # stitching dashes along the burst seam
    for i in range(11):
        x = 292 + i * 44
        line(x, 676 + (i % 2) * 18, x + 20, 666 + (i % 2) * 18, 5,
             (250, 230, 170))
    # burst seam zigzag splitting the left seat cushion, stuffing spilling
    seam = [(196, 668), (238, 648), (262, 684), (302, 652), (330, 690),
            (368, 660)]
    polyline(seam, 7, INK)
    polyline([(x, y + 12) for x, y in seam], 4, (250, 230, 170))
    # arms
    for x in (64, 824):
        rrect(x, 468, 136, 356, 58, INK)
        rrect(x + 8, 476, 120, 340, 52, SOFA)
        ellipse(x + 68, 512, 46, 30, SOFA_L)
    # deflated cushion cover slumped on the floor, mouth gaping open
    cover = [(742, 882), (884, 866), (934, 918), (886, 964), (762, 962),
             (720, 922)]
    polygon(cover, INK)
    polygon([(x + (6 if x < 826 else -6), y + (6 if y < 920 else -6))
             for x, y in cover], (74, 156, 158))
    ellipse(842, 904, 62, 24, (18, 52, 58))
    ellipse(842, 900, 52, 17, (238, 226, 196))
    for i in range(5):
        line(764 + i * 34, 942, 782 + i * 34, 938, 4, (250, 230, 170))


def dog_body():
    # haunches
    outlined_ellipse(392, 712, 104, 118, GOLD, 5)
    outlined_ellipse(632, 712, 104, 118, GOLD, 5)
    # torso: proud upright chest
    polygon([(408, 452), (616, 452), (668, 700), (640, 800),
             (384, 800), (356, 700)], INK)
    polygon([(416, 458), (608, 458), (656, 698), (630, 790),
             (394, 790), (368, 698)], GOLD)
    # cream chest feathering (teardrop bib, zigzag hem)
    bib = [(478, 466), (546, 466), (574, 560), (584, 646), (556, 616),
           (538, 672), (512, 626), (486, 672), (468, 616), (440, 646),
           (450, 560)]
    polygon(bib, CREAM)
    # red collar across the top of the chest
    arc(512, 440, 108, 46, math.pi * 0.14, math.pi * 0.86, 21, INK)
    arc(512, 440, 108, 46, math.pi * 0.14, math.pi * 0.86, 14, RED)
    outlined_ellipse(512, 492, 15, 15, (246, 198, 84), 4)
    # fur strokes
    local = Rng(4242)
    for _ in range(46):
        x = local.range(386, 638)
        y = local.range(500, 770)
        line(x, y, x + local.range(-6, 6), y + local.range(16, 30), 4,
             GOLD_D)
    # straight front leg (viewer left): rounded capsule, paw ON fluff
    line(448, 624, 448, 786, 88, INK)
    line(448, 624, 448, 786, 72, GOLD)
    line(426, 640, 426, 770, 20, GOLD_D)
    for _ in range(9):
        x = 436 + rng.range(0, 30)
        y = 656 + rng.range(0, 104)
        line(x, y, x + 3, y + 22, 4, GOLD_D)
    outlined_ellipse(448, 804, 54, 32, GOLD, 5)
    for dx in (-26, 0, 26):
        line(448 + dx, 784, 448 + dx, 806, 5, GOLD_DD)
    # raised oath paw (viewer right): thick foreleg, paw clear of the ear
    line(600, 652, 716, 584, 88, INK)
    line(600, 652, 716, 584, 72, GOLD)
    line(716, 584, 748, 446, 84, INK)
    line(716, 584, 748, 446, 68, GOLD)
    # paw pad facing viewer, big and unmistakable
    outlined_ellipse(756, 402, 56, 68, GOLD, 6)
    ellipse(756, 432, 29, 23, PINK)
    for dx, dy in [(-38, 366), (-14, 352), (12, 352), (38, 366)]:
        ellipse(756 + dx, dy, 12, 16, PINK)


def dog_head():
    # floppy ears behind head
    for sgn in (-1, 1):
        cx = 512 + sgn * 134
        # rounded floppy ear: overlapping discs down a gentle curve
        for i in range(13):
            t = i / 12
            ex = cx + sgn * (30 * math.sin(t * math.pi * 0.8))
            ey = 226 + 196 * t
            circle(ex, ey, 62 - 18 * t + 6, INK)
        for i in range(13):
            t = i / 12
            ex = cx + sgn * (30 * math.sin(t * math.pi * 0.8))
            ey = 226 + 196 * t
            circle(ex, ey, 62 - 18 * t, GOLD_D)
        local = Rng(777 + sgn)
        for _ in range(16):
            x = cx + sgn * local.range(-6, 44)
            y = local.range(270, 440)
            line(x, y, x + sgn * 4, y + 26, 5, GOLD_DD)
    # skull
    outlined_ellipse(512, 318, 148, 138, GOLD, 6)
    # forehead blaze
    ellipse(512, 252, 52, 62, (240, 186, 104))
    # cheeks
    ellipse(428, 386, 58, 52, (240, 186, 104))
    ellipse(596, 386, 58, 52, (240, 186, 104))
    # muzzle, held high
    outlined_ellipse(512, 402, 86, 62, CREAM, 5)
    # nose
    ellipse(512, 368, 34, 24, NOSE)
    ellipse(500, 360, 11, 7, (120, 92, 84))
    # flat, smug, denying mouth; one corner ticks up
    line(512, 392, 512, 414, 6, INK)
    arc(484, 402, 30, 16, math.pi * 0.08, math.pi * 0.62, 6, INK)
    arc(542, 400, 30, 16, math.pi * 0.42, math.pi * 0.95, 6, INK)
    # eyes: heavy lids, pupils slid sideways in denial
    for sgn in (-1, 1):
        cx = 512 + sgn * 68
        ellipse(cx, 306, 30, 26, (255, 250, 240))
        circle(cx - 13, 310, 15, (40, 26, 20))
        circle(cx - 18, 304, 5, (255, 255, 255))
        # lid line sweeping down = unimpressed
        arc(cx, 296, 33, 26, math.pi * 1.02, math.pi * 1.98, 8, GOLD_DD)
        line(cx - 32, 292, cx + 32, 286, 7, GOLD_DD)
        # raised innocent brow
        arc(cx, 262, 34, 18, math.pi * 1.12, math.pi * 1.88, 7, GOLD_DD)
    # blush of innocence
    ellipse(408, 368, 22, 13, (244, 172, 140))
    ellipse(616, 368, 22, 13, (244, 172, 140))


def evidence():
    # fluff wig: powdered-wig arc of puffs + side curls over the ears
    for i, a in enumerate([i * math.pi / 8 for i in range(9)]):
        x = 512 - 128 * math.cos(a)
        y = 236 - 62 * math.sin(a)
        fluff(x, y, 40, i * 31)
    fluff(512, 168, 48, 5)
    for sgn in (-1, 1):
        fluff(512 + sgn * 146, 292, 36, sgn * 17)
        fluff(512 + sgn * 152, 352, 32, sgn * 23)
    # fluff moustache under the nose
    fluff(462, 428, 26, 91)
    fluff(562, 428, 26, 97)
    # cushion care-tag dangling from mouth corner
    tag = [(578, 420), (624, 436), (612, 492), (566, 476)]
    polygon(tag, INK)
    polygon([(582, 428), (616, 440), (607, 484), (574, 472)],
            (255, 252, 244))
    line(586, 444, 608, 452, 4, RED)
    line(584, 456, 604, 463, 4, (120, 120, 130))
    line(582, 468, 600, 474, 4, (120, 120, 130))
    # a single feather stuck to the chest
    arc(560, 560, 16, 42, math.pi * 0.4, math.pi * 1.5, 5, FLUFF_S)
    line(548, 596, 566, 522, 4, FLUFF_S)


def fluff_field():
    # torn cushion flaps kicked out sideways, lining showing, past the dog
    for sgn in (-1, 1):
        base = 512 + sgn * 150
        tip = 512 + sgn * 292
        flap = [(base, 618), (tip, 576), (512 + sgn * 238, 668),
                (tip - sgn * 18, 726), (base, 716)]
        polygon(flap, INK)
        inner = [(x - sgn * 8, y + (8 if y < 650 else -8)) for x, y in flap]
        polygon(inner, (74, 156, 158))
        lining = [(base + sgn * 26, 634), (512 + sgn * 248, 606),
                  (512 + sgn * 222, 664), (base + sgn * 30, 696)]
        polygon(lining, (238, 226, 196))
        for i in range(4):
            x = base + sgn * (34 + i * 44)
            line(x, 646 + i * 6, x + sgn * 20, 640 + i * 6, 5,
                 (250, 230, 170))
    # stuffing volcano erupting behind both shoulders
    fluff(322, 516, 46)
    fluff(702, 516, 46)
    fluff(316, 606, 40)
    fluff(708, 606, 40)
    # mound the dog is planted in
    for x, y, r in [(352, 742, 62), (430, 776, 70), (512, 792, 76),
                    (596, 776, 70), (672, 742, 62), (300, 700, 44),
                    (724, 700, 44)]:
        fluff(x, y, r)
    # planted paw back on top of the mound
    outlined_ellipse(448, 800, 54, 32, GOLD, 5)
    for dx in (-26, 0, 26):
        line(448 + dx, 780, 448 + dx, 802, 5, GOLD_DD)
    # puffs on sofa arms and back
    fluff(132, 470, 42)
    fluff(892, 470, 42)
    fluff(212, 372, 34)
    fluff(150, 664, 36)
    fluff(874, 664, 36)
    # airborne puffs with motion ticks
    for x, y, r in [(196, 262, 34), (828, 250, 38), (268, 150, 26),
                    (758, 118, 24), (112, 420, 28), (918, 408, 28)]:
        fluff(x, y, r)
        line(x - r - 26, y + 8, x - r - 6, y + 4, 5, (214, 170, 120))
        line(x + r + 6, y - 6, x + r + 26, y - 12, 5, (214, 170, 120))
    # floor drifts + paw-print trail leading away, then back
    for x, y, r in [(168, 900, 58), (300, 946, 66), (724, 946, 58),
                    (512, 968, 60)]:
        fluff(x, y, r)
    fluff(842, 892, 40)
    for x, y, s in [(392, 896, 1.0), (330, 930, 1.1), (632, 896, 1.0),
                    (694, 930, 1.1)]:
        paw_print(x, y, s, (242, 214, 188))
    # scattered single feathers
    local = Rng(31337)
    for _ in range(26):
        x = local.range(70, 954)
        y = local.range(120, 960)
        if 340 < x < 684 and 140 < y < 830:
            continue
        a = local.range(0, math.tau)
        line(x, y, x + 20 * math.cos(a), y + 20 * math.sin(a), 4, FLUFF)
        line(x, y, x + 20 * math.cos(a), y + 20 * math.sin(a), 2, FLUFF_S)


FONT = {
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    " ": ["00000"] * 7,
}


def speech():
    # deadpan denial bubble, tail to the dog's head
    polygon([(742, 148), (668, 262), (800, 160)], INK)
    polygon([(748, 142), (682, 248), (798, 150)], (255, 252, 244))
    outlined_ellipse(828, 104, 172, 72, (255, 252, 244), 6)
    text = "NOT ME."
    scale = 7
    tw = len(text) * 6 * scale - scale
    x0 = 828 - tw // 2
    y0 = 104 - 7 * scale // 2
    for ci, ch in enumerate(text):
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    rect(x0 + (ci * 6 + gx) * scale, y0 + gy * scale,
                         scale, scale, INK)


def render():
    background()
    sofa()
    # stuffing volcano behind the dog, erupting from burst back cushion
    for x, y, r in [(428, 420, 52), (596, 420, 52), (512, 384, 58),
                    (392, 500, 46), (632, 500, 46)]:
        fluff(x, y, r)
    dog_body()
    dog_head()
    evidence()
    fluff_field()
    speech()


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * CW * 3
        r1 = (2 * y + 1) * CW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3] + 2) >> 2
            out[j + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] +
                          px[i1 + 4] + 2) >> 2
            out[j + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] +
                          px[i1 + 5] + 2) >> 2
    return bytes(out)


def write_png(path, rgb):
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3]
                   for y in range(H))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    render()
    os.makedirs("/output", exist_ok=True)
    write_png("/output/entry.png", downsample())


if __name__ == "__main__":
    main()
