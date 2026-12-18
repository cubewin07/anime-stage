"""What companions remember between runs: when you met, when they last saw you, pets."""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Optional

DAY_S = 24 * 3600


def default_memory_path() -> Path:
    override = os.environ.get("ANIME_STAGE_CONFIG_DIR")
    base = Path(override).expanduser() if override else Path("~/.config/anime-stage").expanduser()
    return base / "buddies.json"


@dataclass
class BuddyRecord:
    met: float
    last_seen: float
    pets: int = 0


@dataclass
class BuddyMemory:
    """A tiny JSON store; every failure degrades to "we just met" rather than crashing."""

    path: Path = field(default_factory=default_memory_path)
    clock: Callable[[], float] = time.time
    records: Dict[str, BuddyRecord] = field(default_factory=dict)
    dirty: bool = False

    @classmethod
    def load(cls, path: Optional[Path] = None, clock: Callable[[], float] = time.time) -> "BuddyMemory":
        mem = cls(path=path or default_memory_path(), clock=clock)
        try:
            raw = json.loads(mem.path.read_text(encoding="utf-8"))
            for cid, rec in (raw.get("buddies") or {}).items():
                mem.records[str(cid)] = BuddyRecord(
                    met=float(rec.get("met", 0.0)),
                    last_seen=float(rec.get("last_seen", 0.0)),
                    pets=int(rec.get("pets", 0)),
                )
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        return mem

    def knows(self, char_id: str) -> bool:
        return char_id in self.records

    def get(self, char_id: str) -> Optional[BuddyRecord]:
        return self.records.get(char_id)

    def days_away(self, char_id: str) -> float:
        rec = self.records.get(char_id)
        return 0.0 if rec is None else max(0.0, (self.clock() - rec.last_seen) / DAY_S)

    def meet(self, char_id: str) -> BuddyRecord:
        """Record that this companion is on screen now (creating it on first meeting)."""
        now = self.clock()
        rec = self.records.get(char_id)
        if rec is None:
            rec = BuddyRecord(met=now, last_seen=now)
            self.records[char_id] = rec
        else:
            rec.last_seen = now
        self.dirty = True
        return rec

    def pet(self, char_id: str) -> int:
        rec = self.meet(char_id)
        rec.pets += 1
        return rec.pets

    def save(self) -> bool:
        if not self.dirty:
            return True
        payload = {
            "version": 1,
            "buddies": {
                cid: {"met": r.met, "last_seen": r.last_seen, "pets": r.pets}
                for cid, r in sorted(self.records.items())
            },
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), prefix=".buddies-", suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
            os.replace(tmp, self.path)
        except OSError:
            return False
        self.dirty = False
        return True
