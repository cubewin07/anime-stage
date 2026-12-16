"""Starlight Witch — bookish star witch: pointed hat, lavender hair, cape, star staff, grimoire."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_HAT, G_LOWER, G_PROP, G_TORSO, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register


class Witch(Humanoid):
    lower = "skirt"
    skirt_len = 17.0
    skirt_flare = 12.5
    eye_slant = -0.2
    default_expression = "neutral"

    def leg_materials(self, far: bool):
        return ("legwear", "legwear", "shoe")

    def back(self, cv: Canvas, rig: Rig) -> None:
        self.cape(cv, rig, "cape", length=42.0, width=15.0)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.back_hair_long(cv, rig, length=33.0, width=23.0, n=7, flare=1.3)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        self.skirt(cv, rig, self.skirt_len, self.skirt_flare, pleats=3)
        hem = rig.torso.pt(0, 8.5)[1] - self.skirt_len
        cv.poly([(rig.hip[0] - 30, hem + 3.6), (rig.hip[0] + 30, hem + 3.6), (rig.hip[0] + 30, hem + 1.8),
                 (rig.hip[0] - 30, hem + 1.8)], self.m("gold"), 2, only_grp=G_LOWER)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        self.band(cv, rig, 8.0, 10.4, "gold", 2)
        t = rig.torso
        # Cape clasp and collar.
        cv.poly([t.pt(-6.5, 25.4), t.pt(6.5 * rig.far, 25.4), t.pt(3.0 * rig.far, 21.0), t.pt(-3.0, 21.0)],
                self.m("cape"), 2, r=0.6, only_grp=G_TORSO)
        c = t.pt(0.5 * rig.far, 21.4)
        self.sparkle(cv, c, 2.4, "star", 3)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        hat = self.m("hat")
        x0 = -rig.turn * 1.5
        tipx = x0 - 9.0 + rig.sway * 0.5
        cv.lock(h.pt(x0, R - 4.0), h.pt(x0 + 1.5, R + 12.0), h.pt(tipx, R + 21.0), 13.0, 1.0, hat, 2, n=8,
                grp=G_HAT, form=1.0, bevel=5.0, lo=-0.3, hi=0.7)
        b = h.pt(x0, R - 3.6)
        cv.ellipse(b[0], b[1], 22.5, 4.4, hat, 2, rot=h.rot, grp=G_HAT, form=1.0, bevel=3.0, cast=2.4)
        cv.stroke([h.pt(x0 - 12.0, R - 0.2), h.pt(x0, R + 0.9), h.pt(x0 + 12.0, R - 0.2)], self.m("gold"), 2,
                  width=2.0, only=hat)
        self.sparkle(cv, h.pt(tipx - 1.0, R + 19.0), 2.6, "star", 3)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name == "staff":
            direction = rig.pose.ch("staff", 0.10)
            tip, _ = self.rod(cv, hand, direction, 27.0, 20.0, "wood", r=0.95, form=0.0)
            glow = rig.pose.ch("cast")
            self.sparkle(cv, tip, 4.6 + 1.6 * glow, "star", 3 if glow < 0.5 else 4)
            cv.ellipse(tip[0], tip[1], 1.5, 1.5, self.m("star"), 4, grp=G_PROP)
        elif name == "book":
            c = (hand[0] + 2.0, hand[1] + 4.0 + 1.2 * math.sin(rig.pose.ch("float") * 6.283))
            cover, page = self.m("book"), self.m("page")
            cv.poly([(c[0] - 6.5, c[1] + 3.6), (c[0], c[1] + 2.2), (c[0] + 6.5, c[1] + 3.6),
                     (c[0] + 6.5, c[1] - 2.6), (c[0], c[1] - 3.8), (c[0] - 6.5, c[1] - 2.6)], cover, 2, r=0.6,
                    grp=G_PROP, cast=1.2)
            cv.poly([(c[0] - 5.6, c[1] + 3.2), (c[0], c[1] + 1.8), (c[0] + 5.6, c[1] + 3.2),
                     (c[0] + 5.6, c[1] - 1.6), (c[0], c[1] - 2.8), (c[0] - 5.6, c[1] - 1.6)], page, 3,
                    only=cover)
            cv.stroke([(c[0], c[1] + 1.8), (c[0], c[1] - 2.8)], cover, 1, width=0.0)


def _staffed(pose: Pose, p: float) -> Pose:
    return pose.but(prop_n="staff", arm_n=(-0.42, 0.95), x={"staff": 0.10})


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
            M("hair", (190, 158, 244)),
            M("iris", (150, 96, 236)),
            M("top", (104, 76, 190)),
            M("sleeve", (104, 76, 190)),
            M("bottom", (92, 64, 172)),
            M("cape", (62, 46, 120)),
            M("hat", (78, 56, 150)),
            M("gold", (246, 200, 92)),
            M("legwear", (48, 40, 82)),
            M("shoe", (120, 76, 60)),
            M("wood", (150, 100, 64)),
            M("book", (150, 60, 84)),
            M("page", (250, 244, 226), value_span=0.2),
            M("star", (255, 228, 120), emissive=True),
        ],
        motions={
            "idle": mo.extend(mo.idle, _staffed),
            "walk": mo.extend(mo.walk, lambda pose, p: pose.but(prop_n="staff", arm_n=(-0.30, 0.90),
                                                                 x={"staff": 0.16})),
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
