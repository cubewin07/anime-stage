"""Procedural anime figure: a posable humanoid drawn from smooth outlines.

`Humanoid.solve` turns a :class:`Pose` into joint positions: a two-part spine that curves,
legs that keep their feet planted while the hips move (inverse kinematics), and a head that
rides on top.  `Humanoid.draw` paints the body back-to-front onto a :class:`Canvas`.
Characters subclass it, choosing proportions and materials, declaring their simulated soft
parts (`strands`) and overriding the hair / outfit / accessory hooks.

All coordinates are design units: a figure stands ~97 units tall on y = 0, a bit under four
heads.  The head may be drawn larger on tiny sprites so faces stay readable.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from anime_stage.engine.face import Expression, expression, eye_pixels, mouth_pixels
from anime_stage.engine.palette import MaterialTable
from anime_stage.engine.physics import Anchor, Strand
from anime_stage.engine.pose import Pose
from anime_stage.engine.raster import EDGE_INK, EDGE_NONE, Canvas, Clip, Point, bezier, corner, taper

Line = Sequence[Sequence[float]]

_EMOTIVE_BROWS = ("angry", "teary", "wide", "focused")


class Frame:
    """A local coordinate frame: origin, rotation (counter-clockwise) and scale."""

    __slots__ = ("ox", "oy", "rot", "k", "c", "s")

    def __init__(self, origin: Point, rot: float = 0.0, k: float = 1.0) -> None:
        self.ox, self.oy = origin
        self.rot, self.k = rot, k
        self.c, self.s = math.cos(rot) * k, math.sin(rot) * k

    def pt(self, x: float, y: float) -> Point:
        return (self.ox + x * self.c - y * self.s, self.oy + x * self.s + y * self.c)

    def pts(self, pts: Line) -> List[Tuple[float, ...]]:
        """Transform points, keeping the corner flag of an outline."""
        out: List[Tuple[float, ...]] = []
        for p in pts:
            x, y = p[0], p[1]
            q = (self.ox + x * self.c - y * self.s, self.oy + x * self.s + y * self.c)
            out.append((q[0], q[1], p[2]) if len(p) > 2 else q)
        return out


def limb(a: Point, ang1: float, l1: float, ang2: float, l2: float) -> Tuple[Point, Point]:
    j = (a[0] + math.sin(ang1) * l1, a[1] - math.cos(ang1) * l1)
    e = (j[0] + math.sin(ang2) * l2, j[1] - math.cos(ang2) * l2)
    return j, e


def reach(a: Point, e: Point, l1: float, l2: float, side: float) -> Tuple[Point, Point]:
    """Two-bone inverse kinematics: (joint, end) for a limb from `a` toward `e`.

    `side` > 0 bends the joint toward +x when the limb points down.
    """
    dx, dy = e[0] - a[0], e[1] - a[1]
    d = math.hypot(dx, dy) or 1e-6
    most = (l1 + l2) * 0.9995
    if d > most:
        e = (a[0] + dx / d * most, a[1] + dy / d * most)
        dx, dy, d = e[0] - a[0], e[1] - a[1], most
    d = max(d, abs(l1 - l2) + 1e-3)
    along = (l1 * l1 - l2 * l2 + d * d) / (2.0 * d)
    out = math.sqrt(max(0.0, l1 * l1 - along * along)) * (1.0 if side >= 0 else -1.0)
    ux, uy = dx / d, dy / d
    return (a[0] + ux * along - uy * out, a[1] + uy * along + ux * out), e


def lerp2(a: Sequence[float], b: Sequence[float], t: float) -> Point:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


@dataclass
class Rig:
    """Solved joint positions for one pose (design units)."""

    pose: Pose
    turn: float
    far: float  # foreshortening of the far side (1 = none)
    hip: Point
    waist: Point
    chest: Point  # base of the neck
    lean: float  # direction of the lower and the upper half of the spine
    lean_up: float
    neck: Point
    head: Frame
    fx: float  # how far facial features move across the head when it turns
    sh_n: Point
    sh_f: Point
    el_n: Point
    el_f: Point
    hand_n: Point
    hand_f: Point
    hip_n: Point
    hip_f: Point
    knee_n: Point
    knee_f: Point
    ank_n: Point
    ank_f: Point
    arm_n_ang: float  # forearm direction (for held props)
    arm_f_ang: float
    shin_n_ang: float
    shin_f_ang: float
    expr: Expression
    blink: Optional[str]
    head0: Point = (0.0, 0.0)  # where the head is before it is enlarged for tiny sprites
    soft: Dict[str, np.ndarray] = field(default_factory=dict)  # simulated strands
    lag: Dict[str, Point] = field(default_factory=dict)  # how far short soft parts trail
    talk: bool = False
    leg: Optional[int] = None  # the near leg as drawn

    def trunk(self, u: float, v: float) -> Point:
        """A point on the torso: u across (+ = far side), v up the curved spine from the hips."""
        if u > 0.0:
            u *= self.far
        half = math.hypot(self.waist[0] - self.hip[0], self.waist[1] - self.hip[1])
        k = max(0.0, min(1.0, (v - half * 0.6) / (half * 0.8)))
        a = self.lean + (self.lean_up - self.lean) * k
        s, c = math.sin(a), math.cos(a)
        if v <= half:
            bx, by = self.hip[0] + math.sin(self.lean) * v, self.hip[1] + math.cos(self.lean) * v
        else:
            bx = self.waist[0] + math.sin(self.lean_up) * (v - half)
            by = self.waist[1] + math.cos(self.lean_up) * (v - half)
        return (bx + c * u, by - s * u)

    def trunks(self, pts: Line) -> List[Tuple[float, ...]]:
        return [(*self.trunk(p[0], p[1]), *p[2:]) for p in pts]

    def on_head(self, line: np.ndarray) -> np.ndarray:
        """Simulated points attached to the head, following it when it is enlarged."""
        h = self.head
        if h.k == 1.0:
            return line
        return (line - np.array(self.head0, dtype=np.float32)) * h.k + np.array((h.ox, h.oy), dtype=np.float32)


class Humanoid:
    """Base anime figure. Override hooks to make a character."""

    # ---- proportions (design units)
    head_r = 12.6
    foot_h = 4.0
    shin = 18.6
    thigh = 18.6
    torso_len = 26.0
    neck_len = 3.2
    sh_w = 9.0
    chest_w = 7.6
    waist_w = 5.6
    hip_w = 7.4
    arm_u = 13.5
    arm_l = 12.5
    arm_r = (3.3, 2.7, 2.0)  # shoulder, elbow, wrist radii
    leg_r = (5.4, 3.9, 2.7)  # hip, knee, ankle radii
    hand_r = 2.7

    # ---- look
    sleeve = "long"  # long | short | none
    lower = "pants"  # pants | shorts | skirt | none
    eye_w = 5.4
    eye_h = 7.4
    eye_gap = 10.6  # distance between the centres of the eyes
    eye_slant = 0.0  # + = sharp (outer corner up), - = gentle
    lash = "ink"
    brow = "hair"
    default_expression = "neutral"
    aspect = 1.35  # sprite canvas width / height
    scale = 1.0  # overall size relative to the standard figure
    headroom = 50.0  # height above the neck, ears and hat included

    strands: Mapping[str, Strand] = {}  # simulated soft parts, anchored by `anchors`

    def __init__(self, table: MaterialTable) -> None:
        self.table = table
        self._ids: Dict[str, int] = {}

    def m(self, name: str) -> int:
        mid = self._ids.get(name)
        if mid is None:
            mid = self._ids[name] = self.table.id_of(name)
        return mid

    # ================================================================== kinematics
    def stand_height(self) -> float:
        return self.thigh + self.shin + self.foot_h

    def solve(self, pose: Pose, expr: Optional[Expression] = None, blink: Optional[str] = None) -> Rig:
        turn = max(0.0, min(1.0, pose.turn))
        far = 1.0 - 0.32 * turn

        # Legs: the angles say where the feet go, then the hips move over the planted feet.
        jx = self.hip_w * 0.52
        hn_rel, hf_rel = (-jx, 0.0), (jx * far, 0.0)
        _, an = limb(hn_rel, pose.leg_n[0], self.thigh, pose.leg_n[0] - pose.leg_n[1], self.shin)
        _, af = limb(hf_rel, pose.leg_f[0], self.thigh, pose.leg_f[0] - pose.leg_f[1], self.shin)
        side_n = 1.0 if pose.leg_n[1] >= 0 else -1.0
        side_f = 1.0 if pose.leg_f[1] >= 0 else -1.0
        if pose.airborne:
            hip_y = self.stand_height() + pose.lift
        else:
            hip_y = max(self.foot_h - min(an[1], af[1]), self.leg_r[0] + 1.0)
        ank_n, ank_f = (an[0], an[1] + hip_y), (af[0], af[1] + hip_y)
        low = 0.0 if pose.airborne else self.leg_r[0] + 1.0
        hip = (pose.dx, max(low, hip_y + pose.dy - max(0.0, pose.crouch)))
        most = (self.thigh + self.shin) * 0.9995
        if not pose.airborne:  # a shifted hip sinks rather than lifting a foot off the floor
            for rel, ank in ((hn_rel, ank_n), (hf_rel, ank_f)):
                if ank[1] <= self.foot_h + 0.5:
                    gap = ank[0] - (hip[0] + rel[0])
                    if abs(gap) < most:
                        hip = (hip[0], min(hip[1], ank[1] + math.sqrt(most * most - gap * gap)))
        else:
            ank_n = (ank_n[0] + hip[0], ank_n[1] + hip[1] - hip_y)
            ank_f = (ank_f[0] + hip[0], ank_f[1] + hip[1] - hip_y)
        hip_n, hip_f = (hip[0] + hn_rel[0], hip[1]), (hip[0] + hf_rel[0], hip[1])
        knee_n, ank_n = reach(hip_n, ank_n, self.thigh, self.shin, side_n)
        knee_f, ank_f = reach(hip_f, ank_f, self.thigh, self.shin, side_f)

        # Spine: the pelvis half follows `lean`, the chest half curves on by `bend`.
        half = self.torso_len * 0.46
        rest = (self.torso_len - half) * (1.0 + 0.012 * pose.breath)
        lean, lean_up = pose.lean, pose.lean + pose.bend
        waist = (hip[0] + math.sin(lean) * half, hip[1] + math.cos(lean) * half)
        chest = (waist[0] + math.sin(lean_up) * rest, waist[1] + math.cos(lean_up) * rest)
        ux, uy = math.sin(lean_up), math.cos(lean_up)
        down, rise = 2.6, 0.45 * pose.breath + 2.2 * pose.shrug
        tw = 2.6 * pose.twist
        wn, wf = self.sh_w - 0.6 * abs(pose.twist), self.sh_w * far - 0.6 * abs(pose.twist)
        sh_n = (chest[0] - uy * wn - ux * down + tw, chest[1] + ux * wn - uy * down + rise)
        sh_f = (chest[0] + uy * wf - ux * down - tw, chest[1] - ux * wf - uy * down + rise)
        el_n, hand_n = limb(sh_n, pose.arm_n[0], self.arm_u, pose.arm_n[0] + pose.arm_n[1], self.arm_l)
        el_f, hand_f = limb(sh_f, pose.arm_f[0], self.arm_u, pose.arm_f[0] + pose.arm_f[1], self.arm_l)

        neck = (chest[0] + ux * 0.6 + 0.8 * turn, chest[1] + uy * 0.6)
        tilt = pose.head_tilt + lean_up * 0.45
        up = self.neck_len + self.head_r + 0.6
        head0 = (neck[0] + math.sin(tilt) * up + pose.head_dx + 1.0 * turn,
                 neck[1] + math.cos(tilt) * up + pose.head_dy)

        def direction(a: Point, b: Point) -> float:
            return math.atan2(b[0] - a[0], a[1] - b[1])

        return Rig(
            pose=pose, turn=turn, far=far, hip=hip, waist=waist, chest=chest, lean=lean, lean_up=lean_up,
            neck=neck, head=Frame(head0, -tilt), fx=4.4 * turn, sh_n=sh_n, sh_f=sh_f, el_n=el_n, el_f=el_f,
            hand_n=hand_n, hand_f=hand_f, hip_n=hip_n, hip_f=hip_f, knee_n=knee_n, knee_f=knee_f,
            ank_n=ank_n, ank_f=ank_f, arm_n_ang=pose.arm_n[0] + pose.arm_n[1],
            arm_f_ang=pose.arm_f[0] + pose.arm_f[1], shin_n_ang=direction(knee_n, ank_n),
            shin_f_ang=direction(knee_f, ank_f), expr=expr or expression(pose.expression or self.default_expression),
            blink=blink, head0=head0,
        )

    def growth(self, scale: float) -> float:
        """Optical sizing: the head is this much larger on small sprites, like small print uses wider letters."""
        return 1.0 + 0.42 * max(0.0, min(1.0, (0.80 - scale) / 0.50))

    def fit(self, rig: Rig, k: float) -> None:
        """Enlarge the head by `k`."""
        if k > 1.0:
            nx, ny = rig.neck
            hx, hy = rig.head0
            rig.head = Frame((nx + (hx - nx) * k, ny + (hy - ny) * k), rig.head.rot, k)

    # ------------------------------------------------------------------ soft parts
    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        """Where every strand is attached and which way it points at rest."""
        return {}

    def lag_points(self, rig: Rig) -> Dict[str, Point]:
        """Places whose short soft parts trail behind: fringe, ears, hem, sleeves."""
        return {"head": rig.head.pt(0.0, 4.0), "body": rig.waist, "hand_n": rig.hand_n, "hand_f": rig.hand_f}

    def hang_off_head(self, rig: Rig, x: float, y: float, angle: float, follow: float = 0.55) -> Anchor:
        """Anchor in head space; `follow` = how much the strand turns with the head."""
        p = rig.head.pt(x, y)
        return (p[0], p[1], angle + rig.head.rot * follow)

    # ================================================================== draw order
    def draw(self, cv: Canvas, rig: Rig) -> None:
        self.back(cv, rig)
        self.hair_back(cv, rig)
        if not rig.pose.arm_f_front:
            self.arm(cv, rig, far=True)
        if not rig.pose.arm_n_front:
            self.arm(cv, rig, far=False)
        self.leg(cv, rig, far=True)
        rig.leg = self.leg(cv, rig, far=False)
        self.neck(cv, rig)
        body = self.torso(cv, rig)
        self.lower_garment(cv, rig, body)
        self.outfit(cv, rig, body)
        head = self.head(cv, rig)
        self.face(cv, rig, head)
        if rig.expr.eyes not in _EMOTIVE_BROWS:
            self.brows(cv, rig)  # relaxed brows sit under the fringe
        self.hair_front(cv, rig, head)
        self.eyes(cv, rig, head)  # eyes and strong emotions read through the hair, anime-style
        if rig.expr.eyes in _EMOTIVE_BROWS:
            self.brows(cv, rig)
        self.hair_over(cv, rig, head)
        self.headwear(cv, rig)
        if rig.pose.arm_f_front:
            self.arm(cv, rig, far=True)
        if rig.pose.arm_n_front:
            self.arm(cv, rig, far=False)
        self.front(cv, rig)
        self.face_fx(cv, rig)

    # ---- hooks -------------------------------------------------------------
    def back(self, cv: Canvas, rig: Rig) -> None:
        """Things behind the whole figure (wings, tails, capes)."""

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.hair_mass(cv, rig)

    def hair_front(self, cv: Canvas, rig: Rig, head: int) -> None:
        self.fringe(cv, rig)

    def hair_over(self, cv: Canvas, rig: Rig, head: int) -> None:
        """Hair that really hides the eyes."""

    def outfit(self, cv: Canvas, rig: Rig, body: int) -> None:
        """Collars, belts, ribbons, patterns over the torso."""

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        """Hats, ears, horns."""

    def front(self, cv: Canvas, rig: Rig) -> None:
        """Things in front of everything."""

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        """Draw a held prop `name` at `hand`; `ang` is the forearm direction."""

    # ================================================================== body
    @staticmethod
    def limb_line(a: Point, b: Point, c: Point) -> List[Point]:
        """Centre line of an arm or leg with a joint that is bent, not broken."""
        return [a, lerp2(a, b, 0.5), lerp2(a, b, 0.90), lerp2(b, c, 0.10), lerp2(b, c, 0.45), c]

    def leg_materials(self) -> Tuple[str, str, str]:
        """(thigh, shin, shoe) material names."""
        return ("bottom", "bottom", "shoe") if self.lower == "pants" else ("skin", "legwear", "shoe")

    def leg_radii(self) -> Tuple[float, ...]:
        """Half-widths down the leg: hip, thigh, above and below the knee, calf, ankle."""
        r0, r1, r2 = self.leg_r
        return (r0, r0 * 0.94, r1 * 1.04, r1 * 0.98, r1 * 0.98, r2)

    def leg(self, cv: Canvas, rig: Rig, far: bool) -> int:
        a, b, c = (rig.hip_f, rig.knee_f, rig.ank_f) if far else (rig.hip_n, rig.knee_n, rig.ank_n)
        thigh, shin, shoe = self.leg_materials()
        tone = 1 if far else 2  # the far leg stands in the body's own shadow
        line, radii = self.limb_line(a, b, c), self.leg_radii()
        self.shoe(cv, rig, far, shoe, tone)
        kw = dict(form=1.9, cast=0.0 if far else 1.6)
        upper = cv.ribbon(line, radii, self.m(thigh), tone, **kw)  # type: ignore[arg-type]
        if shin != thigh:
            cv.ribbon(line[2:], [r + 0.15 for r in radii[2:]], self.m(shin), tone, form=1.9, on=upper)
        self.leg_detail(cv, rig, far, upper, line, radii, tone)
        return upper

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, leg: int, line: Line, radii: Sequence[float],
                   tone: int) -> None:
        """Stocking tops, boot cuffs, knee guards."""

    def shoe(self, cv: Canvas, rig: Rig, far: bool, mat: str, tone: int) -> int:
        ank = rig.ank_f if far else rig.ank_n
        f = self.foot_frame(rig, far)
        ln = 0.55 + 0.45 * rig.turn
        h = self.foot_h
        return cv.shape(f.pts([
            corner(-3.0, -h), (0.8, -h), corner(6.2 * ln + 0.8, -h), (6.6 * ln + 0.8, -h + 1.7), (3.4 * ln + 0.6, -0.6),
            (2.5, 1.6), (-2.5, 1.6), (-3.4, -1.6),
        ]), self.m(mat), tone, form=1.2, cast=0.0)

    def foot_frame(self, rig: Rig, far: bool) -> Frame:
        """Coordinates of a foot: origin at the ankle, x toward the toes, sole at -foot_h."""
        ank, ang = (rig.ank_f, rig.shin_f_ang) if far else (rig.ank_n, rig.shin_n_ang)
        extra = rig.pose.foot_f if far else rig.pose.foot_n
        ground = ank[1] <= self.foot_h + 0.6 and not rig.pose.airborne
        pitch = extra if ground else max(-1.1, min(0.5, ang * 0.75 - 0.30)) + extra
        return Frame(ank, pitch)

    def torso_profile(self) -> List[Tuple[float, float]]:
        """Half-widths up the torso: (half_width, height above the hip joints)."""
        return [(self.hip_w * 0.72, -4.4), (self.hip_w, 0.6), (self.waist_w, 10.6), (self.chest_w, 18.6),
                (self.sh_w - 1.2, 23.0), (3.2, 26.2)]

    def torso_outline(self, rig: Rig, grow: float = 0.0, top: float = 99.0, bottom: float = -99.0) -> List[Tuple[float, ...]]:
        prof = [(w + grow, v) for w, v in self.torso_profile() if bottom <= v <= top]
        return rig.trunks([(-w, v) for w, v in prof] + [(w, v) for w, v in reversed(prof)])

    def torso(self, cv: Canvas, rig: Rig) -> int:
        return cv.shape(self.torso_outline(rig), self.m("top"), 2, form=2.6, cast=1.4)

    def lower_garment(self, cv: Canvas, rig: Rig, body: int) -> None:
        if self.lower in ("pants", "shorts"):
            cv.shape(self.torso_outline(rig, grow=0.4, top=10.0), self.m("bottom"), 2, form=2.4, edge=EDGE_NONE,
                     on=rig.leg)

    def arm_materials(self) -> Tuple[str, str]:
        return {"long": ("sleeve", "sleeve"), "short": ("sleeve", "skin")}.get(self.sleeve, ("skin", "skin"))

    def arm_radii(self) -> Tuple[float, ...]:
        r0, r1, r2 = self.arm_r
        return (r0, r0 * 0.94, r1, r1, r1 * 0.98, r2)

    def arm(self, cv: Canvas, rig: Rig, far: bool) -> None:
        sh, el, hand = (rig.sh_f, rig.el_f, rig.hand_f) if far else (rig.sh_n, rig.el_n, rig.hand_n)
        ang = rig.arm_f_ang if far else rig.arm_n_ang
        front = rig.pose.arm_f_front if far else rig.pose.arm_n_front
        up_m, lo_m = self.arm_materials()
        tone = 2 if front else 1
        prop = rig.pose.prop_f if far else rig.pose.prop_n
        line, radii = self.limb_line(sh, el, hand), self.arm_radii()
        d = math.hypot(el[0] - sh[0], el[1] - sh[1]) or 1.0  # a round shoulder instead of a cut end
        cap = lerp2(sh, el, -0.62 * radii[0] / d)
        line, radii = [cap] + line, (radii[0] * 0.66, *radii)
        if prop:
            self.held(cv, rig, prop, hand, ang, far)
        self.hand(cv, rig, far, hand, ang, tone)
        cast = 1.8 if front else 0.0
        lower = cv.ribbon(line, radii, self.m(lo_m), tone, form=1.5, cast=cast)
        if up_m != lo_m:
            cv.ribbon(line[:4], [r + 0.5 for r in radii[:4]], self.m(up_m), tone, form=1.5, on=lower)
        self.arm_detail(cv, rig, far, lower, line, radii, tone)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, arm: int, line: Line, radii: Sequence[float],
                   tone: int) -> None:
        """Cuffs, wide sleeves, bracers."""

    def hand(self, cv: Canvas, rig: Rig, far: bool, hand: Point, ang: float, tone: int) -> None:
        r = self.hand_r
        f = Frame(hand, ang)  # -y runs on along the forearm
        grip = rig.pose.prop_f if far else rig.pose.prop_n
        ln = r * (1.25 if grip else 1.75)
        cv.shape(f.pts([(-r * 0.75, 1.0), (r * 0.75, 1.0), (r * 0.92, -ln * 0.5), (r * 0.30, -ln), (-r * 0.55, -ln * 0.9),
                        (-r * 0.95, -ln * 0.35)]), self.m("skin"), tone, form=0.9, cast=1.0 if tone > 1 else 0.0)

    def neck(self, cv: Canvas, rig: Rig) -> None:
        top = rig.head.pt(rig.fx * 0.10 - 0.8, -self.head_r + 3.0)
        base = rig.trunk(0.4, self.torso_len - 4.0)
        cv.ribbon([base, lerp2(base, top, 0.5), top], (3.1, 2.4, 2.4), self.m("skin"), 1)

    # ================================================================== head & face
    def head_outline(self, rig: Rig) -> List[Tuple[float, float]]:
        """Skull, cheek and chin in head space, turning from full face to three-quarter."""
        t = rig.turn
        return [(0.0, 12.4), (-9.4, 8.6), (-12.0, 0.0), (-10.4 + 1.8 * t, -6.4), (-4.6 + 2.6 * t, -11.6),
                (0.4 + 3.6 * t, -13.4), (5.4 + 2.0 * t, -11.2), (10.2 + 0.6 * t, -5.6), (11.6 + 0.2 * t, 0.0),
                (9.6, 8.4)]

    def head(self, cv: Canvas, rig: Rig) -> int:
        return cv.shape(rig.head.pts(self.head_outline(rig)), self.m("skin"), 2, form=1.8, cast=2.6, edge=EDGE_INK)

    def features(self, cv: Canvas, rig: Rig) -> Tuple[int, int, float]:
        """Pixel (column, row) between the eyes and pixels per design unit on the face."""
        u = cv.scale * rig.head.k
        col, row = cv.pixel(*rig.head.pt(rig.fx, -3.0))
        return col, row, u

    def eye_size(self, cv: Canvas, rig: Rig) -> Tuple[int, int, int]:
        """(near width, far width, height) in pixels."""
        u = cv.scale * rig.head.k
        w = max(1, int(self.eye_w * u + 0.35))
        h = max(2, int(self.eye_h * u + 0.45))
        return w, max(1, w - (1 if rig.turn > 0.3 and w >= 4 else 0)), h

    def eye_boxes(self, cv: Canvas, rig: Rig) -> Tuple[Tuple[int, int, int, int], Tuple[int, int, int, int]]:
        """(left, top, width, height) in pixels of the near and the far eye."""
        col, row, u = self.features(cv, rig)
        wn, wf, h = self.eye_size(cv, rig)
        gap = self.eye_gap * u
        dy = int(round(math.sin(rig.head.rot) * gap * 0.5))
        top = row - h // 2
        return ((int(round(col - gap * (0.50 - 0.02 * rig.turn) - wn * 0.5)), top + dy, wn, h),
                (int(round(col + gap * (0.50 - 0.09 * rig.turn) - wf * 0.5)), top - dy, wf, h))

    def face(self, cv: Canvas, rig: Rig, head: int) -> None:
        """Everything on the face that the hair may cover."""
        ex = rig.expr
        near, far = self.eye_boxes(cv, rig)
        u = cv.scale * rig.head.k
        if ex.cheek and u >= 0.5:
            self.blush(cv, rig, head, near, far, u)
        self.nose(cv, rig, head, near[1] + near[3], u)
        self.mouth(cv, rig, head, "open" if rig.talk and ex.mouth in ("small", "smile", "cat", "flat") else ex.mouth)

    def eyes(self, cv: Canvas, rig: Rig, head: int) -> None:
        ex = rig.expr
        state = ex.eyes
        if rig.blink and ex.blinks:
            state = rig.blink if state in ("open", "focused", "wide", "star") else "closed"
        states = ("happy", "open") if state == "wink" else (state, state)
        for box, st, outer in zip(self.eye_boxes(cv, rig), states, (-1, 1)):
            x, y, w, h = box
            look = int(round(rig.pose.look * 0.9)) if h >= 5 else 0
            self.eye(cv, x + look, y, w, h, st, outer, head)

    def eye(self, cv: Canvas, x: int, y: int, w: int, h: int, state: str, outer: int, head: int) -> None:
        """One anime eye whose top left pixel is (x, y). `outer` is the side of its outer corner."""
        white, iris, lash = self.m("white"), self.m("iris"), self.m(self.lash)
        slant = -0.5 if state == "teary" else 0.5 if state in ("focused", "angry") else self.eye_slant
        rows = eye_pixels(w, h, "open" if state == "teary" else state, slant, cv.light_dir == outer)
        legend = {"K": (lash, 1), "W": (white, 3), "w": (white, 1), "H": (white, 4),
                  "0": (iris, 0), "1": (iris, 1), "2": (iris, 2), "3": (iris, 3), "4": (iris, 4)}
        cv.stamp(x if outer > 0 else x - 1, y, rows, legend, on=head, flip=outer < 0)
        if state == "teary" and h >= 4:
            cv.stamp(x + (w - 1 if outer > 0 else 0), y + h, ("T", "T"), {"T": (self.m("tear"), 3)}, on=head)

    def blush(self, cv: Canvas, rig: Rig, head: int, near: Tuple[int, int, int, int], far: Tuple[int, int, int, int],
              u: float) -> None:
        n = max(2, int(3.4 * u + 0.5))
        rows = ("b" * n,) if u < 1.2 else ("." + "b" * (n - 1), "b" * (n - 1))
        for x, y in ((near[0] - 1, near[1] + near[3]), (far[0] + far[2] - n + 1, far[1] + far[3])):
            cv.stamp(x, y, rows, {"b": (self.m("blush"), 2)}, clip=head)

    def brows(self, cv: Canvas, rig: Rig) -> None:
        u = cv.scale * rig.head.k
        if u < 0.72:
            return
        mood = {"angry": -1, "focused": -1, "teary": 1}.get(rig.expr.eyes, 0)
        up = (2 if u < 1.2 else 3) + (1 if rig.expr.eyes == "wide" else 0) - (1 if mood < 0 else 0)
        legend = {"b": (self.m(self.brow), 0)}
        for (x, y, w, _), outer in zip(self.eye_boxes(cv, rig), (-1, 1)):
            n = max(2, w - 1)
            half = n // 2
            if mood == 0:
                rows: Tuple[str, ...] = ("b" * n,)
            elif mood < 0:  # low at the nose
                rows = ("." * half + "b" * (n - half), "b" * half + "." * (n - half))
            else:
                rows = ("b" * half + "." * (n - half), "." * half + "b" * (n - half))
            cv.stamp(x, y - up, rows, legend, flip=outer < 0)

    def nose(self, cv: Canvas, rig: Rig, head: int, y: int, u: float) -> None:
        if u >= 0.8:
            col, _, _ = self.features(cv, rig)
            cv.stamp(col + int(round((0.4 + 2.0 * rig.turn) * u)), y, ("s",), {"s": (self.m("skin"), 1)}, on=head)

    def mouth(self, cv: Canvas, rig: Rig, head: int, kind: str) -> None:
        u = cv.scale * rig.head.k
        rows = mouth_pixels(kind, u)
        col, row = cv.pixel(*rig.head.pt(rig.fx + 0.9 * rig.turn, -9.4))
        dark = self.m("mouth")
        cv.stamp(col - len(rows[0]) // 2, row - (0 if len(rows) < 3 else 1), rows,
                 {"M": (dark, 0), "R": (dark, 3), "T": (self.m("white"), 4)}, on=head)

    def face_fx(self, cv: Canvas, rig: Rig) -> None:
        fx = rig.expr.fx
        if not fx:
            return
        h = rig.head
        if fx == "sparkle":
            self.sparkle(cv, h.pt(rig.fx + 14.0, 11.0), 3.6)
        elif fx == "sweat":
            c = h.pt(rig.fx + 13.0, 5.0)
            cv.lock((c[0], c[1] - 2.4), (c[0] + 0.3, c[1]), (c[0], c[1] + 3.4), 1.7, self.m("tear"), 3, n=4)
        elif fx == "anger":
            c = h.pt(rig.fx + 11.0, 11.0)
            m = self.m("anger")
            for i in range(4):
                a = 0.4 + i * math.pi / 2
                cv.stroke([(c[0] + math.cos(a) * 1.2, c[1] + math.sin(a) * 1.2),
                           (c[0] + math.cos(a + 0.5) * 3.6, c[1] + math.sin(a + 0.5) * 3.6)], m, 2, width=1.0,
                          edge=EDGE_NONE)

    def sparkle(self, cv: Canvas, c: Point, r: float, mat: str = "glow", tone: int = 3) -> int:
        """Four-point star."""
        k = 0.24 * r
        pts = [(0, r), (k, k), (r, 0), (k, -k), (0, -r), (-k, -k), (-r, 0), (-k, k)]
        return cv.poly([(c[0] + x, c[1] + y) for x, y in pts], self.m(mat), tone)

    # ================================================================== hair toolkit
    # Head space: the skull is a circle of radius ~12.5 around (0, 0), the chin at y = -13.4.
    # A fringe is a list of (x, y) from the far temple to the near one; every second point is
    # the tip of a lock, the points between are the notches where locks part.
    fringe_pts: Sequence[Point] = (
        (12.8, 1.0), (12.4, -8.5), (9.8, 2.6), (7.2, 0.2), (4.2, 3.8), (0.4, -2.4), (-2.2, 3.8), (-6.6, 0.2),
        (-9.0, 2.4), (-12.4, -9.5), (-13.2, 0.0),
    )
    crown = 2.3  # height of the hair above the skull
    hair_side = 1.7  # and its thickness at the temples

    def fringe(self, cv: Canvas, rig: Rig, pts: Optional[Sequence[Point]] = None, mat: str = "hair",
               shine: float = 1.0, cast: float = 2.0) -> int:
        """The hair in front: crown and fringe as one crisp silhouette, tips trailing the head."""
        h = rig.head
        lx, ly = rig.lag.get("head", (0.0, 0.0))
        lx, ly = lx * 0.55, ly * 0.45
        R, s = self.head_r + self.crown, self.head_r + self.hair_side
        t = rig.turn
        out: List[Tuple[float, ...]] = [
            (-s, 1.5), (-s * 0.90 - 0.8 * t, 7.6), (-s * 0.52 - 0.6 * t, R * 0.86), (0.4 - 0.6 * t, R + 0.2),
            (s * 0.56 - 0.4 * t, R * 0.84), (s * 0.90, 7.2),
        ]
        src = pts if pts is not None else self.fringe_pts
        last = len(src) - 1
        for i, (x, y) in enumerate(src):
            inner = 1.0 - min(1.0, abs(x) / 13.0) ** 2
            px = x + rig.fx * (0.35 + 0.65 * inner)
            if i in (0, last):
                out.append((px, y))
            elif i % 2:  # a tip
                out.append((px + lx, y + ly, 1))
            else:
                out.append((px, y, 1))
        m = self.m(mat)
        sid = cv.shape(h.pts(out), m, 2, form=1.3, cast=cast, lit=0.0)
        for i in range(2, last, 2):  # partings running up from the notches
            x, y = src[i]
            px = x + rig.fx * (0.35 + 0.65 * (1.0 - min(1.0, abs(x) / 13.0) ** 2))
            if cv.scale * h.k >= 0.7:
                top = (px * 0.62 - 0.8 * t, min(R * 0.70, y + 7.5))
                cv.fold(h.pts([(px, y), (px * 0.86, (y + top[1]) * 0.5), top]), sid, -1)
        if shine > 0.0:
            self.shine(cv, rig, sid, shine)
        return sid

    def shine(self, cv: Canvas, rig: Rig, sid: int, amount: float = 1.0) -> None:
        """The 'angel ring': a jagged band of light across the crown."""
        u = cv.scale * rig.head.k
        if u < 0.5:
            return
        h, d = rig.head, cv.light_dir
        R = self.head_r + self.crown
        zig = (0.0, 1.4, -0.6, 1.6, -0.2, 1.2, 0.0)
        n = len(zig)
        line = []
        for i in range(n):
            a = math.pi / 2 - d * 0.36 + (i / (n - 1) - 0.5) * 1.55
            line.append(h.pt(math.cos(a) * R * 0.82 - 0.6 * rig.turn, math.sin(a) * R * 0.70 + zig[i]))
        w = [0.2] + [1.05 * amount * h.k] * (n - 2) + [0.2]
        cv.shade(line, sid, 1, radii=[max(v, 0.5 * cv.px) for v in w])

    def hair_mass(self, cv: Canvas, rig: Rig, drop: float = 9.0, width: float = 1.8, mat: str = "hair",
                  tone: int = 1) -> int:
        """The hair behind the head down to the nape."""
        h, t = rig.head, rig.turn
        s = self.head_r + width
        lx = rig.lag.get("head", (0.0, 0.0))[0] * 0.4
        return cv.shape(h.pts([
            (0.0 - t, s + 0.4), (-s * 0.76 - t, s * 0.70), (-s - 1.2 * t, 0.0), (-s * 0.92 - t + lx, -drop),
            corner(-s * 0.55 + lx, -drop - 5.0), (0.0 + lx, -drop - 2.0), corner(s * 0.55 + lx, -drop - 4.0),
            (s * 0.90 - t + lx, -drop + 1.0), (s - t, 0.0), (s * 0.76, s * 0.70),
        ]), self.m(mat), tone, form=1.6)

    def strand(self, cv: Canvas, rig: Rig, name: str, mat: str, w0: float, belly: float = 1.0, w1: float = 0.0,
               tone: int = 2, form: float = 1.3, head: bool = True, tip: Optional[str] = None, tip_at: float = 0.62,
               **kw: object) -> int:
        """One simulated lock, tail or ribbon, optionally with a differently coloured tip."""
        line = rig.soft[name]
        k = 1.0
        if head:
            line, k = rig.on_head(line), rig.head.k
        n = len(line)
        radii = [r * k for r in taper(w0, w1, n, belly)]
        pts = line.tolist()
        sid = cv.ribbon(pts, radii, self.m(mat), tone, form=form, **kw)  # type: ignore[arg-type]
        if tip:
            i = max(1, min(n - 2, int(tip_at * (n - 1) + 0.5)))
            zig = lerp2(pts[i - 1], pts[i], 0.4)
            cv.ribbon([zig] + pts[i:], [0.0] + [r + 0.4 for r in radii[i:]], self.m(tip), tone, form=form, clip=sid)
        return sid

    def streamer(self, cv: Canvas, rig: Rig, name: str, mat: str, w0: float, w1: float, tone: int = 2, head: bool = False,
                 cut: float = 2.6, **kw: object) -> int:
        """A simulated ribbon that widens toward its swallow-tailed end."""
        line, k = rig.soft[name], 1.0
        if head:
            line, k = rig.on_head(line), rig.head.k
        pts = line.tolist()
        n = len(pts)
        left: List[Tuple[float, ...]] = []
        right: List[Tuple[float, ...]] = []
        tx, ty = 0.0, -1.0
        for i, (x, y) in enumerate(pts):
            a, b = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
            d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
            tx, ty = (b[0] - a[0]) / d, (b[1] - a[1]) / d
            r = (w0 + (w1 - w0) * i / (n - 1)) * k
            sharp = (1,) if i in (0, n - 1) else ()
            left.append((x - ty * r, y + tx * r, *sharp))
            right.append((x + ty * r, y - tx * r, *sharp))
        end = pts[-1]
        notch = (end[0] - tx * cut * k, end[1] - ty * cut * k, 1)
        return cv.shape(left + [notch] + right[::-1], self.m(mat), tone, form=max(0.8, w1 * 0.7), **kw)  # type: ignore[arg-type]

    def spikes(self, cv: Canvas, rig: Rig, tips: Sequence[Tuple[float, float]], mat: str = "hair", tone: int = 2,
               base: float = 0.72, form: float = 1.4, wide: float = 0.30, **kw: object) -> int:
        """Wild hair: one silhouette with a spike at every (angle in degrees, length)."""
        h, R = rig.head, self.head_r + 1.0
        lx, ly = rig.lag.get("head", (0.0, 0.0))
        out: List[Tuple[float, ...]] = []
        for i, (deg, ln) in enumerate(tips):
            a = math.radians(deg)
            before = math.radians((tips[i - 1][0] + deg) * 0.5) if i else a - wide
            out.append((math.cos(before) * R * (base + 0.24), math.sin(before) * R * (base + 0.24), 1))
            reach_ = R + ln
            out.append((math.cos(a) * reach_ + lx * 0.6, math.sin(a) * reach_ + ly * 0.5, 1))
        end = math.radians(tips[-1][0]) + wide
        out.append((math.cos(end) * R * (base + 0.24), math.sin(end) * R * (base + 0.24), 1))
        out.append((0.0, 0.0, 1))
        return cv.shape(h.pts([(x - rig.turn, y, *c) for x, y, *c in out]), self.m(mat), tone, form=form, **kw)  # type: ignore[arg-type]

    # ================================================================== cloth toolkit
    def cloth(self, cv: Canvas, lines: Sequence[Line], mat: str, tone: int = 2, form: float = 2.0, scallop: float = 1.0,
              folds: bool = True, trim: Optional[str] = None, trim_w: float = 1.4, **kw: object) -> int:
        """Cloth hanging between simulated strands (left to right): skirts, capes, sleeves."""
        first, last = lines[0], lines[-1]
        out: List[Tuple[float, ...]] = [(p[0], p[1]) for p in first[:-1]]
        out[0] = (*out[0], 1)
        for i, ln in enumerate(lines):
            end = ln[-1]
            out.append((end[0], end[1], 1))
            if i + 1 < len(lines):
                nxt = lines[i + 1][-1]
                m = lerp2(end, nxt, 0.5)
                out.append((m[0], m[1] + scallop))
        back = [(p[0], p[1]) for p in last[:-1]][::-1]
        back[-1] = (*back[-1], 1)  # type: ignore[assignment]
        out.extend(back)
        sid = cv.shape(out, self.m(mat), tone, form=form, **kw)  # type: ignore[arg-type]
        if folds and cv.scale >= 0.42:
            for ln in lines[1:-1]:
                pts = [(p[0], p[1]) for p in ln]
                w = max(0.7, 1.05 * cv.px)
                cv.shade([lerp2(pts[0], pts[1], 0.3)] + pts[1:], sid, -1,
                         radii=[0.55 * cv.px] + [w * (0.7 + 0.5 * i / len(pts)) for i in range(1, len(pts))])
        if trim:
            hem = []
            for i, ln in enumerate(lines):
                a, b = ln[-1], ln[-2]
                d = math.hypot(a[0] - b[0], a[1] - b[1]) or 1.0
                hem.append((a[0] + (b[0] - a[0]) / d * trim_w * 0.9, a[1] + (b[1] - a[1]) / d * trim_w * 0.9))
            hem = [(2 * hem[0][0] - hem[1][0], 2 * hem[0][1] - hem[1][1])] + hem + [
                (2 * hem[-1][0] - hem[-2][0], 2 * hem[-1][1] - hem[-2][1])]
            cv.stroke(hem, self.m(trim), tone, width=trim_w, clip=sid)
        return sid

    def skirt_anchors(self, rig: Rig, name: str, count: int, waist_v: float, length: float, flare: float,
                      grow: float = 0.6) -> Dict[str, Anchor]:
        """A skirt's strands around the waist. They are pushed aside by the knees."""
        wl, wr = rig.trunk(-(self.waist_w + grow), waist_v), rig.trunk(self.waist_w + grow, waist_v)
        knees = (rig.knee_n, rig.knee_f)
        r = self.leg_r[1] + 1.6
        lo = min((math.atan2(k[0] - r - wl[0], max(4.0, wl[1] - k[1])) for k in knees if k[1] > wl[1] - length - 6.0),
                 default=0.0)
        hi = max((math.atan2(k[0] + r - wr[0], max(4.0, wr[1] - k[1])) for k in knees if k[1] > wr[1] - length - 6.0),
                 default=0.0)
        left, right = min(-flare, lo), max(flare * (0.6 + 0.4 * rig.far), hi)
        out: Dict[str, Anchor] = {}
        for i in range(count):
            k = i / (count - 1)
            p = lerp2(wl, wr, k)
            out[f"{name}{i}"] = (p[0], p[1] - 0.8 * math.sin(k * math.pi), left + (right - left) * k - rig.lean * 0.4)
        return out

    def lines(self, rig: Rig, name: str, count: int, head: bool = False) -> List[Line]:
        out = [rig.soft[f"{name}{i}"] for i in range(count)]
        return [rig.on_head(x) for x in out] if head else out  # type: ignore[misc]

    def bell_sleeve(self, cv: Canvas, rig: Rig, far: bool, line: Line, mat: str, tone: int, flare: float = 5.0,
                    drop: float = 9.0, start: float = 0.0, trim: Optional[str] = None, inner: Optional[str] = None,
                    grow: float = 1.0, on: Optional[int] = None) -> int:
        """A wide sleeve that opens toward the wrist, hangs down and swings behind the hand."""
        el, wr = line[-3], line[-1]
        a = lerp2(el, wr, start)
        dx, dy = wr[0] - el[0], wr[1] - el[1]
        d = math.hypot(dx, dy) or 1.0
        dx, dy = dx / d, dy / d
        nx, ny = dy, -dx  # the side of the sleeve that hangs
        if ny > 0.05 or (abs(ny) <= 0.05 and nx > 0.0):
            nx, ny = -nx, -ny
        level = abs(dx)
        lx, ly = rig.lag.get("hand_f" if far else "hand_n", (0.0, 0.0))
        r0, r1 = self.arm_r[1] + grow, self.arm_r[2] + grow
        end = (wr[0] + dx * 0.6, wr[1] + dy * 0.6)
        top = (end[0] - nx * r1, end[1] - ny * r1)
        hang = drop * level
        low = (end[0] + nx * flare + lx * 0.9, end[1] + ny * flare - hang + ly * 0.7)
        back = lerp2(el, wr, 0.45)
        belly = (back[0] + nx * flare * 0.55 + lx * 0.5, back[1] + ny * flare * 0.55 - hang * 0.62 + ly * 0.4)
        kw = {"on": on} if on is not None else {}
        sid = cv.shape([
            corner(a[0] - nx * r0, a[1] - ny * r0), corner(*top), corner(*low), belly,
            corner(a[0] + nx * r0, a[1] + ny * r0),
        ], self.m(mat), tone, form=1.6, cast=1.8 if tone > 1 else 0.0, **kw)  # type: ignore[arg-type]
        if inner and flare + hang > 5.0:  # a look into the opening
            m = lerp2(top, low, 0.5)
            cv.shape([corner(*top), corner(*low), (m[0] - dx * 1.7, m[1] - dy * 1.7)], self.m(inner), 0, clip=sid)
        if trim:
            cv.stroke([top, low], self.m(trim), tone, width=2.2, clip=sid)
        return sid

    def fur(self, cv: Canvas, line: Line, radii: Sequence[float], mat: str, tone: int = 2, tufts: float = 2.4,
            tip: Optional[str] = None, tip_at: float = 0.6, every: int = 1, **kw: object) -> int:
        """A bushy tail along a simulated line: tufts of fur stand out on both sides."""
        n = len(line)
        left: List[Tuple[float, ...]] = []
        right: List[Tuple[float, ...]] = []
        for i in range(n - 1):
            a, b = line[max(0, i - 1)], line[i + 1]
            tx, ty = b[0] - a[0], b[1] - a[1]
            d = math.hypot(tx, ty) or 1.0
            tx, ty = tx / d, ty / d
            r, x, y = radii[i], line[i][0], line[i][1]
            for side, out in ((1.0, left), (-1.0, right)):
                px, py = x - ty * r * side, y + tx * r * side
                if tufts > 0.0 and 0 < i and (i + (side > 0)) % every == 0:
                    out.append((px + tx * tufts * 1.7 - ty * side * tufts, py + ty * tufts * 1.7 + tx * side * tufts, 1))
                    out.append((px + tx * tufts * 0.6 - ty * side * tufts * -0.15,
                                py + ty * tufts * 0.6 + tx * side * tufts * -0.15, 1))
                else:
                    out.append((px, py))
        end = line[-1]
        sid = cv.shape(left + [(end[0], end[1], 1)] + right[::-1], self.m(mat), tone, form=2.4, **kw)  # type: ignore[arg-type]
        if tip:
            i = max(1, min(n - 2, int(tip_at * (n - 1) + 0.5)))
            a, b = line[i - 1], line[i]
            tx, ty = b[0] - a[0], b[1] - a[1]
            d = math.hypot(tx, ty) or 1.0
            tx, ty = tx / d, ty / d
            r = radii[i] + tufts + 2.0
            zig: List[Tuple[float, ...]] = []
            for j, u in enumerate((-1.0, -0.5, 0.0, 0.5, 1.0)):
                k = 3.4 if j % 2 else -0.6
                zig.append((b[0] - ty * r * u + tx * k, b[1] + tx * r * u + ty * k, 1))
            far = 90.0
            zig += [(b[0] - ty * far + tx * far, b[1] + tx * far + ty * far, 1),
                    (b[0] + ty * far + tx * far, b[1] - tx * far + ty * far, 1)]
            rest = [line[j] for j in range(i, n)]
            big = [r] + [radii[j] + tufts + 1.0 for j in range(i, n - 1)]
            cv.ribbon([(b[0] + tx * 1.0, b[1] + ty * 1.0)] + [(p[0], p[1]) for p in rest[1:]], big, self.m(tip), tone,
                      form=2.4, clip=sid)
            cv.shape(zig[:5] + [(b[0] + tx * 5.0 - ty * r, b[1] + ty * 5.0 + tx * r, 1),
                                (b[0] + tx * 5.0 + ty * r, b[1] + ty * 5.0 - tx * r, 1)][::-1], self.m(tip), tone, clip=sid)
        return sid

    def collar(self, cv: Canvas, rig: Rig, body: Clip, mat: str, depth: float = 9.0, width: float = 2.4,
               spread: float = 3.6, skin: bool = True, tone: int = 2) -> None:
        """The crossed collar of a kimono."""
        top, v = self.torso_len + 0.4, self.torso_len - depth
        x = 0.6 + 1.6 * rig.turn
        if skin:
            cv.poly(rig.trunks([(-spread, top), (x, v + 1.0), (spread + 1.0, top)]), self.m("skin"), 1, clip=body)
        m = self.m(mat)
        cv.stroke(rig.trunks([(spread + 1.4, top), (x + 1.0, v + depth * 0.35), (x - 2.2, v - 1.6)]), m, tone,
                  width=width, clip=body)
        cv.stroke(rig.trunks([(-spread - 0.8, top), (x - 1.6, v + depth * 0.42), (x + 3.0, v - 2.2)]), m, tone,
                  width=width, clip=body)

    # ================================================================== accessory toolkit
    def band(self, cv: Canvas, rig: Rig, v0: float, v1: float, mat: str, clip: Clip, tone: int = 2) -> int:
        """A belt or stripe across the torso between two heights."""
        w = self.sh_w + 5.0
        return cv.poly(rig.trunks([(-w, v0), (w, v0), (w, v1), (-w, v1)]), self.m(mat), tone, clip=clip)

    def cuff(self, cv: Canvas, a: Sequence[float], b: Sequence[float], ra: float, rb: float, mat: str, tone: int = 2,
             **kw: object) -> int:
        """A straight-edged piece around a limb between two points: bands, cuffs, guards."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / d, dx / d
        return cv.poly([(a[0] + nx * ra, a[1] + ny * ra), (b[0] + nx * rb, b[1] + ny * rb),
                        (b[0] - nx * rb, b[1] - ny * rb), (a[0] - nx * ra, a[1] - ny * ra)], self.m(mat), tone, **kw)

    def rod(self, cv: Canvas, at: Point, direction: float, up: float, down: float, mat: str, r: float = 0.9,
            tone: int = 2, **kw: object) -> Tuple[Point, Point]:
        """A straight held shaft. `direction` is measured from straight up, + toward +x.

        Returns (tip, butt)."""
        dx, dy = math.sin(direction), math.cos(direction)
        tip = (at[0] + dx * up, at[1] + dy * up)
        butt = (at[0] - dx * down, at[1] - dy * down)
        cv.stroke([butt, lerp2(butt, tip, 0.5), tip], self.m(mat), tone, width=r * 2.0, **kw)
        return tip, butt

    def bow(self, cv: Canvas, c: Point, size: float, mat: str, rot: float = 0.0, tone: int = 2) -> None:
        f = Frame(c, rot)
        for side in (-1, 1):
            cv.shape(f.pts([(0, 0, 1), (side * size * 0.7, size * 0.62), (side * size * 1.15, size * 0.30),
                            (side * size * 1.10, -size * 0.45), (side * size * 0.6, -size * 0.40)]), self.m(mat), tone,
                     form=0.9)
        cv.dot(c[0], c[1], size * 0.30, self.m(mat), max(0, tone - 1))

    def ears(self, cv: Canvas, rig: Rig, mat: str, inner: str, height: float = 12.0, width: float = 9.0,
             spread: float = 8.6, splay: float = 0.30, twitch: float = 0.0, base: float = 8.8) -> None:
        """Animal ears that perk, twitch and fold back with the head's motion."""
        h = rig.head
        lx, ly = rig.lag.get("head", (0.0, 0.0))
        for side in (1, -1):
            k = rig.far if side > 0 else 1.0
            tw = twitch if side > 0 else -0.4 * twitch
            x = side * spread * k - 0.6 * rig.turn
            apex = (x + side * splay * height + lx * 0.7 + tw * 3.0, base + height + ly * 0.8 - abs(tw) * 2.0)
            w = width * 0.5 * (k * 0.4 + 0.6)
            outline = [corner(x - w, base - 1.0), (x - w * 0.75 + side * splay * height * 0.35, base + height * 0.52),
                       corner(*apex), (x + w * 0.85 + side * splay * height * 0.35, base + height * 0.42),
                       corner(x + w, base - 1.6)]
            ear = cv.shape(h.pts(outline), self.m(mat), 2, form=1.2, cast=1.2, edge=EDGE_INK)
            if cv.scale * h.k >= 0.45:
                cv.shape(h.pts([corner(x - w * 0.45, base - 0.5),
                                corner(x + (apex[0] - x) * 0.80, base + (apex[1] - base) * 0.76),
                                corner(x + w * 0.55, base - 0.8)]), self.m(inner), 2 if side < 0 else 1, clip=ear)


__all__ = [
    "Anchor", "Frame", "Humanoid", "Line", "Rig", "Strand", "bezier", "corner", "lerp2", "limb", "reach", "taper",
]
