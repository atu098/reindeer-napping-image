#!/usr/bin/env python3
"""Santa's reindeer caught napping on Christmas Eve.

A wordless picture drawn from scratch with the Python standard library
only: a chubby reindeer fast asleep on a pillow in the snow, Santa hat
slipped down over its eyes, harness only half on -- one strap buckled
round its chest, the other trailing loose in the snow with its bells
scattered -- while the gift-laden sleigh waits beside it, reins slack.

The scene is rendered at twice the final size and box-downsampled, which
gives clean anti-aliased edges without any imaging library.  The PNG is
encoded by hand with zlib and struct.  Output goes to
$MAKEFUN_OUTPUT_DIR/entry.png, defaulting to /output/entry.png.
"""

import math
import os
import random
import struct
import zlib

SIZE = 1024          # final picture is SIZE x SIZE
SS = 2               # supersampling factor while drawing


# ---------------------------------------------------------------- canvas
class Canvas:
    """A tiny RGB rasteriser: ellipses, capsules, polygons, thick lines.

    All coordinates are given in final-image space (1024x1024) and scaled
    up internally, so the drawing code below reads like the picture.
    """

    def __init__(self, size, ss):
        self.ss = ss
        self.w = size * ss
        self.h = size * ss
        self.buf = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, color, alpha):
        """Fill one horizontal run of pixels on row y (device pixels)."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.buf[i:i + n * 3] = bytes(color) * n
        else:
            r, g, b = color
            inv = 255 - alpha
            buf = self.buf
            for _ in range(n):
                buf[i] = (r * alpha + buf[i] * inv) // 255
                buf[i + 1] = (g * alpha + buf[i + 1] * inv) // 255
                buf[i + 2] = (b * alpha + buf[i + 2] * inv) // 255
                i += 3

    def _px(self, x, y, color, alpha):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 255:
                self.buf[i:i + 3] = bytes(color)
            else:
                inv = 255 - alpha
                self.buf[i] = (color[0] * alpha + self.buf[i] * inv) // 255
                self.buf[i + 1] = (color[1] * alpha + self.buf[i + 1] * inv) // 255
                self.buf[i + 2] = (color[2] * alpha + self.buf[i + 2] * inv) // 255

    def vertical_gradient(self, top, bottom, y0=0, y1=SIZE):
        """Fill a horizontal band with a top-to-bottom colour ramp."""
        ss = self.ss
        for yy in range(int(y0 * ss), int(y1 * ss)):
            t = (yy / ss - y0) / max(1.0, (y1 - y0))
            color = tuple(int(top[k] + (bottom[k] - top[k]) * t)
                          for k in range(3))
            self._span(yy, 0, self.w - 1, color, 255)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, rot=0.0):
        ss = self.ss
        if rot == 0.0:
            for yy in range(int((cy - ry) * ss), int((cy + ry) * ss) + 1):
                dy = (yy / ss - cy) / ry
                if abs(dy) >= 1.0:
                    continue
                dx = rx * math.sqrt(1.0 - dy * dy)
                self._span(yy, int((cx - dx) * ss), int((cx + dx) * ss),
                           color, alpha)
            return
        # Rotated ellipse: test each pixel in the bounding box.
        ca, sa = math.cos(rot), math.sin(rot)
        reach = max(rx, ry)
        for yy in range(int((cy - reach) * ss), int((cy + reach) * ss) + 1):
            py = yy / ss - cy
            for xx in range(int((cx - reach) * ss),
                            int((cx + reach) * ss) + 1):
                px = xx / ss - cx
                u = (px * ca + py * sa) / rx
                v = (-px * sa + py * ca) / ry
                if u * u + v * v <= 1.0:
                    self._px(xx, yy, color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def capsule(self, x1, y1, x2, y2, r, color, alpha=255):
        """A thick line segment with round caps."""
        ss = self.ss
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy or 1.0
        for yy in range(int((min(y1, y2) - r) * ss),
                        int((max(y1, y2) + r) * ss) + 1):
            py = yy / ss
            for xx in range(int((min(x1, x2) - r) * ss),
                            int((max(x1, x2) + r) * ss) + 1):
                px = xx / ss
                t = ((px - x1) * dx + (py - y1) * dy) / length2
                t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                ex, ey = px - (x1 + t * dx), py - (y1 + t * dy)
                if ex * ex + ey * ey <= r * r:
                    self._px(xx, yy, color, alpha)

    def poly(self, points, color, alpha=255):
        """Filled polygon by scanline even-odd rule."""
        ss = self.ss
        ys = [p[1] for p in points]
        for yy in range(int(min(ys) * ss), int(max(ys) * ss) + 1):
            py = yy / ss
            nodes = []
            for i in range(len(points)):
                x1, y1 = points[i]
                x2, y2 = points[(i + 1) % len(points)]
                if (y1 <= py < y2) or (y2 <= py < y1):
                    nodes.append(x1 + (py - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(nodes[i] * ss), int(nodes[i + 1] * ss),
                           color, alpha)

    def line(self, points, width, color, alpha=255):
        """A polyline stroked with round joints."""
        r = width / 2.0
        for i in range(len(points) - 1):
            self.capsule(points[i][0], points[i][1],
                         points[i + 1][0], points[i + 1][1],
                         r, color, alpha)
        for x, y in points:
            self.circle(x, y, r, color, alpha)

    def ring(self, cx, cy, r, width, color, alpha=255, a0=None, a1=None):
        """Circle outline, optionally only the arc from a0 to a1 radians."""
        ss = self.ss
        half = width / 2.0
        for yy in range(int((cy - r - half) * ss),
                        int((cy + r + half) * ss) + 1):
            py = yy / ss - cy
            for xx in range(int((cx - r - half) * ss),
                            int((cx + r + half) * ss) + 1):
                px = xx / ss - cx
                if abs(math.hypot(px, py) - r) <= half:
                    if a0 is not None:
                        ang = math.atan2(py, px)
                        if not (a0 <= ang <= a1):
                            continue
                    self._px(xx, yy, color, alpha)

    def rrect(self, cx, cy, w, h, r, color, alpha=255, rot=0.0):
        """Rounded rectangle, optionally rotated about its centre."""
        if rot == 0.0:
            self.ellipse(cx - w / 2 + r, cy - h / 2 + r, r, r, color, alpha)
            self.ellipse(cx + w / 2 - r, cy - h / 2 + r, r, r, color, alpha)
            self.ellipse(cx - w / 2 + r, cy + h / 2 - r, r, r, color, alpha)
            self.ellipse(cx + w / 2 - r, cy + h / 2 - r, r, r, color, alpha)
            self.poly([(cx - w / 2, cy - h / 2 + r), (cx + w / 2, cy - h / 2 + r),
                       (cx + w / 2, cy + h / 2 - r), (cx - w / 2, cy + h / 2 - r)],
                      color, alpha)
            self.poly([(cx - w / 2 + r, cy - h / 2), (cx + w / 2 - r, cy - h / 2),
                       (cx + w / 2 - r, cy + h / 2), (cx - w / 2 + r, cy + h / 2)],
                      color, alpha)
            return
        ca, sa = math.cos(rot), math.sin(rot)

        def place(px, py):
            return (cx + px * ca - py * sa, cy + px * sa + py * ca)

        corners = [place(-w / 2 + r, -h / 2), place(w / 2 - r, -h / 2),
                   place(w / 2, -h / 2 + r), place(w / 2, h / 2 - r),
                   place(w / 2 - r, h / 2), place(-w / 2 + r, h / 2),
                   place(-w / 2, h / 2 - r), place(-w / 2, -h / 2 + r)]
        self.poly(corners, color, alpha)
        for px, py in [(-w / 2 + r, -h / 2 + r), (w / 2 - r, -h / 2 + r),
                       (w / 2 - r, h / 2 - r), (-w / 2 + r, h / 2 - r)]:
            ex, ey = place(px, py)
            self.circle(ex, ey, r, color, alpha)

    def downsample(self):
        """Box-average the supersampled buffer down to final size."""
        ss, w, buf = self.ss, self.w, self.buf
        out = bytearray(SIZE * SIZE * 3)
        area = ss * ss
        for y in range(SIZE):
            for x in range(SIZE):
                r = g = b = 0
                base = ((y * ss) * w + x * ss) * 3
                for dy in range(ss):
                    i = base + dy * w * 3
                    for _ in range(ss):
                        r += buf[i]
                        g += buf[i + 1]
                        b += buf[i + 2]
                        i += 3
                j = (y * SIZE + x) * 3
                out[j] = r // area
                out[j + 1] = g // area
                out[j + 2] = b // area
        return out


def bezier(p0, p1, p2, p3, steps=24):
    """Sample a cubic Bezier curve into polyline points."""
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                    + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                    + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return pts


def write_png(path, pixels):
    """Encode raw RGB rows as a PNG with hand-built chunks."""
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter type: none
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ---------------------------------------------------------------- palette
SKY_TOP = (13, 22, 54)
SKY_LOW = (43, 58, 110)
MOON = (255, 238, 190)
STAR = (255, 246, 214)
PINE_DARK = (18, 52, 58)
PINE = (24, 74, 66)
SNOW = (238, 244, 255)
SNOW_SHADE = (196, 212, 240)
SNOW_DEEP = (164, 186, 228)
SHADOW = (90, 112, 170)
BROWN = (146, 94, 58)
BROWN_DARK = (110, 68, 40)
BROWN_LIGHT = (186, 132, 88)
CREAM = (246, 226, 196)
MUZZLE = (232, 196, 158)
NOSE = (214, 40, 48)
ANTLER = (196, 158, 112)
HOOF = (74, 52, 44)
RED = (196, 32, 40)
RED_DARK = (150, 22, 34)
RED_LIGHT = (224, 64, 64)
GOLD = (240, 184, 64)
GOLD_LIGHT = (255, 216, 120)
GREEN = (34, 112, 70)
GREEN_DARK = (24, 84, 54)
TEAL = (36, 130, 140)
PINK = (240, 150, 160)
LAMP = (255, 206, 110)
ZZZ = (205, 226, 255)
INK = (52, 36, 34)


# ---------------------------------------------------------------- helpers
def pine(cv, cx, base, height, color):
    """One snow-dusted pine silhouette standing on the horizon."""
    w = height * 0.42
    cv.poly([(cx - 7, base), (cx + 7, base), (cx + 5, base - height * 0.16),
             (cx - 5, base - height * 0.16)], (70, 48, 40))
    for i, (frac, wf) in enumerate([(0.10, 1.0), (0.38, 0.78), (0.64, 0.54)]):
        yb = base - height * frac
        yt = base - height * (frac + 0.42)
        cv.poly([(cx - w * wf / 2, yb), (cx + w * wf / 2, yb), (cx, yt)], color)
        # a cap of snow on each tier
        cv.poly([(cx - w * wf * 0.20, yb - height * 0.30),
                 (cx + w * wf * 0.20, yb - height * 0.30),
                 (cx, yt + 4)], SNOW, alpha=210)


def gift(cv, cx, cy, w, h, body, ribbon, rot=0.0):
    """A wrapped present with a ribbon cross and a bow."""
    cv.rrect(cx, cy, w, h, 8, body, rot=rot)
    ca, sa = math.cos(rot), math.sin(rot)

    def place(px, py):
        return (cx + px * ca - py * sa, cy + px * sa + py * ca)

    cv.line([place(0, -h / 2), place(0, h / 2)], w * 0.20, ribbon)
    cv.line([place(-w / 2, 0), place(w / 2, 0)], h * 0.20, ribbon)
    for sx in (-1, 1):
        bx, by = place(sx * w * 0.16, -h / 2 - 6)
        cv.ellipse(bx, by, w * 0.17, h * 0.13, ribbon, rot=rot + sx * 0.6)


def bell(cv, cx, cy, r):
    """A little gold harness bell with a highlight and a slit."""
    cv.circle(cx, cy, r, GOLD)
    cv.circle(cx - r * 0.35, cy - r * 0.4, r * 0.32, GOLD_LIGHT)
    cv.line([(cx - r * 0.55, cy + r * 0.45), (cx + r * 0.55, cy + r * 0.45)],
            max(3.0, r * 0.22), (150, 104, 30))
    cv.circle(cx, cy + r * 0.45, r * 0.18, (120, 80, 24))


def glow(cv, cx, cy, radius, color, strength=60):
    """A soft radial halo: many faint rings so no banding shows."""
    steps = 26
    for i in range(steps, 0, -1):
        t = i / steps
        cv.circle(cx, cy, radius * t, color,
                  alpha=max(2, int(strength * (1.0 - t) ** 1.6)))


def draw_zee(cv, cx, cy, size, width):
    """One floating Z, drawn as a rounded polyline (sleep, wordlessly)."""
    s = size / 2.0
    cv.line([(cx - s, cy - s), (cx + s, cy - s), (cx - s, cy + s),
             (cx + s, cy + s)], width, ZZZ)


# ---------------------------------------------------------------- scene
def draw():
    cv = Canvas(SIZE, SS)
    rng = random.Random(20261220)  # fixed seed: same picture every run

    # --- night sky, stars, moon -------------------------------------------
    cv.vertical_gradient(SKY_TOP, SKY_LOW, 0, 1024)
    for _ in range(150):
        x, y = rng.uniform(8, 1016), rng.uniform(8, 600)
        r = rng.uniform(1.2, 3.2)
        cv.circle(x, y, r, STAR, alpha=rng.randint(90, 230))
    for x, y in [(120, 90), (420, 70), (640, 150), (300, 210), (770, 60)]:
        # four-point sparkle stars
        cv.poly([(x, y - 16), (x + 4, y - 4), (x + 16, y), (x + 4, y + 4),
                 (x, y + 16), (x - 4, y + 4), (x - 16, y), (x - 4, y - 4)],
                STAR, alpha=220)
    # crescent moon, top right, with a soft halo
    cv.circle(882, 128, 54, MOON)
    cv.circle(912, 104, 45, (16, 26, 62))  # bite out of the crescent
    glow(cv, 876, 134, 128, MOON, strength=46)  # halo softens the bite edge
    cv.circle(862, 152, 7, (238, 216, 160))
    cv.circle(850, 122, 5, (238, 216, 160))

    # --- distant pines and snowy hills ------------------------------------
    for cx, h in [(40, 210), (110, 150), (185, 235), (955, 225), (1010, 170),
                  (700, 130), (620, 105)]:
        pine(cv, cx, 700, h, PINE_DARK)
    # (festive lights are strung on the sleigh itself, further down)

    cv.ellipse(180, 800, 520, 190, SNOW_SHADE)          # back hill
    cv.ellipse(880, 820, 520, 210, SNOW_SHADE)
    cv.ellipse(512, 1010, 760, 330, SNOW)               # main snowfield
    cv.ellipse(150, 960, 420, 180, (248, 251, 255))     # bright drift
    cv.ellipse(900, 980, 380, 170, (244, 248, 255))

    # sleigh tracks curving in from the right, ending where it stopped
    for off in (-16, 16):
        track = bezier((1024, 880 + off), (900, 850 + off),
                       (800, 838 + off), (700, 822 + off))
        cv.line(track, 7, SNOW_DEEP, alpha=170)
    # a few reindeer hoofprints that wander, then give up
    for x, y in [(905, 800), (855, 818), (800, 812), (748, 830), (700, 824)]:
        cv.ellipse(x, y, 13, 8, SNOW_DEEP, alpha=180, rot=0.4)

    # soft contact shadows
    cv.ellipse(430, 845, 300, 52, SHADOW, alpha=90)
    cv.ellipse(785, 800, 215, 40, SHADOW, alpha=90)

    # --- the waiting sleigh (right side, facing the reindeer) -------------
    # gift sack bulging behind the seat
    cv.ellipse(862, 492, 104, 122, GREEN)
    cv.ellipse(824, 532, 72, 92, GREEN_DARK, alpha=110)
    for fx in (812, 852, 896):                            # sack folds
        cv.line(bezier((fx, 404), (fx - 14, 486), (fx - 6, 556), (fx + 8, 602)),
                7, GREEN_DARK, alpha=150)
    cv.rrect(892, 556, 52, 52, 10, (196, 140, 84), rot=0.18)  # stitched patch
    cv.rrect(892, 556, 40, 40, 8, (214, 164, 104), rot=0.18)
    cv.poly([(812, 392), (904, 392), (878, 348), (838, 348)], GREEN_DARK)
    cv.line([(806, 396), (910, 396)], 14, GOLD)          # sack tie
    gift(cv, 812, 330, 86, 74, TEAL, GOLD_LIGHT, rot=-0.16)
    gift(cv, 898, 318, 74, 88, RED_LIGHT, CREAM, rot=0.14)
    gift(cv, 856, 268, 62, 56, (128, 84, 180), GOLD_LIGHT, rot=0.05)
    # candy cane poking out of the sack
    cane = [(770, 392), (752, 322)] + bezier((752, 322), (748, 278),
                                             (796, 262), (806, 300), 14)[1:]
    cv.line(cane, 17, (250, 248, 244))
    for i in range(1, len(cane) - 1, 3):
        cv.circle(cane[i][0], cane[i][1], 8.5, RED)
    # a tiny tree riding along for delivery
    pine(cv, 936, 420, 150, PINE)
    cv.circle(936, 262, 9, GOLD_LIGHT)

    # sleigh body: a classic curved silhouette
    body = (bezier((628, 548), (612, 640), (640, 712), (716, 728))
            + bezier((716, 728), (820, 742), (902, 728), (922, 668))[1:]
            + bezier((922, 668), (936, 612), (930, 556), (892, 528))[1:]
            + bezier((892, 528), (800, 566), (700, 574), (628, 548))[1:])
    cv.poly(body, RED)
    cv.ellipse(790, 716, 170, 44, RED_DARK, alpha=110)   # lower shading
    # gold trim along the top edge and a painted swirl on the side
    trim = bezier((628, 548), (700, 574), (800, 566), (892, 528))
    cv.line(trim, 11, GOLD)
    cv.ring(806, 682, 30, 8, GOLD)
    cv.ring(806, 682, 15, 7, GOLD_LIGHT)
    cv.circle(806, 682, 6, GOLD)
    # seat cushion and backrest, conspicuously empty
    cv.ellipse(738, 562, 82, 28, (96, 30, 38))
    cv.ellipse(738, 554, 74, 22, RED_DARK)   # empty velvet seat
    for bx in (700, 738, 776):
        cv.circle(bx, 554, 5, GOLD)
    # a mug of cocoa going cold on the seat while Santa waits
    cv.rrect(706, 522, 40, 34, 8, TEAL)
    cv.ring(732, 522, 12, 7, TEAL, a0=-1.2, a1=1.2)
    cv.ellipse(706, 506, 19, 6, (120, 78, 52))
    for sx in (696, 714):
        cv.line(bezier((sx, 496), (sx - 8, 478), (sx + 8, 464), (sx, 446), 12),
                5, (230, 240, 255), alpha=170)
    cv.rrect(818, 508, 46, 104, 22, GREEN, rot=0.10)
    cv.rrect(818, 508, 31, 86, 15, GREEN_DARK, rot=0.10)
    # a string of festive lights along the sleigh's side
    garland = bezier((652, 606), (730, 652), (846, 652), (916, 596))
    cv.line(garland, 4, GREEN_DARK)
    for i in range(1, 10):
        gx, gy = garland[i * 2]
        cv.circle(gx, gy + 9, 7, [LAMP, RED_LIGHT, TEAL, PINK][i % 4])
    # front curl of the sleigh sweeping up
    curl = bezier((640, 600), (596, 580), (588, 516), (626, 492))
    cv.line(curl, 26, RED)
    cv.line(curl, 9, GOLD_LIGHT)
    cv.circle(626, 492, 17, GOLD)
    # runners and struts
    for sx in (668, 800, 892):
        cv.line([(sx, 722), (sx - 8, 796)], 13, (120, 84, 40))
    runner = (bezier((616, 750), (592, 792), (618, 818), (674, 812))
              + [(934, 800)])
    cv.line(runner, 15, GOLD)
    cv.line([(674, 812), (934, 800)], 6, GOLD_LIGHT)
    # lantern hanging at the front, lighting the wait
    glow(cv, 600, 470, 110, LAMP, strength=64)
    cv.line([(626, 492), (602, 446)], 7, INK)
    cv.rrect(600, 478, 44, 58, 10, INK)
    cv.rrect(600, 478, 32, 46, 8, LAMP)
    cv.circle(600, 478, 11, (255, 240, 200))
    cv.poly([(578, 452), (622, 452), (600, 430)], RED_DARK)
    cv.ellipse(640, 800, 150, 30, LAMP, alpha=42)        # warm pool on snow

    # (the slack reins are drawn over the sleeper's back, further down)

    # --- the reindeer, fast asleep ----------------------------------------
    # antlers first, so the head overlaps their bases
    for base, lean, col in [((252, 552), 0.92, ANTLER),
                            ((312, 560), 1.08, (172, 136, 96))]:
        bx, by = base
        main = [(bx, by), (bx + 34 * lean, by - 74), (bx + 58 * lean, by - 150),
                (bx + 66 * lean, by - 224)]
        cv.line(main, 17, col)
        cv.line([(bx + 30 * lean, by - 66), (bx - 16 * lean, by - 118)], 12, col)
        cv.line([(bx + 52 * lean, by - 138), (bx + 104 * lean, by - 176)], 11, col)
        cv.line([(bx + 62 * lean, by - 196), (bx + 18 * lean, by - 248)], 10, col)
        cv.circle(bx + 66 * lean, by - 224, 9, col)

    # pillow it has thoughtfully brought along, head resting on it
    cv.rrect(204, 744, 300, 92, 42, TEAL, rot=-0.05)
    cv.rrect(204, 736, 300, 92, 42, (64, 170, 180), rot=-0.05)
    cv.line([(84, 716), (330, 700)], 10, GOLD_LIGHT, alpha=200)  # pillow trim
    for tx in (62, 348):
        cv.circle(tx, 748, 16, GOLD_LIGHT)
    cv.ellipse(196, 714, 118, 26, (140, 210, 216), alpha=170, rot=-0.05)

    # tail and far-side legs tucked under
    cv.ellipse(640, 630, 34, 24, BROWN_DARK, rot=0.7)
    cv.ellipse(656, 618, 20, 15, CREAM, rot=0.7)
    cv.capsule(520, 790, 640, 812, 30, BROWN_DARK)
    cv.rrect(656, 812, 52, 34, 14, HOOF, rot=0.1)
    cv.capsule(300, 800, 196, 826, 27, BROWN_DARK)
    cv.rrect(182, 828, 50, 32, 13, HOOF, rot=-0.08)

    # big chubby body lying on its side in the snow
    cv.ellipse(432, 706, 238, 128, BROWN, rot=-0.05)
    cv.ellipse(420, 648, 210, 84, BROWN_LIGHT, alpha=90, rot=-0.05)
    cv.ellipse(448, 756, 168, 76, CREAM, rot=-0.04)      # pale belly
    for x, y, r in [(512, 630, 17), (566, 664, 13), (468, 612, 11),
                    (604, 622, 10)]:
        cv.ellipse(x, y, r, r * 0.7, CREAM, alpha=200, rot=-0.3)  # back spots
    # near hind leg folded, hoof kicked out in deep sleep
    cv.ellipse(566, 736, 92, 66, BROWN, rot=0.35)
    cv.capsule(596, 784, 678, 790, 31, BROWN)
    cv.rrect(694, 790, 56, 36, 15, HOOF, rot=0.12)
    cv.line([(694, 774), (694, 806)], 6, (46, 32, 28))
    # near front leg stretched out along the pillow
    cv.capsule(330, 772, 224, 806, 30, BROWN)
    cv.rrect(208, 808, 54, 34, 14, HOOF, rot=-0.1)
    cv.line([(208, 792), (208, 824)], 6, (46, 32, 28))

    # neck and head, sunk into the pillow
    cv.ellipse(300, 664, 92, 84, BROWN, rot=0.5)
    cv.ellipse(222, 638, 108, 88, BROWN, rot=-0.18)
    cv.ellipse(238, 596, 84, 56, BROWN_LIGHT, alpha=80, rot=-0.18)
    # ear flopped back
    cv.ellipse(316, 574, 44, 22, BROWN_DARK, rot=0.65)
    cv.ellipse(316, 574, 28, 12, PINK, rot=0.65)
    # muzzle and the famous red nose, dimmed by sleep
    cv.ellipse(142, 678, 62, 46, MUZZLE, rot=-0.15)
    cv.ellipse(160, 700, 44, 28, CREAM, alpha=170, rot=-0.15)
    cv.circle(96, 656, 27, NOSE)
    cv.circle(86, 644, 9, (255, 170, 170))
    cv.ellipse(150, 706, 26, 12, PINK, alpha=150, rot=-0.2)   # rosy cheek
    # contented closed mouth
    mouth = bezier((118, 700), (138, 714), (162, 714), (178, 700), 14)
    cv.line(mouth, 6, INK)
    # one closed eye peeking under the hat brim: a happy downward curve
    eye = bezier((196, 640), (214, 652), (236, 652), (250, 638), 14)
    cv.line(eye, 8, INK)
    for lx in (206, 224, 240):                            # sleepy lashes
        cv.line([(lx, 650), (lx - 3, 660)], 5, INK)

    # Santa hat slipped down over the eyes like a sleep mask
    hat = (bezier((150, 606), (176, 528), (262, 500), (322, 548))
           + bezier((322, 548), (352, 576), (340, 616), (306, 628))[1:]
           + bezier((306, 628), (244, 600), (196, 606), (150, 606))[1:])
    cv.poly(hat, RED)
    cv.ellipse(240, 548, 76, 40, RED_LIGHT, alpha=90, rot=-0.25)
    # floppy tip with pompom dangling onto its back
    tip = bezier((322, 548), (404, 552), (452, 592), (452, 634))
    cv.line(tip, 40, RED)
    cv.circle(452, 648, 28, (250, 248, 244))
    cv.circle(444, 638, 10, SNOW_SHADE, alpha=160)
    # fluffy white brim pulled low
    brim = bezier((146, 612), (214, 586), (286, 592), (330, 626))
    cv.line(brim, 34, (250, 248, 244))
    for x, y in [(168, 602), (214, 594), (262, 598), (306, 616)]:
        cv.circle(x, y, 17, (250, 248, 244))

    # --- slack reins draped over its back, going nowhere tonight ----------
    for sag, col, wdt in [(0, (216, 172, 104), 8), (30, (190, 144, 84), 7)]:
        rein = bezier((634, 592), (548, 652 + sag), (452, 664 + sag),
                      (364, 622))
        cv.line(rein, wdt, col)

    # --- harness: half on --------------------------------------------------
    # the strap that made it on: buckled round the chest, bells and all
    strap = bezier((352, 592), (318, 668), (322, 756), (368, 822))
    cv.line(strap, 40, RED_DARK)
    cv.line(strap, 30, RED)
    cv.line(bezier((340, 596), (308, 668), (312, 754), (356, 818)), 6, GOLD)
    for x, y in [(334, 636), (326, 692), (334, 748), (356, 796)]:
        bell(cv, x, y, 17)
    cv.rrect(352, 664, 40, 34, 8, GOLD, rot=0.1)          # buckle
    cv.rrect(352, 664, 24, 19, 5, RED_DARK, rot=0.1)
    # the strap that did not: trailing loose across the snow to the sleigh
    loose = (bezier((452, 812), (540, 852), (612, 800), (676, 848))
             + bezier((676, 848), (724, 882), (772, 852), (806, 884))[1:])
    cv.line(loose, 26, RED_DARK)
    cv.line(loose, 18, RED)
    for x, y in [(512, 838), (612, 812), (700, 862), (772, 864)]:
        bell(cv, x, y, 15)
    cv.ring(824, 888, 20, 9, GOLD)                        # open buckle in snow
    # one bell rolled away on its own
    bell(cv, 470, 884, 16)
    cv.ellipse(470, 902, 26, 7, SNOW_DEEP, alpha=170)

    # --- alarm clock, ignored, face-down-ish in the snow -------------------
    cv.ellipse(112, 912, 74, 16, SHADOW, alpha=80)
    for bx, by in [(70, 820), (154, 820)]:                # twin bells
        cv.ellipse(bx, by, 26, 17, GOLD, rot=-0.6 if bx < 112 else 0.6)
        cv.ellipse(bx, by, 17, 10, GOLD_LIGHT, rot=-0.6 if bx < 112 else 0.6)
    cv.line([(112, 826), (112, 806)], 8, INK)
    cv.circle(112, 806, 9, GOLD)
    cv.circle(112, 866, 58, RED)
    cv.circle(112, 866, 47, (252, 246, 230))
    for ang in range(0, 360, 30):                         # hour ticks, no numerals
        a = math.radians(ang)
        cv.line([(112 + 38 * math.sin(a), 866 - 38 * math.cos(a)),
                 (112 + 44 * math.sin(a), 866 - 44 * math.cos(a))], 5, INK)
    cv.line([(112, 866), (112, 832)], 8, INK)             # minute hand: on the hour
    cv.line([(112, 866), (136, 878)], 9, INK)             # hour hand: well past bedtime
    cv.circle(112, 866, 7, RED)
    for lx in (78, 146):
        cv.line([(lx, 916), (lx - 8, 938)], 9, INK)
    cv.ellipse(112, 812, 30, 8, SNOW, alpha=170)          # snow settling on top

    # a soft snore-puff curling from the muzzle
    for px, py, pr, pa in [(66, 692, 13, 120), (46, 708, 18, 90),
                           (30, 730, 24, 60)]:
        cv.circle(px, py, pr, (235, 244, 255), alpha=pa)

    # --- Zzz drifting up from the sleeper ----------------------------------
    draw_zee(cv, 128, 540, 40, 11)
    draw_zee(cv, 96, 448, 56, 14)
    draw_zee(cv, 78, 336, 76, 18)

    # foreground drifts and snow sparkle, so the bottom is not empty
    cv.ellipse(90, 1060, 420, 130, SNOW_SHADE, alpha=120)
    cv.ellipse(960, 1070, 440, 140, SNOW_SHADE, alpha=110)
    for _ in range(46):
        x, y = rng.uniform(20, 1004), rng.uniform(852, 1006)
        cv.circle(x, y, rng.uniform(1.6, 3.4), (255, 255, 255), alpha=210)

    # --- gentle falling snow ----------------------------------------------
    for _ in range(110):
        x, y = rng.uniform(4, 1020), rng.uniform(4, 1010)
        cv.circle(x, y, rng.uniform(2.0, 5.0), (255, 255, 255),
                  alpha=rng.randint(70, 190))

    return cv.downsample()


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, draw())
    print(f"wrote {path}: {SIZE}x{SIZE}, {size} bytes")


if __name__ == "__main__":
    main()
