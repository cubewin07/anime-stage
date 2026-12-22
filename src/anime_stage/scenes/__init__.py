"""Layered, cached, lit pixel-art backdrop engine.

Layer stack (back to front)::

    sky gradient -> far parallax -> mid -> ground plane     (static, cached)
    stars / clouds / glows / ripples                        (animate_bg, per frame)
    -- characters are composited here by ``layouts`` --
    static foreground framing + weather                     (animate_fg, per frame)

Public API (unchanged for ``layouts``, ``picker``, ``app`` and ``cli``):

* ``render_scene(scene_id, height, width, t) -> (H, W, 3) uint8`` draws every
  layer, including the foreground.
* ``render_backdrop`` + ``draw_foreground`` split the stack around the
  characters for callers that want weather in front of sprites.
* ``SCENES`` / ``SCENE_ORDER`` / ``SceneMeta`` (now with ``key_light``,
  ``light_dir`` and ``ambient`` lighting metadata).
"""

from __future__ import annotations

from typing import Dict, List

import numpy as np

from anime_stage.scenes import alley, bamboo, beach, cyber, festival, rooftop, sakura, shrine
from anime_stage.scenes.base import (
    RGB,
    SceneDef,
    SceneMeta,
    cache_len,
    clear_cache,
    get_static,
)

_DEFS: Dict[str, SceneDef] = {
    m.SCENE.id: m.SCENE for m in (sakura, cyber, rooftop, beach, shrine, festival, bamboo, alley)
}

SCENE_ORDER: List[str] = ["sakura", "cyber", "rooftop", "beach", "shrine", "festival", "bamboo", "alley"]


def _scene_def(scene_id: str) -> SceneDef:
    return _DEFS.get(scene_id, _DEFS["sakura"])


def render_backdrop(scene_id: str, height: int, width: int, t: float) -> np.ndarray:
    """Everything behind the characters (static layers + background animation)."""
    sd = _scene_def(scene_id)
    h, w = max(1, int(height)), max(1, int(width))
    st = get_static(sd, h, w)
    canvas = st.base.copy()
    sd.animate_bg(canvas, st, float(t))
    return canvas


def draw_foreground(scene_id: str, canvas: np.ndarray, t: float) -> np.ndarray:
    """Composite the scene's foreground framing + weather onto ``canvas`` in place."""
    sd = _scene_def(scene_id)
    h, w = canvas.shape[0], canvas.shape[1]
    if sd.animate_fg is not None:
        sd.animate_fg(canvas, get_static(sd, h, w), float(t))
    return canvas


def render_scene(scene_id: str, height: int, width: int, t: float) -> np.ndarray:
    """Render the named full-bleed animated pixel backdrop to an (H, W, 3) uint8 canvas."""
    canvas = render_backdrop(scene_id, height, width, t)
    return draw_foreground(scene_id, canvas, t)


def _make_render_fn(scene_id: str):
    def _render(h: int, w: int, t: float) -> np.ndarray:
        return render_scene(scene_id, h, w, t)

    return _render


SCENES: Dict[str, SceneMeta] = {
    sid: SceneMeta(
        id=sd.id,
        name=sd.name,
        description=sd.description,
        ground_ratio=sd.ground_ratio,
        render_fn=_make_render_fn(sid),
        key_light=sd.key_light,
        light_dir=sd.light_dir,
        ambient=sd.ambient,
    )
    for sid, sd in ((sid, _DEFS[sid]) for sid in SCENE_ORDER)
}

__all__ = [
    "RGB",
    "SCENES",
    "SCENE_ORDER",
    "SceneMeta",
    "cache_len",
    "clear_cache",
    "draw_foreground",
    "render_backdrop",
    "render_scene",
]
