"""Speech bubbles, hearts, name tags and the card of buddies, laid out in terminal cells.

Text is printed by the terminal over the picture. Where it needs a background, the same
area is painted into the frame too, so it looks alike in both renderers.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

from anime_stage.buddy import BuddyMind, BuddyProfile, BuddySession
from anime_stage.cells import clip, text_width, wrap
from anime_stage.characters import CharacterAgent
from anime_stage.memory import DAY_S, LEVELS, BuddyRecord
from anime_stage.terminal import Overlay

RGB = Tuple[int, int, int]
Row = List[Tuple[str, RGB, str]]  # text, colour, attributes

HEART = "♥"
PET_HEARTS: Tuple[str, ...] = (
    f"   {HEART}    {HEART}   ",
    f"  {HEART}  {HEART}   {HEART}  ",
    f" {HEART}   {HEART}  {HEART}   ",
    f"{HEART}  {HEART}      {HEART} ",
    "·    ·   ·  ",
)
BUBBLE_WRAP = 30
BUBBLE_WIDTH = 34
BUBBLE_MIN_WIDTH = 16
NARROW_QUIP_CAP = 24

INACTIVE: RGB = (153, 153, 153)
NAME_COLOR: RGB = (208, 208, 216)
HEART_COLOR: RGB = (175, 135, 255)
SHINY_COLOR: RGB = (255, 230, 120)
TEXT_COLOR: RGB = (236, 236, 240)
PANEL_BG: RGB = (24, 23, 30)
CARD_WIDTH = 36


@dataclass(frozen=True)
class CellBox:
    """Inclusive rectangle of terminal cells."""

    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left + 1

    @property
    def height(self) -> int:
        return self.bottom - self.top + 1

    def overlaps(self, other: "CellBox") -> bool:
        return not (
            self.right < other.left or other.right < self.left or self.bottom < other.top or other.bottom < self.top
        )


class CellGrid:
    """Maps between canvas pixels and the terminal cells they are shown in."""

    def __init__(self, cols: int, rows: int, px_w: int, px_h: int) -> None:
        self.cols = max(1, cols)
        self.rows = max(1, rows)
        self.px_w = max(1, px_w)
        self.px_h = max(1, px_h)

    def box_to_cells(self, box_px: Tuple[int, int, int, int]) -> CellBox:
        x0, y0, x1, y1 = box_px
        left = int(x0 * self.cols / self.px_w)
        top = int(y0 * self.rows / self.px_h)
        right = max(left, math.ceil(x1 * self.cols / self.px_w) - 1)
        bottom = max(top, math.ceil(y1 * self.rows / self.px_h) - 1)
        return CellBox(
            max(0, min(self.cols - 1, left)),
            max(0, min(self.rows - 1, top)),
            max(0, min(self.cols - 1, right)),
            max(0, min(self.rows - 1, bottom)),
        )

    def cells_to_px(self, box: CellBox) -> Tuple[int, int, int, int]:
        x0 = int(round(box.left * self.px_w / self.cols))
        x1 = int(round((box.right + 1) * self.px_w / self.cols))
        y0 = int(round(box.top * self.px_h / self.rows))
        y1 = int(round((box.bottom + 1) * self.px_h / self.rows))
        return max(0, x0), max(0, y0), min(self.px_w, x1), min(self.px_h, y1)


def fill_cells(frame: np.ndarray, grid: CellGrid, box: CellBox, color: RGB) -> None:
    """Paint a solid backing behind text, so it reads in both half-block and Kitty modes."""
    x0, y0, x1, y1 = grid.cells_to_px(box)
    if x1 > x0 and y1 > y0:
        frame[y0:y1, x0:x1] = np.array(color, dtype=np.uint8)


def darken_cells(frame: np.ndarray, grid: CellGrid, box: CellBox, keep: float = 0.5) -> None:
    x0, y0, x1, y1 = grid.cells_to_px(box)
    if x1 > x0 and y1 > y0:
        patch = frame[y0:y1, x0:x1].astype(np.uint16)
        frame[y0:y1, x0:x1] = (patch * int(keep * 256) >> 8).astype(np.uint8)


@dataclass
class BubbleLayout:
    """Where a speech bubble goes. `inline` is the narrow fallback: a quote on the name row."""

    box: CellBox
    lines: List[str]
    tails: List[Tuple[int, int, str]]
    inline: bool = False


def _clamp(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, value)) if hi >= lo else lo


def layout_bubble(
    text: str,
    anchor: CellBox,
    region: CellBox,
    prefer: int = -1,
    obstacles: Sequence[CellBox] = (),
    taken: Optional[CellBox] = None,
) -> BubbleLayout:
    """Place a bubble beside the sprite (tail `─`), else above it (tail `╲`), else inline.

    Bubbles beside the sprite keep clear of `obstacles`, and all of them of `taken`, the card.
    """
    if taken is not None:
        obstacles = [*obstacles, taken]

    def beside(direction: int) -> Optional[BubbleLayout]:
        rows_overlap = [o for o in obstacles if o.bottom >= anchor.top and o.top <= anchor.bottom]
        if direction < 0:
            limit = max([region.left] + [o.right + 1 for o in rows_overlap if o.right < anchor.left])
            avail = (anchor.left - 1) - limit
        else:
            limit = min([region.right] + [o.left - 1 for o in rows_overlap if o.left > anchor.right])
            avail = limit - anchor.right - 1
        width = min(BUBBLE_WIDTH, avail)
        if width < BUBBLE_MIN_WIDTH:
            return None
        lines = wrap(text, min(BUBBLE_WRAP, width - 4))
        height = len(lines) + 2
        if height > region.height:
            return None
        mouth = anchor.top + (anchor.height * 3) // 10
        top = _clamp(mouth - height // 2, region.top, region.bottom - height + 1)
        tail_row = _clamp(mouth, top + 1, top + height - 2)
        if direction < 0:
            tail_col = anchor.left - 1
            left = tail_col - width
        else:
            tail_col = anchor.right + 1
            left = tail_col + 1
        return BubbleLayout(CellBox(left, top, left + width - 1, top + height - 1), lines, [(tail_row, tail_col, "─")])

    def above() -> Optional[BubbleLayout]:
        width = min(BUBBLE_WIDTH, region.width - 2)
        if width < BUBBLE_MIN_WIDTH:
            return None
        lines = wrap(text, min(BUBBLE_WRAP, width - 4))
        height = len(lines) + 2
        tail_rows = min(2, (anchor.top - region.top) - height)
        if tail_rows < 1:
            return None
        head_x = (anchor.left + anchor.right) // 2
        # Like the companion: the bubble hugs the right, its tail drops from near its
        # right edge and leans in toward the sprite's head.
        left = _clamp(head_x - width + 8, region.left, region.right - width + 1)
        start = _clamp(head_x - (tail_rows - 1), left + 2, left + width - 3)
        lean = 1 if head_x >= start else -1
        top = anchor.top - tail_rows - height
        if taken is not None and taken.overlaps(CellBox(left, top, left + width - 1, anchor.top - 1)):
            return None
        glyph = "╲" if lean > 0 else "╱"
        tails = [(top + height + i, start + i * lean, glyph) for i in range(tail_rows)]
        return BubbleLayout(CellBox(left, top, left + width - 1, top + height - 1), lines, tails)

    for attempt in (lambda: beside(prefer), lambda: beside(-prefer), above):
        placed = attempt()
        if placed is not None:
            return placed

    cap = max(1, min(NARROW_QUIP_CAP, region.width - 4))
    quip = text if text_width(text) <= cap else clip(text, max(1, cap - 1)) + "…"
    return BubbleLayout(anchor, [f'"{quip}"'], [], inline=True)


def _box_overlays(
    frame: np.ndarray,
    grid: CellGrid,
    box: CellBox,
    border: RGB,
    rows: Sequence[Row],
) -> List[Overlay]:
    """A rounded box on a dark backing, like the companion's bubble on a dark terminal."""
    overlays: List[Overlay] = []
    inner_w = box.width - 2
    if inner_w < 1 or box.height < 3:
        return overlays
    fill_cells(frame, grid, box, PANEL_BG)
    overlays.append((box.top, box.left, "╭" + "─" * inner_w + "╮", border, PANEL_BG))
    overlays.append((box.bottom, box.left, "╰" + "─" * inner_w + "╯", border, PANEL_BG))
    for i in range(box.height - 2):
        r = box.top + 1 + i
        overlays.append((r, box.left, "│", border, PANEL_BG))
        used = 0
        for text, fg, attrs in rows[i] if i < len(rows) else ():
            text = clip(text, inner_w - used)
            if not text:
                continue
            overlays.append((r, box.left + 1 + used, text, fg, PANEL_BG, attrs))
            used += text_width(text)
        if used < inner_w:
            overlays.append((r, box.left + 1 + used, " " * (inner_w - used), TEXT_COLOR, PANEL_BG))
        overlays.append((r, box.right, "│", border, PANEL_BG))
    return overlays


def bubble_overlays(
    frame: np.ndarray,
    grid: CellGrid,
    layout: BubbleLayout,
    color: RGB,
    fading: bool,
) -> List[Overlay]:
    border = INACTIVE if fading else color
    text_fg = INACTIVE if fading else TEXT_COLOR
    rows = [[(" " + line, text_fg, "3")] for line in layout.lines]
    overlays = _box_overlays(frame, grid, layout.box, border, rows)
    for r, c, glyph in layout.tails:
        fill_cells(frame, grid, CellBox(c, r, c, r), PANEL_BG)
        overlays.append((r, c, glyph, border, PANEL_BG))
    return overlays


def heart_overlays(frame_idx: int, anchor: CellBox, region: CellBox) -> List[Overlay]:
    pattern = PET_HEARTS[max(0, min(len(PET_HEARTS) - 1, frame_idx))]
    rise = frame_idx // 2 if anchor.height >= 8 else 0
    row = max(region.top, anchor.top - 1 - rise)
    overlays: List[Overlay] = []
    for i, ch in enumerate(pattern):
        if ch == " ":
            continue
        col = anchor.left + int((i + 0.5) * anchor.width / len(pattern))
        overlays.append((row, col, ch, HEART_COLOR, None, "1"))
    return overlays


_SPARKLE_SPOTS: Tuple[Tuple[float, float], ...] = ((-0.1, 0.15), (1.05, 0.3), (0.2, -0.05), (0.95, 0.75), (-0.05, 0.6))


def sparkle_overlays(tick: int, anchor: CellBox, region: CellBox) -> List[Overlay]:
    """Shiny companions twinkle: two of five spots light up each tick."""
    overlays: List[Overlay] = []
    for i, (fx, fy) in enumerate(_SPARKLE_SPOTS):
        phase = (tick + i * 2) % 5
        if phase > 1:
            continue
        col = anchor.left + int(round(fx * (anchor.width - 1)))
        row = anchor.top + int(round(fy * (anchor.height - 1)))
        if region.left <= col <= region.right and region.top <= row <= region.bottom:
            overlays.append((row, col, "✦" if phase == 0 else "·", SHINY_COLOR, None, "1"))
    return overlays


def _ago(seconds: float) -> str:
    days = int(seconds // DAY_S)
    if days >= 1:
        return f"{days} day{'s' if days != 1 else ''} ago"
    hours = int(seconds // 3600)
    if hours >= 1:
        return f"{hours}h ago"
    return "today"


def _name_row(anchor: CellBox, region: CellBox) -> int:
    return min(anchor.bottom + 1, region.bottom)


def name_overlay(
    frame: np.ndarray,
    grid: CellGrid,
    mind: BuddyMind,
    anchor: CellBox,
    region: CellBox,
    focused: bool,
    middle: Optional[int] = None,
) -> Overlay:
    """The name below a buddy, centred on the cell column where it stands (not on its tail)."""
    nickname = "???" if mind.hatching else mind.profile.nickname
    text = f" {nickname} " if focused else nickname
    text = clip(text, max(1, region.width))
    width = text_width(text)
    row = _name_row(anchor, region)
    center = (anchor.left + anchor.right + 1) // 2 if middle is None else middle
    col = _clamp(center - width // 2, region.left, region.right - width + 1)
    if focused:
        box = CellBox(col, row, col + width - 1, row)
        fill_cells(frame, grid, box, mind.profile.color)
        return (row, col, text, PANEL_BG, mind.profile.color, "1;3")
    darken_cells(frame, grid, CellBox(col, row, col + width - 1, row), keep=0.3)
    return (row, col, text, NAME_COLOR, None, "3")


def inline_quip_overlay(
    frame: np.ndarray,
    grid: CellGrid,
    layout: BubbleLayout,
    color: RGB,
    fading: bool,
    region: CellBox,
) -> Overlay:
    text = clip(layout.lines[0], max(1, region.width))
    width = text_width(text)
    row = _name_row(layout.box, region)
    center = (layout.box.left + layout.box.right + 1) // 2
    col = _clamp(center - width // 2, region.left, region.right - width + 1)
    darken_cells(frame, grid, CellBox(col, row, col + width - 1, row), keep=0.35)
    return (row, col, text, INACTIVE if fading else color, None, "3")


def card_rows(profile: BuddyProfile, record: BuddyRecord, inner_w: int, now: float) -> List[Row]:
    """The card: rarity, name, personality, stats, and your history together."""
    text_w = max(8, inner_w - 2)
    badge = f"{profile.stars} {profile.rarity.upper()}"
    shiny = " ✦ SHINY" if profile.shiny else ""
    gap = max(1, text_w - len(badge) - len(shiny) - len(profile.species))
    rows: List[Row] = [
        [
            (" " + badge, profile.color, "1"),
            (shiny, SHINY_COLOR, "1"),
            (" " * gap + profile.species, INACTIVE, ""),
        ],
        [],
        [(" " + profile.nickname, profile.color, "1")],
    ]
    rows += [[(" " + line, TEXT_COLOR, "3")] for line in wrap(profile.personality, text_w)]
    rows.append([])
    bar_w = max(4, min(10, text_w - 16))
    for name, value in profile.stats:
        filled = int(round(value / 100 * bar_w))
        rows.append([
            (f" {name:<10}", INACTIVE, ""),
            ("█" * filled, profile.color, ""),
            ("░" * (bar_w - filled), INACTIVE, "2"),
            (f" {value:>3}", TEXT_COLOR, ""),
        ])
    level = record.level
    rows += [
        [],
        [
            (" " + HEART * (level + 1), HEART_COLOR, "1"),
            ("♡" * (len(LEVELS) - 1 - level), INACTIVE, ""),
            (f" {LEVELS[level][1]}", TEXT_COLOR, ""),
        ],
        [(f" {record.pets} pet{'s' if record.pets != 1 else ''} · met {_ago(now - record.met)}", INACTIVE, "3")],
    ]
    return rows


def layout_card(
    mind: BuddyMind, anchor: CellBox, region: CellBox, now: float
) -> Optional[Tuple[CellBox, List[Row]]]:
    """Where the card goes and what is on it, or None if there is no room."""
    width = min(CARD_WIDTH, region.width - 2)
    if width < 26:
        return None
    rows = card_rows(mind.profile, mind.record, width - 2, now)
    if len(rows) + 2 > region.height:
        rows = [r for r in rows if r]  # drop spacer rows first
    if len(rows) + 2 > region.height:
        return None
    height = len(rows) + 2
    center = (region.left + region.right) // 2
    if (anchor.left + anchor.right) // 2 < center:
        left = region.right - width  # buddy on the left: card goes right
    else:
        left = region.left + 1
    top = region.top + (1 if region.height > height + 1 else 0)
    return CellBox(left, top, left + width - 1, top + height - 1), rows


def compose_buddy_ui(
    frame: np.ndarray,
    agents: Sequence[CharacterAgent],
    minds: Sequence[BuddyMind],
    tick: int,
    cols: int,
    rows: int,
    focus: Optional[int] = None,
    card: Optional[int] = None,
    now: float = 0.0,
) -> List[Overlay]:
    """Everything that is attached to the agents, which must have been drawn into `frame`."""
    px_h, px_w = frame.shape[:2]
    grid = CellGrid(cols, rows, px_w, px_h)
    entries = [
        (idx, agent, mind, grid.box_to_cells(agent.sprite_box), grid.box_to_cells(agent.region_box))
        for idx, (agent, mind) in enumerate(zip(agents, minds))
        if agent.sprite_box is not None and agent.region_box is not None
    ]
    boxes = [box for _, _, _, box, _ in entries]
    shown = next((e for e in entries if (e[0] == card if card is not None else e[2].card_until > tick)), None)
    card_at = None
    if shown is not None and not shown[2].hatching:
        card_at = layout_card(shown[2], shown[3], shown[4], now)
    names: List[Overlay] = []
    hearts: List[Overlay] = []
    bubbles: List[Overlay] = []
    for idx, agent, mind, box, region in entries:
        layout: Optional[BubbleLayout] = None
        middle = region.left + int(agent.x * region.width)
        fading = mind.fading(tick)
        if mind.speaking(tick) and mind.text:
            layout = layout_bubble(
                mind.text, box, region, prefer=agent.facing, obstacles=[b for b in boxes if b is not box],
                taken=card_at[0] if card_at is not None else None,
            )
        if layout is not None and layout.inline:
            names.append(inline_quip_overlay(frame, grid, layout, mind.profile.color, fading, region))
        else:
            names.append(name_overlay(frame, grid, mind, box, region, focused=focus == idx, middle=middle))
            if layout is not None:
                bubbles.extend(bubble_overlays(frame, grid, layout, mind.profile.color, fading))
        if mind.profile.shiny and not mind.hatching:
            hearts.extend(sparkle_overlays(tick, box, region))
        heart_frame = mind.heart_frame(tick)
        if heart_frame is not None:
            hearts.extend(heart_overlays(heart_frame, box, region))

    if shown is not None and card_at is not None:
        bubbles.extend(_box_overlays(frame, grid, card_at[0], shown[2].profile.color, card_at[1]))
    return names + hearts + bubbles


def buddy_overlays(
    session: BuddySession, frame: np.ndarray, agents: Sequence[CharacterAgent], cols: int, rows: int
) -> List[Overlay]:
    """All text of the buddy feel, for a frame in which the agents have just been drawn."""
    out = compose_buddy_ui(
        frame, agents, session.minds, session.tick, cols, rows,
        focus=session.focus if len(session.minds) > 1 else None,
        card=session.focus if session.show_card else None,
        now=session.memory.clock(),
    )
    if session.toast is not None and session.tick <= session.toast[1]:
        out.append(toast_overlay(frame, cols, rows, session.toast[0]))
    return out


def text_plate(
    frame: np.ndarray, cols: int, rows: int, row: int, col: int, text: str,
    fg: RGB = TEXT_COLOR, bg: RGB = PANEL_BG, attrs: str = "",
) -> Overlay:
    """A one-line label with a solid background."""
    px_h, px_w = frame.shape[:2]
    fill_cells(frame, CellGrid(cols, rows, px_w, px_h), CellBox(col, row, col + max(0, text_width(text) - 1), row), bg)
    return (row, col, text, fg, bg, attrs)


def toast_overlay(frame: np.ndarray, cols: int, rows: int, text: str) -> Overlay:
    """A short note in the top right corner."""
    label = clip(f" {text} ", max(1, cols - 2))
    return text_plate(frame, cols, rows, 0, max(0, cols - text_width(label) - 1), label, attrs="3")
