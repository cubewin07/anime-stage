"""King Slime — a jiggly crowned gel monarch. Not a humanoid: one squashy teardrop body."""

from __future__ import annotations

import math

import numpy as np

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_HAT, G_HEAD, Frame, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, sd_circle, sd_ellipse, smin
from anime_stage.roster import M, CharacterDef, Traits, ramp, register


class Slime(Humanoid):
    eye_w = 3.9
    eye_h = 5.4
    blush_always = True
    default_expression = "happy"
    aspect = 1.25
    scale = 1.22

    def solve(self, pose: Pose, expr=None, blink=None) -> Rig:
        rig = super().solve(pose, expr, blink)
        knee = 0.5 * (pose.leg_n[1] + pose.leg_f[1])
        s = max(-0.42, min(0.40, pose.squash * 0.30 + pose.breath * 0.035 - knee * 0.07))
        self._w = 25.0 * (1.0 - 0.62 * s)
        self._h = 43.0 * (1.0 + s)
        self._y0 = max(0.0, pose.lift * 1.6 + pose.dy) if pose.airborne else 0.0
        self._x0 = pose.dx
        self._tilt = pose.lean * 0.6 + pose.head_tilt * 0.6
        self._flat = pose.ch("puddle")
        face = Frame((self._x0 + rig.fx * 0.6 + self._tilt * 8.0, self._y0 + self._h * 0.46 + pose.head_dy),
                     -self._tilt)
        rig.head = face
        return rig

    def draw(self, cv: Canvas, rig: Rig) -> None:
        w, h, x0, y0 = self._w, self._h, self._x0, self._y0
        gel = self.m("skin")
        reg = cv.region(x0 - w - 6, y0 - 1, x0 + w + 6, y0 + h + 8)
        if reg is None:
            return
        sway = rig.sway
        body = sd_ellipse(reg.X, reg.Y, x0, y0 + h * 0.40, w, h * 0.44)
        tipx = x0 + self._tilt * h * 0.9 + sway * 0.9
        peak = sd_circle(reg.X, reg.Y, tipx, y0 + h * 0.90 + rig.bounce * 0.4, 2.6 * (1.0 - self._flat))
        d = smin(body, peak, 9.0 * (1.0 - 0.7 * self._flat))
        d = np.maximum(d, (y0 + 0.2) - reg.Y)  # sits flat on the ground
        cv.paint(reg, d, gel, 2, grp=G_HEAD, form=1.0, bevel=w * 0.55, lo=-0.36, hi=0.62)
        # Glossy highlight and a soft inner glow near the base.
        ld = cv.light_dir
        cv.ellipse(x0 + ld * w * 0.42, y0 + h * 0.60, w * 0.15, h * 0.075, gel, 4, rot=-ld * 0.6, only=gel)
        cv.dot(x0 + ld * w * 0.58, y0 + h * 0.46, gel, 4, r=0.9, only=gel)
        cv.tone_ellipse(x0, y0 - h * 0.02, w * 0.80, h * 0.14, 1, mats=gel)

        if self._flat < 0.6:
            self.face(cv, rig)
            self.crown(cv, rig, tipx, y0 + h * 0.90 + rig.bounce * 0.4)
        self.face_fx(cv, rig)

    def nose(self, cv: Canvas, rig: Rig) -> None:
        return

    def crown(self, cv: Canvas, rig: Rig, x: float, y: float) -> None:
        f = Frame((x, y - 1.0), -self._tilt - rig.sway * 0.03)
        gold = self.m("gold")
        pts = [(-6.5, 0.0), (-7.6, 7.4), (-3.9, 3.6), (0.0, 9.0), (3.9, 3.6), (7.6, 7.4), (6.5, 0.0)]
        cv.poly(f.pts(pts), gold, 2, r=0.5, grp=G_HAT, form=1.0, bevel=2.0, cast=1.4, lo=-0.3, hi=0.5)
        cv.poly(f.pts([(-6.6, 0.0), (6.6, 0.0), (6.4, 2.2), (-6.4, 2.2)]), gold, 1, only=gold)
        for px, m_ in ((-7.6, "ruby"), (0.0, "ruby"), (7.6, "ruby")):
            c = f.pt(px, 8.2 if px else 9.8)
            cv.dot(c[0], c[1], self.m(m_), 3, r=1.3, grp=G_HAT)
        c = f.pt(0.0, 1.2)
        cv.dot(c[0], c[1], self.m("gem"), 3, r=1.2)


@mo.motion(period=2.6, steps=14)
def idle(p: float) -> Pose:
    b = wave(p)
    return REST.but(turn=0.3, squash=0.28 * b, breath=b, sway=0.8 * wave(p, 0.2), head_tilt=0.04 * wave(p, 0.1))


_HOP_SQUASH = REST.but(turn=0.6, squash=-0.85, sway=0.5)
_HOP_RISE = REST.but(turn=0.6, squash=0.95, airborne=True, lift=3.5, sway=-1.5, bounce=-2.0, lean=0.10)
_HOP_TOP = REST.but(turn=0.6, squash=0.25, airborne=True, lift=6.5, sway=-0.5, lean=0.04)
_HOP_FALL = REST.but(turn=0.6, squash=0.70, airborne=True, lift=2.5, sway=0.8, bounce=2.0, lean=-0.04)


@mo.motion(period=0.8, steps=12)
def walk(p: float) -> Pose:
    return keyed(p, [(0.0, _HOP_SQUASH), (0.22, _HOP_RISE), (0.48, _HOP_TOP), (0.74, _HOP_FALL)], loop=True)


@mo.motion(period=0.46, steps=8, expression="focused")
def dash(p: float) -> Pose:
    s = wave(p)
    return REST.but(turn=0.9, squash=-0.5 + 0.25 * s, lean=0.5, sway=-3.5, head_tilt=0.1)


@mo.motion(period=1.0, steps=12, expression="sing")
def dance(p: float) -> Pose:
    s, c = wave(p), wave(p * 2.0)
    return REST.but(turn=0.2, dx=3.0 * s, lean=0.16 * s, squash=0.5 * c, sway=2.0 * s, head_tilt=0.08 * s)


@mo.motion(period=4.0, steps=12, expression="asleep")
def sleep(p: float) -> Pose:
    b = wave(p)
    return REST.but(turn=0.35, squash=-1.1 + 0.12 * b, breath=b, head_dy=-2.0)


@mo.motion(period=0.8, steps=10, expression="joy")
def wave_hello(p: float) -> Pose:
    s = wave(p)
    return REST.but(turn=0.15, lean=0.20 * s, squash=0.35 + 0.15 * wave(p * 2.0), sway=2.0 * s, head_tilt=0.10 * s)


@mo.motion(period=0.9, steps=12, expression="excited")
def signature(p: float) -> Pose:
    big = _HOP_TOP.but(lift=9.0, squash=0.5, turn=0.3)
    return keyed(p, [(0.0, _HOP_SQUASH.but(squash=-1.2, turn=0.3)), (0.2, _HOP_RISE.but(turn=0.3)), (0.5, big),
                     (0.78, _HOP_FALL.but(turn=0.3))], loop=True)


@mo.motion(period=3.0, steps=16, expression="calm")
def quirk(p: float) -> Pose:
    puddle = REST.but(turn=0.3, squash=-1.4, x={"puddle": 1.0}, head_dy=-3.0)
    tall = REST.but(turn=0.3, squash=0.7, x={"puddle": 0.0})
    return keyed(p, [(0.0, REST.but(turn=0.3)), (0.25, puddle), (0.55, puddle), (0.75, tall)], loop=True)


@mo.motion(period=0.5, steps=8, expression="excited")
def special(p: float) -> Pose:
    s = wave(p)
    return REST.but(turn=0.2, airborne=True, lift=3.0 + 1.5 * s, squash=0.6 + 0.3 * s, sway=1.5 * s, bounce=-1.5)


register(
    CharacterDef(
        id="slime",
        name="King Slime",
        tagline="Jiggly crowned slime monarch who rules by bouncing",
        home_scene="beach",
        figure=Slime,
        materials=[
            ramp("skin", [(40, 96, 200), (64, 150, 236), (98, 196, 255), (160, 226, 255), (236, 250, 255)]),
            ramp("blush", [(120, 130, 240), (150, 150, 250), (170, 170, 255), (196, 196, 255), (220, 220, 255)]),
            M("iris", (30, 60, 130)),
            M("mouth", (30, 70, 150)),
            M("gold", (252, 204, 72)),
            M("ruby", (236, 60, 90)),
            M("gem", (90, 240, 200)),
        ],
        motions={
            "idle": idle, "walk": walk, "dash": dash, "dance": dance, "sleep": sleep, "wave": wave_hello,
            "signature": signature, "quirk": quirk, "special": special,
        },
        traits=Traits(energy=0.6, sociability=0.85, playfulness=0.8, focus=0.2, shyness=0.05),
        accent=(120, 200, 255),
        vfx="bubbles",
        quirk="melts into a puddle and reforms",
        signature="Royal Bounce",
        chatter=("Bloop!", "Bow to the jiggle", "Royal decree: snacks", "Squish!", "*wobble*"),
    )
)
