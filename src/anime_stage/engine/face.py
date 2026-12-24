"""Facial expressions, a natural blink scheduler, and the pixel patterns faces are made of.

Eyes and mouths are not scaled shapes.  They are built directly on the pixel grid for the
exact size a face has on screen, the way a pixel artist would redraw them for every size.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Expression:
    eyes: str = "open"
    mouth: str = "small"
    cheek: Optional[str] = None
    fx: Optional[str] = None
    blinks: bool = True


EXPRESSIONS: Dict[str, Expression] = {
    "neutral": Expression("open", "small"),
    "happy": Expression("open", "smile", "blush"),
    "joy": Expression("happy", "open", "blush"),
    "excited": Expression("star", "grin", "blush", "sparkle", blinks=False),
    "sleepy": Expression("sleepy", "small"),
    "asleep": Expression("closed", "sleep", blinks=False),
    "surprised": Expression("wide", "o", None, "sweat", blinks=False),
    "angry": Expression("angry", "frown", None, "anger", blinks=False),
    "fierce": Expression("angry", "grin", None, None, blinks=False),
    "smug": Expression("half", "cat"),
    "shy": Expression("half", "small", "blush", "sweat"),
    "timid": Expression("half", "small", "blush"),
    "focused": Expression("focused", "flat", None),
    "sad": Expression("teary", "frown"),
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


# ---------------------------------------------------------------------------- pixel patterns
# K lash, W white of the eye, w the same in shadow, 0-4 iris from dark to bright,
# H catchlight.  Drawn for an eye whose outer corner is on the right.
Rows = Tuple[str, ...]


def _open(w: int, h: int, slant: float, lit_outer: bool, state: str) -> List[List[str]]:
    g = [["."] * (w + 1) for _ in range(h)]
    if w <= 2 or h <= 3:
        for c in range(w):
            g[0][c] = "K"
            for r in range(1, h):
                g[r][c] = "1" if r == 1 and h > 2 else "2"
        return g
    for c in range(1 if w >= 5 else 0, w):
        g[0][c] = "K"
    g[1][w - 1] = "K"
    if w >= 4:
        g[0 if slant > 0.15 else 1 if slant > -0.15 else 2][w] = "K"
    i0, i1 = (0, 2) if w == 3 else (1, 4) if w == 4 else (1, w - 1) if w <= 6 else (1, w - 2)
    if state == "wide" and i1 - i0 > 2:
        i1 -= 1
    for r in range(1, h):
        f = (r - 1) / max(1, h - 2)
        for c in range(w):
            if g[r][c] != ".":
                continue
            if i0 <= c < i1:
                mid = abs(c - (i0 + i1 - 1) / 2.0) < 0.8 and i1 - i0 >= 3
                g[r][c] = "0" if f < 0.18 or (mid and f < 0.55) else "1" if f < 0.45 else "2" if f < 0.8 else "3"
            elif r < h - 1:
                g[r][c] = "w" if r == 1 else "W"
    if i1 - i0 >= 4 or (w == 3 and h > 3):  # round off the bottom of the iris
        g[h - 1][i0] = "."
        if i1 - i0 >= 4:
            g[h - 1][i1 - 1] = "."
    if state == "wide":
        for c in range(i0, i1):
            g[h - 1][c] = "W"
    side = (i1 - 1) if lit_outer else i0
    g[1][side] = "H"
    if h >= 6 and i1 - i0 >= 3:
        g[2][side] = "H"
    if h >= 9:
        inner = i0 + 1 if not lit_outer else i1 - 2
        g[1][inner] = g[2][inner] = "H"
    if state == "star" and h >= 5:
        g[h - 2][i0 if lit_outer else i1 - 1] = "H"
        g[2][side] = "H"
    return g


def _cut(g: List[List[str]], rows: int) -> List[List[str]]:
    """Lower the upper lid by some rows."""
    w = len(g[0])
    rows = max(0, min(rows, len(g) - 2))
    return [["."] * w for _ in range(rows)] + [g[0]] + g[1 + rows :]


@lru_cache(maxsize=1024)
def eye_pixels(w: int, h: int, state: str, slant: float, lit_outer: bool) -> Rows:
    """One eye, w x h pixels plus a column for the outer lash."""
    w, h = max(1, w), max(2, h)
    if state in ("happy", "closed", "asleep"):
        g = [["."] * (w + 1) for _ in range(h)]
        up = state == "happy"
        deep = 1 if w < 7 else 2
        base = min(h - 1, int(h * (0.62 if up else 0.60)))
        for c in range(w):
            from_edge = min(c, w - 1 - c)
            lift = min(deep, from_edge) if w > 2 else 0
            r = base - lift if up else base - deep + lift
            g[max(0, min(h - 1, r))][c] = "K"
        if not up and w >= 4:
            g[max(0, base - deep)][w] = "K"
        return tuple("".join(row) for row in g)
    g = _open(w, h, slant, lit_outer, state)
    if state == "half":
        g = _cut(g, max(1, int(h * 0.28)) if h >= 4 else 0)
    elif state == "sleepy":
        g = _cut(g, max(1, int(h * 0.45)) if h >= 3 else 0)
    elif state == "focused":
        g = _cut(g, 1 if h >= 5 else 0)
    elif state == "angry" and h >= 4 and w >= 3:
        for c in range(w // 2):  # the lid presses down toward the nose
            g[0][c] = "."
            g[1][c] = "K"
        if h >= 6:
            g[2][0] = "K"
    return tuple("".join(row) for row in g)


# M lips / inside of the mouth, R tongue, T teeth
def mouth_pixels(kind: str, u: float) -> Rows:
    """A mouth for a face on which one design unit is `u` pixels."""
    if u < 0.52:
        return {"open": ("MM", "MM"), "sing": ("MM", "MM"), "grin": ("MM",), "o": ("M", "M")}.get(kind, ("MM",))
    if u < 0.85:
        return {
            "open": ("MMM", ".M."), "sing": ("MMM", "MRM"), "sleep": ("M",), "o": ("MM", "MM"),
            "grin": ("MTM", ".M."), "cat": ("M.M", ".M."), "flat": ("MM",), "frown": (".M.", "M.M"),
            "smile": ("M.M", ".M."),
        }.get(kind, ("MM",))
    if u < 1.3:
        return {
            "open": ("MMMM", "MRRM", ".MM."), "sing": ("MMMM", "MMMM", "MRRM", ".MM."), "sleep": ("MM",),
            "o": (".M.", "M.M", ".M."), "grin": ("MTTTM", ".MMM."), "cat": ("M.M.M", ".M.M."), "flat": ("MMM",),
            "frown": (".MM.", "M..M"), "smile": ("M..M", ".MM."),
        }.get(kind, ("MMM",))
    return {
        "open": ("MMMMMM", "MMMMMM", "MRRRRM", ".MRRM."), "sing": (".MMMM.", "MMMMMM", "MMRRMM", "MRRRRM", ".MMMM."),
        "sleep": (".MM.", ".MM."), "o": (".MM.", "MMMM", "MMMM", ".MM."), "grin": ("MTTTTTM", "MMMMMMM", ".MRRRM."),
        "cat": ("M..M..M", ".MM.MM."), "flat": ("MMMM",), "frown": (".MMM.", "M...M"), "smile": ("M....M", ".MMMM."),
    }.get(kind, ("M..M", ".MM."))
