"""Character: binds a figure, its materials and its motions, and renders sprite frames.

Two ways lead to a frame:

* **Settled.** While a looping motion simply repeats, so do hair and cloth. Such loops are
  simulated once, and their frames are drawn once and then come from a cache.
* **Live.** While anything changes (starting, stopping, turning, jumping, landing) a
  :class:`~anime_stage.engine.performer.Performer` simulates and draws every frame.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Mapping, Optional, Tuple

import numpy as np

from anime_stage.engine import motion as mo
from anime_stage.engine.cache import LRUCache
from anime_stage.engine.cel import resolve
from anime_stage.engine.face import blink_state, expression
from anime_stage.engine.palette import NEUTRAL_LIGHT, Light, MaterialTable
from anime_stage.engine.physics import Lag, Soft, interpolate
from anime_stage.engine.pose import Pose
from anime_stage.engine.raster import Canvas

SPRITE = 64  # reference sprite height; any height renders natively
BODY_FRACTION = 0.80  # a 100-unit figure fills this much of the sprite height
DESIGN_HEIGHT = 100.0
BREEZE = 16.0  # how much the air on stage stirs hair and cloth
SEAM = 8  # steps over which the end of a loop fades into its start
WARM_UP = 2.2  # seconds until soft parts have forgotten how they started
LAG_NAMES = ("head", "body", "hand_n", "hand_f")


@dataclass
class RenderState:
    """Everything that determines a sprite frame (and nothing that doesn't)."""

    action: str = "idle"
    t: float = 0.0
    progress: float = 0.0
    expression: Optional[str] = None  # overrides the motion's default face
    blink_seed: float = 0.0
    air: Optional[float] = None  # vertical velocity -1..1 while off the ground, else None
    landed: bool = False  # touched down again during a jump action
    squash: Tuple[float, float] = (1.0, 1.0)
    talk: bool = False  # lips move


@dataclass
class Moment:
    """A body with its soft parts at one instant: all that is needed to draw it."""

    pose: Pose
    soft: np.ndarray
    lag: Dict[str, Tuple[float, float]]


@dataclass
class Loop:
    """One motion with its simulated follow-through, frame by frame."""

    poses: List[Pose]
    soft: List[np.ndarray]
    lag: List[Dict[str, Tuple[float, float]]]

    def moment(self, i: int) -> Moment:
        return Moment(self.poses[i], self.soft[i], self.lag[i])

    def soft_at(self, phase: float) -> np.ndarray:
        return interpolate(self.soft, phase)

    def lag_at(self, phase: float) -> Dict[str, Tuple[float, float]]:
        n = len(self.lag)
        f = (phase % 1.0) * n
        i, k = int(f) % n, f - int(f)
        a, b = self.lag[i], self.lag[(i + 1) % n]
        return {m: (a[m][0] + (b[m][0] - a[m][0]) * k, a[m][1] + (b[m][1] - a[m][1]) * k) for m in a}


# Finished frames for every character share one pool, so a solo performer on a large pane
# and a full cast on a small one get the same memory ceiling.
FRAME_CACHE: LRUCache = LRUCache(maxsize=16384, max_bytes=96 * 1024 * 1024)
_UIDS = itertools.count(1)


class _Packed:
    """A finished frame stored as just its non-transparent window.

    A figure fills well under half of its canvas, so cropping more than doubles how many
    frames fit in the pool; `unpack` pastes the window back into a full-size sprite.
    """

    __slots__ = ("shape", "top", "left", "crop", "nbytes")

    def __init__(self, frame: np.ndarray) -> None:
        self.shape = frame.shape
        alpha = frame[:, :, 3] != 0
        rows = np.flatnonzero(alpha.any(axis=1))
        if rows.size == 0:
            self.top = self.left = 0
            self.crop = frame[:0, :0].copy()
        else:
            cols = np.flatnonzero(alpha.any(axis=0))
            self.top, self.left = int(rows[0]), int(cols[0])
            self.crop = frame[self.top : int(rows[-1]) + 1, self.left : int(cols[-1]) + 1].copy()
        self.nbytes = self.crop.nbytes

    def unpack(self) -> np.ndarray:
        out = np.zeros(self.shape, dtype=np.uint8)
        ch, cw = self.crop.shape[:2]
        out[self.top : self.top + ch, self.left : self.left + cw] = self.crop
        return out


class Character:
    """A drawable, animatable character."""

    def __init__(
        self,
        char_id: str,
        figure: Any,
        table: MaterialTable,
        motions: Optional[Mapping[str, mo.Motion]] = None,
        cache: Optional[LRUCache] = None,
    ) -> None:
        self.char_id = char_id
        self.figure = figure
        self.table = table
        self.motions: Dict[str, mo.Motion] = {**mo.BASE_MOTIONS, **(motions or {})}
        self.cache: LRUCache = FRAME_CACHE if cache is None else cache
        self._uid = next(_UIDS)
        self._loops: Dict[str, Loop] = {}
        self._building: Dict[str, Iterator[Optional[Loop]]] = {}
        self._soft = Soft(figure.strands)

    # ------------------------------------------------------------ posing
    def motion_for(self, action: str) -> mo.Motion:
        return self.motions.get(action) or self.motions["idle"]

    @staticmethod
    def jump_phase(state: RenderState, exact: bool = False) -> Optional[float]:
        """Where in the jump motion a physics state belongs."""
        if state.air is not None:
            air = max(-1.0, min(1.0, state.air if exact else round(state.air * 8.0) / 8.0))
            return 0.44 - 0.20 * air if air >= 0.0 else 0.44 - 0.18 * air
        if state.landed:
            return 0.70 + 0.30 * max(0.0, min(1.0, state.progress))
        return None

    def loop(self, action: str) -> Loop:
        """The motion with everything soft simulated along. Built when first needed."""
        name = action if action in self.motions else "idle"
        while name not in self._loops:
            self.prepare(name, 1000)
        return self._loops[name]

    def ready(self, name: str) -> bool:
        return name in self._loops

    def still(self, action: str = "idle") -> Moment:
        """The first pose of a motion with everything soft hanging at rest: needs no simulation."""
        pose = self.motion_for(action).fn(0.0)
        rig = self.figure.solve(pose)
        soft = self._soft.rest(self._soft.anchors(self.figure.anchors(rig)))
        return Moment(pose, soft, {n: (0.0, 0.0) for n in LAG_NAMES})

    def prepare(self, name: str, steps: int = 6) -> bool:
        """Build a part of a loop ahead of time, so that no single frame has to wait for all of it."""
        if name in self._loops:
            return True
        work = self._building.get(name)
        if work is None:
            work = self._building[name] = self._build(name)
        for _ in range(steps):
            loop = next(work)
            if loop is not None:
                self._loops[name] = loop
                del self._building[name]
                return True
        return False

    def _build(self, name: str) -> Iterator[Optional[Loop]]:
        """Simulate a motion step by step; the last thing it yields is the finished loop."""
        m, fig = self.motions[name], self.figure
        soft, lag = Soft(fig.strands), Lag(LAG_NAMES)
        dt = m.period / m.steps
        velocity = (m.speed, 0.0)
        frames = Loop([], [], [])
        poses, anchors, places = [], [], []
        for i in range(m.steps):
            pose = m.fn(m.phase(i))
            rig = fig.solve(pose)
            poses.append(pose)
            anchors.append(soft.anchors(fig.anchors(rig)))
            places.append(lag.places(fig.lag_points(rig)))
            if i % 4 == 3:
                yield None
        # Loops start early enough that their first frame follows from the last one.
        warm = int(math.ceil(WARM_UP / dt)) if m.loop else 0
        # Wild motions never repeat exactly, so a loop runs on past its end and fades into its start.
        fade = min(SEAM, m.steps // 2) if m.loop else 0
        for step in range(-warm, m.steps + fade):
            i = step % m.steps
            soft.advance(anchors[i], dt, velocity, BREEZE)
            lag.advance(places[i], dt, velocity)
            if step >= m.steps:
                old = (step - m.steps) / fade
                frames.soft[i] = soft.x + (frames.soft[i] - soft.x) * old
                frames.lag[i] = {
                    n: (x + (frames.lag[i][n][0] - x) * old, y + (frames.lag[i][n][1] - y) * old)
                    for n, (x, y) in lag.offsets().items()
                }
            elif step >= 0:
                frames.poses.append(poses[i])
                frames.soft.append(soft.x.copy())
                frames.lag.append(lag.offsets())
            yield None
        yield frames

    def face_of(self, state: RenderState, pose_expression: Optional[str], motion: mo.Motion) -> Tuple[str, Optional[str], bool]:
        """(expression, blink state, lips open)"""
        expr = state.expression or pose_expression or motion.expression or self.figure.default_expression
        blink = blink_state(state.t, state.blink_seed) if expression(expr).blinks else None
        return expr, blink, state.talk and math.sin(state.t * 19.0) + 0.6 * math.sin(state.t * 7.3) > 0.1

    # ------------------------------------------------------------ rendering
    def canvas_size(self, size: int) -> Tuple[int, int]:
        w = int(round(size * self.figure.aspect / 2.0)) * 2
        return int(size), max(2, w)

    def unit(self, size: int) -> float:
        """Pixels per unit of the figure in a sprite `size` pixels tall."""
        fig = self.figure
        scale = size * BODY_FRACTION / DESIGN_HEIGHT * fig.scale
        # Where the head grows, the whole figure gives way, so ears and hats stay in the picture.
        return scale * DESIGN_HEIGHT / (DESIGN_HEIGHT + (fig.growth(scale) - 1.0) * fig.headroom)

    def draw(self, moment: Moment, expr: str, blink: Optional[str], talk: bool, squash: Tuple[float, float],
             light: Light, size: int) -> Canvas:
        """Pose the figure and record it on a fresh canvas."""
        h, w = self.canvas_size(size)
        fig, pose = self.figure, moment.pose
        scale = self.unit(size)
        stretch = (squash[0] * (1.0 - 0.04 * pose.squash), squash[1] * (1.0 + 0.05 * pose.squash))
        cv = Canvas(h, w, scale, (w / 2.0, h - 1.0), light_dir=light.direction, squash=stretch)
        rig = fig.solve(pose, expression(expr), blink)
        rig.soft = self._soft.split(moment.soft)
        rig.lag = moment.lag
        rig.talk = talk
        fig.fit(rig, fig.growth(size * BODY_FRACTION / DESIGN_HEIGHT * fig.scale))
        fig.draw(cv, rig)
        return cv

    def _step_of(self, state: RenderState) -> Tuple[str, int]:
        """The motion a state shows and the prepared step it falls on."""
        name = state.action if state.action in self.motions else "idle"
        at = self.jump_phase(state) if name == "jump" else None
        return name, self.motions[name].index(state.t, state.progress if at is None else at)

    @staticmethod
    def _snapped(squash: Tuple[float, float]) -> Tuple[float, float]:
        """Squash in steps around 1.0, so that frames repeat and a resting figure is never distorted."""
        x, y = (round(1.0 + round((max(0.6, min(1.4, v)) - 1.0) / 0.05) * 0.05, 2) for v in squash)
        return x, y

    def paint(self, state: RenderState, light: Light = NEUTRAL_LIGHT, size: int = SPRITE) -> Canvas:
        """The recorded canvas of a frame, before shading (uncached)."""
        name, i = self._step_of(state)
        moment = self.loop(name).moment(i)
        expr, blink, talk = self.face_of(state, moment.pose.expression, self.motions[name])
        return self.draw(moment, expr, blink, talk, self._snapped(state.squash), light, size)

    def render(self, state: RenderState, light: Light = NEUTRAL_LIGHT, size: int = SPRITE) -> np.ndarray:
        """Finished RGBA sprite `size` pixels tall, drawn natively at that size. Cached by pose."""
        return self.render_step(*self._step_of(state), state, light, size)

    def render_step(self, name: str, i: int, state: RenderState, light: Light = NEUTRAL_LIGHT,
                    size: int = SPRITE) -> np.ndarray:
        """Step `i` of a motion with the face and squash of `state`."""
        size = max(8, int(size))
        moment = self.loop(name).moment(i)
        expr, blink, talk = self.face_of(state, moment.pose.expression, self.motions[name])
        squash = self._snapped(state.squash)

        def build() -> _Packed:
            return _Packed(resolve(self.draw(moment, expr, blink, talk, squash, light, size), self.table, light))

        key = (self._uid, name, i, expr, blink, talk, squash, light.cache_key(), size)
        return self.cache.get_or_build(key, build).unpack()
