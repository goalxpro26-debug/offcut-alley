#!/usr/bin/env python3
"""Offcut Alley - all art drawn in code with PIL. No AI images, no
downloads. A timber stall on a Colombian street: teal wall,
diagonal marigold awning, a woven rug hanging to dry, string
lights, cobblestones. Two clashing colors (teal + marigold),
strong diagonal, old style serif title. Neighbors and furniture
pictograms are simple original figures and line drawings, like
the wordless order cards in the game.
PIL y is down; the game uses GUI coords (y up), so PIL top = GUI top.
PIL ImageDraw on RGBA REPLACES pixels, never blends: every
semi-transparent fill goes through blend().
"""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(os.path.dirname(HERE), "art")
os.makedirs(ART, exist_ok=True)

rng = random.Random(20261211)

INK = (43, 30, 20, 255)
WHITE = (252, 248, 238, 255)
CREAM = (247, 238, 216, 255)
TEAL = (16, 96, 104, 255)
TEAL_D = (10, 66, 74, 255)
TEAL_L = (38, 138, 146, 255)
MARIGOLD = (232, 150, 32, 255)
MARIGOLD_D = (196, 116, 18, 255)
ORANGE = (216, 96, 32, 255)
RED = (196, 52, 40, 255)
GREEN = (64, 128, 56, 255)
WOOD = (186, 138, 84, 255)
WOOD_D = (142, 98, 54, 255)
WOOD_L = (216, 172, 112, 255)
WOOD_PALE = (226, 192, 132, 255)
SKIN = (222, 168, 122, 255)
SKIN_D = (186, 128, 86, 255)
HAIR = (46, 32, 24, 255)
GREY = (150, 148, 144, 255)
GOLD = (240, 190, 64, 255)
SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def save(img, name):
    p = os.path.join(ART, name)
    img.save(p, "PNG")
    print("wrote", p, img.size)


def blend(img, draw_fn):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw_fn(d)
    img.alpha_composite(layer)


def circle(d, cx, cy, r, fill, outline=None, width=1):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill,
              outline=outline, width=width)


def rrect(d, box, rad, fill, outline=None, width=1):
    d.rounded_rectangle(box, rad, fill=fill, outline=outline, width=width)


def wood_grain(d, x0, y0, x1, y1, base, dark, light, seed=1):
    """Horizontal plank: base fill, grain streaks, knots, edge shade."""
    r = random.Random(seed)
    d.rectangle([x0, y0, x1, y1], fill=base)
    h = y1 - y0
    for i in range(max(3, h // 7)):
        gy = y0 + 3 + r.random() * (h - 6)
        col = dark if r.random() < 0.6 else light
        pts = []
        for x in range(int(x0), int(x1) + 1, 24):
            pts.append((x, gy + math.sin(x * 0.02 + i) * 1.6))
        d.line(pts, fill=col, width=2)
    for _ in range(max(1, (x1 - x0) // 220)):
        kx = x0 + 30 + r.random() * max(10, (x1 - x0 - 60))
        ky = y0 + h * (0.3 + r.random() * 0.4)
        for rr in (7, 4.5, 2.2):
            d.ellipse([kx - rr * 1.7, ky - rr, kx + rr * 1.7, ky + rr],
                      outline=dark, width=2)
    d.line([x0, y0 + 1, x1, y0 + 1], fill=light, width=2)
    d.line([x0, y1 - 1, x1, y1 - 1], fill=dark, width=2)
    d.rectangle([x0, y0, x1, y1], outline=INK, width=2)


def background():
    W, H = 1136, 640
    img = Image.new("RGBA", (W, H), TEAL)
    d = ImageDraw.Draw(img)
    # Wall: teal with subtle vertical boards and a warm lower band.
    for x in range(0, W, 64):
        d.line([x, 0, x, H], fill=TEAL_D, width=2)
    blend(img, lambda dd: dd.rectangle([0, 430, W, H],
                                       fill=(232, 150, 32, 46)))
    d = ImageDraw.Draw(img)
    # Distant rooftops + hills across the top.
    d.polygon([(0, 92), (180, 40), (360, 84), (560, 30), (760, 78),
               (960, 36), (1136, 80), (1136, 0), (0, 0)], fill=TEAL_D)
    for x, y, w, h in [(60, 58, 90, 44), (300, 66, 110, 40),
                       (640, 52, 100, 46), (920, 60, 120, 42)]:
        d.rectangle([x, y, x + w, y + h], fill=(24, 84, 92, 255))
        d.polygon([(x - 8, y), (x + w // 2, y - 26), (x + w + 8, y)],
                  fill=MARIGOLD_D)
        d.rectangle([x + 14, y + 12, x + 34, y + 30], fill=GOLD)
        d.rectangle([x + w - 34, y + 12, x + w - 14, y + 30], fill=GOLD)
    # Diagonal striped awning (the strong diagonal).
    awn = Image.new("RGBA", (W, 190), (0, 0, 0, 0))
    ad = ImageDraw.Draw(awn)
    for i in range(-4, 30):
        col = MARIGOLD if i % 2 == 0 else CREAM
        x = i * 64
        ad.polygon([(x, 0), (x + 64, 0), (x + 64 - 90, 190),
                    (x - 90, 190)], fill=col)
    ad.rectangle([0, 182, W, 190], fill=MARIGOLD_D)
    for x in range(0, W, 64):  # scalloped edge
        ad.ellipse([x, 168, x + 64, 204], fill=MARIGOLD)
    img.alpha_composite(awn, (0, 0))
    d = ImageDraw.Draw(img)
    # Woven rug hanging on the wall, right of centre (the anchor).
    rx, ry, rw, rh = 470, 250, 190, 150
    d.rectangle([rx, ry, rx + rw, ry + rh], fill=RED)
    for i in range(6):
        col = [MARIGOLD, TEAL_L, CREAM, ORANGE, TEAL, GOLD][i]
        d.rectangle([rx, ry + i * 25, rx + rw, ry + i * 25 + 12], fill=col)
    for i in range(5):
        cx = rx + 24 + i * 36
        d.polygon([(cx, ry + 38), (cx + 14, ry + 62), (cx, ry + 86),
                   (cx - 14, ry + 62)], outline=CREAM, width=3)
    d.rectangle([rx, ry, rx + rw, ry + rh], outline=INK, width=3)
    for x in range(rx + 6, rx + rw, 14):  # fringe
        d.line([x, ry + rh, x, ry + rh + 16], fill=CREAM, width=3)
    d.line([rx - 14, ry - 8, rx + rw + 14, ry - 8], fill=WOOD_D, width=6)
    # Hair salon sign next door: scissors pictogram on a board.
    sx, sy = 60, 210
    rrect(d, [sx, sy, sx + 120, sy + 96], 10, CREAM, INK, 3)
    for dx, dy in [(34, 26), (34, 62)]:
        d.ellipse([sx + dx, sy + dy, sx + dx + 26, sy + dy + 26],
                  outline=INK, width=5)
    d.line([sx + 52, sy + 40, sx + 96, sy + 74], fill=INK, width=6)
    d.line([sx + 52, sy + 74, sx + 96, sy + 40], fill=INK, width=6)
    # String lights across the street.
    for strand in range(2):
        y0 = 196 + strand * 44
        pts = []
        for x in range(0, W + 1, 16):
            y = y0 + math.sin(x / W * math.pi * 3 + strand) * 14 + 10
            pts.append((x, y))
        d.line(pts, fill=INK, width=2)
        for i, (x, y) in enumerate(pts[::3]):
            col = [GOLD, ORANGE, TEAL_L, RED][i % 4]
            circle(d, x, y + 8, 6, col, INK, 1)
    # Stall counter along the bottom.
    d.rectangle([0, 520, W, 640], fill=WOOD_D)
    for x in range(0, W, 96):
        d.line([x, 520, x, 640], fill=(110, 74, 40, 255), width=3)
    d.rectangle([0, 512, W, 528], fill=WOOD)
    d.line([0, 512, W, 512], fill=WOOD_L, width=3)
    # Cobblestones strip above the counter.
    for row in range(2):
        for x in range(-20 + row * 30, W, 62):
            d.ellipse([x, 462 + row * 26, x + 56, 492 + row * 26],
                      fill=(28, 104, 112, 255), outline=TEAL_D, width=2)
    # Plank stack leaning at the left wall.
    for i in range(4):
        x = 26 + i * 30
        d.polygon([(x, 512), (x + 22, 512), (x + 52, 330), (x + 30, 330)],
                  fill=[WOOD, WOOD_L, WOOD_PALE, WOOD][i], outline=INK)
    save(img, "background.png")


def title():
    img = Image.new("RGBA", (620, 150), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(SERIF, 76)
    text = "OFFCUT ALLEY"
    # shrink to fit
    while d.textbbox((0, 0), text, font=font, stroke_width=8)[2] > 600:
        font = ImageFont.truetype(SERIF, font.size - 4)
    d.text((310, 58), text, font=font, fill=CREAM, anchor="mm",
           stroke_width=8, stroke_fill=INK)
    # small saw + rug stripe under the words
    for i, col in enumerate([RED, MARIGOLD, TEAL_L, ORANGE, GOLD]):
        d.rectangle([150 + i * 64, 116, 150 + i * 64 + 56, 130], fill=col)
    d.rectangle([150, 116, 470, 130], outline=INK, width=2)
    save(img, "title.png")


def plank(name, base, dark, light, seed, stamp=False):
    img = Image.new("RGBA", (600, 60), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    wood_grain(d, 2, 4, 598, 56, base, dark, light, seed)
    # end grain rings at both ends
    for cx in (16, 584):
        for rr in (16, 11, 6):
            d.ellipse([cx - rr, 30 - rr, cx + rr, 30 + rr],
                      outline=dark, width=2)
    if stamp:
        # shared-rack stamp: a small heart in a circle
        cx, cy = 300, 30
        circle(d, cx, cy, 17, CREAM, INK, 2)
        d.polygon([(cx, cy + 10), (cx - 10, cy - 2), (cx - 5, cy - 10),
                   (cx, cy - 4), (cx + 5, cy - 10), (cx + 10, cy - 2)],
                  fill=RED)
    save(img, name)


def saw():
    img = Image.new("RGBA", (300, 174), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # blade: long trapezoid with teeth along the bottom edge
    blade = [(18, 96), (238, 62), (252, 92), (40, 128)]
    d.polygon(blade, fill=(196, 204, 210, 255), outline=INK)
    for i in range(26):
        t = i / 26
        x = 40 + t * 212
        y = 128 - t * 36
        d.polygon([(x, y), (x + 8, y - 1), (x + 4, y + 9)],
                  fill=(170, 180, 188, 255))
    d.line([30, 100, 240, 70], fill=(226, 232, 238, 255), width=5)
    # wooden handle with grip hole
    rrect(d, [232, 44, 296, 140], 16, WOOD_D, INK, 3)
    rrect(d, [248, 66, 282, 118], 12, (0, 0, 0, 0), INK, 3)
    blend(img, lambda dd: dd.rounded_rectangle(
        [248, 66, 282, 118], 12, fill=(0, 0, 0, 0)))
    # punch the grip hole back to transparent
    hole = Image.new("RGBA", img.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(hole)
    hd.rounded_rectangle([250, 68, 280, 116], 10, fill=(0, 0, 0, 255))
    img.paste((0, 0, 0, 0), (0, 0), hole)
    d = ImageDraw.Draw(img)
    rrect(d, [248, 66, 282, 118], 12, None, INK, 3)
    for x, y in [(240, 56), (240, 128)]:
        circle(d, x, y, 5, GOLD, INK, 1)
    save(img, "saw.png")


def neighbor(name, skin, shirt, pants, hair_style, prop):
    img = Image.new("RGBA", (128, 176), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # legs + shoes
    d.rectangle([44, 128, 60, 164], fill=pants)
    d.rectangle([68, 128, 84, 164], fill=pants)
    d.rectangle([40, 162, 62, 172], fill=INK)
    d.rectangle([66, 162, 88, 172], fill=INK)
    # torso
    rrect(d, [36, 66, 92, 134], 12, shirt, INK, 2)
    # arms
    d.line([40, 76, 22, 118], fill=skin, width=13)
    d.line([88, 76, 106, 118], fill=skin, width=13)
    circle(d, 22, 120, 8, skin, INK, 1)
    circle(d, 106, 120, 8, skin, INK, 1)
    # head
    circle(d, 64, 42, 27, skin, INK, 2)
    circle(d, 54, 40, 3.4, INK)
    circle(d, 74, 40, 3.4, INK)
    d.arc([52, 42, 76, 62], 15, 165, fill=INK, width=3)
    circle(d, 44, 52, 5, (232, 150, 130, 160))
    circle(d, 84, 52, 5, (232, 150, 130, 160))
    if hair_style == "bun":
        circle(d, 64, 12, 12, HAIR, INK, 1)
        d.pieslice([37, 15, 91, 52], 180, 360, fill=HAIR)
    elif hair_style == "long":
        d.rectangle([36, 16, 48, 84], fill=HAIR)
        d.rectangle([80, 16, 92, 84], fill=HAIR)
        d.pieslice([37, 14, 91, 54], 180, 360, fill=HAIR)
    elif hair_style == "cap":
        d.pieslice([36, 12, 92, 50], 180, 360, fill=RED)
        d.rectangle([34, 30, 96, 38], fill=RED)
    elif hair_style == "chef":
        rrect(d, [40, 2, 88, 30], 10, WHITE, INK, 2)
        d.rectangle([40, 24, 88, 34], fill=WHITE, outline=INK)
    elif hair_style == "hat":
        d.ellipse([28, 22, 100, 42], fill=MARIGOLD, outline=INK, width=2)
        d.pieslice([42, 2, 86, 40], 180, 360, fill=MARIGOLD_D)
    elif hair_style == "grey":
        d.pieslice([37, 14, 91, 54], 180, 360, fill=(200, 198, 194, 255))
        circle(d, 64, 12, 11, (200, 198, 194, 255), INK, 1)
        d.ellipse([42, 32, 60, 50], outline=INK, width=2)
        d.ellipse([68, 32, 86, 50], outline=INK, width=2)
    if prop == "scissors":
        d.line([100, 112, 122, 92], fill=GREY, width=5)
        d.line([100, 126, 122, 140], fill=GREY, width=5)
        circle(d, 98, 114, 6, None, INK, 2)
        circle(d, 98, 128, 6, None, INK, 2)
        d.rectangle([46, 78, 82, 134], fill=TEAL_L, outline=INK)  # apron
    elif prop == "bread":
        d.ellipse([84, 102, 126, 130], fill=(222, 170, 96, 255),
                  outline=INK, width=2)
        for x in (94, 104, 114):
            d.line([x, 108, x - 4, 120], fill=WOOD_D, width=3)
    elif prop == "shawl":
        d.polygon([(36, 70), (92, 70), (104, 128), (24, 128)],
                  fill=RED, outline=INK)
        for i, col in enumerate([MARIGOLD, TEAL_L, GOLD]):
            d.line([30 + i * 4, 96 + i * 12, 98 - i * 4, 96 + i * 12],
                   fill=col, width=5)
    elif prop == "cane":
        d.line([104, 96, 112, 170], fill=WOOD_D, width=6)
        d.arc([94, 84, 114, 104], 270, 90, fill=WOOD_D, width=6)
    elif prop == "ball":
        circle(d, 104, 126, 17, WHITE, INK, 2)
        d.polygon([(104, 114), (114, 122), (110, 134), (98, 134),
                   (94, 122)], fill=INK)
    elif prop == "fish":
        d.polygon([(84, 118), (112, 104), (112, 132)], fill=TEAL_L,
                  outline=INK)
        d.ellipse([66, 104, 98, 132], fill=(120, 190, 200, 255),
                  outline=INK, width=2)
        circle(d, 76, 114, 3.4, INK)
    save(img, name)


def item(name, draw_fn):
    img = Image.new("RGBA", (124, 96), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    draw_fn(d)
    save(img, name)


def items():
    L = lambda d, pts, w=6: d.line(pts, fill=INK, width=w, joint="curve")
    item("item_shelf.png", lambda d: (
        L(d, [(14, 26), (110, 26)]), L(d, [(14, 56), (110, 56)]),
        L(d, [(24, 26), (24, 86)]), L(d, [(100, 26), (100, 86)]),
        d.rectangle([34, 8, 46, 26], fill=RED),
        d.rectangle([54, 4, 66, 26], fill=TEAL_L),
        d.rectangle([74, 10, 86, 26], fill=MARIGOLD),
        d.rectangle([40, 40, 56, 56], fill=GREEN),
        d.rectangle([66, 38, 84, 56], fill=ORANGE)))
    item("item_bench.png", lambda d: (
        d.rectangle([10, 34, 114, 46], fill=WOOD, outline=INK),
        L(d, [(22, 46), (18, 86)]), L(d, [(102, 46), (106, 86)]),
        L(d, [(20, 68), (104, 68)]),
        d.rectangle([10, 22, 114, 32], fill=WOOD_L, outline=INK)))
    item("item_loom.png", lambda d: (
        L(d, [(18, 10), (18, 88)]), L(d, [(106, 10), (106, 88)]),
        L(d, [(18, 16), (106, 16)]), L(d, [(18, 82), (106, 82)]),
        [d.line([30 + i * 8, 16, 30 + i * 8, 82],
                fill=[RED, MARIGOLD, TEAL_L][i % 3], width=3)
         for i in range(10)],
        d.rectangle([18, 44, 106, 58], fill=RED, outline=INK)))
    item("item_crate.png", lambda d: (
        d.rectangle([22, 22, 102, 86], outline=INK, width=6),
        L(d, [(22, 44), (102, 44)]), L(d, [(22, 66), (102, 66)]),
        L(d, [(22, 22), (102, 86)], 4), L(d, [(102, 22), (22, 86)], 4),
        circle(d, 44, 16, 11, ORANGE, INK, 2),
        circle(d, 66, 12, 11, MARIGOLD, INK, 2),
        circle(d, 86, 17, 10, RED, INK, 2)))
    item("item_table.png", lambda d: (
        d.rectangle([8, 30, 116, 42], fill=WOOD, outline=INK),
        L(d, [(20, 42), (16, 88)]), L(d, [(104, 42), (108, 88)]),
        d.ellipse([46, 14, 78, 30], fill=WHITE, outline=INK, width=2),
        circle(d, 62, 20, 6, RED)))
    item("item_stool.png", lambda d: (
        d.ellipse([26, 18, 98, 40], fill=WOOD_L, outline=INK, width=3),
        L(d, [(36, 38), (30, 88)]), L(d, [(88, 38), (94, 88)]),
        L(d, [(62, 40), (62, 88)]), L(d, [(32, 68), (92, 68)])))
    item("item_planter.png", lambda d: (
        d.polygon([(30, 46), (94, 46), (86, 88), (38, 88)],
                  fill=(186, 92, 58, 255), outline=INK),
        d.rectangle([26, 38, 98, 50], fill=(150, 68, 42, 255),
                    outline=INK),
        [d.line([62, 40, 62 + dx, 14], fill=GREEN, width=5)
         for dx in (-22, -10, 0, 10, 22)],
        circle(d, 40, 14, 8, RED), circle(d, 62, 8, 8, MARIGOLD),
        circle(d, 84, 14, 8, ORANGE)))
    item("item_ladder.png", lambda d: (
        L(d, [(36, 6), (28, 90)]), L(d, [(88, 6), (96, 90)]),
        [L(d, [(34 - i * 1, 24 + i * 18), (90 + i * 1, 24 + i * 18)])
         for i in range(4)]))
    item("item_toybox.png", lambda d: (
        d.rectangle([16, 40, 108, 88], fill=TEAL_L, outline=INK, width=3),
        d.rectangle([12, 30, 112, 44], fill=TEAL, outline=INK, width=3),
        circle(d, 40, 24, 13, RED, INK, 2),
        d.rectangle([66, 8, 88, 30], fill=MARIGOLD, outline=INK, width=2),
        d.polygon([(96, 30), (108, 8), (118, 30)], fill=GREEN,
                  outline=INK)))
    item("item_counter.png", lambda d: (
        d.rectangle([10, 36, 114, 48], fill=WOOD, outline=INK),
        d.rectangle([18, 48, 106, 88], fill=WOOD_D, outline=INK),
        [d.line([x, 48, x, 88], fill=INK, width=3)
         for x in (40, 62, 84)],
        d.rectangle([28, 16, 52, 36], fill=WHITE, outline=INK),
        circle(d, 84, 26, 10, GOLD, INK, 2)))
    item("item_bed.png", lambda d: (
        L(d, [(14, 14), (14, 88)]), L(d, [(110, 40), (110, 88)]),
        d.rectangle([14, 56, 110, 70], fill=TEAL_L, outline=INK),
        d.rectangle([14, 44, 52, 58], fill=WHITE, outline=INK),
        d.rectangle([52, 50, 110, 70], fill=RED, outline=INK),
        L(d, [(14, 24), (44, 24)])))
    item("item_bookshelf.png", lambda d: (
        d.rectangle([18, 8, 106, 90], outline=INK, width=6),
        L(d, [(18, 36), (106, 36)]), L(d, [(18, 64), (106, 64)]),
        [d.rectangle([26 + i * 13, 16, 36 + i * 13, 36],
                     fill=[RED, TEAL_L, MARIGOLD, GREEN, ORANGE][i % 5])
         for i in range(6)],
        [d.rectangle([26 + i * 13, 44, 36 + i * 13, 64],
                     fill=[MARIGOLD, GREEN, RED, TEAL_L, GOLD][i % 5])
         for i in range(6)],
        [d.rectangle([26 + i * 13, 72, 36 + i * 13, 90],
                     fill=[TEAL_L, ORANGE, GOLD, RED, GREEN][i % 5])
         for i in range(6)]))


def star():
    img = Image.new("RGBA", (72, 72), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pts = []
    for i in range(10):
        r = 32 if i % 2 == 0 else 14
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((36 + r * math.cos(a), 36 + r * math.sin(a)))
    d.polygon(pts, fill=GOLD, outline=INK, width=3)
    save(img, "star.png")


def lock():
    img = Image.new("RGBA", (60, 80), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.arc([14, 6, 46, 44], 180, 360, fill=GREY, width=8)
    rrect(d, [8, 34, 52, 74], 8, MARIGOLD_D, INK, 3)
    circle(d, 30, 52, 7, INK)
    d.rectangle([27, 52, 33, 64], fill=INK)
    save(img, "lock.png")


def particle():
    img = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    circle(d, 12, 12, 10, WHITE)
    circle(d, 12, 12, 6, (255, 255, 255, 200))
    save(img, "particle.png")


def check():
    img = Image.new("RGBA", (44, 44), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    circle(d, 22, 22, 20, GREEN, INK, 2)
    d.line([12, 23, 19, 31], fill=WHITE, width=6)
    d.line([19, 31, 33, 14], fill=WHITE, width=6)
    save(img, "check.png")


def atlas():
    names = sorted(f for f in os.listdir(ART) if f.endswith(".png"))
    with open(os.path.join(ART, "atlas.atlas"), "w") as f:
        for n in names:
            f.write('images {\n  image: "/art/%s"\n}\n' % n)
    print("wrote atlas with", len(names), "images")


def main():
    background()
    title()
    plank("plank.png", WOOD, WOOD_D, WOOD_L, seed=7)
    plank("plank_offcut.png", WOOD_PALE, WOOD, WOOD_L, seed=11, stamp=True)
    saw()
    neighbor("neighbor_salon.png", SKIN, TEAL_L, INK, "long", "scissors")
    neighbor("neighbor_baker.png", SKIN_D, WHITE, TEAL_D, "chef", "bread")
    neighbor("neighbor_weaver.png", SKIN_D, RED, INK, "bun", "shawl")
    neighbor("neighbor_grandma.png", SKIN, (120, 70, 140, 255), INK,
             "grey", "cane")
    neighbor("neighbor_kid.png", SKIN, MARIGOLD, TEAL, "cap", "ball")
    neighbor("neighbor_fisher.png", SKIN_D, GREEN, WOOD_D, "hat", "fish")
    items()
    star()
    lock()
    particle()
    check()
    atlas()


if __name__ == "__main__":
    main()
