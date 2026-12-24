"""King Slime: a monarch made of jelly. Everything about him wobbles, the crown included."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, Optional, Tuple

from anime_stage.engine import motion as mo
from anime_stage.engine.face import Expression, mouth_pixels
from anime_stage.engine.figure import Anchor, Frame, Humanoid, Rig, corner
from anime_stage.engine.physics import Strand, fan
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import EDGE_INK, Canvas, Point
from anime_stage.roster import CharacterDef, M, Traits, ramp, register

CAPE = 5
# The dome, right half from the foot to the crown: (x, y).
DOME = ((20.0, 0.4), (30.0, 1.6), (35.0, 9.0), (34.0, 22.0), (27.4, 36.0), (15.0, 46.4))
TOP = 50.0


class Slime(Humanoid):
    """The pose drives a blob: `x["flat"]` squeezes it (volume stays the same), `x["nub"]` grows an arm."""

    aspect = 1.7
    default_expression = "happy"
    eye_w = 8.0
    eye_h = 11.0
    eye_gap = 21.0
    eye_slant = -0.1
    strands = {
        **fan("cape", CAPE, Strand(42, nodes=6, root=3.4, tip=1.4, damp=0.24, drag=2.6, wind=0.9)),
    }

    # ------------------------------------------------------------ a body without bones
    def solve(self, pose: Pose, expr: Optional[Expression] = None, blink: Optional[str] = None) -> Rig:
        rig = super().solve(pose, expr, blink)
        fy, fx = self.stretch(pose)
        up = pose.lift + pose.dy
        rig.head = Frame((pose.dx + pose.lean * 20.0, up + 24.5 * fy), -0.6 * pose.lean - pose.head_tilt * 0.5)
        rig.head0 = (rig.head.ox, rig.head.oy)
        rig.fx = 13.0 * pose.turn - 3.0
        top = self.at(pose, 0.0, TOP)
        rig.chest = rig.waist = (pose.dx + pose.lean * 14.0, up + 20.0 * fy)
        rig.hip = (pose.dx, up + 6.0)
        rig.hand_n, rig.hand_f = self.at(pose, -34.0, 16.0), self.at(pose, 34.0, 16.0)
        rig.neck = top
        return rig

    @staticmethod
    def stretch(pose: Pose) -> Tuple[float, float]:
        flat = pose.ch("flat") - 0.03 * pose.breath
        fy = math.exp(-0.55 * flat)
        return fy, 1.0 / math.sqrt(fy) if fy < 1.0 else fy**-0.6

    def at(self, pose: Pose, x: float, y: float) -> Point:
        fy, fx = self.stretch(pose)
        return (pose.dx + x * fx + pose.lean * y * 0.75, pose.lift + pose.dy + y * fy)

    def growth(self, scale: float) -> float:
        return 1.0 + 0.25 * max(0.0, min(1.0, (0.8 - scale) / 0.5))

    def fit(self, rig: Rig, k: float) -> None:
        rig.head = Frame((rig.head.ox, rig.head.oy), rig.head.rot, k)

    def lag_points(self, rig: Rig) -> Dict[str, Point]:
        return {"head": rig.neck, "body": rig.chest, "hand_n": rig.hand_n, "hand_f": rig.hand_f}

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        out: Dict[str, Anchor] = {}
        for i in range(CAPE):
            k = i / (CAPE - 1)
            p = self.at(rig.pose, -30.0 + 34.0 * k, 28.0 + 12.0 * k)
            out[f"cape{i}"] = (p[0], p[1], -0.85 + 0.65 * k)
        return out

    def wobble(self, rig: Rig, x: float, y: float) -> Point:
        """A point of the body, displaced the way the jelly swings."""
        p = self.at(rig.pose, x, y)
        top, side = rig.lag.get("head", (0.0, 0.0)), rig.lag.get("hand_f" if x > 0 else "hand_n", (0.0, 0.0))
        mid = rig.lag.get("body", (0.0, 0.0))
        h = max(0.0, min(1.0, y / TOP))
        w = (1.0 - h) * min(1.0, abs(x) / 30.0) * h * 3.0
        f = h * h
        return (p[0] + 1.1 * top[0] * f + 0.9 * side[0] * w + 0.5 * mid[0] * h * (1 - h),
                max(0.4, p[1] + 1.1 * top[1] * f + 0.9 * side[1] * w))

    # ------------------------------------------------------------ drawing
    def draw(self, cv: Canvas, rig: Rig) -> None:
        pose, d = rig.pose, cv.light_dir
        # On the floor the cape lies in folds rather than flat as paper.
        cape = [[(p[0], max(p[1], 0.6 + 6.5 * i / (CAPE - 1))) for p in line] for i, line in enumerate(self.lines(rig, "cape", CAPE))]
        self.cloth(cv, cape, "cape", 1, form=2.0, scallop=2.0, trim="fur", trim_w=4.0)
        self.nub(cv, rig, far=True)
        rim = [self.wobble(rig, x, y) for x, y in DOME]
        left = [self.wobble(rig, -x, y) for x, y in DOME]
        ripple = 0.9 * rig.lag.get("body", (0.0, 0.0))[0]
        foot = [self.at(pose, 9.0 + ripple, 0.0), self.at(pose, -9.0 + ripple, 0.0)]
        body = cv.shape(rim + [self.wobble(rig, 0.0, TOP)] + left[::-1] + foot[::-1], self.m("skin"), 2, form=4.2, lit=1.4,
                        cast=2.0, edge=EDGE_INK)
        # Light travels through jelly: bright at the bottom opposite the lamp, a dark core above.
        c = self.wobble(rig, -d * 9.0, 9.0)
        fy, fx = self.stretch(pose)
        cv.shade([(c[0] + math.cos(a) * 17.0 * fx, c[1] + math.sin(a) * 6.4 * fy) for a in [i * math.pi / 5 for i in range(10)]],
                 body, 1)
        for x, y, r in ((-20.0, 15.0, 2.2), (17.0, 9.0, 1.6), (22.0, 25.0, 1.3), (-13.0, 6.0, 1.2)):
            if r * cv.scale >= 0.9:  # bubbles inside
                p = self.wobble(rig, x, y)
                cv.ellipse(p[0], p[1], r, r, self.m("skin"), 3, clip=body)
                cv.dot(p[0] + d * r * 0.3, p[1] + r * 0.3, r * 0.4, self.m("skin"), 4, clip=body)
        a, b = self.wobble(rig, d * 21.0, 32.0), self.wobble(rig, d * 26.0, 22.0)
        cv.ellipse(a[0], a[1], 4.6, 2.5, self.m("skin"), 4, rot=-d * 0.75, clip=body)
        cv.ellipse(b[0], b[1], 1.6, 1.6, self.m("skin"), 4, clip=body)
        lay = rig.lag
        rig.head = Frame((rig.head.ox + lay.get("body", (0.0, 0.0))[0] * 0.5, rig.head.oy + lay.get("body", (0.0, 0.0))[1] * 0.4),
                         rig.head.rot, rig.head.k)
        self.face(cv, rig, body)
        self.eyes(cv, rig, body)
        if rig.expr.eyes in ("angry", "teary", "wide", "focused"):
            self.brows(cv, rig)
        self.nub(cv, rig, far=False, on=body)
        self.regalia(cv, rig)
        self.face_fx(cv, rig)

    def mouth(self, cv: Canvas, rig: Rig, head: int, kind: str) -> None:
        rows = mouth_pixels(kind, cv.scale * rig.head.k * 1.55)
        col, row = cv.pixel(*rig.head.pt(rig.fx + 0.6, -10.6))
        dark = self.m("mouth")
        cv.stamp(col - len(rows[0]) // 2, row - len(rows) // 3, rows,
                 {"M": (dark, 0), "R": (self.m("ruby"), 3), "T": (self.m("white"), 4)}, on=head)

    def nose(self, cv: Canvas, rig: Rig, head: int, y: int, u: float) -> None:
        pass

    def nub(self, cv: Canvas, rig: Rig, far: bool, on: Optional[int] = None) -> None:
        """An arm of jelly that grows when he needs one."""
        k = rig.pose.ch("nub_f" if far else "nub_n")
        if k <= 0.05:
            return
        s = 1.0 if far else -1.0
        a = rig.pose.ch("point_f" if far else "point_n", 1.2)
        base = self.wobble(rig, s * 27.0, 20.0)
        lag = rig.lag.get("hand_f" if far else "hand_n", (0.0, 0.0))
        tip = (base[0] + s * math.sin(a) * 17.0 * k + lag[0], base[1] - math.cos(a) * 17.0 * k + lag[1])
        mid = ((base[0] + tip[0]) / 2 + s * 1.5, (base[1] + tip[1]) / 2 - 1.5)
        inside = self.wobble(rig, s * 20.0, 19.0)
        cv.ribbon([inside, base, mid, tip], (4.0, 6.6, 4.6, 5.0 * min(1.0, k)), self.m("skin"), 2, form=2.0, lit=0.8, on=on)

    def regalia(self, cv: Canvas, rig: Rig) -> None:
        lx = rig.lag.get("head", (0.0, 0.0))[0]
        base = self.wobble(rig, 0.0, TOP)
        f = Frame((base[0], base[1] + rig.pose.ch("hat") - 3.2), -rig.pose.lean * 0.8 - lx * 0.045 + 0.10 - rig.pose.ch("tip"))
        w, g = 14.0, self.m("gold")
        cv.shape(f.pts([(-w, 2.0), (-w * 0.5, 4.8), (w * 0.5, 4.8), (w, 2.0), (w * 0.5, 0.2), (-w * 0.5, 0.2)]), g, 0)
        red = [f.pt(-w * 0.80, 3.0), f.pt(-w * 0.66, 11.5), f.pt(0.0, 15.5), f.pt(w * 0.66, 11.5), f.pt(w * 0.80, 3.0)]
        cv.shape(red, self.m("ruby"), 1, form=2.0)
        band = [corner(-w, 1.8), corner(-w - 3.0, 14.0), corner(-w * 0.55, 6.6), corner(-w * 0.52, 16.5), corner(-0.5, 7.4), corner(0.0, 20.0),
                corner(0.5, 7.4), corner(w * 0.52, 16.5), corner(w * 0.55, 6.6), corner(w + 3.0, 14.0), corner(w, 1.8), (w * 0.5, -1.4), (0.0, -2.2),
                (-w * 0.5, -1.4)]
        sid = cv.shape(f.pts(band), g, 2, form=1.8, lit=0.8, cast=2.4, edge=EDGE_INK)
        cv.stroke(f.pts([(-w, 2.0), (-w * 0.5, -0.6), (0.0, -1.3), (w * 0.5, -0.6), (w, 2.0)]), g, 1, width=1.6, clip=sid)
        for x, y in ((-w - 3.0, 14.6), (-w * 0.52, 17.2), (0.0, 20.8), (w * 0.52, 17.2), (w + 3.0, 14.6)):
            p = f.pt(x, y)
            cv.dot(p[0], p[1], 1.6, self.m("gem" if x == 0.0 else "gold"), 3)
        p = f.pt(0.6, 3.0)
        cv.ellipse(p[0], p[1], 2.6, 2.2, self.m("ruby"), 3, clip=sid)
        for s in (-1, 1):
            q = f.pt(s * 7.6, 3.2)
            cv.ellipse(q[0], q[1], 1.5, 1.5, self.m("gem"), 3, clip=sid)


def _blob(flat: float, **kw: object) -> Pose:
    x: Dict[str, float] = {"flat": flat}
    fields: Dict[str, object] = {}
    for k, v in kw.items():
        if k in ("nub_n", "nub_f", "point_n", "point_f", "hat", "tip"):
            x[k] = v  # type: ignore[assignment]
        else:
            fields[k] = v
    return REST.but(x=x, **{"turn": 0.45, **fields})


@mo.motion(period=6.4, steps=64)
def idle(p: float) -> Pose:
    b = wave(p * 2.0)
    j = mo.pulse(p, 0.58, 0.05) - 0.7 * mo.pulse(p, 0.64, 0.05) + 0.4 * mo.pulse(p, 0.70, 0.05)  # a jiggle, just because
    return _blob(0.09 * b + 0.22 * j, turn=0.45 - 0.25 * mo.plateau(p, 0.2, 0.45), look=-0.8 * mo.plateau(p, 0.2, 0.45), lean=0.03 * wave(p))


def _hop(p: float, height: float, squeeze: float, lean: float) -> Pose:
    """One hop: gather, stretch, fly, splat."""
    ks = [
        (0.0, _blob(squeeze * 1.25, lean=lean * 0.3)), (0.11, _blob(squeeze * 0.85, lean=lean), mo.snap),
        (0.28, _blob(-squeeze * 0.75, lean=lean * 1.2, lift=height * 0.35), mo.rush), (0.50, _blob(-0.05, lean=lean * 0.4, lift=height), mo.snap),
        (0.72, _blob(-squeeze * 0.6, lean=-lean * 0.4, lift=height * 0.30), mo.rush), (0.80, _blob(squeeze * 0.15, lean=-lean * 0.3), mo.rush),
        (0.88, _blob(squeeze * 1.3, lean=-lean * 0.2), mo.snap),
        (1.0, _blob(squeeze * 1.25, lean=lean * 0.3)),
    ]
    return keyed(p, ks)


walk = mo.Motion(lambda p: _hop(p, 9.0, 0.42, 0.14), 0.78, 19, True, None, travel=32.0)
dash = mo.Motion(lambda p: _hop(p, 13.0, 0.62, 0.40), 0.50, 12, True, "focused", travel=78.0)


@mo.motion(period=1.15, steps=26, loop=False, expression="joy")
def jump(p: float) -> Pose:
    return keyed(p, [
        (0.0, _blob(0.0)), (0.14, _blob(0.85)), (0.24, _blob(-0.75), mo.snap), (0.44, _blob(-0.05, hat=2.5, nub_n=0.8, nub_f=0.8, point_n=2.4, point_f=2.4)),
        (0.62, _blob(-0.50, hat=5.0, nub_n=1.0, nub_f=1.0, point_n=2.6, point_f=2.6), mo.rush), (0.70, _blob(1.10, hat=0.0), mo.snap), (0.78, _blob(0.9)),
        (0.88, _blob(-0.35, nub_n=1.0, nub_f=1.0, point_n=2.2, point_f=2.2), mo.snap), (1.0, _blob(0.0, nub_n=1.0, nub_f=1.0, point_n=2.2, point_f=2.2)),
    ])


@mo.motion(period=1.8, steps=36, expression="sing")
def dance(p: float) -> Pose:
    s, b = wave(p), abs(wave(p))
    return _blob(0.30 - 0.62 * b, lean=0.34 * s, dx=6.0 * s, turn=0.35, lift=3.0 * max(0.0, b - 0.5), nub_n=0.9, nub_f=0.9,
                 point_n=1.6 + 0.9 * s, point_f=1.6 - 0.9 * s, tip=-0.10 * s)


@mo.motion(period=1.3, steps=26, expression="joy")
def wave_hello(p: float) -> Pose:
    s = wave(p * 2.0)
    return _blob(0.05 * s, lean=-0.06, turn=0.35, nub_f=1.15, point_f=2.3 + 0.38 * s)


@mo.motion(period=4.6, steps=40, expression="asleep")
def sleep(p: float) -> Pose:
    b = wave(p)
    return _blob(0.72 + 0.12 * b, turn=0.6, tip=0.20, hat=-0.6)


@mo.motion(period=3.2, steps=32, expression="sad")
def slump(p: float) -> Pose:
    return _blob(0.62 + 0.10 * mo.pulse(p, 0.5, 0.3), turn=0.3, tip=0.26, look=0.3)


@mo.motion(period=3.0, steps=36, expression="calm")
def stretch(p: float) -> Pose:
    s = wave(p)
    return _blob(-0.75 - 0.18 * abs(s), lean=0.16 * s, turn=0.2, nub_n=1.0, nub_f=1.0, point_n=2.7, point_f=2.7, hat=1.0)


@mo.motion(period=1.0, steps=22, loop=False, expression="joy")
def high_five(p: float) -> Pose:
    return keyed(p, [(0.0, _blob(0.0)), (0.22, _blob(0.45, lean=-0.18, nub_f=0.4, point_f=1.4)),
                     (0.36, _blob(-0.35, lean=0.26, nub_f=1.35, point_f=2.2), mo.rush), (0.52, _blob(0.15, lean=0.10, nub_f=1.2, point_f=2.0), mo.snap),
                     (0.76, _blob(0.0, nub_f=1.1, point_f=2.0)), (1.0, _blob(0.0))])


@mo.motion(period=1.0, steps=24, expression="excited")
def signature(p: float) -> Pose:
    """The royal bounce: as high as the ceiling allows, crown always a moment late."""
    pose = _hop(p, 20.0, 0.80, 0.0)
    up = mo.plateau(p, 0.22, 0.78, 0.10)
    return replace(pose, turn=0.3, x={**pose.x, "hat": 7.0 * mo.plateau(p, 0.42, 0.80, 0.10), "nub_n": up, "nub_f": up,
                                      "point_n": 2.3, "point_f": 2.3})


@mo.motion(period=3.4, steps=44, expression="sleepy")
def quirk(p: float) -> Pose:
    """Melts into a puddle, thinks about it, pulls himself together."""
    return keyed(p, [
        (0.0, _blob(0.0)), (0.26, _blob(2.30, hat=-1.0, tip=0.16)), (0.56, _blob(2.45, hat=-1.0, tip=0.16, look=0.8)),
        (0.68, _blob(-0.80, hat=5.0), mo.rush), (0.78, _blob(0.40), mo.snap), (0.88, _blob(-0.15)), (1.0, _blob(0.0)),
    ])


@mo.motion(period=1.1, steps=24, expression="joy")
def special(p: float) -> Pose:
    s = wave(p)
    return _blob(-0.35 + 0.35 * s, lift=5.0 + 4.0 * s, turn=0.3, nub_n=1.0, nub_f=1.0, point_n=2.2 + 0.3 * s, point_f=2.2 + 0.3 * s, hat=2.0 - 2.0 * s)


register(
    CharacterDef(
        id="slime",
        name="King Slime",
        tagline="Jiggly crowned slime monarch who rules by bouncing",
        home_scene="beach",
        figure=Slime,
        materials=[
            ramp("skin", [(34, 84, 204), (52, 140, 240), (86, 190, 255), (152, 226, 255), (240, 252, 255)]),
            ramp("blush", [(120, 130, 240), (150, 150, 250), (255, 150, 200), (196, 196, 255), (220, 220, 255)]),
            M("iris", (40, 60, 170)),
            M("mouth", (40, 60, 160)),
            M("hair", (40, 90, 200)),
            M("gold", (255, 204, 60)),
            M("ruby", (240, 44, 84)),
            M("gem", (90, 244, 200)),
            M("cape", (216, 40, 80)),
            M("fur", (252, 246, 244), value_span=0.2),
        ],
        motions={
            "idle": idle, "walk": walk, "dash": dash, "jump": jump, "dance": dance, "sleep": sleep, "wave": wave_hello, "slump": slump,
            "stretch": stretch, "high_five": high_five, "signature": signature, "quirk": quirk, "special": special,
        },
        traits=Traits(energy=0.6, sociability=0.85, playfulness=0.8, focus=0.2, shyness=0.05),
        accent=(120, 200, 255),
        vfx="bubbles",
        quirk="melts into a puddle and reforms",
        signature="Royal Bounce",
        chatter=("Bloop!", "Bow to the jiggle", "Royal decree: snacks", "Squish!", "*wobble*"),
    )
)
