"""Tests for the Claude Code /buddy-style companion feel."""

from __future__ import annotations

import random
from collections import Counter

import numpy as np

from anime_stage.buddy import (
    BUBBLE_SHOW,
    BUBBLE_WIDTH,
    BUBBLE_WRAP,
    FADE_WINDOW,
    IDLE_SEQUENCE,
    NARROW_QUIP_CAP,
    PET_BURST_TICKS,
    RARITY_FLOOR,
    TICK_S,
    BuddyMind,
    CellBox,
    SpeechDirector,
    _TIME_LINES,
    _SCENE_LINES,
    _GENERIC_LINES,
    compose_companion_ui,
    idle_pose,
    layout_bubble,
    make_minds,
    pick_line,
    roll_profile,
)
from anime_stage.characters import BUILTIN_SPECS, CharacterAgent, CharacterRegistry
from anime_stage.layouts import render_grid_frame, render_stage_frame
from anime_stage.picker import _render_picker_canvas
from anime_stage.pixel_sprites import buddy_bounds, render_buddy_frame
from anime_stage.terminal import HalfBlockRenderer, KittyGraphicsRenderer


def test_timing_and_idle_cadence_match_the_companion() -> None:
    assert TICK_S == 0.5
    assert BUBBLE_SHOW * TICK_S == 10.0
    assert FADE_WINDOW * TICK_S == 3.0
    assert PET_BURST_TICKS * TICK_S == 2.5

    loop = [idle_pose(t) for t in range(len(IDLE_SEQUENCE))]
    assert len(loop) == 15
    assert loop.count((0, False)) == 12, "companions should mostly rest"
    assert [p for p in loop if p[1]] == [(0, True)], "exactly one blink per loop, on the rest frame"
    assert {frame for frame, _ in loop} == {0, 1, 2}
    # The loop repeats every 7.5 s.
    assert [idle_pose(t) for t in range(15, 30)] == loop
    # Excited (talking or petted): cycle every pose, no blinking.
    assert [idle_pose(t, excited=True) for t in range(6)] == [(i % 3, False) for i in range(6)]


def test_companion_poses_render_for_every_character() -> None:
    for spec in BUILTIN_SPECS:
        rest = render_buddy_frame(spec.id, 0)
        assert rest.shape == (32, 32, 4) and rest.dtype == np.uint8
        poses = [render_buddy_frame(spec.id, f) for f in (1, 2)] + [render_buddy_frame(spec.id, 0, blink=True)]
        for pose in poses:
            assert not np.array_equal(pose, rest), f"{spec.id} pose looks identical to rest"
        x0, y0, x1, y1 = buddy_bounds(spec.id)
        for pose in [rest] + poses:
            ys, xs = np.nonzero(pose[:, :, 3])
            assert ys.max() == 31, f"{spec.id} feet left the ground while idling"
            assert xs.min() >= x0 and xs.max() < x1 and ys.min() >= y0 and ys.max() < y1


def test_mind_bubble_lifecycle_and_pet_hearts() -> None:
    mind = BuddyMind(profile=roll_profile("slime", owner="test"))
    mind.say("blub.", tick=100)
    assert mind.speaking(100) and not mind.fading(100)
    assert not mind.fading(113) and mind.fading(114), "bubble dims for its last 6 ticks"
    assert mind.speaking(119) and not mind.speaking(120)
    mind.update(120)
    assert mind.reaction is None

    mind.pet(200)
    assert [mind.heart_frame(t) for t in range(199, 207)] == [None, 0, 1, 2, 3, 4, None, None]
    # Petting makes the companion excited: it cycles poses every tick.
    assert [mind.pose(t)[0] for t in range(200, 205)] == [(t + mind.offset) % 3 for t in range(200, 205)]


def test_profiles_are_deterministic_and_stats_follow_rarity() -> None:
    a = roll_profile("kitsune", owner="alice")
    assert a == roll_profile("kitsune", owner="alice")
    assert a.nickname == "Sakura" and a.species == "KITSUNE"
    assert len(a.stars) == ("common", "uncommon", "rare", "epic", "legendary").index(a.rarity) + 1

    rolls = [roll_profile("neko", owner=f"user{i}") for i in range(3000)]
    counts = Counter(p.rarity for p in rolls)
    assert counts["common"] > counts["uncommon"] > counts["rare"] > counts["epic"] > 0
    for p in rolls[:300]:
        values = dict(p.stats)
        assert set(values) == {"DEBUGGING", "PATIENCE", "CHAOS", "WISDOM", "SNARK"}
        assert all(1 <= v <= 100 for v in values.values())
        assert max(values.values()) >= min(100, RARITY_FLOOR[p.rarity] + 50)

    custom = roll_profile("frieren", name="Frieren", kind="custom", owner="alice")
    assert custom.nickname == "Frieren" and custom.species == "CLIP"


def test_director_greets_then_keeps_to_one_bubble_at_a_time() -> None:
    minds = make_minds(BUILTIN_SPECS[:3], owner="test")
    assert len({m.offset for m in minds}) == 3, "companions shouldn't blink in unison"
    director = SpeechDirector(random.Random(5), clock=lambda: 14)
    for tick in range(4):
        director.update(minds, tick, focus=1)
        assert not any(m.speaking(tick) for m in minds)
    director.update(minds, 4, focus=1)
    assert minds[1].speaking(4), "the focused companion says hello first"

    said = set()
    for tick in range(5, 4000):
        director.update(minds, tick)
        speakers = [m for m in minds if m.speaking(tick)]
        assert len(speakers) <= 1
        said.update(m.reaction for m in speakers)
    assert len(said) >= 5, "companions should chat now and then"

    line = director.react(minds, 2, "pet", 4000)
    assert line and minds[2].speaking(4000)
    assert not minds[0].speaking(4000) and not minds[1].speaking(4000)

    director.set_muted(True, minds)
    assert not any(m.speaking(4000) for m in minds)
    assert director.react(minds, 0, "poke", 4001) is None
    director.update(minds, 9000)
    assert not any(m.speaking(9000) for m in minds)


def test_pick_line_knows_the_time_and_the_scene() -> None:
    late = {pick_line("ronin", "idle", random.Random(i), hour=2) for i in range(400)}
    assert late & set(_TIME_LINES["late"])
    afternoon = {pick_line("ronin", "idle", random.Random(i), hour=14) for i in range(400)}
    assert not afternoon & set(_TIME_LINES["late"])
    beach = {pick_line("neko", "scene", random.Random(i), scene_id="beach") for i in range(100)}
    assert beach <= set(_SCENE_LINES["beach"]) | set(_GENERIC_LINES["scene"])
    # Recently said lines are avoided while fresh ones remain.
    pool_first = pick_line("slime", "pet", random.Random(1))
    for i in range(50):
        assert pick_line("slime", "pet", random.Random(i), recent=[pool_first]) != pool_first


def test_bubble_layout_beside_then_above_then_inline() -> None:
    region = CellBox(0, 0, 109, 31)
    anchor = CellBox(60, 10, 80, 25)
    text = "i blessed your next commit. you're welcome."

    left = layout_bubble(text, anchor, region, prefer=-1)
    assert not left.inline and left.box.width == BUBBLE_WIDTH
    assert left.box.right < anchor.left and left.tails == [(left.tails[0][0], anchor.left - 1, "─")]
    assert all(len(line) <= BUBBLE_WRAP for line in left.lines)
    assert left.box.top <= left.tails[0][0] <= left.box.bottom

    right = layout_bubble(text, anchor, region, prefer=1)
    assert right.box.left > anchor.right and right.box.right <= region.right

    # Neighbours on both sides: the bubble goes above with a slanted tail.
    blocked = [CellBox(30, 12, 58, 25), CellBox(82, 12, 109, 25)]
    above = layout_bubble(text, anchor, region, prefer=-1, obstacles=blocked)
    assert not above.inline and above.box.bottom < anchor.top
    assert above.tails and all(glyph in "╲╱" for _, _, glyph in above.tails)
    assert region.left <= above.box.left and above.box.right <= region.right

    # No room anywhere: fall back to a short quote on the name row.
    inline = layout_bubble(text, CellBox(2, 1, 30, 8), CellBox(0, 0, 32, 9))
    assert inline.inline and inline.lines[0].startswith('"') and inline.lines[0].endswith('"')
    assert len(inline.lines[0]) <= NARROW_QUIP_CAP + 2


def test_compose_ui_draws_names_hearts_bubbles_and_card_inside_the_screen() -> None:
    specs = BUILTIN_SPECS[:2]
    minds = make_minds(specs, owner="test")
    director = SpeechDirector(random.Random(2), clock=lambda: 12)
    for cols, rows in [(110, 32), (80, 24), (40, 50)]:
        agents = CharacterAgent.create_group(specs, rng=random.Random(1), calm=True)
        tick = 50
        director.react(minds, 0, "poke", tick)
        minds[1].pet(tick)
        for agent, mind in zip(agents, minds):
            agent.buddy_pose = mind.pose(tick)
        frame = render_stage_frame(agents, "sakura", cols, rows * 2, 1.0)
        before = frame.copy()
        overlays = compose_companion_ui(frame, agents, minds, tick, cols, rows, focus=1, show_card=True)
        text = "".join(o[2] for o in overlays)
        assert "♥" in text
        assert minds[1].profile.nickname in text
        assert minds[0].profile.nickname in text or minds[0].reaction[:6] in text
        for row, col, chunk, *_ in overlays:
            assert 0 <= row < rows and 0 <= col and col + len(chunk) <= cols, (cols, rows, row, col, chunk)
        assert not np.array_equal(frame, before), "text backings should be painted into the frame"

        ansi = HalfBlockRenderer().render_to_ansi(frame, overlays=overlays)
        assert "\x1b[0;3;38;2;" in ansi, "names and bubble text are italic"
        assert "\x1b[0;1;3;7;38;2;" in ansi, "the focused companion's name is inverted"


def test_calm_agents_stay_put_and_ui_anchor_is_stable() -> None:
    specs = BUILTIN_SPECS[:3]
    agents = CharacterAgent.create_group(specs, rng=random.Random(4), calm=True)
    assert [a.facing for a in agents] == [1, -1, -1]
    assert all(a.action == "idle" and a.buddy_pose == (0, False) for a in agents)
    solo = CharacterAgent.create_group(specs[:1], calm=True)[0]
    assert solo.x == 0.5 and solo.facing == -1

    xs = [a.x for a in agents]
    boxes = []
    frames = []
    for pose in [(0, False), (1, False), (2, False), (0, True)]:
        for a in agents:
            a.buddy_pose = pose
        frames.append(render_stage_frame(agents, "cyber", 120, 64, 0.0))
        boxes.append([a.sprite_box for a in agents])
    assert [a.x for a in agents] == xs
    assert all(b == boxes[0] for b in boxes), "bubbles must not hop when the sprite fidgets"
    assert not np.array_equal(frames[0], frames[1]), "fidget poses should be visible"


def test_grid_reports_sprite_boxes_in_canvas_coordinates() -> None:
    specs = CharacterRegistry().all()[:4]
    panels = CharacterAgent.create_group(specs, confined=True, calm=True)
    render_grid_frame(specs, "cyber", 160, 100, 0.0, panel_agents=panels)
    regions = {a.region_box for a in panels}
    assert len(regions) == 4
    for a in panels:
        rx0, ry0, rx1, ry1 = a.region_box
        bx0, by0, bx1, by1 = a.sprite_box
        assert 0 <= rx0 < rx1 <= 160 and 0 <= ry0 < ry1 <= 100
        assert rx0 <= bx0 < bx1 <= rx1 and ry0 <= by0 < by1 <= ry1


def test_overlay_attributes_are_reset_after_each_segment() -> None:
    frame = np.zeros((20, 40, 3), dtype=np.uint8)
    overlays = [(1, 2, "Mochi", (153, 153, 153), None, "3"), (2, 2, "plain", (255, 255, 255), (0, 0, 0))]
    half = HalfBlockRenderer().render_to_ansi(frame, overlays=overlays)
    assert "\x1b[0;3;38;2;153;153;153;48;2;0;0;0mMochi\x1b[0m" in half
    assert "\x1b[0;38;2;255;255;255;48;2;0;0;0mplain\x1b[0m" in half
    kitty = KittyGraphicsRenderer().render_to_ansi(frame, overlays=overlays, cols=40, rows=10)
    assert "\x1b[0;3;38;2;153;153;153mMochi\x1b[0m" in kitty


def test_picker_preview_uses_companion_poses_in_buddy_feel() -> None:
    specs = CharacterRegistry().all()
    profiles = {s.id: roll_profile(s.id, owner="test") for s in specs}
    canvas, overlays = _render_picker_canvas(
        100, 30, 100, 60, specs, 0, {specs[0].id}, "stage", "sakura", 0.0, feel="buddy", profiles=profiles
    )
    assert canvas.shape == (60, 100, 3)
    text = "".join(o[2] for o in overlays)
    assert "Feel: BUDDY" in text and profiles[specs[0].id].nickname in text
    assert "f Feel" in text
    _, lively = _render_picker_canvas(100, 30, 100, 60, specs, 0, set(), "stage", "sakura", 0.0, feel="lively")
    assert "Feel: LIVELY" in "".join(o[2] for o in lively)
