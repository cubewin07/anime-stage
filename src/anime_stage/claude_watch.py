"""Follow the newest local Claude Code session so companions can react to it.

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
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional, Tuple

EVENT_KINDS = ("prompt", "edit", "bash", "test", "commit", "error", "done", "pr")

_EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
_TEST_RE = re.compile(r"\b(pytest|unittest|jest|vitest|mocha|rspec|go test|cargo test|npm (run )?test|pnpm test|yarn test|make test|tox)\b")
_COMMIT_RE = re.compile(r"\bgit\s+(commit|push)\b")
ACTIVE_WINDOW_S = 15 * 60  # only follow sessions touched in the last 15 minutes
RESCAN_S = 10.0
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


class ClaudeSessionWatcher:
    """Tail the most recently active Claude Code transcript, newest lines only."""

    def __init__(
        self,
        projects_dir: Optional[Path] = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.projects_dir = projects_dir or default_projects_dir()
        self.clock = clock
        self.path: Optional[Path] = None
        self._offset = 0
        self._partial = b""
        self._last_scan = -1e18

    def _newest(self) -> Optional[Tuple[Path, float]]:
        best: Optional[Tuple[Path, float]] = None
        try:
            projects = list(self.projects_dir.iterdir())
        except OSError:
            return None
        for project in projects:
            try:
                for path in project.glob("*.jsonl"):
                    mtime = path.stat().st_mtime
                    if best is None or mtime > best[1]:
                        best = (path, mtime)
            except OSError:
                continue
        return best

    def poll(self) -> List[SessionEvent]:
        """Return events written since the last poll (nothing from before attaching)."""
        now = self.clock()
        if now - self._last_scan >= RESCAN_S:
            self._last_scan = now
            newest = self._newest()
            if newest is not None and now - newest[1] <= ACTIVE_WINDOW_S and newest[0] != self.path:
                self.path = newest[0]
                self._partial = b""
                try:
                    self._offset = self.path.stat().st_size  # start at the end: no replaying history
                except OSError:
                    self.path = None
                return []
        if self.path is None:
            return []
        try:
            size = self.path.stat().st_size
            if size < self._offset:  # truncated or replaced
                self._offset = 0
                self._partial = b""
            if size == self._offset:
                return []
            with self.path.open("rb") as fh:
                fh.seek(self._offset)
                chunk = fh.read(min(MAX_READ, size - self._offset))
        except OSError:
            return []
        self._offset += len(chunk)
        lines = (self._partial + chunk).split(b"\n")
        self._partial = lines.pop()
        events: List[SessionEvent] = []
        for line in lines:
            if line.strip():
                events.extend(events_from_line(line.decode("utf-8", errors="replace")))
        return events
