"""Tests for the procedural figure core: rasteriser, cel resolve, poses and motions."""

from __future__ import annotations

import numpy as np

from anime_stage.engine import motion as mo
from anime_stage.engine.cel import resolve, separation_lines
from anime_stage.engine.figure import G_ARM_N, G_TORSO, Humanoid
from anime_stage.engine.palette import Light, Material, MaterialTable
from anime_stage.engine.pose import REST, keyed, mix
from anime_stage.engine.raster import Canvas, bezier, sd_capsule, sd_circle, sd_poly, smin, spline

M = Material.from_base


def _table() -> MaterialTable:
    return MaterialTable.build(
        [M("hair", (255, 168, 206)), M("iris", (255, 176, 48)), M("top", (240, 240, 250)),
         M("sleeve", (240, 240, 250)), M("bottom", (212, 34, 66)), M("legwear", (250, 246, 255)),
         M("shoe", (120, 60, 50))]
    )


def _canvas(size: int = 64, light_dir: int = 1) -> Canvas:
    return Canvas(size, size, size * 0.8 / 100.0, (size / 2, size - 2), light_dir=light_dir)


def test_distance_fields_sign_and_smooth_union() -> None:
    X = np.linspace(-10, 10, 41, dtype=np.float32)[None, :]
    Y = np.linspace(10, -10, 41, dtype=np.float32)[:, None]
    c = sd_circle(X, Y, 0, 0, 5)
    assert c[20, 20] < 0 and c[0, 0] > 0
    assert abs(float(c[20, 30]) - 0.0) < 1e-4  # x = 5 lies on the circle
    cap = sd_capsule(X, Y, (-4, 0), (4, 0), 2.0, 1.0)
    assert cap[20, 20] < 0 and cap[20, 12] < 0 and cap[10, 20] > 0
    sq = sd_poly(X, Y, [(-4, -4), (4, -4), (4, 4), (-4, 4)])
    assert sq[20, 20] < 0 and sq[20, 2] > 0
    assert abs(float(sq[20, 28]) - 0.0) < 1e-4
    u = smin(c, cap, 2.0)
    assert np.all(u <= np.minimum(c, cap) + 1e-5)
    assert bezier((0, 0), (5, 5), (10, 0), 4).shape == (5, 2)


def test_canvas_is_resolution_independent() -> None:
    table = _table()
    top = table.id_of("top")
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


def test_form_shading_follows_the_light() -> None:
    table = _table()
    top = table.id_of("top")
    means = {}
    for d in (1, -1):
        cv = _canvas(96, light_dir=d)
        cv.ellipse(0, 50, 30, 30, top, 2, form=1.0, bevel=30.0)
        tone = cv.tone.astype(np.float32)
        filled = cv.filled()
        half = cv.w // 2
        means[d] = (tone[:, :half][filled[:, :half]].mean(), tone[:, half:][filled[:, half:]].mean())
    assert means[1][1] > means[1][0]  # lit from the right: right half brighter
    assert means[-1][0] > means[-1][1]


def test_cast_shadows_decals_and_separation_lines() -> None:
    table = _table()
    top, bottom = table.id_of("top"), table.id_of("bottom")
    cv = _canvas(96)
    cv.ellipse(0, 50, 30, 30, top, 2, grp=G_TORSO)
    cv.capsule((-10, 62), (10, 62), 4, 4, top, 2, grp=G_ARM_N, cast=4.0)
    assert (cv.tone[cv.grp == G_TORSO] == 1).any()  # shadow dropped onto the body behind
    assert (cv.tone[cv.grp == G_ARM_N] == 2).all()
    lines = separation_lines(cv)
    assert lines.any() and not lines[cv.grp == G_ARM_N].any()  # lines land on the part behind
    # A decal recolours pixels but keeps their group, and never spills outside `only`.
    before = int(cv.filled().sum())
    cv.ellipse(0, 50, 60, 5, bottom, 2, only_grp=G_TORSO)
    assert int(cv.filled().sum()) == before
    assert set(np.unique(cv.grp[cv.mat == bottom])) == {G_TORSO}


def test_resolve_outline_rim_and_ambient() -> None:
    table = _table()
    top = table.id_of("top")
    cv = _canvas(64)
    cv.ellipse(0, 50, 25, 25, top, 2, form=1.0)
    plain = resolve(cv, table, outline=False)
    lined = resolve(cv, table)
    assert plain.shape == (64, 64, 4)
    assert int((lined[..., 3] > 0).sum()) > int((plain[..., 3] > 0).sum())
    ring = (lined[..., 3] > 0) & (plain[..., 3] == 0)
    assert lined[ring, :3].mean() < plain[plain[..., 3] > 0, :3].mean()  # outline is darker
    tinted = resolve(cv, table, Light(ambient=(120, 140, 255)))
    assert tinted[..., 0].sum() < lined[..., 0].sum()
    assert np.array_equal(tinted[..., 3], lined[..., 3])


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


def test_motions_loop_and_are_step_quantised() -> None:
    for name, m in mo.BASE_MOTIONS.items():
        seen = {m.index(t * 0.01, t * 0.0005) for t in range(2000)}
        assert seen <= set(range(m.steps)), name
        assert len(seen) > 1, name
        i0, p0 = m.sample(0.0, 0.0)
        assert i0 == 0 and p0 is not None
    assert mo.walk.index(0.0, 0.0) == mo.walk.index(mo.walk.period, 0.0)
    up, apex, down = mo.airborne(1.0), mo.airborne(0.0), mo.airborne(-1.0)
    assert up.airborne and apex.airborne and down.airborne
    assert apex.leg_n[1] > up.leg_n[1] and apex.leg_n[1] > down.leg_n[1]  # knees tuck at the apex


def test_humanoid_solves_ground_contact_and_draws_every_motion() -> None:
    table = _table()
    fig = Humanoid(table)
    stand = fig.solve(REST)
    assert abs(min(stand.ank_n[1], stand.ank_f[1]) - fig.foot_h) < 1e-5
    assert stand.head.oy > stand.chest[1] > stand.hip[1] > stand.knee_n[1] > 0
    stride = fig.solve(mo.walk.fn(0.25))
    assert abs(min(stride.ank_n[1], stride.ank_f[1]) - fig.foot_h) < 1e-5
    assert stride.hip[1] < stand.hip[1]  # hips dip when the legs are spread
    sit = fig.solve(mo.sleep.fn(0.0))
    assert sit.hip[1] < stand.hip[1] * 0.5
    frames = []
    for name, m in mo.BASE_MOTIONS.items():
        cv = _canvas(72)
        fig.draw(cv, fig.solve(m.fn(0.3)))
        img = resolve(cv, table)
        assert (img[..., 3] > 0).sum() > 400, name
        frames.append(img)
    assert any(not np.array_equal(frames[0], f) for f in frames[1:])


def test_frame_cache_is_bounded_by_bytes() -> None:
    from anime_stage.engine.cache import LRUCache

    cache: LRUCache = LRUCache(maxsize=100, max_bytes=4000)
    for i in range(10):
        cache.get_or_build(i, lambda: np.zeros(1000, dtype=np.uint8))
    assert len(cache) == 4 and cache.nbytes == 4000
    assert 9 in cache and 0 not in cache
    cache.get_or_build("huge", lambda: np.zeros(9000, dtype=np.uint8))
    assert len(cache) == 1 and "huge" in cache  # an oversized frame is still served


def test_outlines_fill_like_polygons_at_any_size() -> None:
    table = _table()
    hair = table.id_of("hair")
    pts = spline([(-20, 30), (0, 60), (20, 30), (0, 20)], closed=True)
    assert len(pts) == 24 and pts[0] == (-20, 30)
    for size in (24, 64, 200):
        a, b = _canvas(size), _canvas(size)
        a.shape(pts, hair, 2, form=1.0, bevel=8.0)
        b.poly(pts, hair, 2)
        off = np.abs(sd_poly(a.xs[None, :], a.ys[:, None], pts))[a.filled() != b.filled()]
        assert off.size == 0 or off.max() < 0.5 * a.px  # same silhouette to within half a pixel
        assert set(np.unique(a.tone[a.filled()])) > {2}  # and still gets form shading


def test_fade_blends_a_material_into_its_tip_colour() -> None:
    pink, blue = (255, 168, 206), (90, 120, 255)
    table = MaterialTable.build([Material.soft("hair", pink, (200, 100, 160), tip=blue)])
    hair = table.id_of("hair")

    def rows(fade: bool) -> np.ndarray:
        cv = _canvas(100)
        cv.poly([(-20, 10), (20, 10), (20, 90), (-20, 90)], hair, 2)
        if fade:
            cv.fade(hair, 80, 20)
        return resolve(cv, table)[:, 50, :3].astype(int)

    plain, faded = rows(False), rows(True)
    top, bottom = 30, 85  # sprite rows near the roots and near the tips
    assert np.abs(faded[top] - plain[top]).max() <= 40
    assert faded[bottom][2] > faded[bottom][0] and plain[bottom][0] > plain[bottom][2]


def test_a_spent_draw_budget_holds_the_last_frame_only_briefly() -> None:
    from anime_stage.engine.character import DRAW_BUDGET, DrawBudget, RenderState
    from anime_stage.roster import get, make_character

    defn = get("slime")
    assert defn is not None
    ch = make_character(defn)
    asleep = RenderState(action="sleep", t=0.4)
    try:
        DRAW_BUDGET.begin_tick(0.0)
        first = ch.render(RenderState())  # nothing to hold yet, so it is drawn regardless
        held = [np.array_equal(ch.render(asleep), first) for _ in range(DrawBudget.MAX_HOLD + 1)]
        assert held == [True] * DrawBudget.MAX_HOLD + [False]
        assert not np.array_equal(ch.render(asleep, size=48), first)  # a resize never shows a wrong size
    finally:
        DRAW_BUDGET.begin_tick(None)
