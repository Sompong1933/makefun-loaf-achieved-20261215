#!/usr/bin/env python3
"""Loaf Achieved — a flour-dusted robot's first sourdough.

One picture, one joke: a tiny kitchen robot, white with flour from a bag it
clearly lost a fight with, hoists a hilariously lopsided sourdough overhead
like a trophy. The loaf leans, sags over the edge of its board, and wears a
tiny summit flag — while one of the robot's feet slides in the spilled flour.
Pure standard library: the scene is rasterised by hand (scanline shapes,
2x supersampling) and written as a 1024x1024 PNG to /output/entry.png.
"""

import math
import os
import random
import struct
import sys
import zlib

S = 2                      # supersample factor
W = H = 1024 * S


def C(hexs):
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))


INK = C("3a2a22")
CREAM = C("fff6e8")
FLOUR = C("ffffff")


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def span(self, y, x0, x1, col, alpha=1.0):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(round(x0)))
        x1 = min(self.w - 1, int(round(x1)))
        if x1 < x0:
            return
        row = y * self.w * 3
        if alpha >= 0.82:
            self.px[row + x0 * 3:row + (x1 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
        else:
            ia = 1.0 - alpha
            for x in range(x0, x1 + 1):
                i = row + x * 3
                self.px[i] = int(self.px[i] * ia + col[0] * alpha)
                self.px[i + 1] = int(self.px[i + 1] * ia + col[1] * alpha)
                self.px[i + 2] = int(self.px[i + 2] * ia + col[2] * alpha)

    def rect(self, x, y, w, h, col, alpha=1.0):
        for yy in range(int(y), int(y + h)):
            self.span(yy, x, x + w - 1, col, alpha)

    def vgrad(self, x, y, w, h, top, bot):
        for i in range(int(h)):
            t = i / max(1, h - 1)
            self.span(int(y) + i, x, x + w - 1, mix(top, bot, t))

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(yy, cx - dx, cx + dx, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=1.0):
        r = min(r, w / 2, h / 2)
        for yy in range(int(y), int(y + h)):
            if yy < y + r:
                dy = (y + r) - yy
                inset = r - math.sqrt(max(0.0, r * r - dy * dy))
            elif yy > y + h - r:
                dy = yy - (y + h - r)
                inset = r - math.sqrt(max(0.0, r * r - dy * dy))
            else:
                inset = 0
            self.span(yy, x + inset, x + w - 1 - inset, col, alpha)

    def poly(self, pts, col, alpha=1.0):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    nodes.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(yy, nodes[i], nodes[i + 1], col, alpha)

    def line(self, x0, y0, x1, y1, width, col, alpha=1.0):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / (width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                         width / 2, width / 2, col, alpha)

    def arc(self, cx, cy, r, a0, a1, width, col, alpha=1.0, ry=None):
        ry = r if ry is None else ry
        steps = max(8, int(abs(a1 - a0) * max(r, ry) / (width * 0.35)))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.ellipse(cx + r * math.cos(a), cy + ry * math.sin(a),
                         width / 2, width / 2, col, alpha)


class Painter:
    """Draws in 1024-space, scales to the supersampled canvas."""

    def __init__(self, cv):
        self.cv = cv

    def rect(self, x, y, w, h, col, a=1.0):
        self.cv.rect(x * S, y * S, w * S, h * S, col, a)

    def vgrad(self, x, y, w, h, top, bot):
        self.cv.vgrad(x * S, y * S, w * S, h * S, top, bot)

    def ell(self, cx, cy, rx, ry, col, a=1.0):
        self.cv.ellipse(cx * S, cy * S, rx * S, ry * S, col, a)

    def rr(self, x, y, w, h, r, col, a=1.0):
        self.cv.rrect(x * S, y * S, w * S, h * S, r * S, col, a)

    def poly(self, pts, col, a=1.0):
        self.cv.poly([(x * S, y * S) for x, y in pts], col, a)

    def line(self, x0, y0, x1, y1, w, col, a=1.0):
        self.cv.line(x0 * S, y0 * S, x1 * S, y1 * S, w * S, col, a)

    def arc(self, cx, cy, r, a0, a1, w, col, a=1.0, ry=None):
        self.cv.arc(cx * S, cy * S, r * S, a0, a1, w * S, col, a,
                    None if ry is None else ry * S)

    def blob(self, cx, cy, r, col, a=1.0, seed=1, squash=0.72):
        """Irregular flour splodge: overlapping soft ellipses."""
        rng = random.Random(seed)
        for _ in range(9):
            ang = rng.uniform(0, 6.283)
            d = rng.uniform(0, r * 0.55)
            rr = r * rng.uniform(0.38, 0.72)
            self.ell(cx + d * math.cos(ang), cy + d * math.sin(ang) * squash,
                     rr, rr * squash, col, a)


def draw():
    cv = Canvas(W, H)
    p = Painter(cv)
    rng = random.Random(20261215)

    # ---- warm kitchen wall -------------------------------------------
    p.vgrad(0, 0, 1024, 1024, C("f7d9ae"), C("e8a06b"))
    # soft spotlight behind the hero
    for r, a in [(430, 0.09), (345, 0.11), (265, 0.13)]:
        p.ell(512, 470, r, r * 0.92, C("fff3d6"), a)
    # wall tiles (faint)
    for gx in range(0, 1025, 128):
        p.line(gx, 0, gx, 790, 3, C("ffffff"), 0.13)
    for gy in range(0, 791, 128):
        p.line(0, gy, 1024, gy, 3, C("ffffff"), 0.13)

    # window, top left, morning light
    p.rr(56, 64, 216, 262, 18, C("8a5a3b"))
    p.rr(72, 80, 184, 230, 12, C("ffe9b8"))
    p.ell(150, 150, 44, 44, C("ffd66e"))
    p.ell(196, 128, 52, 24, C("fff6dd"), 0.9)
    p.ell(116, 196, 58, 26, C("fff6dd"), 0.8)
    p.line(164, 80, 164, 310, 10, C("8a5a3b"))
    p.line(72, 195, 256, 195, 10, C("8a5a3b"))
    p.poly([(272, 90), (560, 330), (470, 470), (272, 320)], C("ffedb8"), 0.16)

    # shelf with jars, top right (kept simple, out of the joke's way)
    p.rr(742, 238, 238, 18, 8, C("8a5a3b"))
    for jx, jw, jh, jc in [(762, 52, 78, "d96c4f"), (830, 44, 62, "7fb069"),
                           (888, 56, 88, "e9c46a")]:
        p.rr(jx, 238 - jh, jw, jh, 12, C(jc))
        p.rr(jx + 4, 238 - jh - 14, jw - 8, 16, 6, C("6b4226"))
        p.rr(jx + 9, 238 - jh + 14, 12, jh - 30, 6, C("ffffff"), 0.35)
    # hanging pan
    p.line(892, 330, 892, 392, 8, C("6b4226"))
    p.ell(892, 438, 52, 52, C("5b6670"))
    p.ell(892, 438, 40, 40, C("78838d"))
    p.ell(878, 424, 14, 10, C("ffffff"), 0.35)
    # bunting
    p.arc(512, -160, 560, 0.35 * math.pi, 0.65 * math.pi, 4, C("8a5a3b"), 0.7)
    for i, bc in enumerate(["d96c4f", "e9c46a", "7fb069", "4fa3a5", "d96c4f"]):
        bx = 356 + i * 78
        by = 58 + 26 * math.sin(i / 4 * math.pi)
        p.poly([(bx, by), (bx + 44, by + 4), (bx + 22, by + 46)], C(bc))

    # ---- counter / floor ---------------------------------------------
    p.vgrad(0, 788, 1024, 236, C("a9714b"), C("7c4f30"))
    p.rect(0, 788, 1024, 14, C("c98d5f"))
    for gx in range(40, 1024, 170):
        p.line(gx, 820, gx - 60, 1024, 4, C("000000"), 0.12)
    # rug
    p.ell(512, 952, 360, 58, C("b5524a"))
    p.ell(512, 952, 316, 46, C("c96a5e"))
    p.ell(512, 952, 250, 34, C("b5524a"))

    # hero shadow
    p.ell(512, 934, 250, 34, C("000000"), 0.22)

    # ---- spilled flour on the floor ----------------------------------
    p.blob(300, 918, 120, FLOUR, 0.95, seed=7, squash=0.30)
    p.blob(700, 936, 95, FLOUR, 0.9, seed=8, squash=0.28)
    p.blob(512, 958, 150, FLOUR, 0.55, seed=9, squash=0.24)
    for _ in range(46):  # stray dust specks
        p.ell(rng.uniform(90, 940), rng.uniform(820, 990),
              rng.uniform(2, 6), rng.uniform(1.5, 4), FLOUR, rng.uniform(0.35, 0.9))

    # tipped-over flour bag, left — the opponent it lost to
    p.poly([(128, 902), (150, 792), (258, 768), (292, 884), (238, 918), (160, 922)],
           C("e8dcc4"))
    p.poly([(150, 792), (258, 768), (268, 812), (160, 836)], C("d9c8a6"))
    p.ell(272, 872, 58, 30, FLOUR)                      # flour pouring out
    p.blob(318, 896, 62, FLOUR, 0.95, seed=11, squash=0.4)
    p.rr(168, 826, 76, 52, 8, C("d96c4f"))              # label
    p.ell(206, 852, 20, 15, C("fff3d6"))
    p.line(196, 866, 206, 840, 5, C("e9c46a"))          # wheat stalk hint
    p.line(216, 866, 206, 840, 5, C("e9c46a"))
    # rolling pin, right
    p.line(742, 884, 884, 842, 34, C("d9a066"))
    p.line(724, 890, 748, 882, 16, C("8a5a3b"))
    p.line(878, 844, 906, 836, 16, C("8a5a3b"))
    p.blob(812, 858, 40, FLOUR, 0.75, seed=12, squash=0.5)
    # two eggs, one cracked
    p.ell(902, 922, 30, 38, C("fff6e8"))
    p.ell(902, 922, 30, 38, C("000000"), 0.0)
    p.ell(838, 940, 34, 18, FLOUR, 0.9)
    p.ell(838, 934, 17, 13, C("f4a259"))
    p.poly([(806, 928), (826, 912), (840, 928), (856, 914), (870, 930),
            (852, 942), (820, 942)], C("fff6e8"))

    # ---- robot legs (one foot sliding in flour) ----------------------
    metal = C("4fa3a5")
    metal_d = C("35787c")
    metal_l = C("8fd0cf")
    # left leg planted, knee bent with effort
    p.line(468, 812, 442, 884, 34, metal_d)
    p.line(442, 884, 452, 928, 30, metal)
    p.ell(442, 884, 24, 24, metal_l)
    p.rr(408, 922, 92, 30, 14, C("2f5d60"))
    p.rr(408, 922, 92, 12, 6, metal_l)
    # right leg skidding out sideways
    p.line(566, 812, 648, 872, 34, metal_d)
    p.line(648, 872, 706, 908, 30, metal)
    p.ell(648, 872, 24, 24, metal_l)
    p.poly([(676, 896), (770, 884), (782, 916), (690, 934)], C("2f5d60"))
    # skid marks in the flour
    for i in range(3):
        p.arc(700, 930, 60 + i * 22, 1.15 * math.pi, 1.62 * math.pi, 6,
              C("d9c8a6"), 0.8, ry=22 + i * 8)
    p.blob(724, 928, 46, FLOUR, 0.9, seed=13, squash=0.35)

    # ---- robot body ---------------------------------------------------
    p.rr(398, 596, 228, 238, 88, metal)                 # torso
    p.rr(398, 596, 228, 238, 88, C("000000"), 0.0)
    p.ell(452, 660, 52, 84, metal_l, 0.55)              # sheen
    p.ell(590, 790, 58, 40, metal_d, 0.45)              # shade
    # belly dial (heart meter, pegged at proud)
    p.ell(512, 812, 30, 30, C("fff3d6"))
    p.ell(512, 812, 30, 30, C("000000"), 0.0)
    p.arc(512, 812, 21, math.pi, 2 * math.pi, 6, C("d96c4f"))
    p.line(512, 812, 528, 796, 6, INK)
    p.ell(512, 812, 6, 6, INK)

    # apron, dusted white, with flour handprints
    p.poly([(446, 636), (578, 636), (606, 828), (418, 828)], CREAM)
    p.poly([(446, 636), (578, 636), (586, 700), (438, 700)], C("f3e3c2"))
    p.line(446, 640, 420, 600, 12, CREAM)               # straps
    p.line(578, 640, 604, 600, 12, CREAM)
    p.rr(472, 752, 80, 56, 10, C("f3e3c2"))             # pocket
    p.line(472, 766, 552, 766, 5, C("d9c8a6"))
    p.ell(500, 786, 11, 11, C("d96c4f")); p.ell(524, 786, 11, 11, C("d96c4f"))
    p.poly([(490, 792), (534, 792), (512, 818)], C("d96c4f"))
    p.blob(478, 712, 42, FLOUR, 0.95, seed=21, squash=0.8)
    p.blob(556, 776, 36, FLOUR, 0.9, seed=22, squash=0.8)
    p.blob(512, 660, 30, FLOUR, 0.85, seed=23, squash=0.7)
    for hx, hy in [(478, 712), (556, 776)]:             # handprints
        p.ell(hx, hy, 13, 15, C("e6d7ba"))
        for f in range(4):
            p.ell(hx - 14 + f * 9, hy - 20, 4.5, 9, C("e6d7ba"))

    # ---- arms hoisting overhead --------------------------------------
    # left arm up to the board
    p.line(416, 640, 340, 520, 38, metal_d)
    p.line(340, 520, 366, 402, 34, metal)
    p.ell(340, 520, 27, 27, metal_l)
    # right arm up, a bit higher (the loaf leans that way)
    p.line(608, 640, 688, 512, 38, metal_d)
    p.line(688, 512, 664, 384, 34, metal)
    p.ell(688, 512, 27, 27, metal_l)
    # flour dust on the arms
    p.blob(352, 470, 26, FLOUR, 0.85, seed=31)
    p.blob(680, 452, 24, FLOUR, 0.85, seed=32)

    # ---- head ---------------------------------------------------------
    p.rr(392, 408, 240, 208, 92, metal)
    p.ell(452, 478, 56, 76, metal_l, 0.5)
    p.ell(596, 578, 52, 34, metal_d, 0.4)
    # ear caps / antenna with a flour puff on top
    p.ell(392, 512, 26, 36, metal_d)
    p.ell(632, 512, 26, 36, metal_d)
    p.ell(392, 512, 13, 20, C("e9c46a"))
    p.ell(632, 512, 13, 20, C("e9c46a"))
    # face screen
    p.rr(424, 440, 176, 140, 62, C("22333b"))
    p.ell(468, 478, 40, 26, C("ffffff"), 0.10)
    # flour splodge across the face (the fight, lost)
    p.blob(566, 462, 44, FLOUR, 0.92, seed=41, squash=0.75)
    p.blob(448, 556, 30, FLOUR, 0.8, seed=42, squash=0.7)
    # eyes: left big and glowing, right squinting with pride
    p.ell(478, 502, 27, 34, C("ffe98a"))
    p.ell(478, 506, 14, 20, C("f4a259"))
    p.ell(470, 490, 8, 10, FLOUR)
    p.arc(552, 508, 24, 1.08 * math.pi, 1.92 * math.pi, 11, C("ffe98a"))
    # proud brows
    p.arc(478, 462, 30, 1.15 * math.pi, 1.8 * math.pi, 8, C("ffe98a"), 0.9)
    # open grin, one tooth
    p.poly([(484, 540), (548, 540), (540, 574), (492, 574)], C("7c3f2c"))
    p.rr(502, 540, 20, 14, 4, FLOUR)
    p.ell(516, 568, 16, 8, C("e88ca0"))
    # rosy cheeks (one through the flour)
    p.ell(448, 542, 20, 13, C("f2a49b"), 0.85)
    p.ell(582, 542, 20, 13, C("f2a49b"), 0.7)
    # chef hat knocked clean off by the board, fallen in the flour
    p.ell(318, 852, 62, 20, C("000000"), 0.15)
    p.ell(282, 828, 42, 36, CREAM)
    p.ell(326, 814, 48, 42, CREAM)
    p.ell(364, 832, 38, 32, CREAM)
    p.poly([(268, 846), (380, 838), (386, 872), (274, 880)], C("f3e3c2"))
    p.blob(326, 820, 32, FLOUR, 0.9, seed=43, squash=0.7)

    # effort sweat / sparkle drops
    for sx, sy in [(356, 430), (668, 420), (330, 560)]:
        p.poly([(sx, sy - 22), (sx + 13, sy + 8), (sx - 13, sy + 8)], C("a8dadc"))
        p.ell(sx, sy + 8, 13, 11, C("a8dadc"))

    # ---- board + lopsided loaf (the trophy) --------------------------
    # board, tilted: right side dipping under the lean
    p.poly([(238, 368), (792, 330), (800, 362), (246, 402)], C("c98d5f"))
    p.poly([(246, 402), (800, 362), (800, 378), (246, 418)], C("8a5a3b"))
    p.line(300, 382, 740, 348, 5, C("a9714b"), 0.7)
    # hands gripping the board edge
    for hx, hy in [(366, 392), (664, 368)]:
        p.ell(hx, hy, 30, 24, metal)
        for f in range(3):
            p.ell(hx - 18 + f * 18, hy - 16, 9, 14, metal_l)
        p.blob(hx, hy - 4, 20, FLOUR, 0.8, seed=50 + hx)

    # loaf body: tall proud left, sagging droopy right
    crust = C("c97b3d")
    crust_d = C("9c5527")
    crust_l = C("e8a558")
    p.ell(478, 258, 218, 128, crust)                    # main dome
    p.ell(640, 292, 150, 104, crust)                    # heavy right lobe
    p.poly([(282, 300), (760, 268), (796, 352), (300, 386)], crust)
    p.ell(478, 258, 218, 128, C("000000"), 0.0)
    # sagging fold spilling over the board's right edge
    p.ell(758, 348, 62, 74, crust)
    p.ell(782, 404, 40, 52, crust_d)
    p.ell(788, 448, 26, 34, crust)                      # drip about to fall
    p.ell(742, 330, 34, 44, crust_l, 0.8)
    # pale under-baked patch where it slumped
    p.ell(668, 340, 76, 36, C("eec27f"))
    p.ell(360, 348, 62, 28, C("dd9a52"))
    # golden top + sheen
    p.ell(452, 206, 150, 74, crust_l)
    p.ell(420, 188, 88, 40, C("f6c177"))
    p.ell(392, 176, 40, 18, C("ffe0ae"))
    # scoring slashes (the baker's signature, slightly panicked)
    for sx, sy in [(356, 228), (446, 200), (538, 206), (624, 238)]:
        # diagonal leaf-shaped score: pale opened crumb, dark lip below
        p.poly([(sx - 44, sy + 14), (sx - 26, sy - 10), (sx + 6, sy - 18),
                (sx + 44, sy - 16), (sx + 26, sy + 8), (sx - 8, sy + 16)],
               C("fff0d0"))
        p.line(sx - 40, sy + 19, sx + 42, sy - 10, 6, crust_d, 0.55)
        p.line(sx - 22, sy + 3, sx + 26, sy - 10, 5, C("e8c890"))
    # flour dusting on the crust
    p.blob(330, 262, 44, FLOUR, 0.55, seed=61, squash=0.6)
    p.blob(586, 262, 38, FLOUR, 0.5, seed=62, squash=0.6)
    p.blob(470, 300, 30, FLOUR, 0.45, seed=63, squash=0.6)
    # cracks on the droopy side
    p.line(700, 300, 736, 338, 6, crust_d, 0.7)
    p.line(736, 338, 722, 372, 6, crust_d, 0.7)

    # tiny summit flag planted in the loaf
    p.line(486, 150, 486, 66, 7, C("8a5a3b"))
    p.poly([(486, 66), (562, 84), (486, 106)], C("d96c4f"))
    p.ell(516, 86, 11, 11, C("fff3d6"))
    # wobble lines around the leaning loaf
    for wx, wy, wa in [(236, 210, 0.9), (812, 200, 2.2), (840, 300, 2.6)]:
        p.arc(wx, wy, 34, wa, wa + 1.1, 7, C("8a5a3b"), 0.65)
    # sparkles of triumph
    for sx, sy, sr in [(258, 130, 20), (788, 118, 24), (700, 70, 15), (330, 76, 14)]:
        p.poly([(sx, sy - sr), (sx + sr * 0.28, sy - sr * 0.28), (sx + sr, sy),
                (sx + sr * 0.28, sy + sr * 0.28), (sx, sy + sr),
                (sx - sr * 0.28, sy + sr * 0.28), (sx - sr, sy),
                (sx - sr * 0.28, sy - sr * 0.28)], C("ffd66e"))

    # flour dust motes drifting in the light
    for _ in range(70):
        p.ell(rng.uniform(120, 920), rng.uniform(90, 760),
              rng.uniform(2, 5), rng.uniform(2, 5), FLOUR, rng.uniform(0.25, 0.7))
    # soft vignette
    for i in range(26):
        p.rect(0, 0, 1024, 1024, C("000000"), 0.0)
        break
    p.ell(512, 512, 760, 760, C("000000"), 0.0)

    return cv


def downsample(cv):
    """2x box downsample to 1024x1024."""
    w, h = cv.w // S, cv.h // S
    out = bytearray(w * h * 3)
    src = cv.px
    sw = cv.w
    for y in range(h):
        r0 = (2 * y) * sw * 3
        r1 = (2 * y + 1) * sw * 3
        orow = y * w * 3
        for x in range(w):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            o = orow + 3 * x
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
    return w, h, out


def write_png(path, w, h, rgb):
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


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    w, h, rgb = downsample(draw())
    n = write_png(os.path.join(out_dir, "entry.png"), w, h, rgb)
    print(f"wrote {os.path.join(out_dir, 'entry.png')} {w}x{h} {n} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
