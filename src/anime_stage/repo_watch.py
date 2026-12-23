"""How your repositories are doing, read from local git.

A thread asks git every half a minute and works out one health state per repository. It only
reads: no fetch, no network, and no lock that could get in the way of your own git commands.
Drawing takes the latest answer and never waits for git.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from anime_stage.characters import get_config_dir

DAY = 86400.0
GIT_TIMEOUT = 20.0
DISCOVER_DEPTH = 3
SKIPPED_DIRS = {"node_modules", "vendor", "target", "build", "dist", "venv", "__pycache__"}
MAX_STATS = 300  # changed files whose age is looked up

# Health states. A paused or quiet repository is resting, never neglected.
THRIVING, BUSY, UNPUSHED, STEADY, DUSTY, PAUSED, UNREADABLE = (
    "thriving", "busy", "unpushed", "steady", "dusty", "paused", "unreadable",
)


class RepoConfigError(Exception):
    """repos.toml cannot be used."""


@dataclass(frozen=True)
class Repo:
    path: Path
    name: str = ""
    character: Optional[str] = None
    paused: bool = False
    # For the GitHub and related-repository stages, which do not exist yet.
    github: Optional[str] = None
    related: Tuple[str, ...] = ()

    @property
    def label(self) -> str:
        return self.name or self.path.name


@dataclass
class RepoConfig:
    repos: List[Repo] = field(default_factory=list)
    thriving_days: float = 2.0
    dusty_after_days: float = 14.0
    unpushed_after_days: float = 1.0
    waiting_pr_days: float = 3.0  # for the GitHub stage
    poll_seconds: float = 30.0
    hold_minutes: float = 1.0  # a new state must last this long before the character changes
    max_repos: int = 12


_NUMBERS = {  # setting -> smallest value
    "thriving_days": 0.0, "dusty_after_days": 0.0, "unpushed_after_days": 0.0, "waiting_pr_days": 0.0,
    "poll_seconds": 5.0, "hold_minutes": 0.0, "max_repos": 1,
}


def _text(value: Any, key: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RepoConfigError(f"{key} must be a text")
    return value.strip()


def parse_repo_config(raw: Dict[str, Any]) -> RepoConfig:
    """Check the values of repos.toml. Raises RepoConfigError with the key at fault."""
    config = RepoConfig()
    for key, value in raw.items():
        if key == "defaults":
            if not isinstance(value, dict):
                raise RepoConfigError("defaults must be a table")
            for name, number in value.items():
                if name not in _NUMBERS:
                    raise RepoConfigError(f"unknown setting defaults.{name}")
                if isinstance(number, bool) or not isinstance(number, (int, float)) or not number >= _NUMBERS[name]:
                    raise RepoConfigError(f"defaults.{name} must be a number from {_NUMBERS[name]:g}")
                setattr(config, name, int(number) if name == "max_repos" else float(number))
        elif key == "repo":
            if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
                raise RepoConfigError("write each repository as [[repo]]")
            for item in value:
                config.repos.append(_parse_repo(item))
        else:
            raise RepoConfigError(f"unknown setting {key}")
    seen = set()
    for repo in config.repos:
        if repo.path in seen:
            raise RepoConfigError(f"{repo.path} is listed twice")
        seen.add(repo.path)
    return config


def _parse_repo(item: Dict[str, Any]) -> Repo:
    if "path" not in item:
        raise RepoConfigError("every [[repo]] needs a path")
    values: Dict[str, Any] = {}
    for key, value in item.items():
        if key == "path":
            values["path"] = Path(_text(value, "path")).expanduser().resolve()
        elif key in ("name", "character", "github"):
            values[key] = _text(value, key)
        elif key == "paused":
            if not isinstance(value, bool):
                raise RepoConfigError("paused must be true or false")
            values[key] = value
        elif key == "related":
            if not isinstance(value, list) or not all(isinstance(name, str) for name in value):
                raise RepoConfigError("related must be a list of repositories")
            values[key] = tuple(value)
        else:
            raise RepoConfigError(f"unknown setting {key} in [[repo]]")
    return Repo(**values)


def load_repo_config() -> RepoConfig:
    """Read repos.toml from the config directory. A missing file is an empty config."""
    path = get_config_dir() / "repos.toml"
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return RepoConfig()
    except (OSError, UnicodeDecodeError) as e:
        raise RepoConfigError(f"{path}: {e}") from e
    try:
        import tomllib
    except ModuleNotFoundError:  # Python < 3.11
        import tomli as tomllib  # type: ignore[no-redef]
    try:
        return parse_repo_config(tomllib.loads(text))
    except (tomllib.TOMLDecodeError, RepoConfigError) as e:
        raise RepoConfigError(f"{path}: {e}") from e


# ---------------------------------------------------------------- finding repositories
def discover(root: Path, depth: int = DISCOVER_DEPTH) -> List[Path]:
    """Git repositories under `root`, by path. Worktrees and submodules (whose .git is a file)
    belong to a repository that is already in the list."""
    found: List[Path] = []

    def look(folder: Path, left: int) -> None:
        try:
            entries = [e for e in os.scandir(folder) if e.is_dir(follow_symlinks=False)]
        except OSError:
            return
        if any(e.name == ".git" for e in entries):
            found.append(folder)
            return
        if left > 0:
            for entry in sorted(entries, key=lambda e: e.name):
                if not entry.name.startswith(".") and entry.name not in SKIPPED_DIRS:
                    look(Path(entry.path), left - 1)

    look(root.expanduser().resolve(), depth)
    return found


def assign_characters(repos: Sequence[Repo], ids: Sequence[str]) -> List[str]:
    """A character for each repository: the configured one, else one that follows from its
    name, so it stays the same. Characters repeat only when there are more repositories."""
    chosen: List[Optional[str]] = [r.character if r.character in ids else None for r in repos]
    uses = {cid: chosen.count(cid) for cid in ids}
    for i in sorted(range(len(repos)), key=lambda i: repos[i].label):
        if chosen[i] is None:
            start = int.from_bytes(hashlib.sha256(repos[i].label.encode()).digest()[:4], "big") % len(ids)
            order = [ids[(start + step) % len(ids)] for step in range(len(ids))]
            chosen[i] = min(order, key=lambda cid: uses[cid])
            uses[chosen[i]] += 1
    return [cid for cid in chosen if cid is not None]


# ---------------------------------------------------------------- signals
@dataclass(frozen=True)
class Signals:
    """What git says about one repository. Times are Unix seconds."""

    head: str = ""
    branch: str = ""
    last_commit: Optional[float] = None  # on any local branch, so work in worktrees counts
    changed: int = 0  # files with uncommitted changes
    changed_at: Optional[float] = None  # when one of them was last written
    unpushed: int = 0  # commits of this branch that no remote has
    unpushed_since: Optional[float] = None
    behind: int = 0
    has_remote: bool = False


class GitError(Exception):
    pass


def _git(path: Path, *args: str) -> str:
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):  # set when started from a git hook
        env.pop(name, None)
    try:
        done = subprocess.run(
            # A repository's own fsmonitor setting can name a program; reading must not start it.
            ["git", "-C", str(path), "-c", "core.fsmonitor=false", *args],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=GIT_TIMEOUT, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GitError(str(e)) from e
    if done.returncode:
        raise GitError(f"git {args[0]} failed")
    return done.stdout.decode("utf-8", "replace")


def _times(text: str) -> List[float]:
    return [float(word) for word in text.split() if word.lstrip("-").isdigit()]


def last_commit_time(path: Path) -> Optional[float]:
    newest = _times(_git(
        path, "for-each-ref", "--sort=-committerdate", "--count=1", "--format=%(committerdate:unix)", "refs/heads"
    ))
    return newest[0] if newest else None


def _changed_paths(records: List[str]) -> List[str]:
    """Paths of `git status --porcelain=v2 -z`."""
    paths = []
    skip = False
    for record in records:
        if skip:  # the old name of a renamed file
            skip = False
        elif record[:2] == "1 ":
            paths.append(record.split(" ", 8)[8])
        elif record[:2] == "2 ":
            paths.append(record.split(" ", 9)[9])
            skip = True
        elif record[:2] == "u ":
            paths.append(record.split(" ", 10)[10])
        elif record[:2] == "? ":
            paths.append(record[2:])
    return paths


def read_signals(path: Path) -> Signals:
    """Ask git about a repository. Raises GitError if it cannot be read."""
    records = _git(path, "status", "--porcelain=v2", "--branch", "-z", "--ignore-submodules=dirty").split("\0")
    info: Dict[str, str] = {}
    for record in records:
        if record.startswith("# branch."):
            key, _, value = record[len("# branch."):].partition(" ")
            info[key] = value
    head = info.get("oid", "")
    head = "" if head == "(initial)" else head
    changed = _changed_paths(records)
    top = path
    if changed:
        top = Path(_git(path, "rev-parse", "--show-toplevel").rstrip("\n"))
    written = []
    for name in changed[:MAX_STATS]:
        for candidate in (top / name, (top / name).parent):  # a deleted file changed its folder
            try:
                written.append(candidate.lstat().st_mtime)
                break
            except OSError:
                pass
    unpushed: List[float] = []
    last = None
    has_remote = bool(_git(path, "for-each-ref", "--count=1", "--format=x", "refs/remotes").strip())
    if head:
        last = max(_times(_git(path, "log", "-1", "--format=%ct")) + [last_commit_time(path) or 0.0])
        if has_remote:
            unpushed = _times(_git(path, "log", "--max-count=999", "--format=%ct", "HEAD", "--not", "--remotes"))
    ahead_behind = info.get("ab", "").split()
    return Signals(
        head=head,
        branch="" if info.get("head") == "(detached)" else info.get("head", ""),
        last_commit=last,
        changed=len(changed),
        changed_at=max(written) if written else None,
        unpushed=len(unpushed),
        unpushed_since=min(unpushed) if unpushed else None,
        behind=abs(int(ahead_behind[1])) if len(ahead_behind) == 2 else 0,
        has_remote=has_remote,
    )


# ---------------------------------------------------------------- health
def health(signals: Optional[Signals], config: RepoConfig, now: float, paused: bool = False) -> str:
    """The state that these signals mean right now."""
    if paused:
        return PAUSED
    if signals is None:
        return UNREADABLE
    if signals.unpushed_since is not None and now - signals.unpushed_since > config.unpushed_after_days * DAY:
        return UNPUSHED
    if signals.changed and signals.changed_at is not None and now - signals.changed_at < DAY:
        return BUSY
    age = now - signals.last_commit if signals.last_commit is not None else None
    if age is not None and age < config.thriving_days * DAY:
        return THRIVING
    if age is not None and age > config.dusty_after_days * DAY:
        return DUSTY
    return STEADY


@dataclass(frozen=True)
class RepoHealth:
    """One repository as the stage shows it."""

    repo: Repo
    state: str
    signals: Optional[Signals] = None
    commits: int = 0  # how often a new commit was seen since the start
    pushes: int = 0
    # A state that has to last before it replaces `state`, and since when it does.
    next_state: Optional[str] = None
    next_since: float = 0.0


def advance(
    before: Optional[RepoHealth], repo: Repo, signals: Optional[Signals], config: RepoConfig, now: float
) -> RepoHealth:
    """Take in new signals. States do not flicker: a new one must hold for `hold_minutes`."""
    state = health(signals, config, now, repo.paused)
    if before is None:
        return RepoHealth(repo, state, signals)
    old = before.signals
    commits, pushes = before.commits, before.pushes
    if old is not None and signals is not None and old.branch == signals.branch:
        moved = signals.head != old.head and (signals.last_commit or 0) >= (old.last_commit or 0)
        # A pull moves the branch, too, but it brings nothing that still has to be pushed.
        if moved and (signals.unpushed > old.unpushed or not signals.has_remote):
            commits += 1
        elif old.unpushed and not signals.unpushed and signals.head == old.head:
            pushes += 1
    result = replace(before, signals=signals, commits=commits, pushes=pushes)
    if state == before.state:
        return replace(result, next_state=None)
    pushed = before.state == UNPUSHED and signals is not None and not signals.unpushed
    since = before.next_since if before.next_state == state else now
    if pushed or now - since >= config.hold_minutes * 60.0:  # what is pushed stays pushed
        return replace(result, state=state, next_state=None)
    return replace(result, next_state=state, next_since=since)


class RepoWatch:
    """Reads the repositories in a thread. `latest` never waits."""

    def __init__(
        self,
        repos: Sequence[Repo],
        config: RepoConfig,
        read: Callable[[Path], Signals] = read_signals,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.repos = list(repos)
        self.config = config
        self._read = read
        self._clock = clock
        self._stop = threading.Event()
        self._latest: List[Optional[RepoHealth]] = [None] * len(self.repos)
        self._thread: Optional[threading.Thread] = None

    @property
    def latest(self) -> List[Optional[RepoHealth]]:
        """One per repository, None until it has been read. The list is replaced, never changed."""
        return self._latest

    def _signals(self, repo: Repo) -> Optional[Signals]:
        try:
            return self._read(repo.path)
        except (GitError, OSError, ValueError):
            return None

    def scan(self) -> None:
        with ThreadPoolExecutor(max_workers=4) as pool:
            found = list(pool.map(self._signals, self.repos))
        now = self._clock()
        self._latest = [
            advance(before, repo, signals, self.config, now)
            for before, repo, signals in zip(self._latest, self.repos, found)
        ]

    def _run(self) -> None:
        while not self._stop.is_set():
            self.scan()
            self._stop.wait(self.config.poll_seconds)

    def __enter__(self) -> "RepoWatch":
        self._thread = threading.Thread(target=self._run, name="repos", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()


def choose_repos(config: RepoConfig, folder: Optional[Path], use_config: bool) -> Tuple[List[Repo], int]:
    """The repositories to show, and how many were left out.

    With `folder`, everything found in it, with the settings that repos.toml has for it.
    When there are too many, those from repos.toml and those with the newest commits stay.
    """
    repos = list(config.repos) if use_config else []
    if folder is not None:
        known = {repo.path: repo for repo in config.repos}
        listed = {repo.path for repo in repos}
        repos += [known.get(path, Repo(path)) for path in discover(folder) if path not in listed]
    if len(repos) <= config.max_repos:
        return repos, 0
    configured = {repo.path for repo in config.repos}

    def newest(repo: Repo) -> float:
        try:
            return last_commit_time(repo.path) or 0.0
        except GitError:
            return 0.0

    with ThreadPoolExecutor(max_workers=8) as pool:
        ages = list(pool.map(newest, repos))
    ranked = sorted(range(len(repos)), key=lambda i: (repos[i].path not in configured, -ages[i]))
    kept = sorted(ranked[: config.max_repos])
    return [repos[i] for i in kept], len(repos) - len(kept)
