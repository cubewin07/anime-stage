"""Neko Hacker — cyberpunk twin-tail DJ with cat-ear headphones and holographic decks."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_ARM_F, G_ARM_N, G_EXTRA, G_HAT, G_PROP, G_TORSO, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas, spline
from anime_stage.roster import M, CharacterDef, Traits, ramp, register, soft


class Neko(Humanoid):
    lower = "skirt"
    skirt_len = 9.0
    skirt_flare = 10.0
    stocking_cover = 0.62
    stocking_band = "neon"
    eye_slant = 0.45
    default_expression = "smug"
    arm_r = (2.9, 2.8, 2.7)  # an oversized hoodie
    fringe_line = (
        (-21.0, 3.5), (-19.0, -7.5), (-14.5, 7.0), (-9.5, 0.5), (-4.0, 10.0), (0.5, -1.0),
        (4.5, 9.0), (6.5, 2.0), (12.0, 8.0), (18.5, -7.0), (21.0, 3.5),
    )

    def leg_materials(self, far: bool):
        return ("skin", "legwear", "shoe")

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        cv.fade(self.m("hair"), h.oy - 10.0, h.oy - 38.0)
        self.bob(cv, rig, drop=15.0, width=21.5, tips=5)
        for side in (-1, 1):
            a = h.pt(side * 20.0 - rig.turn * 1.5, 11.0)
            self.tress(cv, rig, a, 50.0 if side < 0 else 47.0, 12.5, angle=side * 0.30, curl=side * 6.0,
                       shade=2, flip=side, wave=1.4, root=0.42)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.fringe(cv, rig, part=-1.0)
        self.side_locks(cv, rig, length=22.0, width=4.4, inset=0.6)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        self.skirt(cv, rig, self.skirt_len, self.skirt_flare, pleats=7, waist_v=5.6, trim="neon", trim_w=0.7)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        f = rig.far
        # Cropped hoodie: a ribbed hem, a neon zip and drawstrings.
        self.band(cv, rig, 5.0, 7.0, "gear", 2, grps=(G_TORSO,))
        cv.stroke([t.pt(0.5 * f, 19.0), t.pt(0.5 * f, 7.0)], self.m("neon"), 2, width=0.7, only_grp=G_TORSO)
        for side in (-1, 1):
            cv.stroke([t.pt(side * 2.2 * f + 0.5, 17.0), t.pt(side * 2.5 * f + 0.5, 12.2)], self.m("shoe"), 2, width=0.5,
                      only_grp=G_TORSO)

    def collar(self, cv: Canvas, rig: Rig) -> None:
        n = rig.neck
        hood = self.m("top")
        pts = spline([(n[0] - 8.6, n[1] - 1.4), (n[0] - 8.0, n[1] + 2.4), (n[0], n[1] + 3.6), (n[0] + 7.6, n[1] + 2.4),
                      (n[0] + 8.0, n[1] - 1.6), (n[0] + 3.4, n[1] - 3.6), (n[0] + 0.4, n[1] - 5.2), (n[0] - 3.6, n[1] - 3.6)],
                     closed=True, n=4)
        cv.shape(pts, hood, 2, grp=G_EXTRA, form=1.0, bevel=2.4, cast=1.0)
        cv.shape(spline([(n[0] - 4.6, n[1] + 1.0), (n[0], n[1] + 2.0), (n[0] + 4.4, n[1] + 1.0), (n[0] + 0.4, n[1] - 3.0)],
                        closed=True, n=4), self.m("skin"), 1, only=hood)

    def arm_detail(self, cv, rig, far, sh, el, hand, base) -> None:
        g = G_ARM_F if far else G_ARM_N
        for k, w, mat in ((0.16, 0.9, "gear"), (0.52, 0.6, "neon")):
            c = (hand[0] + (el[0] - hand[0]) * k, hand[1] + (el[1] - hand[1]) * k)
            dx, dy = el[0] - hand[0], el[1] - hand[1]
            n = math.hypot(dx, dy) or 1.0
            cv.stroke([(c[0] - dy / n * 4, c[1] + dx / n * 4), (c[0] + dy / n * 4, c[1] - dx / n * 4)], self.m(mat), 2,
                      width=w * 2.0, only=self.m("sleeve"), only_grp=g)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        dark, neon = self.m("gear"), self.m("neon")
        cx = rig.fx * 0.25
        # Headphones with a pair of lit cat ears on the band.
        pts = [h.pt(cx + math.cos(a) * (R + 1.0), 1.6 + math.sin(a) * (R + 2.6))
               for a in [math.radians(d) for d in range(14, 167, 8)]]
        cv.stroke(pts, dark, 2, width=2.6, grp=G_HAT, form=1.0, bevel=1.0, cast=1.0)
        self.animal_ears(cv, rig, "gear", "neon", height=11.0, width=11.0, spread=12.5, twitch=rig.pose.ch("ear"))
        for side in (-1, 1):
            k = 1.0 if side < 0 else 1.0 - 0.35 * rig.turn
            c = h.pt(cx + side * (R + 0.8), -0.5)
            cv.ellipse(c[0], c[1], 4.6 * k, 6.4, dark, 2, rot=h.rot, grp=G_HAT, form=1.0, bevel=2.0, cast=1.0)
            cv.ellipse(c[0], c[1], 2.7 * k, 4.1, neon, 2, rot=h.rot)
            cv.ellipse(c[0], c[1], 1.6 * k, 2.8, dark, 3, rot=h.rot)
        self.pin(cv, h.pt(13.5 + rig.fx * 0.6, 10.0))

    def pin(self, cv: Canvas, c) -> None:
        """Crossed hair clips."""
        for a in (0.6, -0.5):
            dx, dy = math.cos(a) * 2.8, math.sin(a) * 2.8
            cv.stroke([(c[0] - dx, c[1] - dy), (c[0] + dx, c[1] + dy)], self.m("clip"), 2, width=1.1, grp=G_HAT)

    def front(self, cv: Canvas, rig: Rig) -> None:
        deck = rig.pose.ch("deck")
        if deck <= 0.0:
            return
        holo, neon = self.m("holo"), self.m("neon")
        cx = rig.hip[0] + 11.0
        cy = rig.chest[1] - 8.5
        cv.poly([(cx - 15, cy), (cx + 16, cy + 1.6), (cx + 14, cy - 3.6), (cx - 13, cy - 4.8)], holo, 1, r=0.4, grp=G_PROP)
        for x in (-8.0, 8.0):
            cv.ellipse(cx + x, cy - 1.6, 4.6, 1.3, holo, 3, rot=0.05)
            cv.ellipse(cx + x, cy - 1.6, 1.6, 0.6, neon, 4, rot=0.05)
        for i, x in enumerate((-11.0, -7.7, -4.4, -1.1, 2.2, 5.5, 8.8, 12.1)):
            hgt = 1.6 + 5.0 * abs(math.sin(rig.pose.ch("eq") * 6.283 + i * 1.7))
            cv.capsule((cx + x, cy + 3.0), (cx + x, cy + 3.0 + hgt), 0.9, 0.9, neon if i % 2 else holo, 3, grp=G_PROP)


def _idle(pose: Pose, p: float) -> Pose:
    return pose.but(x={"ear": mo.pulse(p, 0.4, 0.06)})


@mo.motion(period=1.0, steps=12, expression="sing")
def signature(p: float) -> Pose:
    s = wave(p * 2.0)
    return REST.but(
        turn=0.55, lean=0.10 + 0.03 * s, head_tilt=0.10 * s, head_dy=-0.6 * abs(s),
        arm_n=(0.85 + 0.25 * s, 0.75), arm_f=(1.10 - 0.25 * s, 0.55), arm_f_front=True,
        leg_n=(-0.20, 0.12 + 0.12 * abs(s)), leg_f=(0.28, 0.20 + 0.12 * abs(s)),
        sway=1.2 * s, bounce=-0.8 * abs(s),
        x={"deck": 1.0, "eq": p, "ear": 0.3 * s},
    )


@mo.motion(period=2.2, steps=12, expression="smug")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.3, head_tilt=0.12 + 0.05 * s, lean=-0.03,
        arm_f=(2.05, 1.10 + 0.08 * s), arm_f_front=True,  # hand up at the ear cup
        arm_n=(-0.50, 1.25),
        leg_n=(-0.10, 0.0), leg_f=(0.22, 0.25),
        sway=0.8 * s, x={"ear": mo.pulse(p, 0.3, 0.1) + mo.pulse(p, 0.7, 0.1)},
    )


def _dance(pose: Pose, p: float) -> Pose:
    return pose.but(x={"ear": 0.5 * wave(p * 2.0)})


register(
    CharacterDef(
        id="neko",
        name="Neko Hacker",
        tagline="Cyberpunk twin-tail DJ dropping neon beats from holographic decks",
        home_scene="cyber",
        figure=Neko,
        materials=[
            soft("hair", (255, 116, 178), (214, 62, 152), tip=(110, 214, 250), tip_shadow=(82, 140, 232)),
            ramp("iris", [(16, 44, 112), (24, 112, 176), (48, 206, 224), (140, 244, 232), (232, 255, 246)]),
            soft("top", (74, 66, 112), (50, 42, 86)),
            soft("sleeve", (74, 66, 112), (50, 42, 86)),
            soft("bottom", (255, 138, 186), (214, 84, 158)),
            soft("legwear", (58, 50, 92), (40, 32, 70)),
            soft("shoe", (250, 248, 255), (204, 196, 230)),
            soft("gear", (52, 48, 82), (36, 30, 62)),
            soft("clip", (255, 226, 120), (232, 166, 90)),
            M("neon", (60, 240, 255), emissive=True),
            M("holo", (150, 120, 255), emissive=True),
        ],
        motions={
            "idle": mo.extend(mo.idle, _idle),
            "dance": mo.extend(mo.dance, _dance),
            "signature": signature,
            "quirk": quirk,
        },
        traits=Traits(energy=0.8, sociability=0.6, playfulness=0.7, focus=0.6, shyness=0.1),
        accent=(0, 238, 255),
        vfx="neon_beat",
        quirk="taps her headphones to the beat",
        signature="Holo-Deck Drop",
        chatter=("Nya~ bass check!", "Dropping the beat!", "Hack the planet!", "Volume UP!", "Ping? Pong~"),
    )
)
