"""Neko Hacker — cyberpunk twin-tail DJ with cat-ear headphones and holographic decks."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_EXTRA, G_HAT, G_PROP, G_TORSO, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas
from anime_stage.roster import M, CharacterDef, Traits, register


class Neko(Humanoid):
    lower = "skirt"
    skirt_len = 11.0
    skirt_flare = 11.0
    stocking_cover = 0.55
    stocking_band = "neon"
    eye_slant = 0.35
    default_expression = "smug"

    def leg_materials(self, far: bool):
        return ("skin", "legwear", "shoe")

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.back_hair_short(cv, rig, drop=5.0)
        self.twin_tails(cv, rig, length=33.0, width=5.2, y=10.0, out=0.42, curl=3.5, tie="neon")

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.hair_cap(cv, rig)
        self.bangs(cv, rig)
        self.side_locks(cv, rig, length=13.0, width=3.0)
        self.hair_shine(cv, rig)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        neon = self.m("neon")
        # Zipper line, hem band and a little hood behind the neck.
        cv.stroke([t.pt(0.8 * rig.far, 24.0), t.pt(0.5 * rig.far, 8.5)], neon, 2, width=0.9, only_grp=G_TORSO)
        self.band(cv, rig, 7.2, 8.8, "neon", 2, grps=(G_TORSO,))
        cv.ellipse(rig.neck[0] - 1.0, rig.neck[1] + 0.6, 7.6, 3.0, self.m("top"), 1, grp=G_EXTRA, form=1.0,
                   bevel=2.0)

    def arm_detail(self, cv, rig, far, sh, el, hand, base) -> None:
        cuff = (hand[0] + (el[0] - hand[0]) * 0.22, hand[1] + (el[1] - hand[1]) * 0.22)
        cv.capsule(cuff, hand, self.arm_r[2] + 0.5, self.arm_r[2] + 0.5, self.m("neon"), base,
                   only=self.m("sleeve"))

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        dark, neon = self.m("gear"), self.m("neon")
        # Headband arc over the crown.
        pts = [h.pt(math.cos(a) * (R + 1.6) - rig.turn, 2.4 + math.sin(a) * (R + 1.4))
               for a in [math.radians(d) for d in range(20, 161, 20)]]
        cv.stroke(pts, dark, 2, width=2.2, grp=G_HAT)
        self.animal_ears(cv, rig, "gear", "neon", height=9.5, width=9.0, spread=11.0,
                         twitch=rig.pose.ch("ear"))
        for side in (-1, 1):
            k = 1.0 if side < 0 else rig.far
            c = h.pt(side * (R + 0.6) * k - rig.turn * 1.2, 0.5)
            cv.ellipse(c[0], c[1], 3.6 * k + 0.4, 5.0, dark, 2, rot=h.rot, grp=G_HAT, form=1.0, bevel=2.0, cast=1.0)
            cv.ellipse(c[0], c[1], 1.5 * k, 2.6, neon, 3, rot=h.rot)

    def front(self, cv: Canvas, rig: Rig) -> None:
        deck = rig.pose.ch("deck")
        if deck <= 0.0:
            return
        holo, neon = self.m("holo"), self.m("neon")
        cx = rig.hip[0] + 9.0
        cy = rig.chest[1] - 9.5
        cv.poly([(cx - 13, cy), (cx + 14, cy + 1.5), (cx + 12, cy - 3.2), (cx - 11, cy - 4.2)], holo, 2, r=0.4,
                grp=G_PROP)
        for i, x in enumerate((-8.5, -5.5, -2.5, 0.5, 3.5, 6.5, 9.5)):
            hgt = 2.0 + 5.5 * abs(math.sin(rig.pose.ch("eq") * 6.283 + i * 1.7))
            cv.capsule((cx + x, cy + 2.6), (cx + x, cy + 2.6 + hgt), 0.9, 0.9, neon if i % 2 else holo, 3, grp=G_PROP)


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
            M("hair", (240, 82, 178)),
            M("iris", (40, 222, 236)),
            M("top", (52, 46, 84)),
            M("sleeve", (52, 46, 84)),
            M("bottom", (255, 110, 170)),
            M("legwear", (36, 32, 58)),
            M("shoe", (240, 240, 250), value_span=0.2),
            M("gear", (44, 44, 70)),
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
