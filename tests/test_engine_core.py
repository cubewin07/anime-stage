"""Unit tests for the hi-bit pixel engine core: ramps, parts, rig, finish, mip, cache."""

from __future__ import annotations

import numpy as np
import pytest

from anime_stage.engine import (
    Bone,
    Light,
    LRUCache,
    Material,
    MaterialTable,
    PartLibrary,
    Pose,
    Skeleton,
    build_ramp,
    compose,
    finish,
    half_scale,
)
from anime_stage.engine.palette import EMPTY, LINE

TINY = """
// tiny test rig
[legend]
r = cloth:1; R = cloth:3
s = skin:2

[part body pivot=3,7 anchor.neck=3,0 anchor.hand=0,3]
.rrRR.
rrrRRr
rrrRRr
rrrRRr
rrrRRr
rrrRRr
.rr.rr
.rr.rr

[part head pivot=3,6 mirror=x]
.ss
sss
s#s
sss
sss
.ss
..s

[part head.blink base=head]
...
...
.s.

[part arm pivot=1,0]
ss
ss
ss
ss
"""


def _rig():
    table = MaterialTable.build([Material.from_base("cloth", (200, 60, 90))])
    lib = PartLibrary.from_text(TINY)
    skel = Skeleton(
        [
            Bone("body", part="body", z=0),
            Bone("head", parent="body", anchor="neck", part="head", z=1),
            Bone("arm", parent="body", anchor="hand", part="arm", z=2),
        ]
    )
    return table, lib, skel


def test_ramp_is_ordered_and_hue_shifted() -> None:
    ramp = build_ramp((200, 60, 90))
    assert ramp.shape == (5, 3)
    luma = ramp.astype(np.float32) @ np.array([0.299, 0.587, 0.114])
    assert np.all(np.diff(luma) > 0), "ramp must go dark -> light"
    # Shadow end is cooler (relatively more blue) than the highlight end.
    assert ramp[0, 2] / max(1, ramp[0, 0]) > ramp[4, 2] / max(1, ramp[4, 0])


def test_parts_parse_mirror_base_and_legend() -> None:
    table, lib, _ = _rig()
    head = lib.get("head", table)
    assert (head.h, head.w) == (7, 6)
    assert np.array_equal(head.mat, head.mat[:, ::-1]), "mirror=x must be symmetric"
    blink = lib.get("head.blink", table)
    assert blink.pivot == head.pivot
    assert not np.array_equal(blink.mat, head.mat)
    assert table.id_of("ink") in head.mat
    with pytest.raises(KeyError):
        PartLibrary.from_text("[part bad]\nZZ\n").get("bad", table)


def test_compose_places_children_on_anchors_and_draws_lines() -> None:
    table, lib, skel = _rig()
    out = compose(skel, lib, table, Pose(), size=(32, 32))
    c = out.canvas
    assert c.mat.shape == (32, 32)
    assert np.any(c.mat == table.id_of("skin"))
    # The arm (z=2) overlaps the body, so a separation line is painted on the body.
    assert np.any(c.mat == LINE)
    # Head pivot sits exactly on the body neck anchor.
    assert out.points["head"] == out.points["body.neck"]

    moved = compose(skel, lib, table, Pose().nudge("head", dy=-2), size=(32, 32))
    assert not np.array_equal(moved.canvas.mat, c.mat)
    hidden = compose(skel, lib, table, Pose().with_bone("arm", part=None), size=(32, 32))
    assert np.sum(hidden.canvas.mat != EMPTY) < np.sum(c.mat != EMPTY)
    with pytest.raises(KeyError):
        compose(skel, lib, table, Pose().with_bone("arm", part="nope"), size=(32, 32))


def test_finish_outlines_rims_and_lighting() -> None:
    table, lib, skel = _rig()
    c = compose(skel, lib, table, Pose(), size=(32, 32)).canvas
    rgba = finish(c, table)
    assert rgba.shape == (32, 32, 4) and rgba.dtype == np.uint8
    filled = c.mat != EMPTY
    opaque = rgba[..., 3] == 255
    assert opaque.sum() > filled.sum(), "outer outline must grow the silhouette"
    outline = opaque & ~filled
    luma = rgba[..., :3].astype(np.float32) @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    assert luma[outline].mean() < luma[filled].mean() * 0.6, "outline should be clearly darker"

    warm = finish(c, table, Light(key=(255, 180, 60), direction=-1, ambient=(255, 200, 160)))
    assert not np.array_equal(warm, rgba), "lighting must change the sprite"
    flipped_light = finish(c, table, Light(direction=-1))
    assert not np.array_equal(flipped_light, rgba), "light direction must matter"


def test_half_scale_keeps_features_and_outline() -> None:
    table, lib, skel = _rig()
    c = compose(skel, lib, table, Pose(), size=(32, 32)).canvas
    small = half_scale(c, table)
    assert small.shape == (16, 16)
    assert np.any(small.mat == table.id_of("ink")), "eye detail survives the mip"
    rgba = finish(small, table)
    assert np.sum(rgba[..., 3] == 255) > np.sum(small.mat != EMPTY)


def test_lru_cache_hits_and_evicts() -> None:
    cache: LRUCache[int] = LRUCache(maxsize=2)
    assert cache.get_or_build("a", lambda: 1) == 1
    assert cache.get_or_build("a", lambda: 99) == 1
    cache.get_or_build("b", lambda: 2)
    cache.get_or_build("c", lambda: 3)
    assert "a" not in cache and len(cache) == 2
    assert cache.hits == 1 and cache.misses == 3
