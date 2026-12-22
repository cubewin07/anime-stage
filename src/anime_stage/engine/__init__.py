"""Procedural pixel-art character engine.

Characters are drawn from smooth signed-distance shapes posed by a skeleton, cel-shaded
against the scene light, and rasterised natively at whatever sprite size is requested.
"""

from anime_stage.engine.cache import LRUCache
from anime_stage.engine.cel import resolve
from anime_stage.engine.character import SPRITE, Character, RenderState
from anime_stage.engine.figure import Frame, Humanoid, Rig
from anime_stage.engine.motion import BASE_MOTIONS, Motion
from anime_stage.engine.palette import Light, Material, MaterialTable, NEUTRAL_LIGHT, build_ramp
from anime_stage.engine.pose import REST, Pose, keyed, mix
from anime_stage.engine.raster import Canvas

__all__ = [
    "BASE_MOTIONS",
    "Canvas",
    "Character",
    "Frame",
    "Humanoid",
    "LRUCache",
    "Light",
    "Material",
    "MaterialTable",
    "Motion",
    "NEUTRAL_LIGHT",
    "Pose",
    "REST",
    "RenderState",
    "Rig",
    "SPRITE",
    "build_ramp",
    "keyed",
    "mix",
    "resolve",
]
