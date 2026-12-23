"""What buddies remember between runs: when you met, your last visit, pets and friendship."""

from __future__ import annotations

import json
import math
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Optional, Set, Tuple

from anime_stage.characters import get_config_dir

DAY_S = 24 * 3600

# Friendship grows with time spent together, not with holding a key: a day adds DAILY_CAP
# at most, so the last level takes about two weeks.
DAILY_CAP = 20
NEW_DAY, PET, WIN = 5, 1, 2
LEVELS: Tuple[Tuple[int, str], ...] = (
    (0, "new friend"),
    (15, "friend"),
    (50, "good friend"),
    (120, "best friend"),
    (260, "inseparable"),
)


def level_of(friendship: int) -> int:
    """0 (new friend) to 4 (inseparable)."""
    return max(i for i, (need, _) in enumerate(LEVELS) if friendship >= need)


@dataclass
class BuddyRecord:
    met: float
    last_seen: float
    pets: int = 0
    friendship: int = 0
    day: int = 0  # the last day together, as an ordinal
    today: int = 0  # friendship gained on that day
    hatched: bool = True

    @property
    def level(self) -> int:
        return level_of(self.friendship)


def _parse(raw: object) -> Dict[str, BuddyRecord]:
    records = {}
    buddies = raw.get("buddies") if isinstance(raw, dict) else None
    for cid, rec in (buddies if isinstance(buddies, dict) else {}).items():
        try:
            met, last_seen = float(rec["met"]), float(rec["last_seen"])
            if not (math.isfinite(met) and math.isfinite(last_seen)):
                continue
            records[str(cid)] = BuddyRecord(
                met=met, last_seen=last_seen, hatched=rec.get("hatched") is not False,
                **{k: max(0, int(rec.get(k, 0))) for k in ("pets", "friendship", "day", "today")},
            )
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            continue  # this one has just met you
    return records


@dataclass
class BuddyMemory:
    """A small JSON file. If it cannot be read or written, buddies have just met you."""

    path: Path = field(default_factory=lambda: get_config_dir() / "buddies.json")
    clock: Callable[[], float] = time.time
    records: Dict[str, BuddyRecord] = field(default_factory=dict)
    _saved: Dict[str, BuddyRecord] = field(default_factory=dict)  # as last read or written here
    _changed: Set[str] = field(default_factory=set)

    @classmethod
    def load(cls, path: Optional[Path] = None, clock: Callable[[], float] = time.time) -> "BuddyMemory":
        memory = cls(clock=clock) if path is None else cls(path=path, clock=clock)
        memory.records = memory._read()
        memory._saved = {cid: replace(rec) for cid, rec in memory.records.items()}
        return memory

    def _read(self) -> Dict[str, BuddyRecord]:
        try:
            return _parse(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError, RecursionError):
            return {}

    def knows(self, char_id: str) -> bool:
        """Whether you have met, and not only its egg."""
        return char_id in self.records and self.records[char_id].hatched

    def days_away(self, char_id: str) -> float:
        rec = self.records.get(char_id)
        return 0.0 if rec is None else max(0.0, (self.clock() - rec.last_seen) / DAY_S)

    def meet(self, char_id: str) -> BuddyRecord:
        """Note that this buddy is on screen now. Creates it on the first meeting."""
        now = self.clock()
        rec = self.records.setdefault(char_id, BuddyRecord(met=now, last_seen=now))
        rec.last_seen = now
        self._changed.add(char_id)
        day = datetime.fromtimestamp(now).toordinal()
        if rec.day != day:
            rec.day, rec.today = day, 0
            self._grow(rec, NEW_DAY)
        return rec

    def hatch(self, char_id: str, done: bool) -> None:
        self.meet(char_id).hatched = done

    @staticmethod
    def _grow(rec: BuddyRecord, points: int) -> None:
        points = max(0, min(points, DAILY_CAP - rec.today))
        rec.today += points
        rec.friendship += points

    def pet(self, char_id: str) -> BuddyRecord:
        rec = self.meet(char_id)
        rec.pets += 1
        self._grow(rec, PET)
        return rec

    def win(self, char_id: str) -> BuddyRecord:
        """You had a success together, such as passing tests."""
        rec = self.meet(char_id)
        self._grow(rec, WIN)
        return rec

    def _merged(self, cid: str, stored: Optional[BuddyRecord]) -> BuddyRecord:
        """Add what happened here since the last save to what is stored now."""
        mine = self.records[cid]
        if stored is None:
            return replace(mine)
        before = self._saved.get(cid) or BuddyRecord(met=mine.met, last_seen=mine.last_seen)
        gained = mine.friendship - before.friendship
        out = replace(
            stored,
            met=min(stored.met, mine.met),
            last_seen=max(stored.last_seen, mine.last_seen),
            pets=stored.pets + mine.pets - before.pets,
            hatched=stored.hatched or mine.hatched,
        )
        if stored.day < mine.day:
            out.day, out.today = mine.day, 0
        elif before.day != mine.day:
            gained -= NEW_DAY  # the other one has counted this day already
        self._grow(out, gained)
        return out

    def save(self) -> bool:
        if not self._changed:
            return True
        # Another anime-stage, in the next pane, may have saved in the meantime.
        records = self._read()
        merged = {cid: self._merged(cid, records.get(cid)) for cid in self._changed}
        records.update(merged)
        payload = {"version": 1, "buddies": {cid: asdict(rec) for cid, rec in sorted(records.items())}}
        tmp = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".buddies-", suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
            os.replace(tmp, self.path)
        except OSError:
            if tmp is not None and os.path.exists(tmp):
                os.unlink(tmp)
            return False
        for cid, rec in merged.items():
            vars(self.records[cid]).update(vars(rec))  # in place: buddies on screen hold these
            self._saved[cid] = rec
        self._changed.clear()
        return True
