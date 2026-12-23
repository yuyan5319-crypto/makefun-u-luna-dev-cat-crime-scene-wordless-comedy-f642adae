#!/usr/bin/env python3
"""Wordless comedy: a proud cat, an overturned flowerpot, zero remorse.

Pure-stdlib rasterizer (zlib + struct PNG encoder, no PIL). The scene is
drawn at 2x with scanline-span primitives, then box-downsampled to a
1024x1024 entry.png. No lettering, captions or speech bubbles anywhere:
the muddy raised paw, the paw-print trail and the tilted halo tell it.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
SS = 2  # supersampling factor for antialiased edges

# ---------------------------------------------------------------- palette
CREAM = (250, 238, 214)
CREAM_D = (243, 222, 188)
WALL_LINE = (232, 204, 164)
FLOOR = (196, 138, 88)
FLOOR_D = (172, 114, 68)
FLOOR_L = (214, 158, 106)
RUG = (64, 145, 150)
RUG_D = (48, 118, 124)
RUG_RING = (240, 201, 120)
INK = (58, 40, 34)
WHITE = (255, 252, 244)
CHALK = (255, 255, 255)
TERRA = (196, 96, 58)
TERRA_D = (158, 70, 40)
TERRA_L = (222, 128, 82)
SOIL = (92, 62, 42)
SOIL_D = (68, 44, 30)
SOIL_L = (122, 88, 58)
LEAF = (74, 158, 84)
LEAF_D = (52, 124, 64)
LEAF_L = (110, 190, 108)
FLOWER = (244, 114, 160)
FLOWER_D = (216, 78, 128)
FLOWER_C = (255, 210, 84)
CAT = (244, 150, 62)
CAT_D = (214, 112, 38)
CAT_L = (252, 186, 110)
CAT_CREAM = (255, 232, 198)
PINK = (246, 140, 150)
PINK_D = (224, 104, 120)
GOLD = (252, 198, 64)
GOLD_D = (224, 162, 36)
MARKER = (255, 205, 48)
MARKER_D = (226, 168, 28)
SHADOW = (150, 102, 62)
RUG_SHADOW = (42, 102, 108)
MOUSE = (168, 164, 178)
MOUSE_D = (132, 128, 146)
EYE = (46, 34, 30)


class Canvas:
    """RGB canvas at supersampled resolution with span-fill primitives."""

    def __init__(self, w, h, ss):
        self.w = w * ss
        self.h = h * ss
        self.ss = ss
        self.px = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        start = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        self.px[start:start + n * 3] = bytes(color) * n

    def fill_all(self, color):
        self.px[:] = bytes(color) * (self.w * self.h)

    def rect(self, x, y, w, h, color):
        s = self.ss
        x0, x1 = int(x * s), int((x + w) * s) - 1
        for yy in range(int(y * s), int((y + h) * s)):
            self._span(yy, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        s = self.ss
        cx, cy, rx, ry = cx * s, cy * s, rx * s, ry * s
        y0, y1 = int(cy - ry), int(cy + ry)
        for yy in range(y0, y1 + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, int(cx - dx), int(cx + dx), color)

    def ellipse_ring(self, cx, cy, rx, ry, thick, color):
        # Ring via outer ellipse rows minus inner ellipse span.
        s = self.ss
        cx, cy = cx * s, cy * s
        rx, ry, thick = rx * s, ry * s, thick * s
        irx, iry = rx - thick, ry - thick
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            ti = (yy - cy) / iry if iry > 0 else 2
            if abs(ti) < 1:
                idx = irx * math.sqrt(1 - ti * ti)
                self._span(yy, int(cx - dx), int(cx - idx), color)
                self._span(yy, int(cx + idx), int(cx + dx), color)
            else:
                self._span(yy, int(cx - dx), int(cx + dx), color)

    def polygon(self, pts, color):
        s = self.ss
        pts = [(x * s, y * s) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            yc = yy + 0.5
            nodes = []
            for i in range(n):
                x1, y1e = pts[i]
                x2, y2e = pts[(i + 1) % n]
                if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                    nodes.append(x1 + (yc - y1e) * (x2 - x1) / (y2e - y1e))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(nodes[i]), int(nodes[i + 1]), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def thick_line(self, x1, y1, x2, y2, width, color):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist * self.ss / max(1.0, width * 0.4)))
        r = width / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)

    def polyline(self, pts, width, color):
        for i in range(len(pts) - 1):
            self.thick_line(pts[i][0], pts[i][1],
                            pts[i + 1][0], pts[i + 1][1], width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 6))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev is not None:
                self.thick_line(prev[0], prev[1], p[0], p[1], width, color)
            prev = p

    def dashed_ellipse(self, cx, cy, rx, ry, width, color, dash=0.32, gap=0.20):
        a = 0.0
        while a < math.tau:
            self.arc(cx, cy, rx, ry, a, min(a + dash, math.tau), width, color)
            a += dash + gap

    def downsample(self):
        """Box-average SSxSS blocks down to the final image bytes."""
        s = self.ss
        ow, oh = self.w // s, self.h // s
        src = self.px
        out = bytearray(ow * oh * 3)
        stride = self.w * 3
        for oy in range(oh):
            base0 = (oy * s) * stride
            base1 = base0 + stride
            orow = oy * ow * 3
            for ox in range(ow):
                i0 = base0 + ox * s * 3
                i1 = base1 + ox * s * 3
                o = orow + ox * 3
                out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
                out[o + 1] = (src[i0 + 1] + src[i0 + 4] +
                              src[i1 + 1] + src[i1 + 4]) >> 2
                out[o + 2] = (src[i0 + 2] + src[i0 + 5] +
                              src[i1 + 2] + src[i1 + 5]) >> 2
        return bytes(out), ow, oh


def rot(pts, cx, cy, deg):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * ca - (y - cy) * sa,
             cy + (x - cx) * sa + (y - cy) * ca) for x, y in pts]


def outlined_ellipse(cv, cx, cy, rx, ry, fill, line=INK, lw=5):
    cv.ellipse(cx, cy, rx + lw / 2, ry + lw / 2, line)
    cv.ellipse(cx, cy, rx, ry, fill)


def outlined_poly(cv, pts, fill, line=INK, lw=5):
    cv.polyline(pts + [pts[0]], lw, line)
    cv.polygon(pts, fill)


def leaf(cv, cx, cy, length, width, deg, color=LEAF):
    """A pointed leaf: two quadratic-ish edges approximated by a polygon."""
    pts = []
    for i in range(13):
        t = i / 12
        x = -length / 2 + length * t
        y = -width * math.sin(math.pi * t) ** 0.8
        pts.append((cx + x, cy + y))
    for i in range(12, -1, -1):
        t = i / 12
        x = -length / 2 + length * t
        y = width * math.sin(math.pi * t) ** 0.8
        pts.append((cx + x, cy + y))
    pts = rot(pts, cx, cy, deg)
    cv.polygon(pts, color)
    tip = rot([(cx - length / 2 + 4, cy), (cx + length / 2 - 4, cy)],
              cx, cy, deg)
    cv.thick_line(tip[0][0], tip[0][1], tip[1][0], tip[1][1], 3, LEAF_D)


def flower(cv, cx, cy, r, petal=FLOWER):
    for k in range(5):
        a = -math.pi / 2 + k * math.tau / 5
        px, py = cx + r * 0.95 * math.cos(a), cy + r * 0.95 * math.sin(a)
        cv.circle(px, py, r * 0.78, FLOWER_D)
        cv.circle(px, py, r * 0.62, petal)
    cv.circle(cx, cy, r * 0.55, FLOWER_C)
    cv.circle(cx - r * 0.15, cy - r * 0.15, r * 0.18, WHITE)


def paw_print(cv, cx, cy, scale, deg, color=SOIL):
    """One muddy paw print: main pad plus four toes, rotated as a group."""
    parts = [(0, 6, 17, 13), (-20, -8, 8, 10), (-7, -15, 8, 11),
             (7, -15, 8, 11), (20, -8, 8, 10)]
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    for dx, dy, rx, ry in parts:
        x = cx + (dx * ca - dy * sa) * scale
        y = cy + (dx * sa + dy * ca) * scale
        cv.ellipse(x, y, rx * scale, ry * scale, color)


def evidence_marker(cv, cx, cy, scale=1.0):
    """Blank yellow evidence tent (deliberately no number: wordless)."""
    w, h = 34 * scale, 52 * scale
    cv.ellipse(cx, cy + 4, w * 1.15, 8 * scale, SHADOW)
    left = [(cx - w, cy), (cx, cy - h), (cx, cy)]
    right = [(cx, cy - h), (cx + w, cy), (cx, cy)]
    outlined_poly(cv, left, MARKER, INK, 4)
    outlined_poly(cv, right, MARKER_D, INK, 4)
    cv.thick_line(cx, cy - h, cx, cy, 4, INK)


def draw_room(cv):
    cv.fill_all(CREAM)
    # subtle wall panels
    for x in (128, 384, 640, 896):
        cv.rect(x, 0, 4, 640, WALL_LINE)
    cv.rect(0, 0, W, 26, CREAM_D)
    # crooked picture frame: the house was calm a minute ago
    frame = rot([(118, 96), (352, 96), (352, 286), (118, 286)], 235, 191, -7)
    outlined_poly(cv, frame, (140, 96, 62), INK, 6)
    inner = rot([(140, 118), (330, 118), (330, 264), (140, 264)], 235, 191, -7)
    cv.polygon(inner, (176, 216, 228))
    sun = rot([(282, 158)], 235, 191, -7)[0]
    cv.circle(sun[0], sun[1], 26, GOLD)
    hill = rot([(140, 264), (205, 196), (258, 238), (300, 205), (330, 264)],
               235, 191, -7)
    cv.polygon(hill, LEAF)
    # second frame, knocked even more crooked, fish silhouette inside
    frame2 = rot([(742, 84), (920, 84), (920, 226), (742, 226)], 831, 155, 11)
    outlined_poly(cv, frame2, (140, 96, 62), INK, 6)
    inner2 = rot([(762, 104), (900, 104), (900, 206), (762, 206)], 831, 155, 11)
    cv.polygon(inner2, (196, 226, 238))
    fish = rot([(792, 155), (838, 128), (872, 155), (838, 182)], 831, 155, 11)
    cv.polygon(fish, (96, 150, 190))
    tail = rot([(872, 155), (896, 132), (896, 178)], 831, 155, 11)
    cv.polygon(tail, (96, 150, 190))
    eye = rot([(812, 148)], 831, 155, 11)[0]
    cv.circle(eye[0], eye[1], 5, WHITE)
    # baseboard + floor
    cv.rect(0, 618, W, 30, WHITE)
    cv.rect(0, 618, W, 5, WALL_LINE)
    cv.rect(0, 648, W, H - 648, FLOOR)
    for i, y in enumerate(range(648, H, 62)):
        cv.rect(0, y, W, 5, FLOOR_D)
        offset = (i % 2) * 256
        for x in range(offset, W, 512):
            cv.rect(x, y, 5, 62, FLOOR_D)
    for y in range(680, H, 62):
        cv.rect(0, y, W, 3, FLOOR_L)
    # rug under the whole incident
    cv.ellipse(512, 856, 478, 152, RUG_D)
    cv.ellipse(512, 850, 478, 152, RUG)
    cv.ellipse_ring(512, 850, 430, 126, 10, RUG_RING)
    cv.ellipse_ring(512, 850, 356, 96, 6, RUG_D)


def draw_crime_scene(cv):
    # chalk outline around the victim (the flowerpot)
    cv.dashed_ellipse(300, 818, 262, 118, 9, CHALK)
    cv.dashed_ellipse(300, 818, 262, 118, 3, (226, 226, 220))

    # spilled soil: big dark mound pouring right out of the pot mouth
    cv.ellipse(352, 852, 196, 58, SOIL_D)
    cv.ellipse(340, 842, 190, 56, SOIL)
    cv.ellipse(452, 866, 96, 34, SOIL)
    cv.ellipse(238, 876, 110, 36, SOIL)
    for x, y, r in [(268, 826, 15), (330, 812, 18), (398, 830, 14),
                    (452, 850, 12), (214, 856, 12), (512, 884, 10),
                    (160, 892, 9), (560, 902, 8)]:
        cv.circle(x, y, r, SOIL_L)
    for x, y, r in [(300, 844, 8), (372, 852, 9), (430, 876, 7),
                    (250, 884, 7), (486, 896, 6)]:
        cv.circle(x, y, r, SOIL_D)

    # overturned terracotta pot lying on its side, mouth facing right
    body = [(128, 700), (300, 742), (300, 884), (128, 928)]
    outlined_poly(cv, body, TERRA, INK, 6)
    shade = [(128, 852), (300, 830), (300, 884), (128, 928)]
    cv.polygon(shade, TERRA_D)
    shine = [(150, 724), (292, 760), (292, 792), (150, 762)]
    cv.polygon(shine, TERRA_L)
    # base rim (left) and mouth rim (right)
    outlined_ellipse(cv, 128, 814, 30, 114, TERRA_D, INK, 6)
    cv.ellipse(128, 814, 17, 88, TERRA)
    outlined_ellipse(cv, 304, 813, 42, 82, TERRA_L, INK, 6)
    cv.ellipse(304, 813, 30, 66, SOIL_D)
    cv.ellipse(310, 826, 22, 44, SOIL)
    # crack across the pot
    cv.polyline([(196, 738), (222, 790), (204, 838), (238, 892)], 5, INK)
    cv.polyline([(222, 790), (262, 812)], 4, INK)
    # broken shard in front
    shard = [(392, 922), (452, 902), (470, 940), (420, 956)]
    outlined_poly(cv, shard, TERRA, INK, 5)
    cv.polyline([(412, 928), (446, 920)], 4, TERRA_D)

    # the plant, sprawled out of the mouth, roots and all
    cv.thick_line(316, 800, 430, 742, 13, LEAF_D)
    cv.thick_line(330, 822, 478, 796, 11, LEAF_D)
    cv.thick_line(322, 780, 396, 700, 10, LEAF_D)
    for x, y, ln, wd, dg, col in [
            (452, 724, 130, 30, -28, LEAF), (512, 786, 128, 30, -6, LEAF_L),
            (420, 676, 116, 27, -52, LEAF_L), (372, 742, 104, 24, -34, LEAF),
            (540, 838, 104, 24, 18, LEAF), (470, 700, 96, 22, -64, LEAF_D)]:
        leaf(cv, x, y, ln, wd, dg, col)
    # root ball strands
    for x2, y2 in [(392, 856), (420, 884), (372, 892), (448, 862)]:
        cv.thick_line(322, 832, x2, y2, 5, SOIL_L)
    flower(cv, 486, 668, 30)
    flower(cv, 566, 756, 24)
    flower(cv, 408, 632, 22)
    # fallen petals and leaves on the rug
    for x, y, dg in [(150, 958, 24), (586, 930, -18), (640, 884, 40),
                     (96, 896, -30)]:
        leaf(cv, x, y, 62, 15, dg, LEAF_L)
    for x, y in [(528, 946), (210, 972), (612, 966)]:
        cv.ellipse(x, y, 16, 9, FLOWER)

    # muddy paw-print trail: pot -> culprit, getting lighter, then one
    # last print right at the cat's own foot
    trail = [(486, 900, 1.15, 78), (556, 862, 1.1, 82), (612, 902, 1.05, 76),
             (664, 856, 1.0, 84)]
    for x, y, s, dg in trail:
        paw_print(cv, x, y, s, dg, SOIL_D)
    paw_print(cv, 522, 942, 0.9, 70, SOIL)
    paw_print(cv, 640, 946, 0.85, 88, SOIL)

    # evidence markers, all blank
    evidence_marker(cv, 118, 966, 0.95)
    evidence_marker(cv, 512, 806, 0.8)
    evidence_marker(cv, 612, 968, 0.9)

    # tiny mouse witness peeking from behind the pot, pointing
    cv.ellipse(84, 700, 44, 36, MOUSE_D)
    cv.ellipse(84, 694, 44, 36, MOUSE)
    cv.circle(58, 664, 17, MOUSE_D)
    cv.circle(58, 664, 10, PINK)
    cv.circle(112, 664, 17, MOUSE_D)
    cv.circle(112, 664, 10, PINK)
    cv.circle(70, 690, 6, EYE)
    cv.circle(100, 690, 6, EYE)
    cv.ellipse(85, 708, 7, 5, PINK_D)
    cv.thick_line(120, 716, 168, 692, 11, MOUSE)   # pointing arm
    cv.circle(172, 690, 10, PINK)
    cv.arc(40, 736, 46, 30, 2.6, 5.6, 6, PINK)      # tail curl


def draw_cat(cv):
    cx = 788  # cat centre x; he sits tall and proud at frame right
    # ground shadow
    cv.ellipse(cx + 6, 946, 196, 42, RUG_SHADOW)

    # haunches and body: a proud pear
    outlined_ellipse(cv, cx - 108, 862, 78, 92, CAT, INK, 6)
    outlined_ellipse(cv, cx + 108, 862, 78, 92, CAT, INK, 6)
    body = []
    for i in range(41):
        a = math.pi * i / 40
        body.append((cx + 138 * math.cos(a), 884 - 300 * math.sin(a) ** 0.9))
    for i in range(40, -1, -1):
        a = math.pi * i / 40
        body.append((cx + 150 * math.cos(a), 884 + 62 * math.sin(a)))
    outlined_poly(cv, body, CAT, INK, 6)
    # cream chest
    cv.ellipse(cx, 760, 74, 132, CAT_CREAM)
    cv.ellipse(cx, 866, 88, 66, CAT_CREAM)
    # body stripes on the flanks
    for sx, sy, dg in [(-112, 700, 24), (-124, 772, 18), (112, 700, -24),
                       (124, 772, -18)]:
        p = rot([(cx + sx - 20, sy), (cx + sx + 20, sy)], cx + sx, sy, dg)
        cv.thick_line(p[0][0], p[0][1], p[1][0], p[1][1], 15, CAT_D)

    # tail sweeping around the front, striped, tip flicked up
    tail_pts = [(636, 910), (700, 950), (806, 960), (900, 940), (950, 888)]
    cv.polyline(tail_pts, 52, INK)
    cv.polyline(tail_pts, 42, CAT)
    for x, y in [(716, 948), (806, 956), (882, 934)]:
        cv.thick_line(x - 8, y - 18, x + 8, y + 18, 13, CAT_D)
    cv.circle(950, 888, 27, INK)
    cv.circle(950, 888, 21, CAT_CREAM)

    # planted front leg (left) ending in a very muddy paw
    cv.thick_line(cx - 52, 742, cx - 58, 906, 62, INK)
    cv.thick_line(cx - 52, 742, cx - 58, 906, 50, CAT)
    outlined_ellipse(cv, cx - 58, 922, 44, 26, CAT, INK, 6)
    cv.ellipse(cx - 58, 932, 40, 17, SOIL)          # caked in soil
    for dx in (-24, 0, 24):
        cv.thick_line(cx - 58 + dx, 906, cx - 58 + dx, 924, 5, INK)
    # soil speckles up the planted leg
    for x, y, r in [(cx - 70, 868, 8), (cx - 44, 842, 6), (cx - 62, 812, 5)]:
        cv.circle(x, y, r, SOIL)

    # raised front leg (right): paw up, pads to camera, soil on every pad.
    # The universal feline gesture for "I have never seen that pot before."
    cv.thick_line(cx + 66, 720, cx + 148, 596, 62, INK)
    cv.thick_line(cx + 66, 720, cx + 148, 596, 50, CAT)
    cv.thick_line(cx + 96, 664, cx + 124, 690, 14, CAT_D)  # arm stripe
    paw_x, paw_y = cx + 162, 548
    outlined_ellipse(cv, paw_x, paw_y, 58, 66, CAT, INK, 6)
    # toe beans, each one muddy
    for dx, dy in [(-40, -34), (-14, -48), (14, -48), (40, -34)]:
        cv.ellipse(paw_x + dx, paw_y + dy, 15, 19, PINK)
        cv.ellipse(paw_x + dx, paw_y + dy + 5, 12, 12, SOIL)
    # main pad, also muddy
    cv.ellipse(paw_x, paw_y + 22, 30, 24, PINK)
    cv.ellipse(paw_x - 6, paw_y + 28, 22, 15, SOIL)
    cv.circle(paw_x + 16, paw_y + 14, 8, SOIL_D)
    for x, y, r in [(paw_x - 44, paw_y + 38, 7), (paw_x + 42, paw_y + 44, 6)]:
        cv.circle(x, y, r, SOIL)

    # head: big, round, chin high
    hx, hy = cx, 452
    # ears first so the head overlaps their bases
    for sgn in (-1, 1):
        ear = [(hx + sgn * 52, hy - 108), (hx + sgn * 128, hy - 196),
               (hx + sgn * 142, hy - 62)]
        outlined_poly(cv, ear, CAT, INK, 6)
        inner = [(hx + sgn * 78, hy - 104), (hx + sgn * 118, hy - 164),
                 (hx + sgn * 124, hy - 80)]
        cv.polygon(inner, PINK)
    outlined_ellipse(cv, hx, hy, 152, 132, CAT, INK, 6)
    # forehead stripes
    for dx, ln in [(-52, 44), (0, 54), (52, 44)]:
        cv.thick_line(hx + dx, hy - 126, hx + dx, hy - 126 + ln, 15, CAT_D)
    # cheek stripes
    for sgn in (-1, 1):
        cv.thick_line(hx + sgn * 148, hy + 6, hx + sgn * 104, hy + 18, 13, CAT_D)
        cv.thick_line(hx + sgn * 140, hy + 48, hx + sgn * 100, hy + 54, 13, CAT_D)
    # cream muzzle
    cv.ellipse(hx, hy + 62, 84, 56, CAT_CREAM)
    # eyes: wide, innocent, looking pointedly AWAY from the pot (up-right)
    for sgn in (-1, 1):
        ex = hx + sgn * 62
        outlined_ellipse(cv, ex, hy - 18, 34, 40, WHITE, INK, 5)
        cv.circle(ex + 15, hy - 34, 15, EYE)        # pupil up and away
        cv.circle(ex + 20, hy - 40, 5, WHITE)
    # raised innocent brows
    cv.arc(hx - 62, hy - 66, 36, 22, math.pi * 1.12, math.pi * 1.88, 8, INK)
    cv.arc(hx + 62, hy - 66, 36, 22, math.pi * 1.12, math.pi * 1.88, 8, INK)
    # nose and a small, smug, closed-mouth smile
    nose = [(hx - 17, hy + 34), (hx + 17, hy + 34), (hx, hy + 54)]
    outlined_poly(cv, nose, PINK_D, INK, 4)
    cv.arc(hx - 24, hy + 52, 26, 20, 0.15 * math.pi, 0.92 * math.pi, 7, INK)
    cv.arc(hx + 24, hy + 52, 26, 20, 0.08 * math.pi, 0.85 * math.pi, 7, INK)
    # whiskers, immaculate (he groomed before the photos)
    for sgn in (-1, 1):
        for dy, tilt in [(-8, -14), (8, 2), (24, 18)]:
            cv.thick_line(hx + sgn * 74, hy + 52 + dy,
                          hx + sgn * 196, hy + 52 + dy + tilt, 5, WHITE)
    # one incriminating soil smudge on the cheek
    cv.circle(hx - 112, hy + 66, 13, SOIL)
    cv.circle(hx - 96, hy + 82, 8, SOIL_D)
    # a leaf stuck on his head, unnoticed
    leaf(cv, hx - 96, hy - 128, 92, 22, -38, LEAF_L)

    # tilted halo, slipping: innocence, but only just
    halo_pts = []
    for i in range(49):
        a = math.tau * i / 48
        halo_pts.append((hx + 18 + 104 * math.cos(a), hy - 216 + 30 * math.sin(a)))
    halo_pts = rot(halo_pts, hx + 18, hy - 216, -13)
    cv.polyline(halo_pts + [halo_pts[0]], 17, GOLD_D)
    cv.polyline(halo_pts + [halo_pts[0]], 10, GOLD)
    # halo sparkles
    for x, y in [(hx - 128, hy - 238), (hx + 168, hy - 196), (hx + 60, hy - 272)]:
        cv.thick_line(x - 14, y, x + 14, y, 6, GOLD)
        cv.thick_line(x, y - 14, x, y + 14, 6, GOLD)


def render():
    cv = Canvas(W, H, SS)
    draw_room(cv)
    draw_crime_scene(cv)
    draw_cat(cv)
    return cv.downsample()


def write_png(path, raw, w, h):
    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    scan = bytearray()
    stride = w * 3
    for y in range(h):
        scan.append(0)
        scan += raw[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(scan), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        pass
    raw, w, h = render()
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, raw, w, h)
    try:
        os.chmod(path, 0o644)
    except OSError:
        pass
    print("wrote %s (%dx%d, %d bytes)" % (path, w, h, size))


if __name__ == "__main__":
    main()
