"""4x supersampled HD cel-shaded vector anime sprite generator (neko, witch, mecha)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import List, Sequence, Tuple

from PIL import Image, ImageDraw

RGBA = Tuple[int, int, int, int]
Pt = Tuple[float, float]

SS_W = 1040
SS_H = 1120
OUT_H = 260

INK: RGBA = (30, 20, 44, 255)
SKIN: RGBA = (255, 228, 210, 255)
SKIN_SHADE: RGBA = (236, 186, 166, 255)
BLUSH: RGBA = (255, 134, 168, 175)
WHITE: RGBA = (255, 255, 255, 255)


def _bezier(p0: Pt, p1: Pt, p2: Pt, p3: Pt, steps: int = 18) -> List[Pt]:
    pts: List[Pt] = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = (u ** 3) * p0[0] + 3 * (u ** 2) * t * p1[0] + 3 * u * (t ** 2) * p2[0] + (t ** 3) * p3[0]
        y = (u ** 3) * p0[1] + 3 * (u ** 2) * t * p1[1] + 3 * u * (t ** 2) * p2[1] + (t ** 3) * p3[1]
        pts.append((x, y))
    return pts


def _darken(col: Tuple[int, int, int], f: float = 0.72) -> RGBA:
    return (int(col[0] * f), int(col[1] * f), int(col[2] * f), 255)


def _lighten(col: Tuple[int, int, int], f: float = 1.24) -> RGBA:
    return (
        min(255, int(col[0] * f + 24)),
        min(255, int(col[1] * f + 24)),
        min(255, int(col[2] * f + 24)),
        255,
    )


def _outlined_poly(
    draw: ImageDraw.ImageDraw, pts: Sequence[Pt], fill: RGBA, outline: RGBA = INK, width: int = 8
) -> None:
    draw.polygon(pts, fill=fill)
    closed = list(pts) + [pts[0]]
    draw.line(closed, fill=outline, width=width, joint="curve")


def _outlined_ellipse(
    draw: ImageDraw.ImageDraw,
    box: Tuple[float, float, float, float],
    fill: RGBA,
    outline: RGBA = INK,
    width: int = 8,
) -> None:
    draw.ellipse(box, fill=fill, outline=outline, width=width)


def _draw_anime_eye(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    iris_rgb: Tuple[int, int, int],
    excited: bool = False,
) -> None:
    # Slightly almond-shaped anime sclera with soft upper eyelid shadow.
    sclera = (
        _bezier((cx - rx, cy + 4), (cx - rx * 0.65, cy - ry), (cx + rx * 0.65, cy - ry), (cx + rx, cy + 4))
        + _bezier((cx + rx, cy + 4), (cx + rx * 0.65, cy + ry * 0.92), (cx - rx * 0.65, cy + ry * 0.92), (cx - rx, cy + 4))
    )
    _outlined_poly(draw, sclera, WHITE, INK, width=5)
    # Soft top sclera shadow.
    draw.arc((cx - rx + 4, cy - ry + 6, cx + rx - 4, cy + 10), start=190, end=350, fill=(220, 224, 242, 255), width=9)

    # Rich multi-tone iris (taller oval, centered slightly inward).
    irx, iry = rx * 0.60, ry * 0.80
    draw.ellipse((cx - irx, cy - iry + 3, cx + irx, cy + iry - 1), fill=(*iris_rgb, 255))
    draw.ellipse(
        (cx - irx * 0.90, cy - iry * 0.88 + 2, cx + irx * 0.90, cy + iry * 0.18),
        fill=_darken(iris_rgb, 0.56),
    )
    # Deep pupil + vibrant lower iris glow arc.
    draw.ellipse((cx - irx * 0.42, cy - iry * 0.25, cx + irx * 0.42, cy + iry * 0.36), fill=INK)
    draw.arc(
        (cx - irx * 0.72, cy - 2, cx + irx * 0.72, cy + iry * 0.82),
        start=18,
        end=162,
        fill=_lighten(iris_rgb, 1.42),
        width=9,
    )

    # Bold sweeping anime upper eyelash + wing + lower lash accent.
    lash = _bezier(
        (cx - rx - 9, cy - ry * 0.05),
        (cx - rx * 0.52, cy - ry * 1.12),
        (cx + rx * 0.52, cy - ry * 1.12),
        (cx + rx + 13, cy - ry * 0.22),
    )
    draw.line(lash, fill=INK, width=13, joint="curve")
    draw.line([(cx - rx * 0.55, cy - ry * 1.26), (cx + rx * 0.55, cy - ry * 1.26)], fill=INK, width=5)

    # Crisp dual anime sparkle highlights.
    draw.ellipse((cx - irx * 0.66, cy - iry * 0.74, cx - irx * 0.08, cy - iry * 0.20), fill=WHITE)
    draw.ellipse((cx + irx * 0.18, cy + iry * 0.24, cx + irx * 0.50, cy + iry * 0.56), fill=WHITE)
    if excited:
        sx, sy = cx, cy + iry * 0.06
        draw.polygon(
            [
                (sx, sy - 9),
                (sx + 3, sy - 2),
                (sx + 9, sy),
                (sx + 3, sy + 2),
                (sx, sy + 9),
                (sx - 3, sy + 2),
                (sx - 9, sy),
                (sx - 3, sy - 2),
            ],
            fill=WHITE,
        )


def _draw_chibi_face(
    draw: ImageDraw.ImageDraw,
    cx: float,
    hy: float,
    iris_rgb: Tuple[int, int, int],
    excited: bool = False,
) -> None:
    # Tapered anime chibi cheek & chin contour.
    head = (
        _bezier((cx - 166, hy - 36), (cx - 172, hy + 112), (cx - 88, hy + 158), (cx + 4, hy + 166))
        + _bezier((cx + 4, hy + 166), (cx + 96, hy + 158), (cx + 174, hy + 110), (cx + 168, hy - 36))
        + _bezier((cx + 168, hy - 36), (cx + 158, hy - 182), (cx - 158, hy - 182), (cx - 166, hy - 36))
    )
    _outlined_poly(draw, head, SKIN, INK, width=9)
    # Soft forehead cel-shadow under bangs + chin shadow.
    draw.chord((cx - 160, hy - 140, cx + 160, hy + 15), start=185, end=355, fill=SKIN_SHADE)
    draw.arc((cx - 72, hy + 122, cx + 80, hy + 162), start=15, end=165, fill=SKIN_SHADE, width=9)

    # Blush ovals + tiny anime cheek hatch lines.
    for side in (-1, 1):
        bx = cx + side * 98
        draw.ellipse((bx - 28, hy + 46, bx + 28, hy + 68), fill=BLUSH)
        for hx in (-10, 4):
            draw.line((bx + hx, hy + 60, bx + hx + 6, hy + 50), fill=(255, 102, 146, 220), width=4)

    _draw_anime_eye(draw, cx - 64, hy + 14, 42, 46, iris_rgb, excited=excited)
    _draw_anime_eye(draw, cx + 76, hy + 14, 40, 46, iris_rgb, excited=excited)

    # Tiny anime dot nose + mouth.
    draw.ellipse((cx + 6, hy + 58, cx + 12, hy + 64), fill=(216, 152, 138, 255))
    if excited:
        mouth = [(cx - 24, hy + 94), (cx + 30, hy + 94), (cx + 18, hy + 126), (cx - 14, hy + 126)]
        _outlined_poly(draw, mouth, (238, 96, 128, 255), INK, width=6)
        draw.ellipse((cx - 12, hy + 108, cx + 16, hy + 124), fill=(255, 158, 180, 255))
    else:
        smile = _bezier((cx - 18, hy + 98), (cx - 4, hy + 114), (cx + 14, hy + 114), (cx + 26, hy + 96))
        draw.line(smile, fill=INK, width=6, joint="curve")


def _draw_hair_gloss(draw: ImageDraw.ImageDraw, cx: float, hy: float, hi: RGBA) -> None:
    """Paint crisp anime hair specular highlight segments."""
    for sx, ex, yoff in ((-105, -55, -118), (-35, 35, -124), (55, 110, -115)):
        draw.polygon(
            [(cx + sx, hy + yoff), (cx + ex, hy + yoff - 6), (cx + ex - 8, hy + yoff + 14), (cx + sx - 8, hy + yoff + 18)],
            fill=hi,
        )


def _draw_neko(action: bool) -> Image.Image:
    im = Image.new("RGBA", (SS_W, SS_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, hy = SS_W * 0.50, 385.0
    hair = (255, 122, 198)
    hair_dark = _darken(hair, 0.72)
    hair_hi = _lighten(hair, 1.32)
    cyan = (0, 238, 255, 255)
    magenta = (255, 72, 188, 255)
    hoodie = (46, 48, 92, 255)
    hoodie_dark = (30, 32, 64, 255)

    # S-curved cat tail with glowing cyan tip.
    tail = (
        _bezier((cx - 75, 805), (cx - 235, 825), (cx - 330, 680), (cx - 265, 550))
        + _bezier((cx - 265, 550), (cx - 235, 525), (cx - 215, 560), (cx - 240, 592))
        + _bezier((cx - 240, 592), (cx - 268, 675), (cx - 200, 780), (cx - 65, 780))
    )
    _outlined_poly(d, tail, (36, 32, 60, 255), INK, width=8)
    _outlined_ellipse(d, (cx - 285, 534, cx - 234, 584), cyan, INK, width=6)

    # Flowing twin-tails with cel-shaded ribbons.
    for side in (-1, 1):
        shift = 28 if (action and side == -1) else 0
        tt = (
            _bezier((cx + side * 145, hy - 35), (cx + side * (298 + shift), hy + 68), (cx + side * (288 + shift), hy + 285), (cx + side * (205 + shift), hy + 388))
            + _bezier((cx + side * (205 + shift), hy + 388), (cx + side * (162 + shift), hy + 324), (cx + side * (182 + shift), hy + 180), (cx + side * 132, hy + 45))
        )
        _outlined_poly(d, tt, hair_dark, INK, width=8)
        inner = (
            _bezier((cx + side * 162, hy - 12), (cx + side * (255 + shift), hy + 80), (cx + side * (252 + shift), hy + 230), (cx + side * (198 + shift), hy + 318))
            + _bezier((cx + side * (198 + shift), hy + 318), (cx + side * 182, hy + 205), (cx + side * 172, hy + 98), (cx + side * 150, hy + 20))
        )
        d.polygon(inner, fill=(*hair, 255))
        _outlined_ellipse(d, (cx + side * 142 - 18, hy + 2, cx + side * 142 + 18, hy + 38), cyan, INK, width=5)

    # Boots & kneesocks.
    for side, lift in ((-1, -22 if action else 0), (1, 0)):
        lx = cx + side * 56
        _outlined_poly(d, [(lx - 24, 825 + lift), (lx + 24, 825 + lift), (lx + 22, 875 + lift), (lx - 22, 875 + lift)], SKIN, INK, width=7)
        _outlined_poly(d, [(lx - 25, 868 + lift), (lx + 25, 868 + lift), (lx + 24, 916 + lift), (lx - 24, 916 + lift)], hoodie_dark, INK, width=7)
        _outlined_poly(d, [(lx - 32, 905 + lift), (lx + 36, 905 + lift), (lx + 46, 995 + lift), (lx - 36, 995 + lift)], hoodie_dark, INK, width=8)
        d.rectangle((lx - 30, 915 + lift, lx + 34, 930 + lift), fill=cyan)

    # Pleated skirt with cel-shaded hem stripe.
    skirt = [(cx - 102, 735), (cx + 102, 735), (cx + 154, 858), (cx - 154, 858)]
    _outlined_poly(d, skirt, magenta, INK, width=8)
    d.polygon([(cx - 148, 832), (cx + 148, 832), (cx + 154, 854), (cx - 154, 854)], fill=cyan)
    for px in (-78, -26, 26, 78):
        d.line((cx + px * 0.68, 740, cx + px, 852), fill=_darken((255, 72, 188), 0.72), width=6)

    # Techwear cropped hoodie + collar + straps.
    torso = _bezier((cx - 96, 545), (cx - 126, 650), (cx - 126, 732), (cx - 104, 762)) + [(cx + 104, 762)] + _bezier((cx + 104, 762), (cx + 126, 732), (cx + 126, 650), (cx + 96, 545))
    _outlined_poly(d, torso, hoodie, INK, width=9)
    _outlined_poly(d, [(cx - 72, 540), (cx + 72, 540), (cx + 52, 592), (cx - 52, 592)], hoodie_dark, INK, width=7)
    d.line((cx, 588, cx, 758), fill=cyan, width=8)
    _outlined_ellipse(d, (cx - 28, 622, cx + 28, 676), magenta, INK, width=6)

    # Arms.
    if action:
        _outlined_poly(d, [(cx - 98, 575), (cx - 165, 655), (cx - 60, 695), (cx - 40, 655)], hoodie, INK, width=8)
        _outlined_poly(d, [(cx + 98, 575), (cx + 175, 650), (cx + 75, 695), (cx + 55, 655)], hoodie, INK, width=8)
    else:
        _outlined_poly(d, [(cx - 98, 575), (cx - 165, 695), (cx - 115, 725), (cx - 68, 635)], hoodie, INK, width=8)
        _outlined_poly(d, [(cx + 98, 575), (cx + 188, 518), (cx + 216, 558), (cx + 118, 635)], hoodie, INK, width=8)
        _outlined_ellipse(d, (cx + 176, 492, cx + 224, 540), SKIN, INK, width=7)

    _draw_chibi_face(d, cx, hy, (0, 224, 255), excited=action)

    # Layered bangs + side-locks framing cheeks + hair gloss!
    bangs = (
        _bezier((cx - 178, hy - 35), (cx - 178, hy - 218), (cx + 178, hy - 218), (cx + 178, hy - 35))
        + [(cx + 175, hy + 80), (cx + 146, hy + 95), (cx + 132, hy - 12), (cx + 98, hy - 74), (cx + 52, hy - 16), (cx + 8, hy - 84), (cx - 40, hy - 12), (cx - 92, hy - 76), (cx - 134, hy - 10), (cx - 148, hy + 95), (cx - 175, hy + 80)]
    )
    _outlined_poly(d, bangs, (*hair, 255), INK, width=9)
    _draw_hair_gloss(d, cx, hy, hair_hi)

    # Glowing cyber cat-ear headphones.
    d.arc((cx - 188, hy - 202, cx + 188, hy + 130), start=190, end=350, fill=hoodie_dark, width=22)
    for side in (-1, 1):
        _outlined_ellipse(d, (cx + side * 162 - 30, hy - 50, cx + side * 162 + 30, hy + 50), hoodie, INK, width=8)
        _outlined_ellipse(d, (cx + side * 162 - 15, hy - 26, cx + side * 162 + 15, hy + 26), cyan, INK, width=5)
        ear = [(cx + side * 62, hy - 158), (cx + side * 134, hy - 275), (cx + side * 162, hy - 124)]
        _outlined_poly(d, ear, hoodie, INK, width=8)
        d.polygon([(cx + side * 82, hy - 164), (cx + side * 126, hy - 240), (cx + side * 145, hy - 144)], fill=magenta)

    if action:
        deck = [(cx - 180, 690), (cx + 210, 670), (cx + 250, 745), (cx - 140, 765)]
        _outlined_poly(d, deck, (18, 196, 238, 225), (170, 252, 255, 255), width=7)
        for k in range(5):
            kx = cx - 125 + k * 68
            d.rectangle((kx, 705, kx + 44, 725), fill=(255, 255, 255, 235))
        d.rectangle((cx - 80, 738, cx + 160, 750), fill=magenta)

    return im


def _draw_witch(action: bool) -> Image.Image:
    im = Image.new("RGBA", (SS_W, SS_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, hy = SS_W * 0.50, 428.0
    hair = (196, 152, 255)
    hair_dark = _darken(hair, 0.72)
    hair_hi = _lighten(hair, 1.28)
    purple = (88, 50, 150, 255)
    purple_dark = (58, 32, 102, 255)
    gold = (255, 212, 84, 255)

    # Billowing starry cape.
    cape = (
        _bezier((cx - 108, 565), (cx - 285, 680), (cx - 310, 860), (cx - 210, 910))
        + [(cx + 210, 910)]
        + _bezier((cx + 210, 910), (cx + 310, 860), (cx + 285, 680), (cx + 108, 565))
    )
    _outlined_poly(d, cape, purple_dark, INK, width=9)
    for sx, sy in ((cx - 165, 815), (cx + 155, 825), (cx - 115, 740)):
        _outlined_ellipse(d, (sx - 12, sy - 12, sx + 12, sy + 12), gold, INK, width=4)

    back_hair = _bezier((cx - 170, hy), (cx - 230, hy + 190), (cx - 175, hy + 340), (cx, hy + 320)) + _bezier((cx, hy + 320), (cx + 175, hy + 340), (cx + 230, hy + 190), (cx + 170, hy))
    _outlined_poly(d, back_hair, hair_dark, INK, width=8)

    # Boots.
    for side, lift in ((-1, -24 if action else 0), (1, -10 if action else 0)):
        lx = cx + side * 52
        _outlined_poly(d, [(lx - 22, 835 + lift), (lx + 22, 835 + lift), (lx + 20, 915 + lift), (lx - 20, 915 + lift)], SKIN, INK, width=7)
        _outlined_poly(d, [(lx - 30, 900 + lift), (lx + 34, 900 + lift), (lx + 42, 985 + lift), (lx - 34, 985 + lift)], purple_dark, INK, width=8)
        d.rectangle((lx - 26, 902 + lift, lx + 30, 918 + lift), fill=gold)

    # Flared dress with pleated layers & golden belt ribbon.
    dress = [(cx - 94, 585), (cx + 94, 585), (cx + 168, 865), (cx - 168, 865)]
    _outlined_poly(d, dress, purple, INK, width=9)
    d.polygon([(cx - 166, 842), (cx + 166, 842), (cx + 168, 865), (cx - 168, 865)], fill=gold)
    d.rectangle((cx - 102, 668, cx + 102, 688), fill=gold)
    _outlined_poly(d, [(cx - 42, 588), (cx + 42, 588), (cx, 658)], (245, 238, 255, 255), INK, width=6)
    _outlined_ellipse(d, (cx - 18, 654, cx + 18, 692), (255, 118, 198, 255), INK, width=5)

    if action:
        _outlined_poly(d, [(cx - 92, 605), (cx - 185, 515), (cx - 148, 480), (cx - 65, 575)], purple, INK, width=8)
        _outlined_poly(d, [(cx + 92, 605), (cx + 205, 470), (cx + 235, 505), (cx + 115, 645)], purple, INK, width=8)
        wx, wy = cx + 265, 315.0
        d.line((cx + 205, 495, wx, wy), fill=(168, 108, 68, 255), width=14)
    else:
        _outlined_poly(d, [(cx - 92, 605), (cx - 155, 710), (cx - 115, 735), (cx - 65, 645)], purple, INK, width=8)
        _outlined_poly(d, [(cx + 92, 605), (cx + 175, 650), (cx + 150, 695), (cx + 75, 645)], purple, INK, width=8)
        wx, wy = cx + 225, 495.0
        d.line((cx + 150, 675, wx, wy), fill=(168, 108, 68, 255), width=14)

    star_pts: List[Pt] = []
    for k in range(10):
        r = 52.0 if k % 2 == 0 else 22.0
        ang = -math.pi / 2 + k * math.pi / 5
        star_pts.append((wx + math.cos(ang) * r, wy + math.sin(ang) * r))
    _outlined_poly(d, star_pts, gold, INK, width=7)
    _outlined_ellipse(d, (wx - 14, wy - 14, wx + 14, wy + 14), WHITE, INK, width=4)

    _draw_chibi_face(d, cx, hy, (255, 192, 72), excited=action)
    bangs = (
        _bezier((cx - 176, hy - 35), (cx - 176, hy - 205), (cx + 176, hy - 205), (cx + 176, hy - 35))
        + [(cx + 170, hy + 82), (cx + 144, hy + 94), (cx + 128, hy - 10), (cx + 90, hy - 72), (cx + 42, hy - 14), (cx, hy - 78), (cx - 48, hy - 14), (cx - 94, hy - 72), (cx - 134, hy - 8), (cx - 146, hy + 94), (cx - 170, hy + 82)]
    )
    _outlined_poly(d, bangs, (*hair, 255), INK, width=9)
    _draw_hair_gloss(d, cx, hy, hair_hi)

    # Oversized tilted starry witch hat.
    _outlined_ellipse(d, (cx - 285, hy - 145, cx + 285, hy - 45), purple_dark, INK, width=9)
    cone = _bezier((cx - 165, hy - 110), (cx - 140, hy - 295), (cx - 45, hy - 365), (cx - 145, hy - 395)) + _bezier((cx - 145, hy - 395), (cx + 35, hy - 355), (cx + 150, hy - 245), (cx + 165, hy - 110))
    _outlined_poly(d, cone, purple, INK, width=9)
    d.polygon([(cx - 158, hy - 132), (cx + 158, hy - 132), (cx + 162, hy - 102), (cx - 162, hy - 102)], fill=gold)
    _outlined_poly(d, [(cx - 28, hy - 142), (cx + 28, hy - 142), (cx + 28, hy - 94), (cx - 28, hy - 94)], gold, INK, width=6)

    if action:
        for sx, sy, sr in ((cx - 220, 320, 22), (cx + 140, 220, 18), (cx + 285, 440, 16)):
            _outlined_ellipse(d, (sx - sr, sy - sr, sx + sr, sy + sr), gold, INK, width=5)

    return im


def _draw_mecha(action: bool) -> Image.Image:
    im = Image.new("RGBA", (SS_W, SS_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, hy = SS_W * 0.50, 375.0
    armor_w = (242, 246, 255, 255)
    armor_s = (196, 208, 232, 255)
    cobalt = (46, 88, 206, 255)
    cobalt_d = (30, 60, 152, 255)
    crimson = (228, 52, 72, 255)
    gold = (255, 208, 62, 255)
    emerald = (52, 255, 174, 255)
    cyan = (64, 238, 255, 255)

    _outlined_poly(d, [(cx - 165, 535), (cx + 165, 535), (cx + 145, 705), (cx - 145, 705)], (68, 80, 114, 255), INK, width=8)
    if action:
        for side in (-1, 1):
            fx = cx + side * 115
            flame = [(fx - 42, 700), (fx + 42, 700), (fx + side * 28, 925)]
            _outlined_poly(d, flame, cyan, (140, 250, 255, 255), width=6)
            d.polygon([(fx - 20, 700), (fx + 20, 700), (fx + side * 14, 835)], fill=WHITE)

    # Angled armored legs & beveled boots.
    for side, lift in ((-1, -20 if action else 0), (1, 10 if action else 0)):
        lx = cx + side * 74
        _outlined_poly(d, [(lx - 44, 755 + lift), (lx + 44, 755 + lift), (lx + 48, 895 + lift), (lx - 48, 895 + lift)], armor_w, INK, width=8)
        d.polygon([(lx - 10, 760 + lift), (lx + 42, 760 + lift), (lx + 44, 890 + lift), (lx - 6, 890 + lift)], fill=armor_s)
        _outlined_poly(d, [(lx - 54, 885 + lift), (lx + 54, 885 + lift), (lx + 64, 965 + lift), (lx - 58, 965 + lift)], cobalt, INK, width=8)
        _outlined_poly(d, [(lx - 32, 805 + lift), (lx + 32, 805 + lift), (lx + 26, 845 + lift), (lx - 26, 845 + lift)], crimson, INK, width=5)

    # Torso with cel-shaded chest plates & waist thrusters.
    chest = [(cx - 135, 545), (cx + 135, 545), (cx + 115, 765), (cx - 115, 765)]
    _outlined_poly(d, chest, cobalt, INK, width=9)
    d.polygon([(cx + 10, 548), (cx + 132, 548), (cx + 112, 760), (cx + 10, 760)], fill=cobalt_d)
    _outlined_poly(d, [(cx - 78, 565), (cx + 78, 565), (cx + 58, 668), (cx - 58, 668)], armor_w, INK, width=7)
    _outlined_poly(d, [(cx - 46, 668), (cx + 46, 668), (cx, 748)], crimson, INK, width=7)
    d.rectangle((cx - 32, 586, cx + 32, 626), fill=gold)

    # Angular layered shoulder pauldrons & forearms.
    for side in (-1, 1):
        px = cx + side * 168
        pauldron = [(px - 74, 520), (px + 74, 520), (px + 94, 636), (px - 88, 636)]
        _outlined_poly(d, pauldron, crimson, INK, width=8)
        d.rectangle((px - 48, 544, px + 48, 564), fill=gold)
        _outlined_poly(d, [(px - 40, 632), (px + 40, 632), (px + 44, 748), (px - 44, 748)], armor_w, INK, width=8)

    if action:
        _outlined_ellipse(d, (cx + 165, 535, cx + 310, 775), (42, 238, 255, 175), WHITE, width=9)
        _outlined_ellipse(d, (cx + 195, 575, cx + 280, 735), (140, 255, 232, 190), cyan, width=6)

    # SD Gundam-inspired helmet with cel-shaded cheek guard & crest.
    helmet = (
        _bezier((cx - 185, hy + 15), (cx - 185, hy - 175), (cx + 185, hy - 175), (cx + 185, hy + 15))
        + [(cx + 155, hy + 125), (cx, hy + 155), (cx - 155, hy + 125)]
    )
    _outlined_poly(d, helmet, armor_w, INK, width=9)
    for side in (-1, 1):
        _outlined_poly(d, [(cx + side * 168 - 28, hy - 45), (cx + side * 168 + 28, hy - 45), (cx + side * 168 + 28, hy + 65), (cx + side * 168 - 28, hy + 65)], armor_s, INK, width=7)

    visor = [(cx - 135, hy - 22), (cx + 135, hy - 22), (cx + 115, hy + 48), (cx - 115, hy + 48)]
    _outlined_poly(d, visor, (24, 32, 54, 255), INK, width=7)
    for side in (-1, 1):
        ex = cx + side * 62
        eye = [(ex - 42, hy - 8), (ex + 42, hy - 2), (ex + 28, hy + 34), (ex - 36, hy + 30)]
        _outlined_poly(d, eye, emerald, WHITE, width=4)

    _outlined_poly(d, [(cx - 75, hy + 55), (cx + 75, hy + 55), (cx + 48, hy + 135), (cx - 48, hy + 135)], armor_s, INK, width=7)
    d.line((cx - 34, hy + 78, cx + 34, hy + 78), fill=INK, width=5)
    d.line((cx - 26, hy + 94, cx + 26, hy + 94), fill=INK, width=5)
    _outlined_poly(d, [(cx - 32, hy + 104), (cx + 32, hy + 104), (cx + 22, hy + 138), (cx - 22, hy + 138)], crimson, INK, width=5)

    v_left = [(cx, hy - 95), (cx - 210, hy - 235), (cx - 175, hy - 265), (cx, hy - 145)]
    v_right = [(cx, hy - 95), (cx + 210, hy - 235), (cx + 175, hy - 265), (cx, hy - 145)]
    _outlined_poly(d, v_left, gold, INK, width=8)
    _outlined_poly(d, v_right, gold, INK, width=8)
    _outlined_poly(d, [(cx - 32, hy - 155), (cx + 32, hy - 155), (cx + 24, hy - 88), (cx - 24, hy - 88)], crimson, INK, width=7)

    return im


def generate_vector_sprites(out_dir: Path) -> List[Path]:
    """Render and downscale 4x supersampled cel-shaded anime PNGs for neko, witch, mecha."""
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("neko_idle.png", _draw_neko(False)),
        ("neko_action.png", _draw_neko(True)),
        ("witch_idle.png", _draw_witch(False)),
        ("witch_action.png", _draw_witch(True)),
        ("mecha_idle.png", _draw_mecha(False)),
        ("mecha_action.png", _draw_mecha(True)),
    ]
    saved: List[Path] = []
    for fname, raw_im in jobs:
        bbox = raw_im.getbbox()
        if bbox:
            pad = 16
            x0 = max(0, bbox[0] - pad)
            y0 = max(0, bbox[1] - pad)
            x1 = min(raw_im.width, bbox[2] + pad)
            y1 = min(raw_im.height, bbox[3] + pad)
            raw_im = raw_im.crop((x0, y0, x1, y1))
        cw, ch = raw_im.size
        new_w = max(16, int(round(cw * (OUT_H / ch))))
        final = raw_im.resize((new_w, OUT_H), Image.Resampling.LANCZOS)
        dst = out_dir / fname
        final.save(dst, format="PNG", optimize=True)
        saved.append(dst)
    return saved


if __name__ == "__main__":
    default_out = Path(__file__).resolve().parent / "assets" / "sprites"
    paths = generate_vector_sprites(default_out)
    print(f"Generated {len(paths)} vector sprites in {default_out}")
