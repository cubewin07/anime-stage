"""Tests for the procedural figure core: rasteriser, cel shading, poses, motions and the skeleton."""

from __future__ import annotations

import numpy as np
import pytest

from anime_stage.engine import motion as mo
from anime_stage.engine.cel import resolve, separation_lines
from anime_stage.engine.character import Character, RenderState
from anime_stage.engine.figure import Humanoid, reach
from anime_stage.engine.palette import Light, Material, MaterialTable
from anime_stage.engine.pose import REST, keyed, mix, offset, values
from anime_stage.engine.raster import EDGE_INK, Canvas, bezier, corner

M = Material.from_base


def _table() -> MaterialTable:
    return MaterialTable.build(
        [M("hair", (255, 168, 206)), M("iris", (255, 176, 48)), M("top", (240, 240, 250)),
         M("sleeve", (240, 240, 250)), M("bottom", (212, 34, 66)), M("legwear", (250, 246, 255)),
         M("shoe", (120, 60, 50))]
    )


def _canvas(size: int = 64, light_dir: int = 1) -> Canvas:
    return Canvas(size, size, size * 0.8 / 100.0, (size / 2, size - 2), light_dir=light_dir)


# ---------------------------------------------------------------- rasteriser
def test_outlines_are_filled_exactly_and_smoothly() -> None:
    table = _table()
    top = table.id_of("top")
    cv = Canvas(40, 40, 1.0, (20.0, 40.0))
    cv.poly([(-10, 10), (10, 10), (10, 30), (-10, 30)], top)
    assert int(cv.filled().sum()) == 20 * 20
    round_ = Canvas(100, 100, 1.0, (50.0, 100.0))
    round_.ellipse(0, 50, 30, 30, top)
    assert abs(int(round_.filled().sum()) / (np.pi * 900) - 1.0) < 0.02  # eight points make a true circle
    # Sharp corners stay sharp, plain points are rounded.
    sharp, soft = Canvas(60, 60, 1.0, (30.0, 60.0)), Canvas(60, 60, 1.0, (30.0, 60.0))
    tri = [(-20.0, 10.0), (20.0, 10.0), (0.0, 50.0)]
    sharp.shape([corner(*p) for p in tri], top)
    soft.shape(tri, top)
    assert abs(int(sharp.filled().sum()) - 800) < 30 and int(soft.filled().sum()) > 900
    assert len(bezier((0, 0), (5, 5), (10, 0), 4)) == 5


def test_canvas_is_resolution_independent() -> None:
    top = _table().id_of("top")
    areas = []
    for size in (32, 64, 128):
        cv = _canvas(size)
        cv.ellipse(0, 50, 20, 30, top, 2)
        areas.append(cv.filled().sum() / float(size * size))
    assert max(areas) - min(areas) < 0.02  # the same shape covers the same fraction at any size
    cv = _canvas(24)
    cv.stroke([(-20, 40), (20, 60)], top, 2, width=0.0)
    cols = np.nonzero(cv.filled().any(axis=0))[0]
    assert cols.size >= 8 and np.all(np.diff(cols) == 1)  # hairlines never break up


def test_patterns_stay_inside_their_surface() -> None:
    table = _table()
    top, bottom = table.id_of("top"), table.id_of("bottom")
    cv = _canvas(96)
    body = cv.ellipse(0, 50, 30, 30, top, 2)
    before = cv.filled().copy()
    cv.ellipse(0, 50, 60, 5, bottom, 2, clip=body)
    assert np.array_equal(cv.filled(), before)
    r = cv.raster()
    assert (cv.materials() == bottom).any()
    assert set(np.unique(r.layer[r.ids[r.ids != 0]])) == {1}  # part of the same surface: no line between them


def test_shapes_off_the_canvas_are_harmless() -> None:
    table = _table()
    cv = _canvas(32)
    assert resolve(cv, table).shape == (32, 32, 4) and not resolve(cv, table).any()  # nothing drawn
    cv.ellipse(500, 500, 10, 10, table.id_of("top"))
    cv.stamp(-3, -3, ("##", "##"), {"#": (table.id_of("top"), 2)})
    assert not resolve(cv, table).any()
    cv.ellipse(0, 50, 300, 300, table.id_of("top"), 2, form=9.0, lit=9.0, cast=9.0)
    assert (resolve(cv, table)[..., 3] == 255).all()


# ---------------------------------------------------------------- shading
def test_form_shading_follows_the_light() -> None:
    table = _table()
    top = table.id_of("top")
    means = {}
    for d in (1, -1):
        cv = _canvas(96, light_dir=d)
        cv.ellipse(0, 50, 30, 30, top, 2, form=8.0, lit=4.0)
        img = resolve(cv, table, Light(direction=d), outline=False)
        light, filled, half = img[..., :3].mean(axis=2), img[..., 3] > 0, cv.w // 2
        means[d] = (light[:, :half][filled[:, :half]].mean(), light[:, half:][filled[:, half:]].mean())
    assert means[1][1] > means[1][0]  # lit from the right: right half brighter
    assert means[-1][0] > means[-1][1]


def test_cast_shadows_and_separation_lines() -> None:
    table = _table()
    top, bottom = table.id_of("top"), table.id_of("bottom")

    def scene(cast: float, mat: int, **kw: object) -> Canvas:
        cv = _canvas(96)
        cv.ellipse(0, 50, 30, 30, top, 2)
        cv.ribbon([(-10, 62), (0, 62), (10, 62)], (4, 4, 4), mat, 2, cast=cast, **kw)  # type: ignore[arg-type]
        return cv

    flat, thrown = (resolve(scene(c, bottom), table) for c in (0.0, 5.0))
    changed = (flat != thrown).any(axis=2)
    layer = scene(5.0, bottom).raster()
    behind = layer.layer[layer.ids] == 1
    assert changed.any() and behind[changed].all()  # the shadow falls on the body behind, not on the arm
    assert thrown[changed, :3].mean() < flat[changed, :3].mean()

    soft, ink = separation_lines(scene(0.0, top).raster())
    assert soft.any() and not ink.any() and behind[soft].all()  # lines land on the part behind
    soft, ink = separation_lines(scene(0.0, bottom).raster())
    assert not soft.any() and not ink.any()  # different colours do not need one ...
    soft, ink = separation_lines(scene(0.0, bottom, edge=EDGE_INK).raster())
    assert ink.any()  # ... unless the part in front asks for it


def test_folds_darken_only_their_own_surface() -> None:
    table = _table()
    top, bottom = table.id_of("top"), table.id_of("bottom")
    cv = _canvas(96)
    body = cv.ellipse(0, 50, 30, 30, top, 2)
    cv.fold([(-30, 50), (30, 50)], body, -1, width=3.0)
    folded = resolve(cv, table)
    cv.ellipse(0, 50, 8, 8, bottom, 2)  # something in front of the fold
    front = resolve(cv, table)
    plain = _canvas(96)
    plain.ellipse(0, 50, 30, 30, top, 2)
    assert folded[..., :3].sum() < resolve(plain, table)[..., :3].sum()
    middle = cv.materials() == bottom
    assert len(np.unique(front[middle][:, :3], axis=0)) <= 2  # one flat tone and the rim


def test_resolve_outline_rim_and_ambient() -> None:
    table = _table()
    top = table.id_of("top")
    cv = _canvas(64)
    cv.ellipse(0, 50, 25, 25, top, 2, form=3.0)
    plain = resolve(cv, table, outline=False)
    lined = resolve(cv, table)
    assert plain.shape == (64, 64, 4)
    assert int((lined[..., 3] > 0).sum()) > int((plain[..., 3] > 0).sum())
    ring = (lined[..., 3] > 0) & (plain[..., 3] == 0)
    assert lined[ring, :3].mean() < plain[plain[..., 3] > 0, :3].mean()  # outline is darker
    tinted = resolve(cv, table, Light(ambient=(120, 140, 255)))
    assert tinted[..., 0].sum() < lined[..., 0].sum()
    assert np.array_equal(tinted[..., 3], lined[..., 3])
    rims = [resolve(cv, table, Light(key=(255, 0, 0), direction=1, rim_strength=s)) for s in (0.0, 1.0)]
    cols = np.nonzero((rims[0] != rims[1]).any(axis=2))[1]
    assert cols.size and cols.min() > 32  # the rim is on the side of the light only


# ---------------------------------------------------------------- poses and motions
def test_pose_blending_and_keyframes() -> None:
    a = REST.but(lean=0.0, arm_n=(0.0, 0.0), expression="happy", x={"ear": 0.0})
    b = REST.but(lean=1.0, arm_n=(1.0, 2.0), expression="joy", x={"ear": 1.0})
    m = mix(a, b, 0.25)
    assert abs(m.lean - 0.25) < 1e-6 and abs(m.arm_n[1] - 0.5) < 1e-6
    assert m.expression == "happy" and abs(m.ch("ear") - 0.25) < 1e-6
    assert mix(a, b, 0.75).expression == "joy"
    assert keyed(0.0, [(0.0, a), (1.0, b)]) is a
    assert keyed(1.0, [(0.0, a), (1.0, b)]) is b
    mid = keyed(0.5, [(0.0, a), (1.0, b)])
    assert abs(mid.lean - 0.5) < 1e-6
    wrapped = keyed(0.95, [(0.0, a), (0.5, b)], loop=True)
    assert 0.0 < wrapped.lean < 0.2  # easing back toward the first key
    struck = keyed(0.25, [(0.0, a), (1.0, b, mo.snap)])
    assert struck.lean > keyed(0.25, [(0.0, a), (1.0, b)]).lean > keyed(0.25, [(0.0, a), (1.0, b, mo.rush)]).lean


def test_pose_differences_can_be_added_back() -> None:
    a, b = REST.but(lean=0.3, arm_f=(1.0, -0.5), x={"ear": 1.0}), REST.but(crouch=4.0, turn=0.9)
    delta = [p - q for p, q in zip(values(a), values(b))]
    back = offset(b, delta, {"ear": 1.0})
    assert np.allclose(values(back), values(a)) and back.ch("ear") == 1.0
    assert back.expression == b.expression  # discrete fields belong to the target


def test_motions_loop_and_are_step_quantised() -> None:
    assert {"idle", "walk", "dash", "jump", "dance", "wave", "sleep", "slump", "stretch", "high_five",
            "signature", "quirk", "special"} == set(mo.BASE_MOTIONS)
    for name, m in mo.BASE_MOTIONS.items():
        seen = {m.index(t * 0.01, t * 0.0005) for t in range(2000)}
        assert seen <= set(range(m.steps)), name
        assert len(seen) > 1, name
        i0, p0 = m.sample(0.0, 0.0)
        assert i0 == 0 and p0 is not None
    walk, dash = mo.BASE_MOTIONS["walk"], mo.BASE_MOTIONS["dash"]
    assert walk.index(0.0, 0.0) == walk.index(walk.period, 0.0)
    assert dash.speed > 2.0 * walk.speed > 0.0
    jump = mo.BASE_MOTIONS["jump"]
    up, apex, down = (jump.fn(Character.jump_phase(RenderState("jump", air=v), exact=True)) for v in (1.0, 0.0, -1.0))
    assert up.airborne and apex.airborne and down.airborne
    assert apex.leg_n[1] > up.leg_n[1] and apex.leg_n[1] > down.leg_n[1]  # knees tuck at the apex
    landed = jump.fn(Character.jump_phase(RenderState("jump", landed=True, progress=0.0)))
    assert not landed.airborne and landed.crouch > 5.0


# ---------------------------------------------------------------- skeleton
def test_inverse_kinematics_reaches_its_target() -> None:
    joint, end = reach((0.0, 20.0), (4.0, 0.0), 12.0, 12.0, 1.0)
    assert np.allclose(end, (4.0, 0.0))
    assert np.isclose(np.hypot(joint[0], joint[1] - 20.0), 12.0) and np.isclose(np.hypot(joint[0] - 4.0, joint[1]), 12.0)
    other, _ = reach((0.0, 20.0), (4.0, 0.0), 12.0, 12.0, -1.0)
    assert joint[0] > other[0]  # knees bend forward, elbows backward
    _, far = reach((0.0, 0.0), (100.0, 0.0), 12.0, 12.0, 1.0)
    assert np.isclose(far[0], 24.0, atol=0.1)  # too far away: stretched out toward it


def test_humanoid_keeps_its_feet_on_the_ground() -> None:
    fig = Humanoid(_table())
    stand = fig.solve(REST)
    assert abs(min(stand.ank_n[1], stand.ank_f[1]) - fig.foot_h) < 1e-5
    assert stand.head.oy > stand.chest[1] > stand.hip[1] > stand.knee_n[1] > 0
    # Crouching and shifting the weight moves the hips, not the feet.
    for pose in (REST.but(crouch=9.0), REST.but(dx=4.0), REST.but(dx=-3.0, crouch=5.0, lean=0.2)):
        rig = fig.solve(pose)
        assert np.allclose(rig.ank_n, stand.ank_n, atol=0.05) and np.allclose(rig.ank_f, stand.ank_f, atol=0.05)
        assert rig.hip != stand.hip
    sit = fig.solve(mo.BASE_MOTIONS["sleep"].fn(0.0))
    assert sit.hip[1] < stand.hip[1] * 0.5


def test_humanoid_draws_every_motion() -> None:
    table = _table()
    char = Character("base", Humanoid(table), table)
    frames = []
    for name in mo.BASE_MOTIONS:
        img = char.render(RenderState(name, t=0.3, progress=0.4), size=72)
        assert (img[..., 3] > 0).sum() > 400, name
        frames.append(img)
    assert all(not np.array_equal(frames[0], f) for f in frames[1:])


@pytest.mark.parametrize("size", (36, 64, 150))
def test_faces_stay_readable_at_every_size(size: int) -> None:
    table = _table()
    char = Character("base", Humanoid(table), table)
    for expression in ("neutral", "happy", "angry"):
        cv = char.paint(RenderState("idle", t=0.4, expression=expression), size=size)
        ids = cv.materials()
        assert (ids == table.id_of("ink")).sum() + (ids == table.id_of("mouth")).sum() >= 3, (size, expression)
    iris = char.paint(RenderState("idle", t=0.4, expression="neutral"), size=size).materials() == table.id_of("iris")
    cols = np.flatnonzero(iris.any(axis=0))
    assert cols.size >= 2 and np.diff(cols).max() > 1, "two separate eyes"


def test_frame_cache_is_bounded_by_bytes() -> None:
    from anime_stage.engine.cache import LRUCache

    cache: LRUCache = LRUCache(maxsize=100, max_bytes=4000)
    for i in range(10):
        cache.get_or_build(i, lambda: np.zeros(1000, dtype=np.uint8))
    assert len(cache) == 4 and cache.nbytes == 4000
    assert 9 in cache and 0 not in cache
    cache.get_or_build("huge", lambda: np.zeros(9000, dtype=np.uint8))
    assert len(cache) == 1 and "huge" in cache  # an oversized frame is still served
