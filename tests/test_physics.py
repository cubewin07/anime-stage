"""Tests for everything that makes the figures move believably: soft parts, performers and agents."""

from __future__ import annotations

import random
from dataclasses import replace

import numpy as np
import pytest

from anime_stage import roster
from anime_stage.characters import BUILTIN_SPECS, CharacterAgent
from anime_stage.engine import Cue, Lag, Performer, Soft, Spring, Strand
from anime_stage.engine.character import RenderState
from anime_stage.engine.performer import MAX_STEP
from anime_stage.particles import ParticleSystem

IDS = [d.id for d in roster.all_defs()]
HAIR = {"lock": Strand(30, nodes=7, root=4.0, tip=1.2, damp=0.25)}
DT = 1.0 / 24.0


def _hang(soft: Soft, seconds: float, velocity=(0.0, 0.0), at=(0.0, 60.0, 0.0), breeze: float = 0.0) -> np.ndarray:
    where = soft.anchors({n: at for n in soft.names})
    for _ in range(int(seconds / DT)):
        soft.advance(where, DT, velocity, breeze)
    return soft.x


# ---------------------------------------------------------------- strands and springs
def test_strands_hang_at_rest_and_never_stretch() -> None:
    soft = Soft(HAIR)
    x = _hang(soft, 3.0)
    assert np.allclose(x[0, :, 0], 0.0, atol=0.05) and np.isclose(x[0, -1, 1], 30.0, atol=0.1)
    for velocity in ((300.0, 0.0), (-500.0, 200.0), (0.0, -600.0)):
        x = _hang(soft, 0.4, velocity)
        lengths = np.linalg.norm(np.diff(x[0], axis=0), axis=1)
        assert np.allclose(lengths, 5.0, atol=0.01) and np.isfinite(x).all()


def test_hair_streams_behind_a_runner_and_floats_up_in_a_fall() -> None:
    soft = Soft(HAIR)
    _hang(soft, 1.0)
    assert _hang(soft, 0.5, (200.0, 0.0))[0, -1, 0] < -4.0
    stopped = [float(_hang(soft, DT * 1.01)[0, -1, 0]) for _ in range(30)]
    assert max(stopped) > 1.0, "it swings on when the runner stops"
    assert abs(float(_hang(soft, 4.0)[0, -1, 0])) < 0.1
    falling = Soft({"skirt": replace(HAIR["lock"], length=20.0)})
    where = (0.0, 60.0, -0.6)
    low = float(_hang(falling, 1.0, at=where)[0, -1, 1])
    assert float(_hang(falling, 0.4, (0.0, -300.0), at=where)[0, -1, 1]) > low + 1.0


def test_soft_parts_do_not_depend_much_on_the_frame_rate() -> None:
    ends = []
    for fps in (15, 30, 60):
        soft = Soft(HAIR)
        where = soft.anchors({"lock": (0.0, 60.0, 0.0)})
        soft.reset(where)
        for _ in range(int(0.6 * fps)):
            soft.advance(where, 1.0 / fps, (150.0, 0.0))
        ends.append(soft.x[0, -1].copy())
    assert max(float(np.linalg.norm(a - ends[-1])) for a in ends) < 1.5


def test_turning_around_swaps_the_two_sides() -> None:
    spec = Strand(20)
    soft = Soft({"lock_n": spec, "lock_f": spec, "hem0": spec, "hem1": spec, "hem2": spec, "wing_n0": spec, "wing_n1": spec,
                 "wing_f0": spec, "wing_f1": spec, "tail": spec})
    soft.reset(soft.anchors({n: (float(i), 50.0, 0.1 * i) for i, n in enumerate(soft.names)}))
    before = {n: x.copy() for n, x in soft.lines().items()}
    soft.mirror()
    after = soft.lines()
    flip = np.array((-1.0, 1.0))
    for name, twin in (("lock_n", "lock_f"), ("hem0", "hem2"), ("hem1", "hem1"), ("wing_n0", "wing_f0"), ("wing_f1", "wing_n1"), ("tail", "tail")):
        assert np.allclose(after[name], before[twin] * flip), name
    soft.mirror()
    assert all(np.allclose(soft.lines()[n], before[n]) for n in soft.names)


def test_springs_and_lagging_points_overshoot_and_settle() -> None:
    spring = Spring(0.0, hz=3.0, damp=0.3)
    path = [spring.step(1.0, DT) for _ in range(72)]
    assert max(path) > 1.1 and abs(path[-1] - 1.0) < 0.02
    lag = Lag(("head",))
    lag.reset(lag.places({"head": (0.0, 80.0)}))
    lag.advance(lag.places({"head": (10.0, 80.0)}), DT)
    assert lag.offsets()["head"][0] < -2.0  # left behind
    for _ in range(100):
        lag.advance(lag.places({"head": (10.0, 80.0)}), DT)
    assert abs(lag.offsets()["head"][0]) < 0.05


# ---------------------------------------------------------------- prepared loops
@pytest.mark.parametrize("char_id", IDS)
def test_loops_are_seamless(char_id: str) -> None:
    char = roster.get(char_id).character()
    for name in ("idle", "walk", "dash", "dance", "signature"):
        soft = np.array(char.loop(name).soft)
        if soft.shape[1] == 0:
            continue
        assert np.isfinite(soft).all() and soft[..., 1].min() >= 0.0, (char_id, name)
        move = np.abs(np.diff(soft, axis=0)).max(axis=(1, 2, 3))
        seam = float(np.abs(soft[0] - soft[-1]).max())
        assert seam <= 1.35 * float(move.max()) + 1.2, (char_id, name, seam, float(move.max()))


def test_feet_do_not_slide_while_walking() -> None:
    checked = 0
    for char_id in IDS:
        defn = roster.get(char_id)
        if defn.levitates or char_id in ("slime", "dragon"):  # float, hop, have their own legs
            continue
        char = defn.character()
        m = char.motions["walk"]
        n, down = 48, []
        for i in range(n):
            rig = char.figure.solve(m.fn(i / n))
            down.append(rig.ank_n[0] + m.speed * m.period * i / n if rig.ank_n[1] <= char.figure.foot_h + 0.35 else None)
        steps = [b - a for a, b in zip(down, down[1:]) if a is not None and b is not None]
        assert len(steps) > n * 0.2, char_id
        assert max(abs(s) for s in steps) < 0.30, (char_id, max(abs(s) for s in steps))
        checked += 1
    assert checked == 8


@pytest.mark.parametrize("char_id", IDS)
def test_nothing_is_cut_off_at_any_size(char_id: str) -> None:
    char = roster.get(char_id).character()
    for size in (38, 60, 110):
        for name in ("idle", "walk", "dash", "dance", "signature", "stretch", "quirk"):
            m = char.motions[name]
            for i in range(0, m.steps, 7):
                at = i / m.steps
                solid = char.render(RenderState(name, t=at * m.period, progress=at), size=size)[..., 3] > 200
                assert max(solid[0].sum(), solid[:, 0].sum(), solid[:, -1].sum()) < 2, (size, name, at)


# ---------------------------------------------------------------- performers
class _Stage:
    """Drives a performer the way an agent does."""

    def __init__(self, char_id: str = "kitsune") -> None:
        self.body = Performer(roster.get(char_id).character())
        self.take = 0

    def play(self, action: str, seconds: float, vx: float = 0.0, facing: int = 1, **cue: object) -> list:
        self.take += 1
        out = []
        n = int(round(seconds / DT))
        for i in range(n):
            self.body.advance(DT, Cue(action, self.take, i / n, facing, vx, **cue))  # type: ignore[arg-type]
            out.append(self.body.character.figure.solve(self.body.pose))
        return out


@pytest.mark.parametrize("char_id", IDS)
def test_actions_flow_into_each_other(char_id: str) -> None:
    stage = _Stage(char_id)
    rigs = stage.play("idle", 0.5)
    for action, vx in (("walk", 45.0), ("dance", 0.0), ("idle", 0.0), ("dash", 180.0), ("slump", 0.0), ("wave", 0.0), ("sleep", 0.0), ("idle", 0.0)):
        rigs += stage.play(action, 0.5, vx)
    head = np.array([(r.head.ox, r.head.oy) for r in rigs])
    jumps = np.linalg.norm(np.diff(head, axis=0), axis=1)
    limit = 17.0 if char_id == "slime" else 13.0  # all of a slime stretches when it hops
    assert jumps.max() < limit, (char_id, int(jumps.argmax()), float(jumps.max()))


def test_turning_passes_through_the_front_view() -> None:
    stage = _Stage()
    stage.play("walk", 0.6, 45.0)
    turns = [r.turn for r in stage.play("walk", 0.6, -45.0, facing=-1)]
    assert stage.body.dir == -1
    assert min(turns) < 0.35 and turns[-1] > 0.6


def test_a_loop_settles_onto_prepared_frames_and_wakes_up_again() -> None:
    stage = _Stage()
    stage.play("idle", 3.0)
    body, cache = stage.body, stage.body.character.cache
    assert body.settled
    body.render(48, 0.5)
    misses = cache.misses
    body.render(48, 0.5)
    assert cache.misses == misses, "a settled figure comes from the cache"
    last = body.soft.x.copy()
    stage.play("walk", DT * 2, 45.0)
    assert not body.settled
    assert np.abs(body.soft.x - last).max() < 25.0, "hair carries on from where it was"


def test_a_paused_or_hidden_performer_stays_sane() -> None:
    stage = _Stage()
    stage.play("dance", 0.5)
    a = stage.body.render(48, 1.0)
    stage.body.advance(0.0, Cue("dance", stage.take))
    assert np.array_equal(a, stage.body.render(48, 1.0))
    stage.body.advance(500.0, Cue("walk", 99, 0.0, 1, 45.0))  # hidden for a while
    assert np.isfinite(stage.body.soft.x).all() and stage.body.render(48, 1.0)[..., 3].any()
    stage.body.advance(MAX_STEP, Cue("no such action", 100))
    assert stage.body.name == "idle"


def test_a_jump_is_wound_up_flown_and_absorbed() -> None:
    stage = _Stage("ronin")
    stage.play("idle", 0.4)
    body = stage.body
    hips = []
    phases = [dict(progress=0.12)] * 4 + [dict(air=v, vy=200 * v) for v in np.linspace(1, -1, 14)] + [dict(landed=i * DT) for i in range(20)]
    for p in phases:
        body.advance(DT, Cue("jump", 50, facing=1, **p))
        hips.append(body.character.figure.solve(body.pose).hip[1])
    stand = hips[-1]
    assert min(hips[:4]) < stand - 2.0, "crouches before taking off"
    assert min(hips[18:28]) < stand - 5.0, "and again to absorb the landing"


# ---------------------------------------------------------------- agents
def _agent(char_id: str = "kitsune", **kw: object) -> CharacterAgent:
    spec = next(s for s in BUILTIN_SPECS if s.id == char_id)
    agent = CharacterAgent(spec=spec, x=0.4, depth=0.5, muted=True, standing_action="idle", **kw)  # type: ignore[arg-type]
    agent.fit_stage(300.0, 180.0)
    return agent


def test_agents_get_going_and_skid_to_a_halt() -> None:
    rng, ps = random.Random(3), ParticleSystem()
    agent = _agent()
    agent.set_action("dash", duration=0.8, rng=rng, heading=1)
    speeds = []
    for _ in range(48):
        agent.step(DT, rng, particles=ps)
        speeds.append(agent.vel)
    top = max(speeds)
    assert 0.0 < speeds[0] < 0.6 * top, "it takes a moment to reach full speed"
    after = speeds[20:]  # the dash is over
    assert any(0.1 * top < v < 0.9 * top for v in after), "it brakes instead of stopping dead"
    assert speeds[-1] == 0.0


def test_agents_turn_around_before_the_edge() -> None:
    rng = random.Random(4)
    for heading in (1, -1):
        agent = _agent()
        for _ in range(12):
            agent.set_action("dash", duration=1.0, rng=rng, heading=heading)
            for _ in range(24):
                agent.step(DT, rng)
                assert 0.08 <= agent.x <= 0.92
        fresh = _agent()
        fresh.x = 0.5 + 0.2 * heading
        fresh.set_action("dash", duration=2.0, rng=rng, heading=heading)
        path = []
        for _ in range(36):
            fresh.step(DT, rng)
            path.append(fresh.x)
        far = max(path) if heading > 0 else min(path)
        assert fresh.facing == -heading and fresh.vx * heading < 0
        assert 0.75 < abs(far - 0.5) + 0.5 < 0.92, "slows down in time, not by hitting the edge"


def test_agents_walk_at_the_pace_of_their_feet() -> None:
    rng = random.Random(5)
    agent = _agent("ronin")
    m = agent.performer.character.motions["walk"]
    agent.set_action("walk", duration=3.0, rng=rng, heading=1)
    pace = abs(agent.vx) * agent.span / m.speed
    assert 0.5 < pace < 1.4  # within what the walk cycle can follow
    agent.fit_stage(600.0, 300.0)  # the same figure on a stage twice as wide
    assert np.isclose(abs(agent.vx) * agent.span / m.speed, pace)


def test_a_jump_hangs_at_the_top_and_comes_down_fast() -> None:
    rng = random.Random(6)
    agent = _agent()
    agent.set_action("jump", duration=1.5, rng=rng)
    path, squash = [], []
    for _ in range(120):
        agent.step(1 / 60, rng)
        path.append(agent.y_offset)
        squash.append(agent.squash_y)
    top = int(np.argmax(path))
    start, end = next(i for i, y in enumerate(path) if y > 0), next(i for i in range(top, 120) if path[i] == 0.0)
    assert start >= 6, "winds up first"
    assert (top - start) > (end - top) * 0.95, "falls faster than it rose"
    assert sum(y > 0.85 * path[top] for y in path) > 0.36 * (end - start), "hangs at the top"
    assert min(squash[end : end + 4]) < 0.95 and max(squash[end : end + 30]) > 1.01, "squashes, then springs back"
    assert abs(squash[-1] - 1.0) < 0.02


def test_repeating_an_action_does_not_restart_its_motion() -> None:
    rng = random.Random(7)
    agent = _agent()
    agent.perform()
    for _ in range(30):
        agent.step(DT, rng)
        agent.perform()
    clock = agent.performer.clock
    agent.set_action("idle", rng=rng)
    agent.step(DT, rng)
    agent.perform()
    assert agent.performer.clock > clock > 0.0


def test_imported_clips_need_no_body() -> None:
    spec = replace(BUILTIN_SPECS[0], kind="custom")
    agent = CharacterAgent(spec=spec, x=0.5, depth=0.5)
    agent.set_action("walk", rng=random.Random(1), heading=1)
    agent.step(DT, random.Random(1))
    assert agent.performer is None and agent.perform() is None and agent.x > 0.5
