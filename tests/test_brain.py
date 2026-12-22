"""Tests for the personality brain: needs, moods, utility choices, relationships and chatter."""

from __future__ import annotations

import random
from types import SimpleNamespace

import numpy as np

from anime_stage.brain import RELATIONSHIPS, Brain, affinity, pick_interaction, relationship
from anime_stage.characters import BUILTIN_SPECS, CharacterAgent, update_agent_interactions
from anime_stage.layouts import chatter_overlays, render_stage_frame
from anime_stage.roster import Traits


def _spec(cid: str):
    return next(s for s in BUILTIN_SPECS if s.id == cid)


def _stub(cid: str, x: float = 0.5):
    return SimpleNamespace(spec=SimpleNamespace(id=cid), x=x, brain=Brain(cid, Traits()))


def test_needs_drift_and_mood_follows() -> None:
    brain = Brain.for_character("kitsune", random.Random(1))
    for _ in range(200):
        brain.tick(0.1, "dash")
    assert brain.needs.rest > 0.9
    assert brain.mood == "sleepy"
    for _ in range(200):
        brain.tick(0.1, "sleep")
    assert brain.needs.rest < 0.1
    assert brain.mood != "sleepy"


def test_traits_shape_behaviour_scores() -> None:
    ronin = CharacterAgent(spec=_spec("ronin"), x=0.5, depth=0.5)
    slime = CharacterAgent(spec=_spec("slime"), x=0.5, depth=0.5)
    for agent in (ronin, slime):
        agent.brain.needs.fun = agent.brain.needs.show = 0.6
        agent.brain.needs.rest = 0.1
    r, s = ronin.brain.score_behaviours(ronin, []), slime.brain.score_behaviours(slime, [])
    assert r["quirk"] > s["quirk"], "focused ronin should prefer his quirk more than the slime"
    assert s["dance"] > r["dance"], "playful slime should prefer dancing more than the ronin"


def test_exhausted_character_tends_to_sleep() -> None:
    rng = random.Random(5)
    agent = CharacterAgent(spec=_spec("neko"), x=0.5, depth=0.5)
    agent.brain.needs.rest = 1.0
    agent.brain.update_mood()
    picks = [agent.brain.choose(agent, [], rng)[0] for _ in range(200)]
    assert picks.count("sleep") > 40


def test_every_relationship_pair_has_a_distinct_interaction() -> None:
    rng = random.Random(0)
    for (a, b), (aff, inter) in RELATIONSHIPS.items():
        assert inter is not None
        assert affinity(a, b) == affinity(b, a) == aff
        seen = set()
        for _ in range(40):
            got, swapped = pick_interaction(_stub(a), _stub(b), rng)
            assert not swapped
            seen.add(got.kind)
            got_rev, swapped_rev = pick_interaction(_stub(b), _stub(a), rng)
            if got_rev.kind == inter.kind:
                assert swapped_rev, "reverse order must swap roles"
        assert inter.kind in seen, f"{a}<->{b} never performed {inter.kind}"


def test_yurei_hides_from_strangers_but_greets_witch() -> None:
    aff, inter, _ = relationship("ronin", "yurei")
    assert aff < 0 and inter is not None and inter.kind == "hide" and inter.b_flee
    aff, inter, _ = relationship("witch", "yurei")
    assert aff > 0 and inter is not None and inter.kind == "ghost_friend"


def test_pair_interaction_sets_faces_and_chatter() -> None:
    rng = random.Random(3)
    a = CharacterAgent(spec=_spec("kitsune"), x=0.48, depth=0.5)
    b = CharacterAgent(spec=_spec("witch"), x=0.52, depth=0.5)
    for _ in range(8):  # retry a few seeds' worth so the 75% special path triggers
        a.emote_cooldown = b.emote_cooldown = 0.0
        a.x, b.x = 0.48, 0.52
        update_agent_interactions([a, b], 0.01, rng)
        if a.face_override == "happy" and a.action == "idle" and b.action == "wave":
            break
    assert a.action == "idle" and b.action == "wave"
    assert a.emote == b.emote == "heart"
    assert a.face == "happy"


def test_approach_walks_toward_a_friend() -> None:
    rng = random.Random(9)
    a = CharacterAgent(spec=_spec("kitsune"), x=0.2, depth=0.5)
    b = CharacterAgent(spec=_spec("witch"), x=0.8, depth=0.5)
    a.brain.needs.social = 1.0
    hits = 0
    for _ in range(60):
        act, _ = a.brain.choose(a, [a, b], rng)
        if act == "walk" and a.brain.target_x is not None:
            hits += 1
            assert a.facing == 1
    assert hits > 5


def test_chatter_appears_and_maps_to_overlays() -> None:
    rng = random.Random(4)
    agents = CharacterAgent.create_group([_spec("kitsune"), _spec("slime")], rng=rng)
    for ag in agents:
        ag.brain.chatter_cooldown = 0.0
    said = False
    for _ in range(400):
        update_agent_interactions(agents, 0.05, rng)
        if any(a.chatter for a in agents):
            said = True
            break
    assert said
    render_stage_frame(agents, "sakura", 320, 180, 1.0)
    ovs = chatter_overlays(agents, 320, 180, 100, 30)
    assert ovs and all(0 <= r < 30 and 0 <= c < 100 for r, c, *_ in ovs)
    assert all(text.strip() for _, _, text, _, _ in ovs)


def test_mood_face_changes_rendered_sprite() -> None:
    agent = CharacterAgent(spec=_spec("kitsune"), x=0.5, depth=0.5)
    agent.set_action("idle", duration=5.0)
    agent.face_override, agent.face_timer = "angry", 5.0
    angry = agent.spec.render_sprite(64, 0.1, action="idle", expression=agent.face)
    agent.face_override = "joy"
    joy = agent.spec.render_sprite(64, 0.1, action="idle", expression=agent.face)
    assert not np.array_equal(angry, joy)


def test_halfblock_chatter_icon_draws_bubble() -> None:
    agent = CharacterAgent(spec=_spec("kitsune"), x=0.5, depth=0.5)
    agent.set_action("idle", duration=5.0)
    agent.say("Kon kon~!", duration=3.0)
    plain = render_stage_frame([agent], "sakura", 80, 48, 0.2, chatter_icons=False)
    with_icon = render_stage_frame([agent], "sakura", 80, 48, 0.2, chatter_icons=True)
    assert not np.array_equal(plain, with_icon)


def test_chosen_direction_is_kept(monkeypatch) -> None:
    """Approach and chase go towards the other character, avoid goes away, also near the edges."""
    for choice, cid, other_id, towards in (
        ("approach", "kitsune", "slime", True), ("avoid", "yurei", "oni", False), ("chase", "kitsune", "slime", True),
    ):
        monkeypatch.setattr(Brain, "score_behaviours", lambda self, agent, others, c=choice: {c: 1.0})
        for x, other_x in ((0.4, 0.7), (0.6, 0.3), (0.24, 0.1), (0.76, 0.9)):
            for seed in range(20):
                agent = CharacterAgent(spec=_spec(cid), x=x, depth=0.5, facing=1 if seed % 2 else -1)
                agent.others = [agent, CharacterAgent(spec=_spec(other_id), x=other_x, depth=0.5)]
                agent.state_timer = 0.0
                agent.step(0.02, random.Random(seed))
                assert (agent.vx > 0) == ((other_x > x) == towards), (choice, x, other_x, seed)
                assert agent.facing == (1 if agent.vx > 0 else -1)
