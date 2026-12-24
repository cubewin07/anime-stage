"""Procedural pixel-art character engine.

Characters are drawn from smooth outlines posed by a skeleton, with simulated hair and cloth,
cel-shaded against the scene light, and rasterised natively at whatever size is requested.
"""

from anime_stage.engine.cache import LRUCache
from anime_stage.engine.cel import resolve
from anime_stage.engine.character import SPRITE, Character, RenderState
from anime_stage.engine.figure import Frame, Humanoid, Rig
from anime_stage.engine.motion import BASE_MOTIONS, Gait, Motion, repertoire
from anime_stage.engine.palette import NEUTRAL_LIGHT, Light, Material, MaterialTable, build_ramp
from anime_stage.engine.performer import Cue, Performer
from anime_stage.engine.physics import Lag, Soft, Spring, Strand
from anime_stage.engine.pose import REST, Pose, keyed, mix
from anime_stage.engine.raster import Canvas

__all__ = [
    "BASE_MOTIONS",
    "Canvas",
    "Character",
    "Cue",
    "Frame",
    "Gait",
    "Humanoid",
    "LRUCache",
    "Lag",
    "Light",
    "Material",
    "MaterialTable",
    "Motion",
    "NEUTRAL_LIGHT",
    "Performer",
    "Pose",
    "REST",
    "RenderState",
    "Rig",
    "SPRITE",
    "Soft",
    "Spring",
    "Strand",
    "build_ramp",
    "keyed",
    "mix",
    "repertoire",
    "resolve",
]
