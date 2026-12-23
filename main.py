"""Shiba Barista Latte Art Sprint.

A focused Shiba Inu barista pours a paw print rosetta into a ceramic cup.
Pure Python standard library: a small supersampling rasterizer draws the
scene with scanline fills, then writes /output/entry.png (1024 x 1024).
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor for antialiasing
N = W * SS
buf = bytearray(N * N * 3)

# Palette
CREAM = (255, 243, 220)
PAPER = (255, 250, 238)
INK = (74, 44, 26)
TEAL = (23, 107, 102)
TEAL_D = (15, 79, 76)
TEAL_L = (64, 145, 138)
TERRA = (196, 102, 66)
TERRA_D = (160, 76, 48)
WOOD = (146, 92, 56)
WOOD_D = (112, 66, 38)
FUR = (232, 138, 58)
FUR_D = (205, 108, 38)
FUR_L = (246, 178, 102)
MUZZLE = (255, 238, 205)
PINK = (244, 150, 140)
STEEL = (196, 206, 212)
STEEL_D = (130, 146, 156)
STEEL_L = (235, 242, 245)
COFFEE = (122, 72, 38)
COFFEE_D = (92, 50, 24)
MILK = (255, 246, 226)
RED = (198, 64, 52)
GOLD = (238, 183, 84)
LEAF = (86, 140, 82)


def _row_fill(y, x0, x1, color):
    """Fill one supersampled scanline span with an opaque color."""
    if y < 0 or y >= N:
        return
    x0 = max(0, x0)
    x1 = min(N - 1, x1)
    if x1 < x0:
        return
    start = (y * N + x0) * 3
    buf[start:start + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)


def rect(x0, y0, x1, y1, color):
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        _row_fill(y, int(x0 * SS), int(x1 * SS), color)


def ellipse(cx, cy, rx, ry, color, rot=0.0):
    """Filled ellipse, optionally rotated (radians), via scanlines."""
    reach = math.hypot(rx, ry) + 2
    cosr, sinr = math.cos(rot), math.sin(rot)
    for py in range(int((cy - reach) * SS), int((cy + reach) * SS) + 1):
        y = py / SS - cy
        # Solve ((x cos + y sin)/rx)^2 + ((-x sin + y cos)/ry)^2 = 1 for x.
        a = (cosr / rx) ** 2 + (sinr / ry) ** 2
        b = 2 * y * (cosr * sinr / rx ** 2 - sinr * cosr / ry ** 2)
        c = (y * sinr / rx) ** 2 + (y * cosr / ry) ** 2 - 1
        disc = b * b - 4 * a * c
        if disc < 0:
            continue
        root = math.sqrt(disc)
        xa = cx + (-b - root) / (2 * a)
        xb = cx + (-b + root) / (2 * a)
        _row_fill(py, int(xa * SS), int(xb * SS), color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def ring(cx, cy, rx, ry, width, color, rot=0.0, a0=0.0, a1=math.tau):
    """Elliptical arc stroke drawn as a thick sampled polyline."""
    steps = max(24, int(abs(a1 - a0) * max(rx, ry) / 4))
    pts = []
    cosr, sinr = math.cos(rot), math.sin(rot)
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * cosr - ey * sinr, cy + ex * sinr + ey * cosr))
    polyline(pts, width, color)


def polygon(points, color):
    """Filled polygon via scanline edge intersections."""
    ys = [p[1] for p in points]
    for py in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
        y = py / SS
        nodes = []
        for i in range(len(points)):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % len(points)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _row_fill(py, int(nodes[i] * SS), int(nodes[i + 1] * SS), color)


def polyline(points, width, color, closed=False):
    """Thick polyline: offset quads plus round joints."""
    pts = list(points) + ([points[0]] if closed else [])
    half = width / 2
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * half, dx / length * half
        polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                 (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
    for x, y in pts:
        circle(x, y, half, color)


def bezier(p0, p1, p2, p3, width, color):
    pts = []
    for i in range(41):
        t = i / 40
        u = 1 - t
        pts.append((
            u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1],
        ))
    polyline(pts, width, color)


def rounded_rect(x0, y0, x1, y1, r, color):
    rect(x0 + r, y0, x1 - r, y1, color)
    rect(x0, y0 + r, x1, y1 - r, color)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(cx, cy, r, color)


def outlined_ellipse(cx, cy, rx, ry, fill, line=INK, lw=6, rot=0.0):
    ellipse(cx, cy, rx + lw / 2, ry + lw / 2, line, rot)
    ellipse(cx, cy, rx - lw / 2, ry - lw / 2, fill, rot)


def outlined_polygon(points, fill, line=INK, lw=6):
    polygon(points, fill)
    polyline(points, lw, line, closed=True)


# Tiny 5x7 bitmap font for the cafe lettering.
FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}


def text(cx, y, s, scale, color):
    width = len(s) * 6 * scale - scale
    x = cx - width / 2
    for ch in s:
        rows = FONT[ch].split()
        for r, row in enumerate(rows):
            for c, bit in enumerate(row):
                if bit == "1":
                    rect(x + c * scale, y + r * scale,
                         x + (c + 1) * scale - 1, y + (r + 1) * scale - 1, color)
        x += 6 * scale


def heart(cx, cy, size, color):
    circle(cx - size * 0.42, cy - size * 0.25, size * 0.48, color)
    circle(cx + size * 0.42, cy - size * 0.25, size * 0.48, color)
    polygon([(cx - size * 0.88, cy - size * 0.05),
             (cx + size * 0.88, cy - size * 0.05),
             (cx, cy + size)], color)


def coffee_bean(cx, cy, rx, ry, rot):
    ellipse(cx, cy, rx, ry, COFFEE_D, rot)
    dx, dy = math.cos(rot), math.sin(rot)
    bezier((cx - dx * rx * 0.8, cy - dy * rx * 0.8),
           (cx - dy * ry * 0.5, cy + dx * ry * 0.5),
           (cx + dy * ry * 0.5, cy - dx * ry * 0.5),
           (cx + dx * rx * 0.8, cy + dy * rx * 0.8), 3, COFFEE)


def draw_background():
    # Warm wall, vertical gradient.
    top, bottom = (255, 231, 196), (238, 190, 144)
    for py in range(N):
        t = py / N
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        _row_fill(py, 0, N - 1, color)
    # Arched window behind the barista.
    arch = [(212, 768), (212, 330)]
    for i in range(33):
        t = math.pi - math.pi * i / 32
        arch.append((512 + 300 * math.cos(t), 330 - 262 * math.sin(t)))
    arch.append((812, 768))
    polygon(arch, TEAL_D)
    inner = [(232, 768), (232, 336)]
    for i in range(33):
        t = math.pi - math.pi * i / 32
        inner.append((512 + 280 * math.cos(t), 336 - 244 * math.sin(t)))
    inner.append((792, 768))
    polygon(inner, (191, 226, 214))
    # Morning sky bands, sun, rooftops inside the window.
    for y0, y1, color in ((92, 250, (214, 238, 224)), (250, 430, (243, 238, 205)),
                          (430, 610, (250, 224, 178)), (610, 768, (244, 205, 158))):
        rect(232, y0, 792, y1, color)
    circle(708, 196, 54, GOLD)
    circle(708, 196, 41, (250, 205, 110))
    polygon([(232, 768), (232, 690), (340, 640), (455, 690), (455, 768)], (120, 158, 150))
    polygon([(430, 768), (430, 700), (560, 648), (700, 700), (700, 768)], (96, 140, 134))
    polygon([(660, 768), (660, 706), (792, 664), (792, 768)], (120, 158, 150))
    for wx, wy in ((300, 680), (372, 700), (520, 690), (606, 706), (722, 700)):
        rect(wx, wy, wx + 26, wy + 34, (255, 240, 190))
    # Window frame and muntins redrawn over the sky.
    polyline(arch, 16, TEAL_D, closed=True)
    polyline([(512, 76), (512, 768)], 12, TEAL_D)
    polyline([(232, 420), (792, 420)], 12, TEAL_D)
    # Bunting across the arch.
    bezier((250, 150), (400, 235), (624, 235), (774, 150), 5, INK)
    flag_colors = [RED, GOLD, TEAL_L, TERRA, TEAL]
    for i in range(9):
        t = (i + 0.5) / 9
        u = 1 - t
        x = u ** 3 * 250 + 3 * u * u * t * 400 + 3 * u * t * t * 624 + t ** 3 * 774
        y = u ** 3 * 150 + 3 * u * u * t * 235 + 3 * u * t * t * 235 + t ** 3 * 150
        polygon([(x - 24, y), (x + 24, y), (x, y + 46)], flag_colors[i % 5])
    # Chalkboard menu, left.
    rounded_rect(42, 196, 218, 452, 16, WOOD_D)
    rounded_rect(56, 210, 204, 438, 10, (44, 74, 70))
    text(130, 238, "MENU", 5, CREAM)
    polyline([(82, 292), (178, 292)], 4, GOLD)
    text(130, 312, "LATTE", 4, CREAM)
    text(130, 356, "CAFE", 4, (190, 220, 205))
    heart(130, 414, 16, PINK)
    # Shelf with jars, right.
    rect(820, 330, 986, 348, WOOD)
    rect(820, 348, 986, 356, WOOD_D)
    for jx, fill in ((848, COFFEE), (908, GOLD), (962, TEAL_L)):
        rounded_rect(jx - 24, 262, jx + 24, 330, 10, (232, 240, 238))
        rect(jx - 19, 292, jx + 19, 326, fill)
        rect(jx - 26, 252, jx + 26, 266, WOOD_D)
    # Hanging lamps.
    for lx in (128, 896):
        polyline([(lx, 0), (lx, 108)], 6, INK)
        polygon([(lx - 58, 168), (lx + 58, 168), (lx + 26, 104), (lx - 26, 104)], TERRA)
        polyline([(lx - 58, 168), (lx + 58, 168)], 8, TERRA_D)
        circle(lx, 182, 17, (255, 226, 140))


def draw_counter():
    rect(0, 762, 1024, 1024, WOOD)
    for x in range(64, 1024, 128):
        polyline([(x, 800), (x, 1024)], 5, WOOD_D)
    rect(0, 738, 1024, 782, (176, 118, 72))
    rect(0, 738, 1024, 750, (205, 148, 96))
    polyline([(0, 782), (1024, 782)], 6, WOOD_D)
    # Scattered beans and a small plant on the counter.
    for bx, by, rot in ((96, 724, 0.5), (142, 736, -0.4), (560, 728, 0.9),
                        (612, 738, 0.2), (972, 726, -0.7)):
        coffee_bean(bx, by, 15, 10, rot)
    polygon([(52, 738), (112, 738), (102, 688), (62, 688)], TERRA)
    polyline([(52, 694), (112, 694)], 8, TERRA_D)
    for ang in (-0.9, -0.45, 0.0, 0.45, 0.9):
        ex, ey = 82 + 52 * math.sin(ang), 688 - 58 * math.cos(ang)
        ellipse((82 + ex) / 2, (688 + ey) / 2, 30, 13, LEAF, ang - math.pi / 2)


def draw_shiba():
    # Torso: shirt then apron, behind the counter.
    outlined_polygon([(300, 770), (322, 560), (400, 520), (500, 520),
                      (566, 560), (584, 770)], PAPER, lw=7)
    outlined_polygon([(356, 770), (372, 596), (512, 596), (528, 770)], TEAL, lw=6)
    polyline([(388, 596), (404, 528)], 20, TEAL_D)
    polyline([(496, 596), (480, 528)], 20, TEAL_D)
    rounded_rect(408, 682, 476, 742, 10, TEAL_D)
    heart(442, 706, 15, GOLD)
    # Name tag.
    rounded_rect(368, 618, 436, 648, 7, CREAM)
    text(402, 628, "BARISTA", 1, TEAL_D)
    # Left arm resting on the counter.
    polyline([(330, 600), (262, 690), (244, 726)], 84, INK)
    polyline([(330, 600), (262, 690), (244, 726)], 72, PAPER)
    outlined_ellipse(236, 728, 52, 30, FUR, lw=6, rot=-0.25)
    for tx in (206, 232, 258):
        polyline([(tx, 712), (tx - 4, 734)], 5, FUR_D)
    # Ears.
    for sign in (-1, 1):
        base_x = 442 + sign * 168
        tip_x = 442 + sign * 228
        outlined_polygon([(base_x - sign * 78, 300), (tip_x, 92),
                          (base_x + sign * 72, 268)], FUR, lw=7)
        polygon([(base_x - sign * 40, 272), (442 + sign * 205, 140),
                 (base_x + sign * 40, 252)], PINK)
    # Head.
    outlined_ellipse(442, 372, 232, 208, FUR, lw=8)
    # Cream cheeks and muzzle.
    ellipse(442, 494, 168, 104, MUZZLE)
    ellipse(330, 464, 92, 78, MUZZLE)
    ellipse(554, 464, 92, 78, MUZZLE)
    # Barista cap band with a knot, between the ears.
    ring(442, 344, 216, 196, 30, TEAL, a0=math.pi * 1.12, a1=math.pi * 1.88)
    circle(442, 138, 26, TEAL_D)
    ellipse(414, 124, 30, 15, TEAL, -0.6)
    ellipse(470, 124, 30, 15, TEAL, 0.6)
    # Focused brows, angled down toward the pour.
    polyline([(306, 318), (386, 342)], 17, INK)
    polyline([(578, 318), (498, 342)], 17, INK)
    # Eyes looking down and to the right, at the cup.
    for ex in (356, 528):
        outlined_ellipse(ex, 386, 34, 40, PAPER, lw=5)
        circle(ex + 13, 400, 19, INK)
        circle(ex + 20, 392, 7, PAPER)
    # Nose, mouth, tongue tip of concentration.
    outlined_ellipse(442, 470, 40, 29, INK, lw=4)
    ellipse(428, 460, 14, 8, (140, 110, 96))
    polyline([(442, 498), (442, 516)], 6, INK)
    bezier((442, 516), (420, 536), (398, 532), (392, 514), 6, INK)
    bezier((442, 516), (464, 536), (486, 532), (492, 514), 6, INK)
    outlined_ellipse(470, 540, 17, 24, PINK, lw=4, rot=0.25)
    polyline([(470, 524), (474, 552)], 4, (214, 110, 104))
    # Blush and a sweat drop: this pour matters.
    ellipse(292, 470, 42, 22, PINK, -0.2)
    ellipse(592, 470, 42, 22, PINK, 0.2)
    polygon([(646, 300), (622, 348), (670, 348)], (140, 205, 230))
    circle(646, 350, 24, (140, 205, 230))
    ellipse(638, 344, 8, 13, (210, 240, 252))


def draw_pitcher_and_cup():
    # Right arm reaching out with the pitcher.
    polyline([(552, 596), (636, 580), (688, 566)], 82, INK)
    polyline([(552, 596), (636, 580), (688, 566)], 70, PAPER)
    ring(690, 578, 40, 34, 16, FUR_D)           # paw wrap shadow
    # Pitcher body, tilted toward the cup.
    body = [(648, 512), (756, 486), (806, 548), (782, 662),
            (700, 688), (646, 630)]
    outlined_polygon(body, STEEL, lw=7)
    polygon([(664, 524), (742, 502), (776, 548), (700, 566)], STEEL_L)
    polygon([(700, 566), (776, 548), (762, 640), (706, 656)], (172, 186, 194))
    # Spout lip and milk surface.
    outlined_polygon([(748, 488), (824, 528), (806, 560), (756, 526)], STEEL_D, lw=5)
    ellipse(712, 504, 46, 14, MILK, -0.18)
    # Handle and gripping paw.
    ring(648, 584, 44, 58, 17, STEEL_D, a0=math.pi * 0.55, a1=math.pi * 1.5)
    outlined_ellipse(668, 560, 44, 36, FUR, lw=6, rot=-0.4)
    for tx, ty in ((640, 538), (662, 530), (684, 534)):
        polyline([(tx, ty), (tx + 8, ty + 24)], 5, FUR_D)
    # The pour: a thin, steady stream into the cup.
    bezier((812, 548), (826, 630), (806, 712), (792, 786), 17, (226, 204, 170))
    bezier((812, 548), (826, 630), (806, 712), (792, 786), 11, MILK)
    bezier((812, 548), (826, 630), (806, 712), (792, 786), 4, (255, 255, 250))
    # Saucer and ceramic cup in the foreground.
    outlined_ellipse(792, 952, 196, 40, PAPER, lw=6)
    ellipse(792, 944, 150, 27, (238, 226, 204))
    ring(940, 862, 58, 62, 24, PAPER, a0=-math.pi * 0.48, a1=math.pi * 0.48)
    ring(940, 862, 58, 62, 24, INK, a0=-math.pi * 0.48, a1=math.pi * 0.48)
    ring(940, 862, 58, 62, 13, PAPER, a0=-math.pi * 0.48, a1=math.pi * 0.48)
    cup = [(648, 792), (936, 792), (908, 922), (676, 922)]
    outlined_polygon(cup, PAPER, lw=7)
    polygon([(648, 792), (720, 792), (706, 922), (676, 922)], (255, 255, 252))
    polygon([(856, 792), (936, 792), (908, 922), (842, 922)], (232, 218, 196))
    # Teal band and paw print on the cup wall.
    polygon([(662, 852), (922, 852), (916, 892), (668, 892)], TEAL)
    ellipse(792, 880, 24, 13, CREAM)
    for px, py in ((762, 866), (784, 861), (804, 861), (824, 866)):
        circle(px, py, 7, CREAM)
    # Coffee surface with a paw print rosetta.
    outlined_ellipse(792, 792, 144, 46, COFFEE, lw=6)
    ellipse(792, 792, 128, 38, COFFEE_D)
    ellipse(792, 790, 118, 34, COFFEE)
    # Rosetta: separated leaves along a stem, heart at the pour point.
    polyline([(792, 822), (792, 780)], 5, MILK)
    for ly, spread, leaf in ((816, 30, 23), (802, 47, 27), (788, 60, 27)):
        for sign in (-1, 1):
            ellipse(792 + sign * spread, ly, leaf, 7, MILK, sign * -0.34)
    heart(792, 768, 15, MILK)
    # Steam curls, short and pale so they never read as a second pour.
    for sx in (716, 876):
        bezier((sx, 750), (sx - 18, 732), (sx + 18, 720), (sx - 4, 702),
               9, (246, 238, 224))


def draw_foreground():
    # Croissant plate, lower left.
    outlined_ellipse(196, 946, 150, 34, PAPER, lw=6)
    for cx, cy, rx, ry, rot in ((128, 912, 52, 34, -0.5), (196, 896, 62, 42, 0.0),
                                 (264, 912, 52, 34, 0.5)):
        outlined_ellipse(cx, cy, rx, ry, (222, 160, 84), lw=5, rot=rot)
    for cx in (160, 196, 232):
        bezier((cx - 14, 872), (cx + 6, 896), (cx + 6, 916), (cx - 12, 934),
               5, (176, 112, 52))
    # Order ticket pinned by the cup.
    rounded_rect(560, 824, 640, 928, 8, PAPER)
    polyline([(560, 852), (640, 852)], 4, (216, 200, 176))
    for ty in (876, 898, 920):
        polyline([(576, ty), (624, ty)], 5, (196, 178, 152))
    heart(600, 838, 10, RED)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        row0 = (2 * y) * N * 3
        row1 = (2 * y + 1) * N * 3
        base = y * W * 3
        for x in range(W):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            o = base + 3 * x
            for c in range(3):
                out[o + c] = (buf[i0 + c] + buf[i0 + 3 + c] +
                              buf[i1 + c] + buf[i1 + 3 + c]) // 4
    return bytes(out)


def write_png(path, pixels):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + pixels[y * W * 3:(y + 1) * W * 3] for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw_background()
    draw_shiba()
    draw_counter()
    draw_pitcher_and_cup()
    draw_foreground()
    os.makedirs("/output", exist_ok=True)
    size = write_png("/output/entry.png", downsample())
    # Read back and verify the gate limits before reporting success.
    with open("/output/entry.png", "rb") as fh:
        head = fh.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    width, height = struct.unpack(">II", head[16:24])
    assert (width, height) == (1024, 1024), (width, height)
    assert size <= 1048576, size
    print(f"entry.png written: {width}x{height}, {size} bytes")


if __name__ == "__main__":
    main()
