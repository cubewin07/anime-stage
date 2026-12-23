"""Tests for repository characters: config, git signals, health without flicker, and the stage."""

from __future__ import annotations

import os
import random
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import pytest

from anime_stage.cells import text_width
from anime_stage.characters import CharacterAgent, CharacterRegistry
from anime_stage.cli import main
from anime_stage.layouts import render_grid_frame, render_stage_frame
from anime_stage.particles import ParticleSystem
from anime_stage.repo_stage import BEHAVIOURS, RepoStage, strip_parts
from anime_stage.repo_watch import (
    BUSY, DAY, DUSTY, PAUSED, STEADY, THRIVING, UNPUSHED, UNREADABLE,
    GitError, Repo, RepoConfig, RepoConfigError, RepoWatch, Signals,
    advance, assign_characters, choose_repos, discover, health, load_repo_config, parse_repo_config, read_signals,
)

NOW = 1_700_000_000.0


def git(path: Path, *args: str, when: float = None) -> str:
    env = {
        "PATH": os.environ["PATH"], "HOME": str(path), "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    if when is not None:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{int(when)} +0000"
    return subprocess.run(["git", *args], cwd=path, env=env, check=True, capture_output=True, text=True).stdout


def make_repo(path: Path, when: float = None) -> Path:
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    (path / "a.txt").write_text("a")
    git(path, "add", ".")
    git(path, "commit", "-qm", "one", when=when)
    return path


def with_remote(path: Path) -> Path:
    remote = path.parent / f"{path.name}-remote.git"
    remote.mkdir()
    git(remote, "init", "-q", "--bare", "-b", "main")
    git(path, "remote", "add", "origin", str(remote))
    git(path, "push", "-q", "-u", "origin", "main")
    return remote


# ---------------------------------------------------------------- config
def test_config_from_the_issue(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ANIME_STAGE_CONFIG_DIR", str(tmp_path))
    assert load_repo_config() == RepoConfig()
    (tmp_path / "repos.toml").write_text(
        '[defaults]\ndusty_after_days = 21\nwaiting_pr_days = 3\n'
        '[[repo]]\npath = "~/work/wallpaper"\ncharacter = "kitsune"\ngithub = "me/wallpaper"\nrelated = ["me/pulse"]\n'
        '[[repo]]\npath = "/tmp/old"\npaused = true\n'
    )
    config = load_repo_config()
    assert config.dusty_after_days == 21
    assert config.repos[0].character == "kitsune" and config.repos[0].related == ("me/pulse",)
    assert config.repos[0].path == (Path.home() / "work/wallpaper").resolve()
    assert config.repos[1].paused and config.repos[1].label == "old"


@pytest.mark.parametrize("raw, message", [
    ({"nope": 1}, "nope"),
    ({"defaults": {"poll_seconds": 1}}, "poll_seconds"),
    ({"defaults": {"dusty_after_days": True}}, "dusty_after_days"),
    ({"defaults": {"dusty_after_days": float("nan")}}, "dusty_after_days"),
    ({"defaults": {"max_repos": 0}}, "max_repos"),
    ({"defaults": {"x": 1}}, "defaults.x"),
    ({"repo": {"path": "/a"}}, "[[repo]]"),
    ({"repo": [{}]}, "path"),
    ({"repo": [{"path": "/a", "paused": "yes"}]}, "paused"),
    ({"repo": [{"path": "/a", "colour": "red"}]}, "colour"),
    ({"repo": [{"path": "/a"}, {"path": "/a"}]}, "twice"),
])
def test_config_errors_name_the_setting(raw, message) -> None:
    with pytest.raises(RepoConfigError, match=message.replace("[", r"\[")):
        parse_repo_config(raw)


# ---------------------------------------------------------------- finding repositories
def test_discover_skips_worktrees_hidden_folders_and_nested_repos(tmp_path) -> None:
    one = make_repo(tmp_path / "one")
    make_repo(one / "nested")
    make_repo(tmp_path / "group" / "deep" / "two")
    make_repo(tmp_path / ".hidden" / "three")
    make_repo(tmp_path / "node_modules" / "four")
    make_repo(tmp_path / "a" / "b" / "c" / "too-deep")
    git(one, "worktree", "add", "-q", str(tmp_path / "one-worktree"))
    assert [p.name for p in discover(tmp_path)] == ["two", "one"]


def test_characters_are_stable_and_shared_out_evenly() -> None:
    ids = CharacterRegistry().ids()
    repos = [Repo(Path(f"/x/repo{i}")) for i in range(len(ids) + 3)]
    chosen = assign_characters(repos, ids)
    assert chosen == assign_characters(repos, ids)
    assert max(chosen.count(i) for i in ids) == 2 and set(chosen) == set(ids)
    assert assign_characters([replace(repos[0], character="slime"), repos[1]], ids)[0] == "slime"


def test_too_many_repos_keeps_the_configured_and_the_newest(tmp_path) -> None:
    for i, name in enumerate(("a", "b", "c", "d")):
        make_repo(tmp_path / name, when=NOW - i * DAY)
    root = tmp_path.resolve()
    config = RepoConfig(repos=[Repo(root / "d", paused=True)], max_repos=2)
    repos, hidden = choose_repos(config, tmp_path, use_config=False)
    assert [r.label for r in repos] == ["a", "d"] and hidden == 2
    assert repos[1].paused  # settings from repos.toml apply to what was found, too
    assert choose_repos(config, None, use_config=True) == (config.repos, 0)


# ---------------------------------------------------------------- git signals
def test_signals_of_a_repo_without_a_remote(tmp_path) -> None:
    repo = make_repo(tmp_path / "r", when=NOW)
    s = read_signals(repo)
    assert (s.branch, s.last_commit, s.changed, s.unpushed, s.has_remote) == ("main", NOW, 0, 0, False)

    (repo / "a.txt").unlink()
    (repo / "new file\nwith newline.txt").write_text("x")
    os.utime(repo / "new file\nwith newline.txt", (NOW, NOW))
    s = read_signals(repo)
    assert s.changed == 2 and abs(s.changed_at - time.time()) < 60  # the deletion is recent


def test_signals_of_an_empty_repo_and_of_no_repo(tmp_path) -> None:
    (tmp_path / "empty").mkdir()
    git(tmp_path / "empty", "init", "-q")
    s = read_signals(tmp_path / "empty")
    assert s.head == "" and s.last_commit is None
    assert health(s, RepoConfig(), NOW) == STEADY
    with pytest.raises(GitError):
        read_signals(tmp_path / "missing")


def test_renames_and_changes_below_the_top_folder(tmp_path) -> None:
    repo = make_repo(tmp_path / "r")
    (repo / "sub").mkdir()
    git(repo, "mv", "a.txt", "sub/b.txt")
    os.utime(repo / "sub" / "b.txt", (NOW, NOW))
    s = read_signals(repo / "sub")
    assert (s.changed, s.changed_at) == (1, NOW)


def test_unpushed_commits_on_a_branch_without_upstream(tmp_path) -> None:
    repo = make_repo(tmp_path / "r", when=NOW - 9 * DAY)
    with_remote(repo)
    assert read_signals(repo).unpushed == 0
    git(repo, "checkout", "-qb", "feature")
    for days in (3, 2):
        git(repo, "commit", "-q", "--allow-empty", "-m", "x", when=NOW - days * DAY)
    s = read_signals(repo)
    assert (s.unpushed, s.unpushed_since, s.branch) == (2, NOW - 3 * DAY, "feature")
    git(repo, "push", "-q", "origin", "feature")
    assert read_signals(repo).unpushed == 0


def test_work_in_a_worktree_counts_as_activity(tmp_path) -> None:
    repo = make_repo(tmp_path / "r", when=NOW - 60 * DAY)
    git(repo, "worktree", "add", "-q", "-b", "side", str(tmp_path / "w"))
    git(tmp_path / "w", "commit", "-q", "--allow-empty", "-m", "x", when=NOW)
    assert read_signals(repo).last_commit == NOW


def test_reading_takes_no_lock_and_runs_no_program_of_the_repo(tmp_path) -> None:
    repo = make_repo(tmp_path / "r")
    hook = tmp_path / "hook.sh"
    hook.write_text(f"#!/bin/sh\ntouch {tmp_path}/ran\n")
    hook.chmod(0o755)
    git(repo, "config", "core.fsmonitor", str(hook))
    index = (repo / ".git" / "index").stat().st_mtime_ns
    (repo / ".git" / "index.lock").touch()  # as if you were committing right now
    os.utime(repo / "a.txt", (NOW, NOW))
    assert read_signals(repo).changed == 0
    assert (repo / ".git" / "index").stat().st_mtime_ns == index
    assert not (tmp_path / "ran").exists()


# ---------------------------------------------------------------- health
def signals(**fields) -> Signals:
    return Signals(**{"head": "1", "branch": "main", "last_commit": NOW, **fields})


@pytest.mark.parametrize("state, fields", [
    (THRIVING, {}),
    (STEADY, {"last_commit": NOW - 5 * DAY}),
    (DUSTY, {"last_commit": NOW - 15 * DAY}),
    (BUSY, {"last_commit": NOW - 15 * DAY, "changed": 2, "changed_at": NOW - 60}),
    (DUSTY, {"last_commit": NOW - 15 * DAY, "changed": 2, "changed_at": NOW - 9 * DAY}),
    (THRIVING, {"unpushed": 1, "unpushed_since": NOW - 3600}),
    (UNPUSHED, {"unpushed": 1, "unpushed_since": NOW - 2 * DAY, "changed": 1, "changed_at": NOW}),
])
def test_health(state, fields) -> None:
    assert health(signals(**fields), RepoConfig(), NOW) == state
    assert health(signals(**fields), RepoConfig(), NOW, paused=True) == PAUSED


def test_a_state_must_last_before_it_shows() -> None:
    config, repo = RepoConfig(hold_minutes=1), Repo(Path("/r"))
    calm, busy = signals(), signals(changed=1, changed_at=NOW)
    item = advance(None, repo, calm, config, NOW)
    for step in range(20):  # changes come and go: the character keeps its mood
        item = advance(item, repo, busy if step % 2 else calm, config, NOW + 30 * step)
        assert item.state == THRIVING
    item = advance(item, repo, calm, config, NOW + 590)
    item = advance(item, repo, busy, config, NOW + 600)
    item = advance(item, repo, busy, config, NOW + 630)
    assert item.state == THRIVING
    assert advance(item, repo, busy, config, NOW + 660).state == BUSY


def test_a_change_shows_within_two_minutes() -> None:
    config = RepoConfig()
    assert config.hold_minutes * 60 + 2 * config.poll_seconds <= 120


def test_commits_and_pushes_are_told_apart_from_pulls_and_checkouts() -> None:
    config, repo = RepoConfig(), Repo(Path("/r"))
    old = signals(has_remote=True, unpushed=1, unpushed_since=NOW - 3 * DAY)
    item = advance(None, repo, old, config, NOW)
    assert item.state == UNPUSHED
    more = replace(old, head="2", last_commit=NOW + 5, unpushed=2)
    item = advance(item, repo, more, config, NOW + 30)
    assert (item.commits, item.pushes) == (1, 0)
    item = advance(item, repo, replace(more, unpushed=0, unpushed_since=None), config, NOW + 60)
    assert (item.commits, item.pushes) == (1, 1)
    assert item.state == THRIVING  # at once: what is pushed stays pushed
    item = advance(item, repo, signals(head="3", last_commit=NOW + 70, has_remote=True), config, NOW + 90)  # pull
    item = advance(item, repo, signals(head="4", last_commit=NOW + 99, branch="other"), config, NOW + 120)
    assert (item.commits, item.pushes) == (1, 1)


def test_watch_reads_in_a_thread_and_survives_a_deleted_repo(tmp_path) -> None:
    repo = make_repo(tmp_path / "r")
    watch = RepoWatch([Repo(repo), Repo(tmp_path / "gone")], RepoConfig())
    assert watch.latest == [None, None]
    started = time.monotonic()
    with watch:
        assert time.monotonic() - started < 0.1
        while watch.latest[0] is None and time.monotonic() - started < 10:
            time.sleep(0.01)
    assert [item.state for item in watch.latest] == [THRIVING, UNREADABLE]


# ---------------------------------------------------------------- stage
class FakeWatch:
    def __init__(self, *states: str) -> None:
        self.repos = [Repo(Path(f"/x/project-{i}")) for i in range(len(states))]
        self.latest = [advance(None, r, signals(), RepoConfig(), NOW) for r in self.repos]
        self.show(*states)

    def show(self, *states: str, **changes) -> None:
        self.latest = [replace(item, state=state, **changes) for item, state in zip(self.latest, states)]


def cast(stage: RepoStage):
    agents = CharacterAgent.create_group(stage.specs, rng=random.Random(1), confined=True)
    return agents, [ParticleSystem(seed=i) for i in range(len(agents))]


def play(stage: RepoStage, agents, systems, seconds: float, rng=random.Random(5)) -> list:
    seen = [set() for _ in agents]
    for _ in range(int(seconds * 10)):
        stage.update(agents, systems, 0.1)
        for agent, system, actions in zip(agents, systems, seen):
            agent.step(0.1, rng, particles=system, min_x=0.28, max_x=0.72)
            system.step(0.1)
            actions.add(agent.action)
    return seen


def make_stage(*states: str) -> RepoStage:
    return RepoStage(FakeWatch(*states), CharacterRegistry(), rng=random.Random(2), clock=lambda: NOW)


def test_mood_follows_health() -> None:
    states = (THRIVING, BUSY, UNPUSHED, DUSTY, PAUSED)
    stage = make_stage(*states)
    agents, systems = cast(stage)
    play(stage, agents, systems, 5)
    seen = play(stage, agents, systems, 40)
    moods = {state: agent.brain.mood for state, agent in zip(states, agents)}
    assert moods[THRIVING] == "excited" and moods[BUSY] == "focused" and moods[DUSTY] == "sleepy"
    assert len(seen[0]) > 3  # full of ideas of its own
    assert "sleep" in seen[3] and "wave" in seen[2]
    assert seen[4] == {"sleep"}


def test_a_paused_repo_is_content_and_left_alone() -> None:
    stage = make_stage(PAUSED)
    agents, systems = cast(stage)
    play(stage, agents, systems, 10)
    assert agents[0].brain.mood == "happy" and agents[0].emote_cooldown > 0
    assert stage._said == [("", 0.0)]


def test_a_push_is_cheered_and_a_new_state_gets_a_word() -> None:
    stage = make_stage(UNPUSHED, STEADY)
    agents, systems = cast(stage)
    play(stage, agents, systems, 3)
    stage.watch.show(THRIVING, DUSTY)
    stage.watch.latest[0] = replace(stage.watch.latest[0], pushes=1)
    stage.update(agents, systems, 0.1)
    assert agents[0].action == "jump" and agents[0].face == "joy"
    assert all(text for text, _ in stage._said)
    play(stage, agents, systems, 8)
    assert stage._said == [("", 0.0)] * 2


@pytest.mark.parametrize("cols, rows", [(200, 50), (80, 24), (30, 10)])
@pytest.mark.parametrize("grid", [True, False])
def test_nameplates_fit_and_do_not_overlap(cols, rows, grid) -> None:
    stage = make_stage(*BEHAVIOURS, THRIVING, DUSTY)
    agents, systems = cast(stage)
    stage._said = [("Off it goes!", 5.0)] * len(agents)
    if not grid:
        agents = CharacterAgent.create_group(stage.specs, rng=random.Random(1))
    w, h = cols * 2, rows * 4
    if grid:
        frame = render_grid_frame(stage.specs, "sakura", w, h, 0.0, panel_agents=agents, panel_particles=systems)
    else:
        frame = render_stage_frame(agents, "sakura", w, h, 0.0)
    overlays = stage.overlays(frame, agents, cols, rows, grid)
    taken = set()
    for row, col, text, *_ in overlays:
        spots = {(row, c) for c in range(col, col + text_width(text))}
        assert 0 <= row < rows and 0 <= col and col + text_width(text) <= cols
        assert not spots & taken
        taken |= spots
    if cols == 200:
        texts = " ".join(o[2] for o in overlays)
        assert all(f"project-{i}" in texts for i in range(len(agents)))
        assert not grid or "at work" in texts


def test_details_put_the_telling_ones_first_and_hide_control_characters() -> None:
    item = advance(None, Repo(Path("/r")), signals(
        branch="evil\x1b[2J", changed=3, changed_at=NOW, unpushed=2, unpushed_since=NOW, behind=1,
        last_commit=NOW - 5 * 3600,
    ), RepoConfig(), NOW)
    assert strip_parts(item, NOW) == ["↑2", "3 changed", "↓1", "5h", "evil?[2J"]


# ---------------------------------------------------------------- command line
def test_cli_starts_in_grid_mode_and_explains_errors(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("ANIME_STAGE_CONFIG_DIR", str(tmp_path / "config"))
    calls = []
    monkeypatch.setattr("anime_stage.cli.run_stage", lambda **kw: calls.append(kw) or 0)
    make_repo(tmp_path / "code" / "one")
    assert main(["--repos-dir", str(tmp_path / "code")]) == 0
    assert calls[0]["mode"] == "grid" and calls[0]["repos"].watch.repos[0].label == "one"
    assert main(["--chars", "slime"]) == 0
    assert calls[1]["mode"] == "stage" and calls[1]["repos"] is None

    assert main(["--repos"]) == 1
    assert main(["--repos-dir", str(tmp_path / "nowhere")]) == 1
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "repos.toml").write_text('[[repo]]\npath = "/x"\ncharacter = "nobody"\n')
    assert main(["--repos"]) == 1
    errors = capsys.readouterr().err
    assert "no git repositories in repos.toml" in errors and "not a folder" in errors and "nobody" in errors
