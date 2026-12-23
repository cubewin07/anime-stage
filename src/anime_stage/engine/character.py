"""Character: binds a figure, its materials and its motions, and renders cached sprite frames."""

from __future__ import annotations

import itertools
import time
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Tuple

import numpy as np

from anime_stage.engine import motion as mo
from anime_stage.engine.cache import LRUCache
from anime_stage.engine.cel import resolve
from anime_stage.engine.face import blink_state, expression
from anime_stage.engine.palette import NEUTRAL_LIGHT, Light, MaterialTable
from anime_stage.engine.pose import Pose
from anime_stage.engine.raster import Canvas

SPRITE = 64  # reference sprite height; any height renders natively
BODY_FRACTION = 0.80  # a 100-unit figure fills this much of the sprite height
DESIGN_HEIGHT = 100.0


@dataclass
class RenderState:
    """Everything that determines a sprite frame (and nothing that doesn't)."""

    action: str = "idle"
    t: float = 0.0
    pose_t: Optional[float] = None  # time of looping motions if it differs from t (blinks use t)
    progress: float = 0.0
    expression: Optional[str] = None  # overrides the motion's default face
    sway: int = 0  # secondary-motion sway (-2..2), e.g. from horizontal velocity
    blink_seed: float = 0.0
    air: Optional[float] = None  # vertical velocity -1..1 while off the ground, else None
    landed: bool = False  # touched down again during a jump action
    squash: Tuple[float, float] = (1.0, 1.0)


# Finished frames for every character share one pool, so a solo performer on a large pane
# and a full cast on a small one get the same memory ceiling.
FRAME_CACHE: LRUCache = LRUCache(maxsize=16384, max_bytes=96 * 1024 * 1024)
_UIDS = itertools.count(1)


class DrawBudget:
    """Caps how long one tick of the live app spends drawing frames it has never drawn before.

    When a whole cast strikes new poses at once, the characters that no longer fit in the
    tick keep their previous frame for a moment, which nobody notices, instead of stalling
    everything on screen, which everybody does. Off unless `begin_tick` is called.
    """

    MAX_HOLD = 3  # ticks in a row a character may keep an outdated frame

    def __init__(self) -> None:
        self._left: Optional[float] = None

    def begin_tick(self, seconds: Optional[float]) -> None:
        """Allow `seconds` of new drawing until the next call; None removes the cap."""
        self._left = seconds

    def spent(self) -> bool:
        return self._left is not None and self._left <= 0.0

    def charge(self, seconds: float) -> None:
        if self._left is not None:
            self._left -= seconds


DRAW_BUDGET = DrawBudget()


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


def _q(v: float, step: float) -> float:
    return round(v / step) * step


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
        self._last: Optional[Tuple[int, _Packed]] = None  # (size, frame) shown most recently
        self._held = 0

    # ------------------------------------------------------------ posing
    def motion_for(self, action: str) -> mo.Motion:
        return self.motions.get(action) or self.motions["idle"]

    def pose(self, state: RenderState) -> Tuple[Tuple, Pose, str, Optional[str]]:
        """(cache key, pose, expression name, blink state) for a render state."""
        motion = self.motion_for(state.action)
        if state.action == "jump" and state.air is not None:
            air = max(-1.0, min(1.0, _q(state.air, 0.25)))
            pose, mkey = mo.airborne(air), ("air", air)
        elif state.action == "jump" and state.landed:
            step = min(7, int(max(0.0, min(0.999, state.progress)) * 8))
            pose, mkey = mo.landed(step / 7.0), ("land", step)
        else:
            pose_t = state.t if state.pose_t is None else state.pose_t
            idx, pose = motion.sample(pose_t, state.progress)
            mkey = (state.action if state.action in self.motions else "idle", idx)
        sway = max(-2, min(2, int(state.sway)))
        if sway:
            pose = pose.but(sway=pose.sway + 1.7 * sway)
        expr = state.expression or pose.expression or motion.expression or self.figure.default_expression
        blink = blink_state(state.t, state.blink_seed) if expression(expr).blinks else None
        # Squash is snapped around 1.0 so the resting figure is never distorted.
        sq = tuple(round(1.0 + _q(max(0.6, min(1.4, v)) - 1.0, 0.06), 2) for v in state.squash[:2])
        return (mkey, sway, expr, blink, sq), pose, expr, blink

    # ------------------------------------------------------------ rendering
    def canvas_size(self, size: int) -> Tuple[int, int]:
        w = int(round(size * getattr(self.figure, "aspect", 1.25) / 2.0)) * 2
        return int(size), max(2, w)

    def paint(self, state: RenderState, light: Light = NEUTRAL_LIGHT, size: int = SPRITE) -> Canvas:
        """Pose the figure and paint it onto a fresh indexed canvas (uncached)."""
        key, pose, expr, blink = self.pose(state)
        h, w = self.canvas_size(size)
        scale = size * BODY_FRACTION / DESIGN_HEIGHT * getattr(self.figure, "scale", 1.0)
        sqx, sqy = key[4]
        squash = (sqx * (1.0 - 0.05 * pose.squash), sqy * (1.0 + 0.07 * pose.squash))
        cv = Canvas(h, w, scale, (w / 2.0, h - 1.0), light_dir=light.direction, squash=squash)
        rig = self.figure.solve(pose, expression(expr), blink)
        self.figure.draw(cv, rig)
        return cv

    def render(self, state: RenderState, light: Light = NEUTRAL_LIGHT, size: int = SPRITE) -> np.ndarray:
        """Finished RGBA sprite `size` pixels tall, drawn natively at that size. Cached by pose."""
        size = max(8, int(size))
        key = (self._uid, self.pose(state)[0], light.cache_key(), size)

        last = self._last
        if (
            DRAW_BUDGET.spent()
            and last is not None
            and last[0] == size
            and self._held < DrawBudget.MAX_HOLD
            and key not in self.cache
        ):
            self._held += 1
            return last[1].unpack()

        def build() -> _Packed:
            t0 = time.perf_counter()
            packed = _Packed(resolve(self.paint(state, light, size), self.table, light))
            DRAW_BUDGET.charge(time.perf_counter() - t0)
            return packed

        packed = self.cache.get_or_build(key, build)
        self._last, self._held = (size, packed), 0
        return packed.unpack()
