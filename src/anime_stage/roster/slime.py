"""King Slime — a jiggly crowned gel monarch. Not a humanoid: one squashy teardrop body."""

from __future__ import annotations

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_BACK, G_HAT, G_HEAD, Frame, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, quad, spline
from anime_stage.roster import CharacterDef, Traits, ramp, register, soft


class Slime(Humanoid):
    eye_w = 5.0
    eye_h = 6.6
    brow = "skin"
    rest_brows = False
    default_expression = "happy"
    aspect = 1.25
    scale = 1.22

    def solve(self, pose: Pose, expr=None, blink=None) -> Rig:
        rig = super().solve(pose, expr, blink)
        knee = 0.5 * (pose.leg_n[1] + pose.leg_f[1])
        s = max(-0.42, min(0.40, pose.squash * 0.30 + pose.breath * 0.035 - knee * 0.07))
        self._w = 27.0 * (1.0 - 0.62 * s)
        self._h = 45.0 * (1.0 + s)
        self._y0 = max(0.0, pose.lift * 1.6 + pose.dy) if pose.airborne else 0.0
        self._x0 = pose.dx
        self._tilt = pose.lean * 0.6 + pose.head_tilt * 0.6
        self._flat = pose.ch("puddle")
        rig.head = Frame((self._x0 + rig.fx * 0.5 + self._tilt * 8.0, self._y0 + self._h * 0.45 + pose.head_dy), -self._tilt)
        return rig

    def eye_centres(self, rig: Rig):
        return (rig.fx - 9.6, 0.0, self.eye_w), (rig.fx + 9.0 - 1.4 * rig.turn, 0.0, self.eye_w * (1.0 - 0.16 * rig.turn))

    def draw(self, cv: Canvas, rig: Rig) -> None:
        w, h, x0, y0 = self._w, self._h, self._x0, self._y0
        gel = self.m("skin")
        ld = cv.light_dir
        flat = self._flat
        lean = self._tilt * h
        tip = (x0 + lean * 0.9 + rig.sway * 0.9, y0 + h * (0.95 - 0.10 * flat) + rig.bounce * 0.4)

        def at(x: float, y: float):  # body space: x -1..1, y 0..1, sheared by the lean
            return (x0 + x * w + lean * 0.5 * y, y0 + y * h)

        # A plump drop: flat on the ground, bulging low, gathered into a soft peak.
        half = [(0.50, 0.004), (0.86, 0.05), (1.0, 0.24), (0.94, 0.47), (0.68, 0.70), (0.34, 0.86)]
        pts = spline([at(-x, y) for x, y in half] + [tip] + [at(x, y) for x, y in reversed(half)], closed=True, n=6)
        cv.fade(gel, y0 + h * 0.78, y0 + h * 0.05)
        cv.shape(pts, gel, 2, grp=G_HEAD, form=1.0, bevel=w * 0.40, lo=-0.40, hi=9.0)
        # Light passes through the gel and pools on the side away from it.
        cv.tone_shape(quad(at(-ld * 0.84, 0.22), at(-ld * 0.62, 0.05), at(-ld * 0.02, 0.055), 7)
                      + quad(at(-ld * 0.02, 0.055), at(-ld * 0.50, 0.12), at(-ld * 0.84, 0.22), 7), mats=gel, set_to=3)
        for bx, by, r in ((-0.62 * ld, 0.42, 1.6), (-0.50 * ld, 0.60, 1.0), (0.70 * ld, 0.18, 1.2)):  # bubbles
            p = at(bx, by)
            cv.dot(p[0], p[1], gel, 3, r=r, only=gel)
            cv.dot(p[0] + 0.3 * ld * r, p[1] + 0.3 * r, gel, 4, r=r * 0.4, only=gel)
        # Window highlight high on the lit side.
        a, b, e = at(0.50 * ld, 0.80), at(0.78 * ld, 0.68), at(0.84 * ld, 0.46)
        cv.lock(a, b, e, 1.0, 0.8, gel, 4, n=7, belly=1.5, only=gel)
        q = at(0.82 * ld, 0.36)
        cv.dot(q[0], q[1], gel, 4, r=1.2, only=gel)

        if flat < 0.6:
            self.face(cv, rig)
            self.brows(cv, rig)
            self.crown(cv, rig, tip[0], tip[1])
        self.face_fx(cv, rig)

    def nose(self, cv: Canvas, rig: Rig) -> None:
        return

    def mouth(self, cv: Canvas, rig: Rig, kind: str) -> None:
        up = Frame(rig.head.pt(0.0, 6.4), rig.head.rot)
        head, rig.head = rig.head, up
        super().mouth(cv, rig, kind)
        rig.head = head

    def crown(self, cv: Canvas, rig: Rig, x: float, y: float) -> None:
        f = Frame((x, y - 4.0), -self._tilt - rig.sway * 0.03)
        gold = self.m("gold")
        # Velvet inside, then the band with its points.
        cv.ellipse(*f.pt(0, 5.0), 8.4, 5.2, self.m("ruby"), 1, rot=f.rot, grp=G_BACK)
        rim = quad(f.pt(-8.6, 1.8), f.pt(0, -2.4), f.pt(8.6, 1.8), 8)
        pts = rim + [f.pt(8.6, 1.8), f.pt(11.0, 11.0), f.pt(5.6, 6.0), f.pt(0.0, 12.6), f.pt(-5.6, 6.0), f.pt(-11.0, 11.0)]
        cv.shape(pts, gold, 2, grp=G_HAT, form=1.0, bevel=2.4, cast=1.8, lo=-0.3, hi=0.5)
        cv.stroke([f.pt(-8.8, 4.0), f.pt(-4.0, 2.2), f.pt(0, 1.8), f.pt(4.0, 2.2), f.pt(8.8, 4.0)], gold, 1, width=0.6, only=gold)
        for px, py, r in ((-11.0, 12.0, 1.7), (0.0, 13.8, 2.1), (11.0, 12.0, 1.7)):
            c = f.pt(px, py)
            cv.dot(c[0], c[1], self.m("pearl"), 2, r=r, grp=G_HAT, form=1.0, bevel=1.2, hi=0.4)
        for px, py, mat in ((0.0, 5.4, "ruby"), (-5.6, 4.6, "gem"), (5.6, 4.6, "gem")):
            c = f.pt(px, py)
            cv.ellipse(c[0], c[1], 1.3, 1.6, self.m(mat), 2, form=1.0, bevel=1.0, hi=0.3)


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
            soft("skin", (134, 214, 255), (82, 156, 240), tip=(120, 144, 255), tip_shadow=(96, 104, 230), shine=(248, 254, 255)),
            ramp("blush", [(238, 130, 190), (246, 152, 204), (250, 170, 214), (222, 178, 236), (180, 188, 250)]),
            ramp("iris", [(26, 30, 92), (40, 62, 158), (76, 122, 230), (142, 196, 255), (226, 246, 255)]),
            soft("gold", (255, 214, 104), (232, 152, 78)),
            soft("ruby", (244, 78, 112), (180, 38, 94)),
            soft("gem", (120, 240, 206), (64, 176, 186)),
            soft("pearl", (255, 250, 252), (222, 200, 226)),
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
