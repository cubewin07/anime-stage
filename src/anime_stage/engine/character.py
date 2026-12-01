"""CharacterRig: binds skeleton + parts + materials + clips and renders cached sprite frames."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from anime_stage.engine.animation import Clip, Key, merge_frames
from anime_stage.engine.cache import LRUCache
from anime_stage.engine.downsample import half_scale
from anime_stage.engine.face import Expression, blink_state, expression
from anime_stage.engine.finish import finish
from anime_stage.engine.palette import EMPTY, NEUTRAL_LIGHT, Light, MaterialTable
from anime_stage.engine.parts import PartLibrary
from anime_stage.engine.rig import DEFAULT, BonePose, IndexedCanvas, Pose, Skeleton, compose

SPRITE = 64
GROUND_ROW = SPRITE - 2  # leave a row for the outline under the feet

_FACE_BONES = ("eyes", "mouth", "cheek", "fx")


@dataclass
class RenderState:
    """Everything that determines a sprite frame (and nothing that doesn't)."""

    action: str = "idle"
    t: float = 0.0
    progress: float = 0.0
    expression: Optional[str] = None  # overrides the clip's default face
    sway: int = 0  # secondary-motion sway in px (-2..2)
    bounce: int = 0
    special: float = 0.0
    blink_seed: float = 0.0
    alpha: float = 1.0


@dataclass
class CharacterRig:
    char_id: str
    skeleton: Skeleton
    library: PartLibrary
    table: MaterialTable
    style: Mapping[str, Sequence[str]]  # bone -> part-name prefixes, most specific first
    defaults: Mapping[str, str]
    clips: Mapping[str, Clip]
    flipped: Sequence[str] = ()
    sway_bones: Mapping[str, float] = field(default_factory=dict)  # bone -> sway gain
    action_alias: Mapping[str, str] = field(default_factory=dict)
    ground_snap: bool = True
    default_expression: str = "neutral"
    z_overrides: Mapping[str, int] = field(default_factory=dict)
    cache: LRUCache = field(default_factory=lambda: LRUCache(maxsize=768))

    # ------------------------------------------------------------ resolution
    def resolve(self, bone: str, variant: Optional[str]) -> Optional[str]:
        prefixes = self.style.get(bone, ())
        candidates: List[str] = []
        if variant:
            candidates += [f"{p}.{variant}" for p in prefixes]
        default = self.defaults.get(bone)
        if default and default != variant:
            candidates += [f"{p}.{default}" for p in prefixes]
        for name in candidates:
            if self.library.has(name):
                return name
        return None

    def clip_for(self, action: str) -> Clip:
        name = self.action_alias.get(action, action)
        return self.clips.get(name) or self.clips["idle"]

    def face_for(self, state: RenderState, clip: Clip) -> Expression:
        name = state.expression or clip.expression or self.default_expression
        return expression(name)

    # ------------------------------------------------------------ posing
    def pose(self, state: RenderState) -> Pose:
        clip = self.clip_for(state.action)
        frame = dict(clip.frame(state.t, state.progress))
        face = self.face_for(state, clip)

        eyes = face.eyes
        if face.blinks:
            b = blink_state(state.t, state.blink_seed)
            if b is not None:
                eyes = b if eyes in ("open", "focused", "wide", "star") else "closed"
        face_keys: Dict[str, Key] = {
            "eyes": Key(v=eyes),
            "mouth": Key(v=face.mouth),
            "cheek": Key(v=face.cheek) if face.cheek else Key(hide=True),
            "fx": Key(v=face.fx) if face.fx else Key(hide=True),
        }
        sway_keys: Dict[str, Key] = {}
        for bone, gain in self.sway_bones.items():
            amt = int(round(state.sway * gain))
            if amt:
                variant = "swayl" if amt < 0 else "swayr"
                sway_keys[bone] = Key(dx=amt, v=variant if abs(amt) >= 2 else None)
            if state.bounce:
                prev = sway_keys.get(bone, Key())
                sway_keys[bone] = Key(dx=prev.dx, dy=state.bounce, v=prev.v)
        merged = merge_frames(face_keys, sway_keys, frame)

        bones: Dict[str, BonePose] = {}
        root = (0, 0)
        for b in self.skeleton.bones:
            key = merged.get(b.name)
            if b.name == "root":
                if key is not None:
                    root = (key.dx, key.dy)
                continue
            if b.part is None and key is None:
                continue
            variant = key.v if key is not None else None
            hidden = key is not None and key.hide
            part_name = None if (b.part is None or hidden) else self.resolve(b.name, variant)
            base_flip = b.name in self.flipped
            flip = base_flip if key is None or key.flip is None else (key.flip ^ base_flip)
            bones[b.name] = BonePose(
                dx=key.dx if key else 0,
                dy=key.dy if key else 0,
                part=None if (hidden or part_name is None) else part_name,
                flip=flip,
                z=key.z if (key is not None and key.z is not None) else self.z_overrides.get(b.name),
            )
        return Pose(bones=bones, root=root)

    # ------------------------------------------------------------ rendering
    def compose_indexed(self, state: RenderState) -> Tuple[IndexedCanvas, Dict[str, Tuple[int, int]]]:
        pose = self.pose(state)
        composed = compose(self.skeleton, self.library, self.table, Pose(bones=pose.bones), size=(SPRITE, SPRITE))
        canvas = composed.canvas
        dy_total = pose.root[1]
        dx_total = pose.root[0]
        if self.ground_snap:
            rows = np.nonzero(np.any(canvas.mat != EMPTY, axis=1))[0]
            if rows.size:
                dy_total += GROUND_ROW - int(rows[-1])
        if dx_total or dy_total:
            canvas = _shift_canvas(canvas, dx_total, dy_total)
        points = {k: (x + dx_total, y + dy_total) for k, (x, y) in composed.points.items()}
        return canvas, points

    def render(self, state: RenderState, light: Light = NEUTRAL_LIGHT, mip: int = 0) -> np.ndarray:
        """Finished RGBA frame (64x64 at mip 0, 32x32 at mip 1). Cached by pose."""
        pose = self.pose(state)
        key = (pose.key(), light.cache_key(), mip)

        def build() -> np.ndarray:
            canvas, _ = self.compose_indexed(state)
            if mip >= 1:
                canvas = half_scale(canvas, self.table)
            return finish(canvas, self.table, light)

        return self.cache.get_or_build(key, build)

    def anchor_points(self, state: RenderState) -> Dict[str, Tuple[int, int]]:
        _, pts = self.compose_indexed(state)
        return pts


def _shift_canvas(c: IndexedCanvas, dx: int, dy: int) -> IndexedCanvas:
    h, w = c.shape
    out = IndexedCanvas.blank(h, w)
    ys0, yd0 = max(0, -dy), max(0, dy)
    xs0, xd0 = max(0, -dx), max(0, dx)
    hh, ww = h - abs(dy), w - abs(dx)
    if hh <= 0 or ww <= 0:
        return out
    for name in ("mat", "shade", "aux"):
        getattr(out, name)[yd0 : yd0 + hh, xd0 : xd0 + ww] = getattr(c, name)[ys0 : ys0 + hh, xs0 : xs0 + ww]
    return out
