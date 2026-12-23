"""Follow your local Claude Code sessions so companions can react to it.

The /buddy companion comments on what happens in your Claude Code session. This
watcher gives buddies the same awareness where Pulse does not, by tailing the transcript Claude Code
writes under ``~/.claude/projects/<project>/<session>.jsonl`` (or
``$CLAUDE_CONFIG_DIR/projects``). It only reads local files, never sends anything
anywhere, and never shows transcript content on screen: it turns new lines into a
handful of coarse events (an edit happened, a tool failed, the turn ended...).
Prompt text is kept only long enough to check whether you called a companion by name.
"""

from __future__ import annotations

import json
import math
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

EVENT_KINDS = ("prompt", "edit", "bash", "test", "commit", "error", "done", "pr")

_EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
_TEST_RE = re.compile(r"\b(pytest|unittest|jest|vitest|mocha|rspec|go test|cargo test|npm (run )?test|pnpm test|yarn test|make test|tox)\b")
_COMMIT_RE = re.compile(r"\bgit\s+(commit|push)\b")
ACTIVE_WINDOW_S = 15 * 60  # only follow sessions touched in the last 15 minutes
RESCAN_S = 10.0
STALE_S = 30.0  # older news is not worth a remark
_TIMESTAMP_RE = re.compile(rb'"timestamp"\s*:\s*"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)[^"]*Z"')
MAX_READ = 512 * 1024


@dataclass(frozen=True)
class SessionEvent:
    kind: str
    text: str = ""  # prompt text for "prompt" events (name detection only), else ""


def default_projects_dir() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    root = Path(base).expanduser() if base else Path("~/.claude").expanduser()
    return root / "projects"


def events_from_line(line: str) -> List[SessionEvent]:
    """Turn one transcript JSON line into zero or more coarse events."""
    try:
        record = json.loads(line)
    except (ValueError, TypeError):
        return []
    if not isinstance(record, dict) or record.get("isSidechain"):
        return []
    if record.get("isMeta") or record.get("isCompactSummary"):
        return []  # written by Claude Code, not by you
    kind = record.get("type")
    if kind == "pr-link":
        return [SessionEvent("pr")]
    message = record.get("message")
    if not isinstance(message, dict):
        return []
    content = message.get("content")
    out: List[SessionEvent] = []

    if kind == "user":
        if isinstance(content, str):
            if content.strip() and not content.lstrip().startswith("<"):
                out.append(SessionEvent("prompt", content[:2000]))
        elif isinstance(content, list):
            texts = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_result" and block.get("is_error"):
                    out.append(SessionEvent("error"))
                elif block.get("type") == "text" and isinstance(block.get("text"), str):
                    texts.append(block["text"])
            joined = " ".join(texts).strip()
            if joined and not joined.startswith("<"):
                out.append(SessionEvent("prompt", joined[:2000]))
    elif kind == "assistant" and isinstance(content, list):
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = block.get("name", "")
            tool_input = block.get("input") if isinstance(block.get("input"), dict) else {}
            if name in _EDIT_TOOLS:
                out.append(SessionEvent("edit"))
            elif name == "Bash":
                command = str(tool_input.get("command", ""))
                if _COMMIT_RE.search(command):
                    out.append(SessionEvent("commit"))
                elif _TEST_RE.search(command):
                    out.append(SessionEvent("test"))
                else:
                    out.append(SessionEvent("bash"))
        if message.get("stop_reason") == "end_turn":
            out.append(SessionEvent("done"))
    return out


def _age(line: bytes, now: float) -> float:
    """Seconds since a transcript line was written, or 0 if it does not say."""
    found = _TIMESTAMP_RE.search(line)
    if found is None:
        return 0.0
    try:
        when = datetime.strptime(found.group(1).decode(), "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return 0.0
    return now - when.replace(tzinfo=timezone.utc).timestamp()


@dataclass
class _Tail:
    offset: int
    partial: bytes = b""


class ClaudeSessionWatcher:
    """Tail the Claude Code transcripts that are in use, newest lines only."""

    def __init__(
        self,
        projects_dir: Optional[Path] = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.projects_dir = projects_dir or default_projects_dir()
        self.clock = clock
        self._tails: Dict[Path, _Tail] = {}
        self._sizes: Optional[Dict[Path, int]] = None  # of all transcripts at the last scan
        self._last_scan = self._last_poll = -math.inf

    def _transcripts(self) -> Dict[Path, os.stat_result]:
        found: Dict[Path, os.stat_result] = {}
        try:
            projects = list(self.projects_dir.iterdir())
        except OSError:
            return found
        for project in projects:
            try:
                for path in project.glob("*.jsonl"):
                    found[path] = path.stat()
            except OSError:
                continue
        return found

    def _scan(self, now: float) -> None:
        """Pick up sessions that were started or resumed since the last scan."""
        found = self._transcripts()
        active = {path for path, st in found.items() if now - st.st_mtime <= ACTIVE_WINDOW_S}
        self._tails = {path: tail for path, tail in self._tails.items() if path in active}
        for path in active - set(self._tails):
            # Start where the file ended at the last scan: a new one is read from the top.
            size = found[path].st_size
            self._tails[path] = _Tail(size if self._sizes is None else min(size, self._sizes.get(path, 0)))
        self._sizes = {path: st.st_size for path, st in found.items()}

    def poll(self) -> List[SessionEvent]:
        """Return events written since the last poll (nothing from before attaching)."""
        now = self.clock()
        if now - self._last_poll > STALE_S:  # nobody listened for a while: that is old news
            self._tails, self._sizes, self._last_scan = {}, None, -math.inf
        self._last_poll = now
        if now - self._last_scan >= RESCAN_S:
            self._last_scan = now
            self._scan(now)
        events: List[SessionEvent] = []
        for path, tail in self._tails.items():
            for line in self._new_lines(path, tail):
                if line.strip() and _age(line, now) <= STALE_S:
                    events.extend(events_from_line(line.decode("utf-8", errors="replace")))
        return events

    @staticmethod
    def _new_lines(path: Path, tail: _Tail) -> List[bytes]:
        try:
            size = path.stat().st_size
            if size < tail.offset:  # truncated or replaced
                tail.offset, tail.partial = 0, b""
            if size == tail.offset:
                return []
            if size - tail.offset > MAX_READ:  # only the end matters
                tail.offset, tail.partial = size - MAX_READ, b""
            with path.open("rb") as fh:
                fh.seek(tail.offset)
                chunk = fh.read(size - tail.offset)
        except OSError:
            return []
        tail.offset += len(chunk)
        lines = (tail.partial + chunk).split(b"\n")
        tail.partial = lines.pop()
        return lines
