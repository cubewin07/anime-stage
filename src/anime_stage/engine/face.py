"""Facial expressions: eyes x mouth x cheeks x face-fx, plus a natural blink scheduler."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass(frozen=True)
class Expression:
    eyes: str = "open"
    mouth: str = "small"
    cheek: Optional[str] = "soft"
    fx: Optional[str] = None
    blinks: bool = True


EXPRESSIONS: Dict[str, Expression] = {
    "neutral": Expression("open", "small"),
    "happy": Expression("open", "smile", "blush"),
    "joy": Expression("happy", "open", "blush"),
    "excited": Expression("star", "grin", "blush", "sparkle", blinks=False),
    "sleepy": Expression("sleepy", "small", "soft"),
    "asleep": Expression("closed", "sleep", "soft", blinks=False),
    "surprised": Expression("wide", "o", None, "sweat", blinks=False),
    "angry": Expression("angry", "frown", None, "anger", blinks=False),
    "smug": Expression("half", "cat", "soft"),
    "shy": Expression("half", "small", "blush", "sweat"),
    "timid": Expression("half", "small", "blush"),
    "focused": Expression("focused", "flat", None, blinks=False),
    "sad": Expression("teary", "frown", "soft"),
    "wink": Expression("wink", "grin", "blush", blinks=False),
    "sing": Expression("happy", "open", "blush", blinks=False),
    "calm": Expression("closed", "flat", None, None, blinks=False),
}


def expression(name: str) -> Expression:
    return EXPRESSIONS.get(name, EXPRESSIONS["neutral"])


def blink_state(t: float, seed: float = 0.0) -> Optional[str]:
    """Deterministic, irregular blinking: returns 'half'/'closed' during a blink, else None.

    Blinks happen every ~2.4-4.6s (varied by a hash of the interval index) and take ~0.16s,
    with an occasional quick double-blink.
    """
    period_base = 3.4
    k = math.floor((t + seed * 7.3) / period_base)
    jitter = (math.sin(k * 12.9898 + seed * 78.233) * 43758.5453) % 1.0
    start = k * period_base + jitter * 1.1 - seed * 7.3
    local = t - start
    if 0.0 <= local < 0.05 or 0.13 <= local < 0.17:
        return "half"
    if 0.05 <= local < 0.13:
        return "closed"
    if jitter > 0.72:  # double blink
        if 0.30 <= local < 0.36:
            return "closed"
    return None
