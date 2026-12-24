"""A character's body in motion: everything that happens between the frames of a loop.

:class:`Performer` follows what its owner does (a :class:`Cue` per frame) and turns it into
believable movement:

* actions flow into each other: the old pose carries on with its momentum and fades out,
* figures turn around through the front view instead of flipping,
* legs advance with the distance covered, so feet do not slide,
* starting and stopping throws the weight back and forth, a sprint ends in a skid,
* hair, tails and cloth are simulated with the real velocity, jumps and landings included.

Once a loop has been running undisturbed for a while, the simulation glides onto the loop's
prepared frames and the figure costs next to nothing until something happens again.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Tuple

import numpy as np

from anime_stage.engine.character import BREEZE, LAG_NAMES, Character, Moment, RenderState
from anime_stage.engine.cel import resolve
from anime_stage.engine.motion import Motion
from anime_stage.engine.palette import NEUTRAL_LIGHT, Light
from anime_stage.engine.physics import Lag, Soft, Spring
from anime_stage.engine.pose import FLOATS, LIMBS, Pose, offset, smooth, values

_N = len(FLOATS)
_AT = {name: i for i, name in enumerate(FLOATS)}
_FLIPPED = [_AT[n] for n in ("dx", "lean", "bend", "head_tilt", "head_dx", "look")]
_FEET = (_AT["foot_n"], _AT["foot_f"])

MAX_STEP = 0.12  # longer gaps (hidden, paused) are not simulated
SETTLE_AFTER = 1.1  # seconds without a disturbance before gliding onto the prepared loop
SETTLE_FOR = 0.7
LANDING = 0.80  # seconds from touching down to standing again


@dataclass
class Cue:
    """What the figure is supposed to do right now, in design units and seconds."""

    action: str = "idle"
    start: float = 0.0  # changes whenever an action begins anew
    progress: float = 0.0
    facing: int = 1
    vx: float = 0.0  # real velocity over the stage, + to the right
    vy: float = 0.0  # + up
    air: Optional[float] = None
    landed: Optional[float] = None  # seconds since touching down in this action


def _mirrored(v: np.ndarray) -> np.ndarray:
    """The pose values of a figure as seen from the other side."""
    out = v.copy()
    out[_FLIPPED] *= -1.0
    out[list(_FEET)] = v[list(_FEET[::-1])]
    an, af, ln, lf = (v[_N + 2 * i : _N + 2 * i + 2] for i in range(len(LIMBS)))
    out[_N:] = np.concatenate((-af, -an, -lf, -ln))
    return out


class Performer:
    """One figure on stage."""

    def __init__(self, character: Character, blink_seed: float = 0.0) -> None:
        self.character = character
        self.blink_seed = blink_seed
        fig = character.figure
        self.soft, self.lag = Soft(fig.strands), Lag(LAG_NAMES)
        self.name = "idle"
        self.clock = 0.0  # position in the current motion, in cycles
        self.dir = 1  # which way the figure is drawn; follows `yaw`
        self.yaw = Spring(1.0, hz=3.4, damp=0.85)
        self.push = Spring(0.0, hz=2.4, damp=0.42)  # weight thrown by acceleration
        self.skid = Spring(0.0, hz=3.6, damp=0.9)
        self.settled = False
        self.quiet = 0.0
        self.pose: Optional[Pose] = None
        self._event: Tuple = ()
        self._shown = np.zeros(_N + 2 * len(LIMBS), dtype=np.float64)
        self._speed = np.zeros_like(self._shown)
        self._off = np.zeros_like(self._shown)
        self._off_v = np.zeros_like(self._shown)
        self._off_x: Dict[str, float] = {}
        self._hip = 0.0
        self._vx = 0.0
        self._progress = 0.0

    # ------------------------------------------------------------ following the owner
    def _phase(self, cue: Cue, m: Motion) -> float:
        if self.name == "jump":
            if cue.landed is not None:
                return 0.70 + 0.30 * min(1.0, cue.landed / LANDING)
            at = self.character.jump_phase(RenderState("jump", air=cue.air), exact=True)
            return min(0.14, cue.progress) if at is None else at  # still on the ground: winding up
        return self.clock % 1.0 if m.loop else max(0.0, min(1.0, cue.progress))

    def advance(self, dt: float, cue: Cue) -> None:
        """Move on by `dt` seconds."""
        name = cue.action if cue.action in self.character.motions else "idle"
        m = self.character.motions[name]
        dt = max(0.0, dt)
        if self.pose is None or dt > MAX_STEP:
            self._enter(name, cue, dt)
            return
        event = (name, cue.start, cue.air is None, cue.landed is None)
        fresh = event != self._event
        if fresh and event[:2] != self._event[:2]:
            self.clock = 0.0
        turning = cue.facing != self.dir or self.yaw.x * self.dir < 0.98
        accel = (cue.vx - self._vx) / dt if dt > 0.0 else 0.0
        restless = fresh or turning or not m.loop or cue.air is not None or abs(accel) > 60.0
        if m.travel > 0.0:
            pace = abs(cue.vx) / m.travel
            nominal = 1.0 / m.period
            self.clock += dt * max(0.55 * nominal, min(1.35 * nominal, pace))
        else:
            self.clock += dt / m.period
        if self.settled and not restless:
            self._vx = cue.vx
            return
        if dt <= 0.0 and not fresh:
            return
        if self.settled:
            self._wake()
        self.name, self._event = name, event
        self.quiet = 0.0 if restless else self.quiet + dt

        # Turning around passes through the front view, where both sides look alike.
        self.yaw.step(float(cue.facing), dt)
        flipped = self.yaw.x * self.dir < 0.0
        if flipped:
            self.dir = -self.dir
            self.soft.mirror()
            self.lag.mirror()
            self._shown = _mirrored(self._shown)
            self._speed = _mirrored(self._speed)

        target = m.fn(self._phase(cue, m))
        goal = np.array(values(target))
        if fresh or flipped:
            # Whatever the body was doing fades out instead of being cut off.
            assert self.pose is not None
            self._off = self._shown - goal
            self._off_v = np.clip(self._speed, -14.0, 14.0)
            for i in _AT["dy"], _AT["crouch"], _AT["dx"]:
                self._off_v[i] = max(-90.0, min(90.0, self._speed[i]))
            was = self.pose.x
            self._off_x = {k: was.get(k, 0.0) - target.x.get(k, 0.0) for k in set(was) | set(target.x)}
            jumped = self.pose.airborne != target.airborne
            if jumped:
                rig = self.character.figure.solve(offset(target, self._off.tolist(), {}))
                self._off[_AT["dy"]] += max(-16.0, min(16.0, self._hip - rig.hip[1]))
        rate = 26.0 if not m.loop else 15.0
        decay = math.exp(-rate * dt)
        k = (self._off_v + rate * self._off) * dt
        self._off, self._off_v = (self._off + k) * decay, (self._off_v - rate * k) * decay
        self._off_x = {n: v * decay for n, v in self._off_x.items() if abs(v) > 1e-3}

        pose = offset(target, self._off.tolist(), self._off_x)
        now = np.array(values(pose))
        self._speed = (now - self._shown) / dt if dt > 0.0 and not (fresh or flipped) else self._speed
        self._shown = now
        self._vx = cue.vx
        self.pose = self._weigh(pose, cue, accel, m, dt)
        self._simulate(cue, dt)
        if m.loop and not self.character.prepare(name):
            self.quiet = min(self.quiet, SETTLE_AFTER)  # nothing to glide onto yet
        if self.quiet >= SETTLE_AFTER + SETTLE_FOR and m.loop:
            self.settled = True

    def _weigh(self, pose: Pose, cue: Cue, accel: float, m: Motion, dt: float) -> Pose:
        """Add what the ground and momentum do to the body."""
        ahead = cue.vx * self.dir
        self.push.step(max(-0.20, min(0.20, accel * self.dir / 3200.0)), dt)
        lean = pose.lean + self.push.x
        turn = pose.turn * min(1.0, abs(self.yaw.x))
        sliding = m.travel <= 0.0 and cue.air is None and not pose.airborne and abs(ahead) > 25.0
        k = self.skid.step(math.copysign(smooth((abs(ahead) - 25.0) / 110.0), ahead) if sliding else 0.0, dt)
        hard = abs(k)
        if hard > 0.02 and not pose.airborne:
            return replace(
                pose, turn=turn, lean=lean - 0.26 * k, crouch=pose.crouch + 6.0 * hard, bend=pose.bend + 0.10 * k,
                leg_f=(pose.leg_f[0] + 0.34 * k, pose.leg_f[1] * (1.0 - hard)), leg_n=(pose.leg_n[0] + 0.10 * k, pose.leg_n[1]),
                foot_f=pose.foot_f + 0.18 * hard,
            )
        return replace(pose, turn=turn, lean=lean)

    def _simulate(self, cue: Cue, dt: float) -> None:
        fig = self.character.figure
        rig = fig.solve(self.pose)
        self._hip = rig.hip[1]
        v = (cue.vx * self.dir, cue.vy)
        self.soft.advance(self.soft.anchors(fig.anchors(rig)), dt, v, BREEZE)
        self.lag.advance(self.lag.places(fig.lag_points(rig)), dt, v)

    # ------------------------------------------------------------ prepared loops
    def _enter(self, name: str, cue: Cue, dt: float) -> None:
        """Appear in the middle of an action, without a history."""
        m = self.character.motions[name]
        if self._event[:2] != (name, cue.start):
            self.clock = 0.0
        self.name, self._event = name, (name, cue.start, cue.air is None, cue.landed is None)
        if m.loop:
            self.clock += min(dt, 3600.0) / m.period
        self.dir = 1 if cue.facing >= 0 else -1
        self.yaw.x, self.yaw.v = float(self.dir), 0.0
        self.push.x = self.push.v = self.skid.x = self.skid.v = 0.0
        self._off[:] = 0.0
        self._off_v[:] = 0.0
        self._off_x = {}
        self._speed[:] = 0.0
        self._vx = cue.vx
        self.pose = m.fn(self._phase(cue, m))
        self._shown = np.array(values(self.pose))
        # With a prepared loop there is nothing left to simulate; without one everything soft
        # starts out hanging still, which nobody has to wait for.
        self.settled = m.loop and self.character.ready(name)
        self.quiet = SETTLE_AFTER + SETTLE_FOR if self.settled else 0.0
        self._adopt(m, self.settled)

    def _adopt(self, m: Motion, prepared: bool = True) -> None:
        """Take over the state of the prepared loop, or start with everything soft at rest."""
        fig = self.character.figure
        phase = self.clock % 1.0 if m.loop else 0.0
        rig = fig.solve(self.pose)
        self._hip = rig.hip[1]
        self.soft.reset(self.soft.anchors(fig.anchors(rig)))
        if not prepared:
            self.soft.v[..., 0] += m.speed
            self.lag.reset(self.lag.places(fig.lag_points(rig)))
            self.lag.v[:, 0] += m.speed
            return
        loop = self.character.loop(self.name)
        dt = m.period / m.steps
        x = loop.soft_at(phase)
        self.soft.x = x
        speed = m.speed
        self.soft.v = (x - loop.soft_at(phase - 1.0 / m.steps)) / dt
        self.soft.v[..., 0] += speed
        places = self.lag.places(fig.lag_points(rig))
        self.lag.reset(places)
        off = loop.lag_at(phase)
        self.lag.x = places + np.array([off[n] for n in self.lag.names], dtype=np.float32)
        self.lag.v[:, 0] += speed

    def _wake(self) -> None:
        """Leave the prepared loop and simulate again from where it was."""
        m = self.character.motions[self.name]
        i = int(self.clock * m.steps) % m.steps
        self.pose = m.fn(m.phase(i))
        self._shown = np.array(values(self.pose))
        ahead = np.array(values(m.fn(m.phase((i + 1) % m.steps))))
        self._speed = (ahead - self._shown) / (m.period / m.steps)
        self._off[:] = 0.0
        self._off_v[:] = 0.0
        self._off_x = {}
        self._adopt(m)
        self.settled = False

    def moment(self) -> Moment:
        """The figure as it is now, gliding onto the prepared loop when all is quiet."""
        assert self.pose is not None
        m = self.character.motions[self.name]
        x, lag = self.soft.x, self.lag.offsets()
        k = smooth((self.quiet - SETTLE_AFTER) / SETTLE_FOR) if m.loop else 0.0
        if k > 0.0:
            loop = self.character.loop(self.name)
            x = x + (loop.soft_at(self.clock) - x) * k
            to = loop.lag_at(self.clock)
            lag = {n: (a[0] + (to[n][0] - a[0]) * k, a[1] + (to[n][1] - a[1]) * k) for n, a in lag.items()}
        return Moment(self.pose, x, lag)

    # ------------------------------------------------------------ drawing
    def render(self, size: int, t: float, expression: Optional[str] = None, talk: bool = False,
               squash: Tuple[float, float] = (1.0, 1.0), light: Light = NEUTRAL_LIGHT) -> np.ndarray:
        """Finished RGBA sprite, facing the way the figure faces."""
        ch = self.character
        m = ch.motions[self.name]
        assert self.pose is not None
        if self.dir < 0:
            light = replace(light, direction=-light.direction)
        state = RenderState(self.name, t, 0.0, expression, self.blink_seed, talk=talk, squash=squash)
        size = max(8, int(size))
        if self.settled:
            i = int(self.clock * m.steps + 1e-6) % m.steps
            sprite = ch.render_step(self.name, i, state, light, size)
        else:
            moment = self.moment()
            expr, blink, open_ = ch.face_of(state, moment.pose.expression, m)
            sprite = resolve(ch.draw(moment, expr, blink, open_, squash, light, size), ch.table, light)
        return np.ascontiguousarray(sprite[:, ::-1]) if self.dir < 0 else sprite


__all__: List[str] = ["Cue", "Performer"]
