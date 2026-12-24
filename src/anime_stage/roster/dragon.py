"""Pocket Dragon: a jade whelp on four paws, with wings he has not quite grown into."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

from anime_stage.engine import motion as mo
from anime_stage.engine.face import Expression, mouth_pixels
from anime_stage.engine.figure import Anchor, Frame, Humanoid, Rig, corner, lerp2, reach
from anime_stage.engine.physics import Strand
from anime_stage.engine.pose import REST, Pose, keyed, smooth, wave
from anime_stage.engine.raster import EDGE_INK, EDGE_NONE, Canvas, Point
from anime_stage.roster import CharacterDef, M, Traits, ramp, register

STAND = 24.0  # height of the middle of the body
FINGERS = 3
# The body from the side and from the front, point for point, around its middle.
SIDE = ((14.0, 10.5), (3.0, 10.0), (-9.0, 11.0), (-19.0, 8.5), (-24.5, 1.0), (-21.0, -8.0), (-9.0, -10.0), (5.0, -10.5), (16.0, -7.5), (20.5, 1.5))
FRONT = ((8.0, 12.0), (0.0, 13.5), (-8.0, 12.0), (-13.5, 6.0), (-15.0, -1.0), (-12.5, -8.5), (-5.0, -11.5), (5.0, -11.5), (12.5, -8.5), (15.0, 0.0))
PAWS = {  # name: (joint from the side, joint from the front, paw x from the side, paw x from the front)
    "fn": ((10.0, -2.0), (-7.0, -3.0), 11.0, -7.5),
    "ff": ((15.0, -2.0), (7.0, -3.0), 17.0, 7.5),
    "hn": ((-15.0, -1.0), (-9.0, -4.0), -17.0, -11.0),
    "hf": ((-10.0, -1.0), (9.0, -4.0), -10.0, 11.0),
}


class Dragon(Humanoid):
    """A quadruped. `fnx`/`fny` and friends move the front/hind near/far paws, `lean` pitches the body,
    `hump` arches the back, `wing` and `flap` drive the wings, `tail` lifts the tail."""

    eye_w = 7.0
    eye_h = 9.8
    eye_gap = 14.6
    eye_slant = 0.1
    default_expression = "happy"
    brow = "skin"
    scale = 1.12
    aspect = 1.6
    headroom = 24.0
    strands = {
        "tail": Strand(52, nodes=10, root=3.4, tip=1.15, damp=0.20, curl=-1.25, hook=-0.8, drag=1.4, wind=0.5),
        **{f"finger_{s}{i}": Strand(ln, nodes=4, root=9.0, tip=5.0, damp=0.32, curl=0.35, drag=0.8, wind=0.2)
           for s in "nf" for i, ln in enumerate((30.0, 27.0, 21.0))},
    }

    # ------------------------------------------------------------ skeleton
    def solve(self, pose: Pose, expr: Optional[Expression] = None, blink: Optional[str] = None) -> Rig:
        rig = super().solve(pose, expr, blink)
        q = self.side(pose)
        up = pose.lift if pose.airborne else 0.0
        by = max(9.0, STAND + pose.dy - pose.crouch + 0.35 * pose.breath) + up
        body = Frame((pose.dx, by), -pose.lean)
        nb = body.pt(13.0 * q, 6.0)
        head = (nb[0] + 11.0 * q + pose.head_dx, nb[1] + 20.0 + 0.3 * pose.breath + pose.head_dy)
        rig.head = Frame(head, -pose.head_tilt - 0.15 * pose.lean)
        rig.head0 = head
        rig.neck = nb
        rig.fx = 6.0 * q
        rig.hip = rig.waist = (body.ox, body.oy)
        rig.chest = body.pt(10.0 * q, 0.0)
        rig.lean = pose.lean
        rig.hand_n, rig.hand_f = body.pt(-4.0, 20.0), body.pt(-14.0 * q, 8.0)
        return rig

    @staticmethod
    def side(pose: Pose) -> float:
        """0 = seen from the front, 1 = seen from the side."""
        return smooth(pose.turn / 0.80)

    @staticmethod
    def body_frame(rig: Rig) -> Frame:
        return Frame(rig.hip, -rig.lean)

    def growth(self, scale: float) -> float:
        return 1.0 + 0.30 * max(0.0, min(1.0, (0.85 - scale) / 0.5))

    def fit(self, rig: Rig, k: float) -> None:
        rig.head = Frame((rig.head.ox, rig.head.oy + 9.0 * (k - 1.0)), rig.head.rot, k)

    def lag_points(self, rig: Rig) -> Dict[str, Point]:
        return {"head": rig.head.pt(-4.0, 10.0), "body": rig.hip, "hand_n": rig.hand_n, "hand_f": rig.hand_f}

    # ------------------------------------------------------------ wings
    def wing_arm(self, rig: Rig, far: bool) -> Tuple[Point, Point, Point, float]:
        """Root, elbow and wrist, and which way (-1 .. 1) the wing points."""
        q, o, flap = self.side(rig.pose), rig.pose.ch("wing"), rig.pose.ch("flap")
        s = (1.0 - q) - 0.62 * q if far else -1.0
        b = self.body_frame(rig)
        root = b.pt((3.0 * q + 5.0 * (1 - q)) if far else (-3.0 * q - 5.0 * (1 - q)), 8.5)
        tilt = -rig.lean * s
        a1 = 0.75 + 0.20 * o + 0.55 * flap + tilt
        el = (root[0] + s * math.cos(a1) * 9.0, root[1] + math.sin(a1) * (8.0 + 2.0 * o))
        a2 = 1.35 - 0.25 * o + 0.75 * flap + tilt
        r = 7.0 + 9.0 * o
        return root, el, (el[0] + s * math.cos(a2) * r, el[1] + math.sin(a2) * r), s

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        q, o, flap = self.side(rig.pose), rig.pose.ch("wing"), rig.pose.ch("flap")
        b = self.body_frame(rig)
        t = b.pt(-20.0 * q, 1.5)
        out: Dict[str, Anchor] = {"tail": (t[0], t[1], -(1.15 * q + 0.35 * (1 - q)) - rig.pose.ch("tail") - rig.lean)}
        for far, side in ((False, "n"), (True, "f")):
            _, _, wrist, s = self.wing_arm(rig, far)
            for i in range(FINGERS):
                shut, wide = (-0.35, -0.62, -0.95)[i], (0.72, 0.02, -0.62)[i]
                a = shut + (wide - shut) * o + 0.85 * flap * (1.0 - 0.2 * i) - rig.lean * s
                out[f"finger_{side}{i}"] = (wrist[0], wrist[1], math.atan2(s * math.cos(a), -math.sin(a)))
        return out

    def wing(self, cv: Canvas, rig: Rig, far: bool) -> None:
        side, tone = ("f", 1) if far else ("n", 2)
        root, el, wrist, _ = self.wing_arm(rig, far)
        k = 0.62 + 0.38 * min(1.0, 0.25 + rig.pose.ch("wing"))  # fingers fold up along the arm
        lines = []
        for i in range(FINGERS):
            ln = rig.soft[f"finger_{side}{i}"].tolist()
            lines.append([lerp2(ln[0], p, k) for p in ln])
        tips = [ln[-1] for ln in lines]
        back = self.body_frame(rig).pt((-15.0 if not far else -9.0) * self.side(rig.pose), 8.0)
        out: List[Sequence[float]] = [corner(*root), el, corner(*wrist), lines[0][1], corner(*tips[0])]
        for a, b in zip(tips, tips[1:] + [back]):
            m = lerp2(a, b, 0.5)
            out += [lerp2(m, wrist, 0.26), corner(*b)]
        skin = cv.shape(out, self.m("fin"), tone, form=1.8, cast=0.0 if far else 2.0)
        for ln in lines[1:]:
            cv.stroke(ln, self.m("wing"), tone, width=1.2, clip=skin)
        cv.ribbon(lines[0], (1.7, 1.4, 1.0, 0.3), self.m("skin"), tone, form=0.7)
        cv.ribbon([root, el, wrist], (3.0, 2.3, 1.7), self.m("skin"), tone, form=1.0, lit=0.6)
        cv.poly([(wrist[0] - 1.4, wrist[1]), (wrist[0] + 1.4, wrist[1]), (wrist[0] + 0.6, wrist[1] + 4.6)], self.m("horn"), tone)

    # ------------------------------------------------------------ drawing
    def draw(self, cv: Canvas, rig: Rig) -> None:
        self.tail(cv, rig)
        self.wing(cv, rig, far=True)
        self.leg4(cv, rig, "hf", None)
        self.leg4(cv, rig, "ff", None)
        body = self.trunk4(cv, rig)
        self.leg4(cv, rig, "hn", body)
        self.leg4(cv, rig, "fn", body)
        self.wing(cv, rig, far=False)
        self.horn(cv, rig, far=True)
        self.frill(cv, rig, far=True)
        head = self.skull(cv, rig)
        self.face(cv, rig, head)
        self.eyes(cv, rig, head)
        if rig.expr.eyes in ("angry", "teary", "wide", "focused"):
            self.brows(cv, rig)
        self.frill(cv, rig, far=False)
        self.horn(cv, rig, far=False)
        self.fire(cv, rig)
        self.face_fx(cv, rig)

    def tail(self, cv: Canvas, rig: Rig) -> None:
        line = rig.soft["tail"].tolist()
        n = len(line)
        radii = [8.0 * (1.0 - i / (n - 1)) ** 0.85 + 1.0 for i in range(n)]
        for i in range(2, n - 2):  # a crest of small spikes along the upper side
            a, b = line[i], line[i + 1]
            d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
            tx, ty = (b[0] - a[0]) / d, (b[1] - a[1]) / d
            nx, ny, r = ty, -tx, radii[i]
            h = r + 4.6 - 0.3 * i
            cv.poly([(a[0] + nx * r * 0.6 - tx * 2.4, a[1] + ny * r * 0.6 - ty * 2.4), (a[0] + nx * h + tx * 2.6, a[1] + ny * h + ty * 2.6),
                     (a[0] + nx * r * 0.6 + tx * 2.6, a[1] + ny * r * 0.6 + ty * 2.6)], self.m("fin"), 2)
        end, near = line[-1], line[-3]
        d = math.hypot(end[0] - near[0], end[1] - near[1]) or 1.0
        f = Frame((end[0], end[1]), math.atan2(end[1] - near[1], end[0] - near[0]))
        cv.shape(f.pts([corner(-3.0, 0.0), (0.0, 5.4), corner(3.4, 7.6), (6.0, 3.6), corner(13.0, 0.0), (6.0, -3.6), corner(3.4, -7.6), (0.0, -5.4)]),
                 self.m("fin"), 2, form=1.4)
        cv.ribbon([(p[0], p[1]) for p in line], radii, self.m("skin"), 2, form=2.4)

    def leg4(self, cv: Canvas, rig: Rig, name: str, body: Optional[int]) -> None:
        pose, q = rig.pose, self.side(rig.pose)
        (sx, sy), (tx, ty), px, pf = PAWS[name]
        b = self.body_frame(rig)
        hind, far = name[0] == "h", name[1] == "f"
        joint = b.pt(tx + (sx - tx) * q, ty + (sy - ty) * q)
        lift = pose.lift if pose.airborne else 0.0
        paw = (pf + (px - pf) * q + pose.ch(name + "x") * (0.25 + 0.75 * q), 3.4 + pose.ch(name + "y") + lift)
        knee, ank = reach(joint, paw, 10.5, 11.0, 1.0 if hind else -1.0)
        tone, m = 1 if far else 2, self.m("skin")
        r = (8.4, 6.2, 4.4, 3.9) if hind else (6.2, 5.0, 4.2, 3.9)
        up = max(0.0, min(1.0, pose.ch(name + "y") / 10.0))
        f = Frame(ank, -0.75 * up if not pose.airborne else -0.5)
        ln = 0.55 + 0.45 * q
        foot = cv.shape(f.pts([(-4.2, -1.0), corner(-3.6, -3.4), corner(6.0 * ln, -3.4), (8.0 * ln, -1.2), (5.0 * ln, 2.4), (-2.0, 3.2)]), m, tone,
                        form=1.2, cast=0.0)
        if cv.scale >= 0.5:
            for u in (3.4, 6.2):
                c = f.pt(u * ln + 0.4, -2.6)
                cv.dot(c[0], c[1], 0.9, self.m("horn"), 3)
        kw = {"on": foot}
        cv.ribbon([joint, lerp2(joint, knee, 0.7), lerp2(knee, ank, 0.35), ank], r, m, tone, form=1.9, cast=0.0 if far else 1.4, **kw)
        if hind and not far and body is not None and q > 0.4:  # the haunch
            h = lerp2(joint, knee, 0.25)
            cv.ellipse(h[0], h[1], 9.0, 8.6, m, 2, form=2.2, lit=0.8, on=foot)

    def trunk4(self, cv: Canvas, rig: Rig) -> int:
        q, b, m = self.side(rig.pose), self.body_frame(rig), self.m("skin")
        hump = rig.pose.ch("hump")
        grow = 1.0 + 0.012 * rig.pose.breath
        pts = []
        for (sx, sy), (fx, fy) in zip(SIDE, FRONT):
            x, y = fx + (sx - fx) * q, fy + (sy - fy) * q
            mid = max(0.0, 1.0 - abs(x + 4.0) / 18.0)
            pts.append((x * (1.0 - 0.08 * hump * q), y * grow + 5.0 * hump * mid * q))
        nb = rig.neck
        for i, x in enumerate((8.0, 0.5, -7.0, -14.0, -20.0)):  # crest along the back
            y = 10.2 - (0.0 if x > -12 else (x + 12.0) ** 2 * 0.045) + 5.0 * hump * max(0.0, 1.0 - abs(x + 4.0) / 18.0)
            cv.poly(b.pts([(x * q + 3.0, y - 2.0), (x * q - 3.4, y + 5.4), (x * q - 3.4, y - 2.0)]), self.m("fin"), 2)
        body = cv.shape(b.pts(pts), m, 2, form=3.0, lit=0.9, cast=1.6)
        top = rig.head.pt(-3.0, -6.0)
        mid2 = (nb[0] * 0.5 + top[0] * 0.5 + 1.5 * q, (nb[1] + top[1]) * 0.5)
        for k in (0.25, 0.60):
            p = lerp2(nb, top, k)
            cv.poly([(p[0] - 5.0, p[1] - 3.0), (p[0] - 11.0, p[1] + 3.6), (p[0] - 4.0, p[1] + 3.6)], self.m("fin"), 2)
        neck = cv.ribbon([b.pt(8.0 * q, 0.0), nb, mid2, top], (9.4, 9.0, 7.2, 6.4), m, 2, form=2.4, on=body)
        # Pale plates down the throat and chest.
        a = [rig.head.pt(3.0, -10.0), (mid2[0] + 6.0 * q, mid2[1] - 1.0), (nb[0] + 7.6 * q, nb[1] - 1.0), b.pt(17.0 * q, -3.0), b.pt(8.0 * q, -11.0),
             b.pt(-8.0 * q, -12.5)]
        cv.ribbon(a, (4.4, 4.8, 5.6, 6.2, 4.6, 3.0), self.m("belly"), 2, form=1.6, clip=(body, neck))
        if cv.scale >= 0.6:
            for k in range(4):
                p = lerp2(a[1], a[3], k / 3.0) if k < 3 else a[3]
                cv.fold([(p[0] - 7.0, p[1] - 0.6), (p[0] + 7.0, p[1] + 1.0)], (body, neck), -1)
            for x, y in ((-7.0, 5.6), (-12.5, 3.2), (-2.4, 3.0)):
                c = b.pt(x * q, y)
                cv.dot(c[0], c[1], 1.4, m, 1, clip=body)
        return body

    # ------------------------------------------------------------ head
    def skull(self, cv: Canvas, rig: Rig) -> int:
        t = self.side(rig.pose)
        gape = rig.pose.ch("gape")
        h = rig.head
        head = cv.shape(h.pts([
            (0.0, 14.6), (-9.5, 11.6), (-14.6, 3.0), (-13.0, -6.0), (-6.0, -11.6), (3.0 + 4.0 * t, -13.4 - 2.0 * gape),
            (9.0 + 7.6 * t, -11.8 - 2.0 * gape), (13.0 + 7.4 * t, -7.0), (13.4 + 4.6 * t, -1.6), (14.0 + 0.6 * t, 4.0), (9.5, 11.4),
        ]), self.m("skin"), 2, form=2.4, lit=1.0, cast=2.6, edge=EDGE_INK)
        cv.shape(h.pts([(-3.0 + 6.0 * t, -8.6), (2.0 + 8.0 * t, -5.8), (14.0 + 7.4 * t, -5.8), (16.0 + 8.0 * t, -10.0), (8.0 + 8.0 * t, -16.0), (-3.0 + 5.0 * t, -15.0)]),
                 self.m("belly"), 2, form=1.4, clip=head)
        for s in (-1, 1):  # nostrils
            c = h.pt(7.4 * t + 2.2 + s * 2.6 + 3.0 * t, -4.2)
            if cv.scale * h.k >= 0.55:
                cv.dot(c[0], c[1], 0.7, self.m("skin"), 0, clip=head)
        return head

    def features(self, cv: Canvas, rig: Rig) -> Tuple[int, int, float]:
        col, row = cv.pixel(*rig.head.pt(rig.fx - 2.0, 2.4))
        return col, row, cv.scale * rig.head.k

    def nose(self, cv: Canvas, rig: Rig, head: int, y: int, u: float) -> None:
        pass

    def mouth(self, cv: Canvas, rig: Rig, head: int, kind: str) -> None:
        rows = mouth_pixels(kind, cv.scale * rig.head.k * 1.35)
        col, row = cv.pixel(*rig.head.pt(rig.fx * 1.5 + 0.8, -9.4))
        dark = self.m("mouth")
        cv.stamp(col - len(rows[0]) // 2, row - len(rows) // 3, rows, {"M": (dark, 0), "R": (dark, 3), "T": (self.m("white"), 4)}, on=head)
        if kind in ("open", "sing", "grin") and cv.scale * rig.head.k >= 0.55:
            cv.stamp(col + len(rows[0]) // 2 - 1, row - len(rows) // 3, ("T",), {"T": (self.m("white"), 4)}, on=head)

    def frill(self, cv: Canvas, rig: Rig, far: bool) -> None:
        """Webbed fins where ears would be; they flare and flap with the head."""
        h, t = rig.head, self.side(rig.pose)
        if far and t > 0.75:
            return  # hidden behind the head
        lx, ly = rig.lag.get("head", (0.0, 0.0))
        s = 1.0 if far else -1.0
        x = (12.4 - 3.0 * t) if far else -12.0 + 2.0 * t
        up = 0.5 * rig.pose.ch("wing")
        k = (0.35 if far else 1.0) * t + (1.0 - t)
        tips = [(x + s * 11.0 * k + lx, 12.0 + 4.0 * up + ly), (x + s * 14.0 * k + lx, 3.4 + 2.0 * up + ly), (x + s * 9.0 * k + lx * 0.7, -4.6 + ly * 0.6)]
        root = (x, 1.0)
        out: List[Sequence[float]] = [corner(x, 6.0), corner(*tips[0]), lerp2(lerp2(tips[0], tips[1], 0.5), root, 0.24), corner(*tips[1]),
                                      lerp2(lerp2(tips[1], tips[2], 0.5), root, 0.24), corner(*tips[2]), corner(x, -4.0)]
        fin = cv.shape(h.pts(out), self.m("fin"), 1 if far else 2, form=1.2, cast=0.0 if far else 1.2)
        for tip in tips[:2]:
            cv.stroke(h.pts([root, lerp2(root, tip, 0.92)]), self.m("wing"), 1 if far else 2, width=1.0, clip=fin)

    def horn(self, cv: Canvas, rig: Rig, far: bool) -> None:
        h, t = rig.head, self.side(rig.pose)
        x = (6.4 - 1.0 * t) if far else (-6.0 - 1.0 * t)
        s = (1.0 - t) - 0.55 * t if far else -1.0
        horn = cv.shape(h.pts([corner(x - 3.2, 10.6), (x - 2.0 + s * 1.6, 16.0), (x - 0.8 + s * 5.0, 20.6), corner(x + s * 9.6, 24.4),
                               (x + 3.0 + s * 3.0, 17.8), corner(x + 3.4, 11.4)]), self.m("horn"), 1 if far else 2, form=1.4, lit=0.7,
                        cast=0.0 if far else 1.4, edge=EDGE_INK)
        for y in (13.6, 16.6):
            cv.fold(h.pts([(x - 6.0, y - 1.0), (x + 6.0, y + 1.0)]), horn, -1)

    def fire(self, cv: Canvas, rig: Rig) -> None:
        """Bubble-fire: a warm jet that breaks up into drifting bubbles."""
        k = rig.pose.ch("fire")
        if k <= 0.05:
            return
        a, ph = rig.head.pt(20.0, -8.0), rig.pose.ch("ph") * 2.0 * math.pi
        n = 7
        for mat, tone, wide, far in (("flame", 1, 1.0, 1.0), ("flame", 3, 0.62, 0.78), ("flame", 4, 0.30, 0.52)):
            line, radii = [], []
            for i in range(n):
                u = i / (n - 1)
                line.append((a[0] + 33.0 * k * far * u, a[1] + 2.6 * u * math.sin(ph * 3.0 - u * 6.0) + 3.0 * u * u))
                radii.append(wide * (1.2 + 7.6 * k * u ** 0.7 * (1.0 - u) ** 0.35 * 1.5))
            radii[-1] = 0.0
            cv.ribbon(line, radii, self.m(mat), tone, edge=EDGE_NONE)
        for i in range(5):
            u = (rig.pose.ch("ph") * 2.0 + i * 0.37) % 1.0
            c = (a[0] + (12.0 + 34.0 * u) * k, a[1] + (i % 3 - 1) * 8.0 * u + 9.0 * u * u)
            r = (1.4 + 1.0 * (i % 3)) * min(1.0, 3.0 * (1.0 - u))
            if r > 0.5:
                cv.dot(c[0], c[1], r, self.m("bubble"), 2, edge=EDGE_NONE)
                cv.dot(c[0] - r * 0.3, c[1] + r * 0.3, r * 0.35, self.m("bubble"), 4, edge=EDGE_NONE)


# ------------------------------------------------------------------------- movement
STANCE = REST.but(turn=0.72, x={"wing": 0.12, "fnx": 1.0, "hnx": -1.0})
_TROT = mo.Gait(stride=19.0, period=0.66, contact=0.55, knee=5.0)
_BOUND = mo.Gait(stride=30.0, period=0.44, contact=0.34, knee=9.0)


def _paws(g: mo.Gait, p: float, fn: float, ff: float, hn: float, hf: float) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for name, at in (("fn", fn), ("ff", ff), ("hn", hn), ("hf", hf)):
        x, y, _ = g.foot(p + at)
        out[name + "x"], out[name + "y"] = x, y
    return out


@mo.motion(period=6.0, steps=60)
def idle(p: float) -> Pose:
    b, look = wave(p * 2.0), mo.plateau(p, 0.42, 0.66, 0.05)
    ruffle = mo.pulse(p, 0.80, 0.05)
    return STANCE.but(breath=b, dx=0.7 * wave(p), head_tilt=0.03 * b - 0.16 * look, look=-0.9 * look, turn=0.72 - 0.16 * look,
                      head_dy=0.5 * b).plus(wing=0.12 + 0.45 * ruffle, flap=0.35 * ruffle * wave(p * 24.0), tail=0.10 * wave(p * 3.0) + 0.14 * b)


def _trot(p: float) -> Pose:
    beat = wave(p * 2.0, 0.10)
    return REST.but(turn=0.82, dy=1.3 * beat, lean=0.03 * wave(p * 2.0, 0.35), head_dy=-1.2 * wave(p * 2.0, 0.0), head_tilt=0.04 * wave(p * 2.0, 0.2),
                    x={**_paws(_TROT, p, 0.0, 0.5, 0.52, 0.02), "wing": 0.16 + 0.06 * beat, "tail": 0.16 * wave(p) + 0.1})


def _gallop(p: float) -> Pose:
    s = wave(p, 0.16)
    return REST.but(turn=0.92, dy=2.0 + 2.6 * wave(p, 0.02), lean=0.15 * wave(p, 0.36), head_dy=1.5 * wave(p, 0.60), head_dx=4.0, head_tilt=0.06,
                    x={**_paws(_BOUND, p, 0.0, 0.12, 0.52, 0.64), "hump": -0.35 - 0.8 * s, "wing": 0.55, "flap": 0.45 * wave(p, 0.4), "tail": 0.25})


_COIL = REST.but(turn=0.75, crouch=9.0, lean=-0.10, head_dy=-4.0, x={"wing": 0.35, "flap": 0.6, "hump": 0.4, "tail": 0.5})
_LEAP = REST.but(turn=0.80, airborne=True, lift=4.0, lean=-0.48, head_dy=2.0, x={"wing": 1.0, "flap": -0.55, "fnx": 9.0, "ffx": 9.0, "fny": 14.0, "ffy": 14.0,
                                                                                  "hnx": -9.0, "hfx": -9.0, "hump": -0.5, "tail": -0.3})
_FLOAT = REST.but(turn=0.75, airborne=True, lift=4.0, lean=-0.06, head_tilt=-0.10, x={"wing": 1.0, "flap": 0.75, "fnx": 5.0, "ffx": 6.0, "fny": 9.0, "ffy": 8.0,
                                                                                      "hnx": 3.0, "hfx": 4.0, "hny": 8.0, "hfy": 8.0, "hump": 0.3, "tail": 0.3})
_DIVE = REST.but(turn=0.75, airborne=True, lift=3.0, lean=0.18, head_tilt=-0.12, x={"wing": 1.0, "flap": 0.35, "fnx": 8.0, "ffx": 8.0, "fny": -1.0, "ffy": -1.0,
                                                                                    "hnx": -3.0, "hfx": -3.0, "hny": 4.0, "hfy": 4.0, "tail": 0.9})
_SPLAT = REST.but(turn=0.70, crouch=11.0, lean=0.06, head_dy=-7.0, x={"wing": 0.8, "flap": -0.6, "fnx": 5.0, "ffx": 5.0, "hnx": -4.0, "hfx": -4.0, "tail": 0.5})


@mo.motion(period=1.15, steps=26, loop=False, expression="joy")
def jump(p: float) -> Pose:
    return keyed(p, [(0.0, STANCE), (0.14, _COIL), (0.24, _LEAP, mo.snap), (0.44, _FLOAT), (0.62, _DIVE), (0.70, _SPLAT, mo.rush), (0.77, _SPLAT),
                     (0.90, STANCE.but(dy=2.0, head_dy=2.0)), (1.0, STANCE)])


# Sitting up like a dog that has been promised something.
_SIT = REST.but(turn=0.62, dx=-4.0, dy=-4.5, lean=-0.72, head_dx=-1.5, head_dy=0.0, x={"wing": 0.18, "hnx": 8.0, "hfx": 6.0, "fnx": -1.0, "ffx": -2.0, "tail": -0.35})


@mo.motion(period=1.4, steps=28, expression="joy")
def wave_hello(p: float) -> Pose:
    s = wave(p * 2.0)
    return _SIT.but(head_tilt=0.08 * wave(p), dy=-4.5 + 0.4 * s).plus(ffx=5.0 + 3.0 * s, ffy=36.0, tail=-0.35 + 0.2 * s, wing=0.30, flap=0.15 * s)


@mo.motion(period=1.0, steps=22, loop=False, expression="joy")
def high_five(p: float) -> Pose:
    up = _SIT.but(lean=-0.82).plus(ffx=2.0, ffy=22.0)
    hit = _SIT.but(lean=-0.72, dx=0.0, head_dy=1.5).plus(ffx=15.0, ffy=40.0, wing=0.7, flap=0.4)
    return keyed(p, [(0.0, STANCE), (0.22, up), (0.36, hit, mo.rush), (0.55, hit), (0.78, _SIT), (1.0, STANCE)])


@mo.motion(period=5.0, steps=44, expression="asleep")
def sleep(p: float) -> Pose:
    b = wave(p)
    return REST.but(turn=0.72, breath=1.6 * b, dy=-14.0 + 0.7 * b, lean=0.05, head_dx=6.0, head_dy=-19.0 + 0.8 * b, head_tilt=0.12,
                    x={"wing": 0.02 + 0.03 * b, "fnx": 11.0, "ffx": 11.0, "hnx": 9.0, "hfx": 6.0, "tail": -0.75, "hump": 0.35})


@mo.motion(period=3.4, steps=34, expression="sad")
def slump(p: float) -> Pose:
    b, sigh = wave(p), mo.pulse(p, 0.5, 0.16)
    return REST.but(turn=0.66, breath=b + 1.5 * sigh, dy=-9.0 + 1.2 * sigh, lean=0.05, head_dx=2.0, head_dy=-11.0 - 1.5 * sigh, head_tilt=0.22, look=0.3,
                    x={"wing": 0.0, "fnx": 8.0, "ffx": 8.0, "hnx": 6.0, "tail": -0.7})


@mo.motion(period=3.0, steps=36, expression="calm")
def stretch(p: float) -> Pose:
    """The play bow: chest down, rump up, wings as wide as they go."""
    k, s = mo.plateau(p, 0.10, 0.86, 0.12), wave(p * 3.0)
    bow = REST.but(turn=0.76, dy=-4.0, lean=0.34, head_dx=5.0, head_dy=-6.0, head_tilt=-0.34, x={"wing": 1.0, "flap": 0.35 + 0.10 * s, "fnx": 13.0, "ffx": 13.0,
                                                                                                  "hump": -0.8, "tail": 0.55 + 0.15 * s})
    return keyed(k, [(0.0, STANCE), (1.0, bow)])


@mo.motion(period=1.5, steps=32, expression="sing")
def dance(p: float) -> Pose:
    s, hop = wave(p), abs(wave(p))
    n, f = max(0.0, s), max(0.0, -s)
    return REST.but(turn=0.55 + 0.18 * s, dx=2.4 * s, dy=2.4 * hop - 1.0, lean=-0.06 + 0.10 * wave(p * 2.0), head_tilt=0.22 * s, head_dy=2.0 * hop,
                    x={"wing": 0.55, "flap": 0.7 * wave(p * 2.0, 0.2), "fny": 9.0 * n, "hfy": 7.0 * n, "ffy": 9.0 * f, "hny": 7.0 * f, "fnx": 4.0 * n, "ffx": 4.0 * f,
                       "tail": 0.35 * s + 0.2})


_INHALE = REST.but(turn=0.80, dx=-3.0, crouch=1.0, lean=-0.20, breath=4.0, head_dx=-6.0, head_dy=2.0, head_tilt=-0.24, expression="focused",
                   x={"wing": 0.7, "flap": 0.7, "tail": 0.6, "fnx": 2.0, "hnx": -4.0, "hfx": -3.0})
_BLOW = REST.but(turn=0.88, dx=-2.0, crouch=3.5, lean=0.10, breath=-2.0, head_dx=3.0, head_dy=-4.0, head_tilt=0.06, expression="sing",
                 x={"wing": 0.9, "flap": -0.4, "tail": 0.2, "fnx": 5.0, "ffx": 3.0, "hnx": -6.0, "hfx": -5.0, "gape": 1.0})


@mo.motion(period=1.9, steps=44, expression="sing")
def signature(p: float) -> Pose:
    """Breathes in until he is round, then lets go."""
    pose = keyed(p, [(0.0, _INHALE), (0.28, _INHALE.but(breath=5.0)), (0.38, _BLOW, mo.snap), (0.84, _BLOW.but(dx=-1.0))], loop=True)
    out = mo.plateau(p, 0.36, 0.90, 0.07)
    return pose.plus(fire=out * (0.92 + 0.08 * wave(p * 9.0)), ph=p)


@mo.motion(period=1.8, steps=40, expression="excited")
def quirk(p: float) -> Pose:
    """That tail again. This time for sure."""
    hop, s = abs(wave(p * 2.0)), wave(p * 2.0)
    lunge = mo.pulse(p, 0.55, 0.12)
    return REST.but(turn=0.34 + 0.10 * s, dx=2.0 * s, dy=1.0 + 3.0 * hop, lean=-0.26 - 0.10 * lunge, head_dx=-13.0 - 5.0 * lunge, head_dy=1.0 + 5.0 * lunge,
                    head_tilt=-0.46 - 0.16 * lunge, look=-0.9,
                    x={"fny": 7.0 * hop, "ffy": 9.0 * (1.0 - hop), "fnx": 3.0, "ffx": -3.0, "hnx": 4.0, "wing": 0.45, "flap": 0.5 * wave(p * 4.0),
                       "tail": 1.35 + 0.35 * s, "gape": lunge})


@mo.motion(period=0.9, steps=22, expression="excited")
def special(p: float) -> Pose:
    s = wave(p)
    return _FLOAT.but(lift=8.0 + 3.0 * wave(p, -0.2), lean=-0.24 + 0.05 * s).plus(flap=0.85 * s, tail=0.2 - 0.2 * s, fire=0.45 + 0.35 * max(0.0, s), ph=p, gape=0.8)


register(
    CharacterDef(
        id="dragon",
        name="Pocket Dragon",
        tagline="Cheeky jade dragon whelp who chases its tail and breathes bubble-fire",
        home_scene="alley",
        figure=Dragon,
        materials=[
            ramp("skin", [(18, 92, 104), (30, 146, 124), (66, 206, 146), (148, 240, 170), (220, 255, 214)]),
            ramp("blush", [(40, 170, 150), (70, 196, 170), (255, 160, 150), (255, 190, 170), (255, 214, 196)]),
            M("iris", (255, 168, 32)),
            M("belly", (255, 236, 186), value_span=0.24),
            M("fin", (255, 138, 84)),
            M("wing", (232, 88, 70)),
            M("horn", (255, 242, 208), value_span=0.28),
            M("mouth", (150, 44, 66)),
            M("flame", (255, 138, 64), emissive=True),
            M("bubble", (140, 236, 255), emissive=True),
        ],
        motions={
            "idle": idle,
            "walk": mo.Motion(_trot, _TROT.period, 16, True, None, _TROT.travel),
            "dash": mo.Motion(_gallop, _BOUND.period, 12, True, "excited", _BOUND.travel),
            "jump": jump, "dance": dance, "wave": wave_hello, "high_five": high_five, "sleep": sleep, "slump": slump, "stretch": stretch,
            "signature": signature, "quirk": quirk, "special": special,
        },
        traits=Traits(energy=0.85, sociability=0.7, playfulness=0.95, focus=0.25, shyness=0.1),
        accent=(86, 230, 152),
        vfx="bubblefire",
        quirk="chases its tail and curls up for a nap",
        signature="Bubble-Fire Breath",
        chatter=("Rawr!", "*sniffs ramen*", "Shiny?!", "Bloop-fwoosh!", "Tail caught!"),
    )
)
