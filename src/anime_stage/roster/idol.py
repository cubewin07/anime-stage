"""Starlight Idol — twin-bun pop idol: ribbons, frilled dress, star microphone."""

from __future__ import annotations

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_EXTRA, G_PROP, G_TORSO, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register


class Idol(Humanoid):
    lower = "skirt"
    sleeve = "short"
    skirt_len = 11.5
    skirt_flare = 13.0
    eye_w = 4.9
    eye_h = 6.0
    eye_slant = -0.1
    blush_always = True
    default_expression = "happy"

    def leg_materials(self, far: bool):
        return ("skin", "legwear", "shoe")

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.back_hair_short(cv, rig, drop=5.0)
        self.twin_tails(cv, rig, length=27.0, width=5.6, y=12.0, out=0.50, curl=4.5, tie="ribbon", bun=4.6)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.hair_cap(cv, rig)
        self.bangs(cv, rig)
        self.side_locks(cv, rig, length=14.0, width=3.0, curl=1.8)
        self.hair_shine(cv, rig)
        self.sparkle(cv, rig.head.pt(rig.fx + 11.0, 9.5), 2.6, "star", 3)  # star hair clip

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        self.skirt(cv, rig, self.skirt_len + 2.6, self.skirt_flare + 1.0, mat="frill", pleats=0)
        self.skirt(cv, rig, self.skirt_len, self.skirt_flare, pleats=4)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        cv.poly([t.pt(-5.0, 25.6), t.pt(5.0 * rig.far, 25.6), t.pt(2.6 * rig.far, 21.5), t.pt(-2.6, 21.5)],
                self.m("frill"), 2, r=0.5, only_grp=G_TORSO)
        self.band(cv, rig, 8.2, 10.2, "ribbon", 2, grps=(G_TORSO,))
        self.bow(cv, t.pt(0.4 * rig.far, 20.4), 3.4, "ribbon")
        for sh, k in ((rig.sh_n, 1.0), (rig.sh_f, rig.far)):  # puff sleeves
            cv.ellipse(sh[0], sh[1] - 0.4, 4.4 * k + 0.4, 4.0, self.m("sleeve"), 2, grp=G_EXTRA, form=1.0,
                       bevel=2.4, cast=1.0)

    def leg_detail(self, cv, rig, far, hipj, knee, ank) -> None:
        top = (knee[0] + (ank[0] - knee[0]) * 0.12, knee[1] + (ank[1] - knee[1]) * 0.12)
        cv.capsule(knee, top, self.leg_r[1] + 0.3, self.leg_r[1] + 0.3, self.m("ribbon"), 1 if far else 2,
                   only=self.m("legwear"))

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "mic":
            return
        direction = rig.pose.ch("mic", 0.2)
        tip, _ = self.rod(cv, hand, direction, 5.0, 2.5, "gear", r=1.0)
        cv.ellipse(tip[0], tip[1], 2.3, 2.3, self.m("star"), 3, grp=G_PROP)
        self.sparkle(cv, (tip[0], tip[1]), 3.4, "star", 4)


_SING_A = REST.but(
    turn=0.3, dx=-1.6, lean=-0.05, head_tilt=-0.10,
    arm_n=(0.50, 2.05), prop_n="mic",
    arm_f=(2.45, 0.30), arm_f_front=True,
    leg_n=(-0.16, 0.0), leg_f=(0.34, 0.45),
    sway=1.2, x={"mic": 0.9},
)
_SING_B = REST.but(
    turn=0.45, dx=1.6, lean=0.06, head_tilt=0.10,
    arm_n=(0.60, 2.00), prop_n="mic",
    arm_f=(1.35, 0.10), arm_f_front=True,
    leg_n=(-0.34, 0.40), leg_f=(0.18, 0.0),
    sway=-1.2, x={"mic": 0.9},
)


@mo.motion(period=1.3, steps=14, expression="sing")
def signature(p: float) -> Pose:
    return keyed(p, [(0.0, _SING_A), (0.5, _SING_B)], loop=True)


@mo.motion(period=1.8, steps=12, expression="wink")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.15, dx=1.5 * s, lean=0.05 * s, head_tilt=0.14,
        arm_f=(2.10, 1.35), arm_f_front=True,  # peace sign by the eye
        arm_n=(-0.55, 1.30),
        leg_n=(-0.14, 0.0), leg_f=(0.30, 0.50),
        sway=1.0 * s,
    )


def _mic(pose: Pose, p: float) -> Pose:
    return pose.but(prop_n="mic", x={"mic": 0.2})


register(
    CharacterDef(
        id="idol",
        name="Starlight Idol",
        tagline="Twin-bun pop idol with a star mic who turns every stage into an encore",
        home_scene="festival",
        figure=Idol,
        materials=[
            M("hair", (255, 214, 104)),
            M("iris", (72, 168, 255)),
            M("top", (255, 128, 184)),
            M("sleeve", (255, 128, 184)),
            M("bottom", (255, 128, 184)),
            M("frill", (255, 244, 250), value_span=0.18),
            M("ribbon", (236, 60, 130)),
            M("legwear", (255, 246, 250), value_span=0.18),
            M("shoe", (236, 60, 130)),
            M("gear", (60, 52, 90)),
            M("star", (255, 232, 120), emissive=True),
        ],
        motions={
            "dance": mo.extend(mo.dance, _mic),
            "signature": signature,
            "quirk": quirk,
        },
        traits=Traits(energy=0.85, sociability=0.95, playfulness=0.8, focus=0.5, shyness=0.05),
        accent=(255, 128, 206),
        vfx="spotlight",
        quirk="practises idol poses and waves to the crowd",
        signature="Spotlight Encore",
        chatter=("Thank you all~!", "Encore! Encore!", "Wave your glowsticks!", "Love & sparkle~!", "Ready, set, sing!"),
    )
)
