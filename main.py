#!/usr/bin/env python3
"""Sofa Fluff Denial — a proud golden retriever amid exploded cushion fluff.

Pure-stdlib procedural illustration. Draws at 2x and box-downsamples to a
1024x1024 PNG with smooth edges, then writes it with a small zlib PNG encoder.
"""
import math
import os
import struct
import sys
import zlib

S = 2                      # supersample factor
W = H = 1024 * S
OUT_W = OUT_H = 1024

# palette -----------------------------------------------------------------
INK      = (74, 44, 28)     # warm brown outline
WALL_TOP = (250, 226, 190)
WALL_BOT = (240, 199, 152)
FLOOR    = (176, 116, 72)
FLOOR_D  = (146, 90, 52)
RUG      = (190, 84, 55)
RUG_IN   = (204, 102, 66)
CREAM    = (255, 243, 214)
SOFA     = (43, 122, 118)
SOFA_L   = (62, 152, 145)
SOFA_D   = (30, 88, 86)
SOFA_XD  = (20, 62, 62)
GOLD     = (232, 165, 74)
GOLD_L   = (246, 195, 110)
GOLD_D   = (198, 124, 44)
GOLD_XD  = (166, 96, 32)
WHITE    = (255, 255, 252)
FLUFF_SH = (206, 224, 230)
FLUFF_MD = (235, 244, 246)
RED      = (196, 52, 48)
TAG      = (250, 205, 84)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0)); x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, color):
        x0, x1 = int(x * S), int((x + w) * S)
        for yy in range(int(y * S), int((y + h) * S)):
            self.span(yy, x0, x1, color)

    def vgrad(self, y0, y1, top, bot):
        for yy in range(int(y0 * S), int(y1 * S)):
            t = (yy / S - y0) / max(1.0, y1 - y0)
            self.span(yy, 0, W - 1, mix(top, bot, t))

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            dy = (yy - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(yy, cx - dx, cx + dx, color)

    def oellipse(self, cx, cy, rx, ry, color, outline=INK, ow=5):
        self.ellipse(cx, cy, rx + ow, ry + ow, outline)
        self.ellipse(cx, cy, rx, ry, color)

    def poly(self, pts, color):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if y0 == y1:
                    continue
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i], xs[i + 1], color)

    def opoly(self, pts, color, outline=INK, ow=5):
        self.poly(pts, color)
        for i in range(len(pts)):
            self.line(pts[i], pts[(i + 1) % len(pts)], ow, outline)

    def rot_ellipse(self, cx, cy, rx, ry, deg, color):
        a = math.radians(deg)
        pts = []
        for i in range(56):
            t = 2 * math.pi * i / 56
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(a) - ey * math.sin(a),
                        cy + ex * math.sin(a) + ey * math.cos(a)))
        self.poly(pts, color)

    def orot_ellipse(self, cx, cy, rx, ry, deg, color, outline=INK, ow=5):
        self.rot_ellipse(cx, cy, rx + ow, ry + ow, deg, outline)
        self.rot_ellipse(cx, cy, rx, ry, deg, color)

    def rrect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, color)

    def orrect(self, x, y, w, h, r, color, outline=INK, ow=5):
        self.rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, outline)
        self.rrect(x, y, w, h, r, color)

    def line(self, p0, p1, width, color):
        dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        steps = max(2, int(dist / max(2.0, width * 0.45)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(p0[0] + (p1[0] - p0[0]) * t,
                         p0[1] + (p1[1] - p0[1]) * t,
                         width / 2, width / 2, color)

    def curve(self, p0, pc, p1, w0, w1, color):
        steps = 60
        for i in range(steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * pc[0] + t * t * p1[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * pc[1] + t * t * p1[1]
            r = (w0 + (w1 - w0) * t) / 2
            self.ellipse(x, y, r, r, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        steps = max(8, int(abs(a1 - a0) * 1.2))
        prev = None
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev, p, width, color)
            prev = p


def puff(c, cx, cy, scale=1.0, shadow=True):
    """One cloud of cushion stuffing: shaded base, white lobes, cream top."""
    lobes = [(-46, 10, 34), (-18, -14, 40), (16, -18, 44), (46, 6, 34),
             (0, 14, 42), (-30, 20, 30), (32, 20, 30)]
    if shadow:
        for dx, dy, r in lobes:
            c.ellipse(cx + dx * scale, cy + (dy + 10) * scale,
                      r * scale, r * 0.82 * scale, FLUFF_SH)
    for dx, dy, r in lobes:
        c.ellipse(cx + dx * scale, cy + dy * scale,
                  r * scale, r * 0.85 * scale, WHITE)
    for dx, dy, r in ((-16, -20, 26), (18, -24, 28), (0, -4, 30)):
        c.ellipse(cx + dx * scale, cy + dy * scale,
                  r * scale, r * 0.7 * scale, FLUFF_MD)
    c.arc(cx - 20 * scale, cy + 6 * scale, 22 * scale, 13 * scale,
          20, 150, max(3, 4 * scale), FLUFF_SH)
    c.arc(cx + 26 * scale, cy + 2 * scale, 18 * scale, 11 * scale,
          30, 160, max(3, 4 * scale), FLUFF_SH)


def mini_puff(c, cx, cy, r):
    c.ellipse(cx, cy + r * 0.25, r, r * 0.8, FLUFF_SH)
    c.ellipse(cx - r * 0.4, cy, r * 0.65, r * 0.55, WHITE)
    c.ellipse(cx + r * 0.35, cy - r * 0.2, r * 0.7, r * 0.6, WHITE)
    c.ellipse(cx, cy + r * 0.15, r * 0.75, r * 0.55, WHITE)


def draw():
    c = Canvas()

    # ---- room ----------------------------------------------------------
    c.vgrad(0, 700, WALL_TOP, WALL_BOT)
    # soft light pool on the wall behind the sofa
    c.ellipse(512, 360, 470, 330, (252, 234, 200))
    c.ellipse(512, 360, 380, 262, (253, 240, 210))
    # floor
    c.rect(0, 700, 1024, 324, FLOOR)
    for i, y in enumerate(range(742, 1024, 52)):
        c.rect(0, y, 1024, 5, FLOOR_D)
    for x in range(-200, 1200, 210):          # plank seams, slight perspective
        c.line((x, 700), (x - 90, 1024), 4, FLOOR_D)
    c.rect(0, 684, 1024, 18, (255, 238, 210))  # baseboard
    c.rect(0, 700, 1024, 4, FLOOR_D)

    # crooked picture frame (collateral damage)
    def frame(cx, cy, deg):
        a = math.radians(deg)
        def rot(x, y):
            return (cx + x * math.cos(a) - y * math.sin(a),
                    cy + x * math.sin(a) + y * math.cos(a))
        c.opoly([rot(-95, -72), rot(95, -72), rot(95, 72), rot(-95, 72)],
                (150, 96, 52), INK, 4)
        c.poly([rot(-78, -55), rot(78, -55), rot(78, 55), rot(-78, 55)],
               (188, 222, 226))
        # little hill + sun inside
        pts = [rot(-78, 55), rot(-78, 18), rot(-30, -14), rot(8, 16),
               rot(40, -6), rot(78, 22), rot(78, 55)]
        c.poly(pts, (126, 184, 120))
        sx, sy = rot(46, -30)
        c.ellipse(sx, sy, 17, 17, TAG)
    frame(178, 168, -9)
    frame(856, 150, 6)

    # rug
    c.oellipse(512, 872, 452, 138, RUG, (128, 52, 34), 5)
    c.ellipse(512, 872, 404, 112, RUG_IN)
    c.ellipse(512, 872, 330, 86, RUG)
    for x in range(190, 860, 84):             # rug diamonds
        y = 872 + (26 if (x // 84) % 2 else -26)
        c.poly([(x, y - 13), (x + 17, y), (x, y + 13), (x - 17, y)], CREAM)

    # ---- sofa ----------------------------------------------------------
    # shadow, legs
    c.ellipse(512, 726, 430, 44, (140, 84, 48))
    for x in (150, 838):
        c.orrect(x, 676, 34, 56, 8, (110, 66, 36), INK, 4)
    # back
    c.orrect(108, 292, 808, 330, 64, SOFA, SOFA_XD, 6)
    # intact left back cushion
    c.orrect(150, 330, 300, 252, 44, SOFA_L, SOFA_XD, 5)
    for bx in (225, 300, 375):
        for by in (398, 466, 534):
            c.ellipse(bx, by, 9, 9, SOFA_D)
    # right back cushion: gaping exploded hole
    c.orrect(574, 330, 300, 252, 44, SOFA_L, SOFA_XD, 5)
    hole = [(640, 372), (720, 344), (806, 378), (838, 452), (800, 536),
            (712, 562), (640, 528), (612, 448)]
    c.poly(hole, (24, 48, 48))
    # torn fabric flaps around the hole
    for flap in ([(640, 372), (596, 318), (690, 340)],
                 [(806, 378), (862, 330), (838, 452)],
                 [(800, 536), (856, 584), (712, 562)],
                 [(640, 528), (592, 580), (612, 448)]):
        c.opoly(flap, SOFA, SOFA_XD, 4)
    # burst lines radiating from the explosion
    for p0, p1 in (((838, 356), (892, 312)), ((856, 440), (922, 430)),
                   ((842, 528), (900, 562)), ((700, 322), (690, 262)),
                   ((788, 330), (824, 274))):
        c.line(p0, p1, 9, SOFA_XD)
    # stuffing bursting out of the hole, spilling past the dog's shoulder
    puff(c, 762, 424, 1.75)
    puff(c, 646, 512, 0.95)
    puff(c, 822, 528, 1.0)
    puff(c, 700, 322, 0.85)
    mini_puff(c, 866, 366, 32)
    # seat cushions
    c.orrect(150, 566, 352, 116, 36, SOFA_L, SOFA_XD, 5)
    c.orrect(522, 566, 352, 116, 36, (54, 140, 134), SOFA_XD, 5)
    c.line((512, 578), (512, 670), 6, SOFA_D)
    # armrests
    c.orrect(78, 452, 118, 240, 52, SOFA, SOFA_XD, 6)
    c.orrect(828, 452, 118, 240, 52, SOFA, SOFA_XD, 6)
    c.ellipse(137, 486, 44, 30, SOFA_L)
    c.ellipse(887, 486, 44, 30, SOFA_L)
    # fluff draped over the left armrest
    puff(c, 140, 452, 0.8)

    # ---- the dog (sitting proudly, centre stage) -----------------------
    # ground shadow
    c.ellipse(512, 892, 262, 40, (150, 62, 40))
    # tail sweeping out to the right, thick and feathery, tip wagging up
    c.curve((650, 840), (872, 900), (900, 700), 112, 62, INK)
    c.curve((650, 840), (872, 900), (900, 700), 98, 50, GOLD)
    c.curve((700, 862), (852, 884), (886, 760), 40, 22, GOLD_L)
    c.curve((894, 756), (900, 728), (900, 700), 52, 48, CREAM)
    # haunches
    c.oellipse(356, 796, 104, 96, GOLD, INK, 5)
    c.oellipse(668, 796, 104, 96, GOLD, INK, 5)
    c.ellipse(356, 812, 66, 58, GOLD_L)
    c.ellipse(668, 812, 66, 58, GOLD_L)
    # hind paws peeking out
    c.oellipse(300, 884, 66, 30, GOLD_L, INK, 5)
    c.oellipse(724, 884, 66, 30, GOLD_L, INK, 5)
    for px in (300, 724):
        c.line((px - 22, 868), (px - 22, 892), 5, GOLD_XD)
        c.line((px + 16, 866), (px + 16, 892), 5, GOLD_XD)
    # body: chest puffed out
    body = [(512, 462), (596, 500), (644, 580), (664, 700), (648, 800),
            (620, 856), (404, 856), (376, 800), (360, 700), (380, 580),
            (428, 500)]
    c.opoly(body, GOLD, INK, 6)
    c.ellipse(512, 700, 128, 178, GOLD_L)
    # cream chest ruff (zigzag)
    ruff = [(430, 540), (470, 600), (500, 552), (532, 612), (562, 556),
            (596, 540), (578, 660), (540, 626), (512, 688), (484, 626),
            (446, 660)]
    c.poly(ruff, CREAM)
    # front legs, perfectly parallel and innocent
    for lx in (438, 548):
        c.orrect(lx, 676, 74, 196, 34, GOLD, INK, 5)
        c.ellipse(lx + 37, 760, 24, 78, GOLD_L)
        c.oellipse(lx + 37, 880, 52, 28, GOLD_L, INK, 5)
        c.line((lx + 18, 862), (lx + 18, 890), 5, GOLD_XD)
        c.line((lx + 56, 862), (lx + 56, 890), 5, GOLD_XD)

    # a slightly crooked halo: butter would not melt in his mouth
    c.orot_ellipse(512, 160, 104, 27, -8, TAG, (196, 140, 40), 4)
    c.rot_ellipse(512, 160, 80, 15, -8, (253, 240, 210))
    # ears first (behind head), long and floppy
    c.orot_ellipse(330, 438, 66, 158, 14, GOLD_D, INK, 5)
    c.orot_ellipse(694, 438, 66, 158, -14, GOLD_D, INK, 5)
    c.orot_ellipse(338, 452, 38, 118, 14, GOLD_XD, GOLD_XD, 1)
    c.orot_ellipse(686, 452, 38, 118, -14, GOLD_XD, GOLD_XD, 1)
    # head held high
    c.oellipse(512, 392, 198, 182, GOLD, INK, 6)
    c.ellipse(512, 330, 150, 108, GOLD_L)          # forehead light
    c.ellipse(398, 478, 74, 62, GOLD_L)            # cheeks
    c.ellipse(626, 478, 74, 62, GOLD_L)
    # forehead tuft
    c.poly([(472, 232), (496, 182), (520, 226), (546, 184), (556, 238),
            (512, 254)], GOLD)
    c.line((496, 196), (506, 232), 6, GOLD_D)
    c.line((540, 198), (532, 234), 6, GOLD_D)
    # muzzle
    c.oellipse(512, 492, 104, 76, CREAM, INK, 5)
    c.ellipse(512, 468, 72, 44, WHITE)
    # nose
    c.oellipse(512, 448, 42, 30, (52, 36, 34), INK, 4)
    c.ellipse(496, 438, 15, 9, (140, 116, 110))
    c.line((512, 478), (512, 500), 6, INK)
    # smug little smile, slightly lopsided
    c.arc(486, 496, 30, 22, 15, 130, 7, INK)
    c.arc(540, 494, 32, 24, 40, 168, 7, INK)
    c.ellipse(578, 512, 10, 7, INK)                # smirk dimple
    # tongue tip peeking, very pleased with himself
    c.orot_ellipse(548, 532, 20, 30, -18, (240, 138, 148), INK, 4)
    c.line((544, 514), (552, 546), 4, (208, 96, 108))
    # eyes: half-lidded and looking pointedly AWAY from the wreckage
    for ex in (424, 600):
        c.oellipse(ex, 386, 34, 40, WHITE, INK, 5)
        c.ellipse(ex - 15, 390, 16, 20, (52, 36, 34))   # pupils hard left
        c.ellipse(ex - 21, 380, 6, 8, WHITE)
        # lowered golden lid = maximum smug innocence
        c.poly([(ex - 36, 374), (ex + 36, 366), (ex + 30, 340),
                (ex - 28, 342)], GOLD_L)
        c.line((ex - 36, 374), (ex + 36, 366), 7, INK)
    # one brow raised higher than the other: "who, me?"
    c.arc(424, 308, 44, 26, 200, 330, 11, GOLD_XD)
    c.arc(600, 326, 42, 24, 210, 340, 10, GOLD_XD)
    # blush of pure innocence
    c.ellipse(372, 462, 30, 17, (244, 168, 128))
    c.ellipse(652, 462, 30, 17, (244, 168, 128))
    # collar: a curved band hugging the neck, plus tag
    c.curve((414, 542), (512, 606), (610, 542), 46, 46, INK)
    c.curve((414, 542), (512, 606), (610, 542), 34, 34, RED)
    c.oellipse(512, 612, 26, 26, TAG, INK, 4)
    c.ellipse(512, 612, 11, 11, (232, 168, 52))
    c.ellipse(503, 603, 6, 6, (255, 238, 170))

    # ---- evidence: fluff absolutely everywhere -------------------------
    # big pile front-left with the torn cushion cover in it
    puff(c, 196, 876, 1.5)
    puff(c, 300, 918, 1.15)
    cover = [(102, 798), (172, 776), (238, 790), (256, 848), (196, 888),
             (118, 880), (92, 838)]
    c.opoly(cover, SOFA_L, SOFA_XD, 5)
    c.line((112, 806), (238, 800), 5, SOFA_D)      # cushion piping
    c.poly([(148, 816), (198, 806), (216, 842), (176, 864), (144, 844)],
           (24, 48, 48))
    mini_puff(c, 182, 836, 32)
    c.line((112, 884), (84, 922), 7, SOFA_D)       # dangling zipper strip
    # pile front-right
    puff(c, 838, 890, 1.45)
    puff(c, 724, 930, 1.05)
    # scattered puffs on rug and floor
    for x, y, r in ((150, 742, 30), (884, 760, 34), (250, 700, 24),
                    (792, 688, 26), (96, 640, 22), (936, 636, 24),
                    (420, 952, 30), (612, 958, 26), (512, 918, 22)):
        mini_puff(c, x, y, r)
    # fluff still floating in the air
    for x, y, r in ((238, 300, 26), (150, 470, 20), (880, 300, 24),
                    (930, 480, 19), (330, 168, 18), (700, 150, 20),
                    (120, 596, 17), (912, 584, 18), (452, 116, 15),
                    (612, 104, 16)):
        mini_puff(c, x, y, r)
    # telltale fluff stuck to the culprit
    mini_puff(c, 414, 222, 30)                     # caught in his head tuft
    mini_puff(c, 606, 138, 20)                     # resting on the halo
    mini_puff(c, 316, 540, 26)                     # on his ear
    mini_puff(c, 700, 330, 22)                     # on the other ear
    mini_puff(c, 512, 428, 15)                     # on his nose
    mini_puff(c, 462, 872, 20)                     # between his paws
    mini_puff(c, 648, 700, 24)                     # on his shoulder
    # a jagged strip of torn cushion fabric draped over the stuffing
    c.opoly([(812, 348), (884, 330), (862, 378), (892, 402), (846, 436),
             (820, 396)], SOFA, SOFA_XD, 4)

    return c


def downsample(buf):
    out = bytearray(OUT_W * OUT_H * 3)
    stride = W * 3
    for y in range(OUT_H):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * OUT_W * 3
        for x in range(OUT_W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
            o += 3
    return out


def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    raw = bytearray()
    stride = OUT_W * 3
    for y in range(OUT_H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", OUT_W, OUT_H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 6)) +
           chunk(b"IEND", b""))
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out = (sys.argv[1] if len(sys.argv) > 1 else
           os.environ.get("OUTPUT_PATH") or "/output/entry.png")
    canvas = draw()
    size = write_png(out, downsample(canvas.buf))
    print(f"wrote {out} ({OUT_W}x{OUT_H}, {size} bytes)")


if __name__ == "__main__":
    main()
