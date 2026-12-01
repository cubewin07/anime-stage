"""Tests for clips, springs, blinking, expressions and the humanoid CharacterRig."""

from __future__ import annotations

from pathlib import Path

import numpy as np

import anime_stage
from anime_stage.engine import Material, MaterialTable, PartLibrary
from anime_stage.engine.animation import K, Spring, clip
from anime_stage.engine.character import CharacterRig, RenderState
from anime_stage.engine.face import EXPRESSIONS, blink_state
from anime_stage.engine.humanoid import HUMANOID, HUMANOID_CLIPS, HUMANOID_DEFAULTS, HUMANOID_FLIPPED
from anime_stage.engine.parts import parse_parts

BASE = Path(anime_stage.__file__).parent / "assets" / "parts" / "base_body.parts"

HAIR = """
[legend]
g = hair:1; h = hair:2
[part t.hairf.base pivot=4,2]
gghhhgg
ghhhhhg
g.....g
[part t.hairb.base pivot=5,2]
.ghhhhhhg.
ghhhhhhhhg
ghhhhhhhhg
"""


def _rig() -> CharacterRig:
    lib = PartLibrary()
    lib.add(parse_parts(BASE.read_text(encoding="utf-8")))
    lib.add(parse_parts(HAIR))
    table = MaterialTable.build(
        [Material.from_base(n, c) for n, c in [
            ("hair", (90, 120, 230)), ("iris", (60, 200, 120)), ("top", (240, 240, 250)),
            ("trim", (40, 60, 160)), ("bottom", (40, 50, 120)), ("legwear", (30, 30, 40)),
            ("shoe", (90, 50, 40)), ("sleeve", (240, 240, 250)),
        ]]
    )
    style = {b: [b.split("_")[0]] for b in HUMANOID.names()}
    style.update({"hair_front": ["t.hairf"], "hair_back": ["t.hairb"]})
    return CharacterRig("t", HUMANOID, lib, table, style, HUMANOID_DEFAULTS, HUMANOID_CLIPS,
                        HUMANOID_FLIPPED, sway_bones={"hair_back": 1.0})


def test_clip_sampling_loop_and_progress() -> None:
    c = clip("c", [{}, {"head": K(dy=1)}, {}], fps=10.0)
    assert [c.index(t, 0) for t in (0.0, 0.1, 0.2, 0.3)] == [0, 1, 2, 0]
    once = clip("o", [{}, {}, {}, {}], loop=False)
    assert once.index(99.0, 0.0) == 0 and once.index(0.0, 0.99) == 3


def test_spring_settles_on_target() -> None:
    s = Spring()
    for _ in range(120):
        s.step(2.0, 1 / 30)
    assert abs(s.value - 2.0) < 0.05


def test_blink_is_brief_and_periodic() -> None:
    samples = [blink_state(i / 100.0, 0.3) for i in range(0, 1200)]
    closed = sum(1 for s in samples if s is not None)
    assert 0 < closed < len(samples) * 0.12


def test_every_action_and_expression_renders_outlined() -> None:
    rig = _rig()
    idle = rig.render(RenderState(action="idle", t=0.6))
    assert idle.shape == (64, 64, 4)
    assert idle[-2:, :, 3].any(), "feet must be snapped to the ground row"
    for action in list(HUMANOID_CLIPS) + ["unknown-action"]:
        spr = rig.render(RenderState(action=action, t=0.3, progress=0.5))
        assert spr[..., 3].sum() > 255 * 300, action
    for name in EXPRESSIONS:
        face = rig.render(RenderState(action="idle", t=0.6, expression=name))
        assert face[..., 3].any()
    assert not np.array_equal(
        rig.render(RenderState(action="idle", t=0.6, expression="happy")),
        rig.render(RenderState(action="idle", t=0.6, expression="angry")),
    )


def test_actions_animate_and_differ() -> None:
    rig = _rig()
    idle = rig.render(RenderState(action="idle", t=0.1))
    for action in ("walk", "dance", "dash", "signature"):
        a = rig.render(RenderState(action=action, t=0.0))
        b = rig.render(RenderState(action=action, t=0.26))
        assert not np.array_equal(a, b), f"{action} did not animate"
        assert not np.array_equal(a, idle), f"{action} looks like idle"


def test_sway_mip_and_cache() -> None:
    rig = _rig()
    still = rig.render(RenderState(t=0.1, sway=0))
    swayed = rig.render(RenderState(t=0.1, sway=2))
    assert not np.array_equal(still, swayed)
    small = rig.render(RenderState(t=0.1), mip=1)
    assert small.shape == (32, 32, 4) and small[..., 3].any()
    hits = rig.cache.hits
    rig.render(RenderState(t=0.1, sway=0))
    assert rig.cache.hits == hits + 1
