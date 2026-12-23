"""Starlight Witch — bookish star witch: pointed hat, lavender hair, cape, star staff, grimoire."""

from __future__ import annotations

import math

import numpy as np

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_EXTRA, G_HAT, G_PROP, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas, Point, quad, spline
from anime_stage.roster import M, CharacterDef, Traits, ramp, register, soft


class Witch(Humanoid):
    lower = "skirt"
    skirt_len = 13.0
    skirt_flare = 12.5
    eye_slant = -0.2
    sleeve_drop = 7.0
    sleeve_trim = "gold"
    default_expression = "neutral"
    fringe_line = (
        (-21.0, 3.0), (-18.5, -8.0), (-14.0, 5.5), (-12.5, 0.0), (-8.0, 7.5), (-6.5, -0.5), (-2.0, 8.5), (0.5, 0.0),
        (4.0, 8.5), (6.5, 0.0), (10.0, 7.0), (12.5, 0.5), (15.0, 5.0), (18.5, -7.0), (21.0, 3.0),
    )

    def leg_materials(self, far: bool):
        return ("legwear", "legwear", "shoe")

    def back(self, cv: Canvas, rig: Rig) -> None:
        self.cape(cv, rig, "cape", length=35.0, width=14.0)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        y = rig.head.oy
        cv.fade(self.m("hair"), y - 8.0, y - 40.0)
        self.mane(cv, rig, length=41.0, top=20.0, mid=26.0, bottom=22.0, tips=7, depth=8.0, wave=1.8)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.fringe(cv, rig, part=0.0, shine=False)
        self.side_locks(cv, rig, length=30.0, width=5.6, curl=2.2)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        self.skirt(cv, rig, self.skirt_len + 1.6, self.skirt_flare + 0.4, mat="frill", pleats=9, waist_v=7.6)
        self.skirt(cv, rig, self.skirt_len, self.skirt_flare, pleats=6, trim="gold", trim_w=0.9, puff=0.6)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        self.band(cv, rig, 6.4, 8.4, "gold", 2)

    def collar(self, cv: Canvas, rig: Rig) -> None:
        # A capelet over the shoulders, fastened with a star.
        n, f = rig.neck, rig.far
        sw = rig.sway * 0.3
        c = self.m("cape")
        hem = [(n[0] - 11.0 + sw, n[1] - 9.0), (n[0] - 5.5 + sw, n[1] - 11.6), (n[0] + 0.4 + sw, n[1] - 8.4),
               (n[0] + 5.8 * f + sw, n[1] - 11.6), (n[0] + 11.0 * f + sw, n[1] - 9.0)]
        pts = spline([(n[0] - 3.8, n[1] + 1.0), (n[0] - 8.0, n[1] - 2.4)] + hem + [(n[0] + 8.0 * f, n[1] - 2.4),
                                                                               (n[0] + 3.8 * f, n[1] + 1.0)], n=4)
        cv.shape(pts, c, 2, grp=G_EXTRA, form=1.0, bevel=3.0, cast=1.2)
        edge = spline([(p[0], p[1] + 1.1) for p in hem], n=4)
        cv.stroke(edge, self.m("gold"), 2, width=0.8, only=c, only_grp=G_EXTRA)
        self.bow(cv, (n[0] + 0.6, n[1] - 3.0), 4.2, "ribbon", tails=6.5)
        self.sparkle(cv, (n[0] + 0.6, n[1] - 3.0), 2.6, "star", 3)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        hat, inner, gold = self.m("hat"), self.m("cape"), self.m("gold")
        x0 = rig.fx * 0.25
        y0 = R - 7.5
        sway = rig.sway * 0.8
        # Brim: a wide disc seen from slightly below, its underside in shadow.
        disc = spline([h.pt(x0 - 33.0, y0 - 3.4), h.pt(x0 - 22.0, y0 + 2.6), h.pt(x0, y0 + 5.0), h.pt(x0 + 21.0, y0 + 3.2),
                       h.pt(x0 + 32.0, y0 - 1.8), h.pt(x0 + 23.0, y0 - 5.2), h.pt(x0, y0 - 4.4), h.pt(x0 - 22.0, y0 - 6.6)],
                      closed=True, n=6)
        cv.shape(disc, inner, 1, grp=G_HAT, cast=3.4)
        top = spline([h.pt(x0 - 33.0, y0 - 3.4), h.pt(x0 - 22.0, y0 + 2.8), h.pt(x0, y0 + 6.6), h.pt(x0 + 21.0, y0 + 3.8),
                      h.pt(x0 + 32.0, y0 - 1.8), h.pt(x0 + 22.0, y0 - 1.4), h.pt(x0, y0 - 0.4), h.pt(x0 - 22.0, y0 - 2.6)],
                     closed=True, n=6)
        cv.shape(top, hat, 2, grp=G_HAT, form=1.0, bevel=2.0, hi=0.9)
        # Crown: a soft cone that folds over at the tip.
        tip = h.pt(x0 - 25.0 + sway, R + 15.5 + rig.bounce * 0.5)
        left = quad(h.pt(x0 - 17.5, y0 + 1.6), h.pt(x0 - 12.0, R + 9.0), h.pt(x0 - 11.0 + sway * 0.4, R + 16.0), 6) \
            + quad(h.pt(x0 - 11.0 + sway * 0.4, R + 16.0), h.pt(x0 - 15.0 + sway * 0.7, R + 19.0), tip, 5)
        right = quad(tip, h.pt(x0 - 9.0 + sway * 0.7, R + 30.0), h.pt(x0 + 3.0 + sway * 0.3, R + 21.0), 7) \
            + quad(h.pt(x0 + 3.0 + sway * 0.3, R + 21.0), h.pt(x0 + 10.0, R + 12.0), h.pt(x0 + 17.5, y0 + 2.4), 7) \
            + quad(h.pt(x0 + 17.5, y0 + 2.4), h.pt(x0, y0 - 1.0), h.pt(x0 - 17.5, y0 + 1.6), 6)
        cv.shape(left + right, hat, 2, grp=G_EXTRA, form=1.0, bevel=6.0, lo=-0.2, hi=0.75)
        for a, b, c in (((-9.0, R + 15.0), (-3.0, R + 15.0), (4.0, R + 18.5)), ((-10.0, R + 8.0), (-5.0, R + 10.5), (1.0, R + 9.5))):
            cv.tone_curve(h.pt(x0 + a[0], a[1]), h.pt(x0 + b[0], b[1]), h.pt(x0 + c[0], c[1]), -1, width=0.8, mats=hat,
                          grps=G_EXTRA)
        band = quad(h.pt(x0 - 19.0, y0 + 2.8), h.pt(x0, y0 + 0.4), h.pt(x0 + 19.0, y0 + 3.6), 8) + [h.pt(x0 + 19.0, y0 + 3.6)]
        cv.stroke(band, gold, 2, width=3.0, only=hat, only_grp=G_EXTRA)
        self.bow(cv, h.pt(x0 + 12.5, y0 + 4.4), 5.0, "ribbon", rot=0.15, tails=6.0)
        self.sparkle(cv, (tip[0] - 0.6, tip[1] - 3.2), 3.6, "star", 3)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name == "staff":
            direction = rig.pose.ch("staff", 0.10)
            tip, _ = self.rod(cv, hand, direction, 25.0, 17.0, "wood", r=0.95, form=1.0, bevel=0.8)
            glow = rig.pose.ch("cast")
            dx, dy = math.sin(direction), math.cos(direction)
            c = (tip[0] + dx * 4.6, tip[1] + dy * 4.6)
            ring = [(c[0] + math.cos(a) * 5.0, c[1] + math.sin(a) * 5.0)
                    for a in np.linspace(2.4 - direction, 7.0 - direction, 14)]
            cv.ribbon(np.asarray(ring, dtype=np.float32), np.linspace(0.45, 1.0, 14), self.m("gold"), 2, grp=G_PROP)
            self.sparkle(cv, c, 4.0 + 1.8 * glow, "star", 2 if glow < 0.5 else 3)
            cv.ellipse(c[0], c[1], 1.4, 1.4, self.m("star"), 4, grp=G_PROP)
            self.grip(cv, hand, 2 if not far else 1)
        elif name == "book":
            c = (hand[0] + 1.0, hand[1] + 5.0 + 1.2 * math.sin(rig.pose.ch("float") * 6.283))
            cover, page = self.m("book"), self.m("page")
            cv.poly([(c[0] - 9.0, c[1] + 4.8), (c[0], c[1] + 3.0), (c[0] + 9.0, c[1] + 4.8), (c[0] + 9.0, c[1] - 3.4),
                     (c[0], c[1] - 5.2), (c[0] - 9.0, c[1] - 3.4)], cover, 2, r=0.6, grp=G_PROP, cast=1.2)
            for s in (-1, 1):
                cv.shape(quad((c[0], c[1] + 2.4), (c[0] + s * 4.0, c[1] + 5.8), (c[0] + s * 8.0, c[1] + 4.2), 4)
                         + quad((c[0] + s * 8.0, c[1] + 4.2), (c[0] + s * 8.0, c[1]), (c[0] + s * 8.0, c[1] - 2.4), 2)
                         + quad((c[0] + s * 8.0, c[1] - 2.4), (c[0] + s * 4.0, c[1] - 1.2), (c[0], c[1] - 4.2), 4), page, 2)
                for v in (1.6, -0.2):
                    cv.tone_curve((c[0] + s * 1.8, c[1] + v), (c[0] + s * 4.0, c[1] + v + 1.4), (c[0] + s * 6.4, c[1] + v + 0.8),
                                  -1, mats=page)
            cv.stroke([(c[0], c[1] + 2.6), (c[0], c[1] - 4.4)], page, 0, width=0.0)


def _staffed(pose: Pose, p: float) -> Pose:
    return pose.but(prop_n="staff", arm_n=(-0.95, 0.10), x={"staff": -0.10})


@mo.motion(period=1.4, steps=14, expression="excited")
def signature(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.3, airborne=True, lift=1.5 + 1.2 * s, lean=-0.05, head_tilt=-0.10,
        arm_n=(-2.30 + 0.10 * s, -0.20), prop_n="staff",
        arm_f=(1.50, 0.60), arm_f_front=True,
        leg_n=(-0.22, 0.42), leg_f=(0.36, 0.75),
        sway=1.5 * s, bounce=-2.0 + 1.0 * s,
        x={"staff": -0.25, "cast": 0.5 + 0.5 * s},
    )


@mo.motion(period=3.0, steps=12, expression="calm")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.5, head_tilt=0.16, head_dy=-0.5, lean=0.04,
        arm_f=(0.80, 1.10), arm_f_front=True, prop_f="book",
        arm_n=(0.55, 1.30),
        sway=0.5 * s, x={"float": p},
    )


@mo.motion(period=0.5, steps=8, expression="excited")
def special(p: float) -> Pose:
    return mo.special.fn(p).but(prop_n="staff", x={"staff": -0.2, "cast": 1.0})


register(
    CharacterDef(
        id="witch",
        name="Starlight Witch",
        tagline="Bookish star witch who rides moonbeams and calls down starfall",
        home_scene="shrine",
        figure=Witch,
        materials=[
            soft("hair", (206, 184, 250), (160, 130, 222), tip=(168, 214, 255), tip_shadow=(124, 160, 232)),
            ramp("iris", [(56, 22, 112), (98, 50, 176), (156, 96, 236), (214, 156, 255), (250, 226, 255)]),
            soft("top", (126, 98, 208), (88, 62, 164)),
            soft("sleeve", (126, 98, 208), (88, 62, 164)),
            soft("bottom", (112, 84, 194), (78, 54, 152)),
            soft("frill", (248, 242, 255), (204, 192, 236)),
            soft("cape", (74, 58, 140), (50, 38, 104)),
            soft("hat", (92, 72, 166), (62, 46, 124)),
            soft("ribbon", (255, 146, 178), (214, 90, 148)),
            soft("gold", (252, 212, 122), (216, 152, 92)),
            soft("legwear", (64, 52, 106), (44, 34, 78)),
            soft("shoe", (132, 84, 80), (88, 52, 66)),
            soft("wood", (176, 124, 92), (122, 80, 78)),
            soft("book", (186, 76, 104), (132, 46, 84)),
            soft("page", (255, 250, 236), (226, 208, 206)),
            M("star", (255, 228, 120), emissive=True),
        ],
        motions={
            "idle": mo.extend(mo.idle, _staffed),
            "walk": mo.extend(mo.walk, lambda pose, p: pose.but(prop_n="staff", arm_n=(-0.85, 0.10),
                                                                 x={"staff": -0.04})),
            "wave": mo.extend(mo.wave_hello, _staffed),
            "signature": signature,
            "quirk": quirk,
            "special": special,
        },
        traits=Traits(energy=0.35, sociability=0.55, playfulness=0.45, focus=0.85, shyness=0.4),
        accent=(200, 170, 255),
        vfx="stars",
        levitates=True,
        quirk="reads a floating grimoire",
        signature="Starfall Circle",
        chatter=("By the stars!", "Footnote 47...", "Hat stays ON.", "Tea, anyone?", "Twinkle twinkle~"),
    )
)
