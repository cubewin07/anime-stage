"""Character: binds a figure, its materials and its motions, and renders cached sprite frames."""

from __future__ import annotations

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
    progress: float = 0.0
    expression: Optional[str] = None  # overrides the motion's default face
    sway: int = 0  # secondary-motion sway (-2..2), e.g. from horizontal velocity
    blink_seed: float = 0.0
    air: Optional[float] = None  # vertical velocity -1..1 while off the ground, else None
    landed: bool = False  # touched down again during a jump action
    squash: Tuple[float, float] = (1.0, 1.0)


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
        cache_size: int = 640,
    ) -> None:
        self.char_id = char_id
        self.figure = figure
        self.table = table
        self.motions: Dict[str, mo.Motion] = {**mo.BASE_MOTIONS, **(motions or {})}
        self.cache: LRUCache = LRUCache(maxsize=cache_size)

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
            idx, pose = motion.sample(state.t, state.progress)
            mkey = (state.action if state.action in self.motions else "idle", idx)
        sway = max(-2, min(2, int(state.sway)))
        if sway:
            pose = pose.but(sway=pose.sway + 1.7 * sway)
        expr = state.expression or pose.expression or motion.expression or self.figure.default_expression
        blink = blink_state(state.t, state.blink_seed) if expression(expr).blinks else None
        sq = (_q(max(0.6, min(1.4, state.squash[0])), 0.04), _q(max(0.6, min(1.4, state.squash[1])), 0.04))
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
        key = (self.pose(state)[0], light.cache_key(), size)

        def build() -> np.ndarray:
            return resolve(self.paint(state, light, size), self.table, light)

        return self.cache.get_or_build(key, build)
