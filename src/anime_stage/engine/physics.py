"""Soft-body physics: hair, tails, scarves and cloth as damped strands, and single springs.

A :class:`Strand` is a chain of nodes hanging from an anchor on the body.  It has a shape it
likes to rest in, held firmly at the root and loosely at the tip, and it feels gravity-like
sag, air resistance and wind.  Because only the anchors are driven, everything that makes
motion look alive follows by itself: tips lag behind, overshoot, swing out in a turn, float
up in a fall and stream back in a run.

All strands of a figure are integrated together as one array.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

Point = Tuple[float, float]
Anchor = Tuple[float, float, float]  # x, y, direction (0 = hanging down, + toward +x)

STEP = 1.0 / 60.0  # longest integration step in seconds
MAX_SPEED = 900.0  # design units per second; keeps violent moves from exploding


@dataclass(frozen=True)
class Strand:
    """How one soft part behaves.

    length  in design units
    nodes   points along it, including the anchor
    root    how fast the root springs back to its rest shape, in Hz
    tip     the same at the tip; a big root/tip ratio makes a whip, a small one a rod
    damp    damping ratio: 0.2 keeps swinging, 1.0 returns without overshoot
    curl    how much the rest shape turns along its length (radians)
    hook    extra turn concentrated at the tip (radians)
    drag    how strongly it is held back by the air (streams behind when moving)
    wind    how much the breeze plays with it
    """

    length: float
    nodes: int = 7
    root: float = 4.5
    tip: float = 1.5
    damp: float = 0.30
    curl: float = 0.0
    hook: float = 0.0
    drag: float = 1.0
    wind: float = 1.0


class Soft:
    """The simulated state of all strands of one figure, in drawing space.

    Positions are relative to the figure; velocities are in the world.  So a figure that
    starts to run leaves its hair behind although nobody told the hair about it.
    """

    def __init__(self, strands: Mapping[str, Strand]) -> None:
        self.names = list(strands)
        self.specs = [strands[n] for n in self.names]
        self.index = {n: i for i, n in enumerate(self.names)}
        c = len(self.specs)
        n = self.n = max((s.nodes for s in self.specs), default=2)
        self.count = [s.nodes for s in self.specs]
        t = np.zeros((c, n), dtype=np.float32)
        self.seg = np.zeros((c, 1), dtype=np.float32)
        k = np.zeros((c, n, 1), dtype=np.float32)
        damp = np.zeros((c, n, 1), dtype=np.float32)
        bend = np.zeros((c, n - 1), dtype=np.float32)
        air = np.zeros((c, n, 1), dtype=np.float32)
        breeze = np.zeros((c, n), dtype=np.float32)
        for i, s in enumerate(self.specs):
            t[i] = np.minimum(1.0, np.arange(n) / (s.nodes - 1))
            self.seg[i] = s.length / (s.nodes - 1)
            w = 2.0 * math.pi * (s.root * (s.tip / s.root) ** t[i] ** 0.6)
            k[i, :, 0] = w * w
            damp[i, :, 0] = 2.0 * s.damp * w
            mid = (t[i, 1:] + t[i, :-1]) * 0.5
            bend[i] = s.curl * mid + s.hook * mid**4
            air[i, :, 0] = s.drag * (0.4 + 2.2 * t[i])
            breeze[i] = s.wind * t[i] ** 1.5
        self.k, self.damp, self.bend, self.air, self.breeze = k, damp, bend, air, breeze
        self.phase = np.arange(c, dtype=np.float32)[:, None] * 1.7 - 4.2 * t
        self.x = np.zeros((c, n, 2), dtype=np.float32)
        self.v = np.zeros((c, n, 2), dtype=np.float32)
        self.clock = 0.0
        self._last: Optional[np.ndarray] = None
        self._twins = self._pair_up()

    def _pair_up(self) -> List[int]:
        """For every strand the one that takes its place when the figure turns around:
        the near lock becomes the far one, the left end of a skirt the right end."""
        groups: Dict[str, List[int]] = {}
        for i, name in enumerate(self.names):
            groups.setdefault(name.rstrip("0123456789"), []).append(i)
        twins = list(range(len(self.names)))
        for stem, group in groups.items():
            other = {"_n": "_f", "_f": "_n"}.get(stem[-2:])
            across = groups.get(stem[:-2] + other) if other else None
            for i, j in zip(group, across or reversed(group)):
                twins[i] = j
        return twins

    # ------------------------------------------------------------ shapes
    def anchors(self, where: Mapping[str, Anchor]) -> np.ndarray:
        return np.array([where[n] for n in self.names], dtype=np.float32).reshape(-1, 3)

    def rest(self, anchors: np.ndarray) -> np.ndarray:
        """Node positions if nothing moved."""
        ang = anchors[:, 2:3] + self.bend
        out = np.empty((len(self.names), self.n, 2), dtype=np.float32)
        out[:, 0] = anchors[:, :2]
        out[:, 1:, 0] = anchors[:, 0:1] + np.cumsum(np.sin(ang) * self.seg, axis=1)
        out[:, 1:, 1] = anchors[:, 1:2] - np.cumsum(np.cos(ang) * self.seg, axis=1)
        return out

    def reset(self, anchors: np.ndarray) -> None:
        self.x = self.rest(anchors)
        self.v = np.zeros_like(self.x)
        self._last = anchors.copy()

    def lines(self) -> Dict[str, np.ndarray]:
        return self.split(self.x)

    def split(self, x: np.ndarray) -> Dict[str, np.ndarray]:
        return {n: x[i, : self.count[i]] for i, n in enumerate(self.names)}

    def mirror(self) -> None:
        """The figure turned around: what is drawn mirrored now has to stay put in the world."""
        self.x, self.v = self.x[self._twins], self.v[self._twins]
        self.x[..., 0] *= -1.0
        self.v[..., 0] *= -1.0
        if self._last is not None:
            self._last = self._last[self._twins] * np.array((-1.0, 1.0, -1.0), dtype=np.float32)

    # ------------------------------------------------------------ motion
    def advance(self, anchors: np.ndarray, dt: float, velocity: Point = (0.0, 0.0), breeze: float = 0.0) -> None:
        """Move on by dt while the anchors travel to `anchors` and the figure moves at `velocity`."""
        if not self.names or dt <= 0.0:
            return
        if self._last is None:
            self.reset(anchors)
        assert self._last is not None
        steps = max(1, int(math.ceil(dt / STEP - 1e-6)))
        h = dt / steps
        body = np.array(velocity, dtype=np.float32)
        start = self._last
        x, v = self.x, self.v
        for i in range(1, steps + 1):
            now = start + (anchors - start) * (i / steps)
            rest = self.rest(now)
            self.clock += h
            rel = v - body
            a = self.k * (rest - x) - self.damp * rel - self.air * v
            if breeze:
                gust = 0.65 + 0.35 * math.sin(self.clock * 0.9)
                a[..., 0] += breeze * self.breeze * (gust + 1.3 * np.sin(self.clock * 3.1 + self.phase))
                a[..., 1] += 0.6 * breeze * self.breeze * np.sin(self.clock * 4.3 + self.phase * 1.3)
            v = v + a * h
            np.clip(v, -MAX_SPEED, MAX_SPEED, out=v)
            new = x + (v - body) * h
            new[:, 0] = now[:, :2]
            # Strands do not stretch, and they do not sink into the floor.
            for j in range(1, self.n):
                d = new[:, j] - new[:, j - 1]
                ln = np.sqrt(d[:, 0:1] ** 2 + d[:, 1:2] ** 2) + 1e-5
                new[:, j] = new[:, j - 1] + d * (self.seg / ln)
            np.maximum(new[..., 1], 0.8, out=new[..., 1])
            v = (new - x) / h + body
            x = new
        self.x, self.v = x, v
        self._last = anchors.copy()


class Spring:
    """A damped spring that follows a target: overshoots, then settles."""

    __slots__ = ("x", "v", "w", "z")

    def __init__(self, x: float = 0.0, hz: float = 3.0, damp: float = 0.4) -> None:
        self.x, self.v = x, 0.0
        self.w, self.z = 2.0 * math.pi * hz, damp

    def step(self, target: float, dt: float) -> float:
        n = max(1, int(math.ceil(dt / STEP - 1e-6)))
        h = dt / n
        for _ in range(n):
            self.v += (self.w * self.w * (target - self.x) - 2.0 * self.z * self.w * self.v) * h
            self.x += self.v * h
        return self.x


class Lag:
    """Points that trail behind places on the body, for parts too short to be strands.

    ``offset[name]`` is how far the part is pulled away from where it would rest.
    """

    LIMIT = 6.0

    def __init__(self, names: Sequence[str], hz: float = 2.6, damp: float = 0.26) -> None:
        self.names = list(names)
        self.w, self.z = 2.0 * math.pi * hz, damp
        self.x = np.zeros((len(self.names), 2), dtype=np.float32)
        self.v = np.zeros_like(self.x)
        self.last: Optional[np.ndarray] = None

    def places(self, where: Mapping[str, Point]) -> np.ndarray:
        return np.array([where[n] for n in self.names], dtype=np.float32)

    def reset(self, places: np.ndarray) -> None:
        self.x = places.copy()
        self.v = np.zeros_like(self.x)
        self.last = places.copy()

    def mirror(self) -> None:
        self.x[:, 0] *= -1.0
        self.v[:, 0] *= -1.0
        if self.last is not None:
            self.last[:, 0] *= -1.0

    def advance(self, places: np.ndarray, dt: float, velocity: Point = (0.0, 0.0)) -> None:
        if self.last is None:
            self.reset(places)
        assert self.last is not None
        steps = max(1, int(math.ceil(dt / STEP - 1e-6)))
        h = dt / steps
        body = np.array(velocity, dtype=np.float32)
        start = self.last
        for i in range(1, steps + 1):
            now = start + (places - start) * (i / steps)
            self.v += (self.w * self.w * (now - self.x) - 2.0 * self.z * self.w * (self.v - body)
                       - 0.9 * self.v) * h
            self.x += (self.v - body) * h
            d = self.x - now
            far = np.sqrt((d * d).sum(axis=1, keepdims=True)) + 1e-5
            self.x = now + d * np.minimum(1.0, self.LIMIT / far)
        self.last = places.copy()

    def offsets(self) -> Dict[str, Point]:
        assert self.last is not None
        d = self.x - self.last
        return {n: (float(d[i, 0]), float(d[i, 1])) for i, n in enumerate(self.names)}


def interpolate(frames: Sequence[np.ndarray], phase: float) -> np.ndarray:
    """A frame of a looping sequence at a fractional position."""
    n = len(frames)
    f = (phase % 1.0) * n
    i = int(f) % n
    k = f - int(f)
    return frames[i] * (1.0 - k) + frames[(i + 1) % n] * k


def fan(name: str, count: int, strand: Strand) -> Dict[str, Strand]:
    """`count` alike strands named name0, name1, ... (skirts, capes, sleeves, manes)."""
    return {f"{name}{i}": strand for i in range(count)}


def names(name: str, count: int) -> List[str]:
    return [f"{name}{i}" for i in range(count)]
