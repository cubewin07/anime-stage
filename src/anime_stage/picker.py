"""Full-screen interactive multi-select TUI with live HD animated character preview."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Protocol, Set

import numpy as np

from anime_stage import roster
from anime_stage.buddy import BuddyProfile, roll_profile
from anime_stage.characters import CALM_TICK, CharacterRegistry, CharacterSpec
from anime_stage.layouts import _draw_ground_shadow, scene_light, snap_pixel_sprite_height
from anime_stage.scenes import SCENE_ORDER, SCENES, render_scene
from anime_stage.sprites import alpha_blit, cover_crop_resize, draw_emote
from anime_stage.terminal import Overlay, TerminalSession, get_size, read_key


class RendererProtocol(Protocol):
    mode_name: str

    def preferred_canvas_size(self, cols: int, rows: int) -> tuple[int, int]: ...
    def invalidate(self) -> None: ...
    def present(
        self,
        frame: np.ndarray,
        overlays: Optional[List[Overlay]] = None,
        force_full: bool = False,
        stream: Optional[object] = None,
        cols: Optional[int] = None,
        rows: Optional[int] = None,
    ) -> None: ...


@dataclass
class PickerResult:
    """Confirmed character selection and display configuration from the picker."""

    selected_ids: List[str]
    mode: str
    scene_id: str
    feel: str = "buddy"


def _trait_blurb(char_id: str) -> Optional[str]:
    defn = roster.get(char_id)
    if defn is None:
        return None
    tr = defn.traits
    tags = []
    if tr.energy >= 0.7:
        tags.append("energetic")
    elif tr.energy <= 0.4:
        tags.append("chill")
    if tr.playfulness >= 0.7:
        tags.append("playful")
    if tr.focus >= 0.75:
        tags.append("focused")
    if tr.sociability >= 0.75:
        tags.append("social")
    elif tr.shyness >= 0.6:
        tags.append("shy")
    if not tags:
        tags.append("balanced")
    scene_name = SCENES.get(defn.home_scene, SCENES["sakura"]).name
    return f" {', '.join(tags[:3]).title()} · {defn.signature} · {scene_name}"


def _render_picker_canvas(
    cols: int,
    rows: int,
    px_w: int,
    px_h: int,
    specs: List[CharacterSpec],
    cursor: int,
    selected: Set[str],
    mode: str,
    scene_id: str,
    t: float,
    feel: str = "buddy",
    profile: Optional[BuddyProfile] = None,
) -> tuple[np.ndarray, List[Overlay]]:
    """Build pixel-aligned split-pane canvas (live preview on right) and text overlays."""
    canvas = np.zeros((px_h, px_w, 3), dtype=np.uint8)

    split_col = max(26, min(cols - 22, int(cols * 0.44))) if cols >= 54 else cols
    split_px = int(round(split_col * px_w / max(1, cols)))
    header_px = max(2, int(round(2 * px_h / max(1, rows))))
    footer_px = max(2, int(round((rows - 1) * px_h / max(1, rows)))) if rows >= 4 else px_h

    left_bg = np.array([18, 16, 36], dtype=np.uint8)
    header_bg = np.array([34, 28, 66], dtype=np.uint8)
    footer_bg = np.array([26, 22, 50], dtype=np.uint8)

    canvas[:, :split_px] = left_bg
    canvas[:header_px, :split_px] = header_bg
    if rows >= 4:
        canvas[footer_px:px_h, :] = footer_bg

    list_start_row = 3
    reserved_bottom = 4 if rows >= 9 else 2
    max_visible = max(1, rows - list_start_row - reserved_bottom)
    scroll = max(0, min(cursor - max_visible + 1, max(0, len(specs) - max_visible)))
    if scroll > cursor:
        scroll = cursor

    active_spec = specs[cursor] if specs else None
    for idx in range(scroll, min(len(specs), scroll + max_visible)):
        screen_row = list_start_row + (idx - scroll)
        if idx == cursor and screen_row < rows - reserved_bottom:
            y0 = int(round(screen_row * px_h / max(1, rows)))
            y1 = int(round((screen_row + 1) * px_h / max(1, rows)))
            canvas[y0:y1, 1 : max(2, split_px - 1)] = np.array([62, 48, 108], dtype=np.uint8)

    # Right panel: larger live animated preview (cycles quirk -> signature -> emotes).
    preview_cycle = (
        ("quirk", None),
        ("signature", "sparkle"),
        ("wave", "heart"),
        ("dance", "note"),
        ("jump", None),
    )
    stage_idx = int(t / 2.2) % len(preview_cycle)
    preview_action, preview_emote = preview_cycle[stage_idx]
    preview_pose_t: Optional[float] = None
    if feel == "buddy":  # mostly rests, now and then its quirk
        preview_action, preview_emote = ("quirk" if t % 9.0 > 6.6 else "idle"), None
        if preview_action == "idle":
            preview_pose_t = math.floor(t / CALM_TICK) * CALM_TICK

    if split_col < cols and active_spec is not None:
        prev_w = max(8, px_w - split_px)
        prev_h = max(8, footer_px)
        preview_scene = active_spec.default_scene if active_spec.kind == "builtin" else scene_id
        if active_spec.kind == "custom":
            raw = active_spec.sample_custom_frame(t)
            panel = cover_crop_resize(raw, prev_w, prev_h)
        else:
            panel = render_scene(preview_scene, prev_h, prev_w, t)
            sprite_h = snap_pixel_sprite_height(
                max(16, int(round(prev_h * 0.86))), max(16, prev_h - 4)
            )
            sprite = active_spec.render_sprite(
                target_h=sprite_h,
                t=t,
                walking=(preview_action == "walk"),
                special=1.0 if preview_action == "signature" else 0.0,
                facing=1,
                action=preview_action,
                pose_t=preview_pose_t,
                light=scene_light(preview_scene),
            )
            sh, sw = sprite.shape[:2]
            meta = SCENES.get(preview_scene, SCENES["sakura"])
            foot_y = min(prev_h - 3, int(round(prev_h * (meta.ground_ratio + 0.12))))
            jump_lift = (
                int(round(abs(np.sin(t * 4.5)) * prev_h * 0.10))
                if preview_action == "jump"
                else 0
            )
            _draw_ground_shadow(
                panel,
                prev_w // 2,
                min(prev_h - 1, foot_y + 1),
                max(2, int(round(sh * 0.24))),
                max(1, int(round(sh * 0.045))),
                intensity=0.28,
            )
            top_y = foot_y - jump_lift - sh + 1
            alpha_blit(panel, sprite, (prev_w - sw) // 2, top_y)
            if preview_emote is not None:
                emote_y = max(4, top_y + sh // 10)
                draw_emote(panel, preview_emote, prev_w // 2, emote_y, scale=max(1, sh // 32))

        canvas[:prev_h, split_px:] = panel
        div_w = max(1, px_w // 260)
        canvas[:prev_h, split_px : min(px_w, split_px + div_w)] = np.array([92, 74, 152], dtype=np.uint8)

    overlays: List[Overlay] = []
    scroll_tag = f" ({cursor + 1}/{len(specs)})" if len(specs) > max_visible else ""
    title = f" ✦ ANIME STAGE — PICK CHARACTERS{scroll_tag} ✦"
    if len(title) > split_col:
        title = f" ✦ PICK CHARACTERS{scroll_tag} ✦"
    overlays.append((0, 0, title.ljust(split_col)[:split_col], (255, 214, 242), (34, 28, 66)))

    meta_line = (
        f" {len(selected)}/{len(specs)} · {mode.upper()} · {feel.upper()} · {SCENES[scene_id].name}"
    )
    overlays.append((1, 0, meta_line[:split_col].ljust(split_col), (168, 224, 255), (26, 22, 50)))

    for idx in range(scroll, min(len(specs), scroll + max_visible)):
        spec = specs[idx]
        screen_row = list_start_row + (idx - scroll)
        is_cur = idx == cursor
        is_sel = spec.id in selected
        mark = "[✓]" if is_sel else "[ ]"
        pointer = "▸" if is_cur else " "
        tag = " (custom)" if spec.kind == "custom" else ""
        label = f" {pointer} {mark} {spec.name}{tag}"
        fg = (255, 244, 168) if is_cur else ((144, 246, 206) if is_sel else (228, 224, 244))
        bg = (62, 48, 108) if is_cur else (18, 16, 36)
        overlays.append((screen_row, 0, label[: max(4, split_col - 1)], fg, bg))

    if active_spec is not None and rows >= 9:
        desc = f" {active_spec.name}: {active_spec.tagline}"
        overlays.append((rows - 4, 0, desc[: max(4, split_col - 1)], (205, 196, 232), (18, 16, 36)))
        blurb = _trait_blurb(active_spec.id)
        if blurb:
            overlays.append((rows - 3, 0, blurb[: max(4, split_col - 1)], (164, 226, 210), (18, 16, 36)))
        defn = roster.get(active_spec.id)
        if defn is not None:
            quirk_line = f" Quirk: {defn.quirk}"
            overlays.append((rows - 2, 0, quirk_line[: max(4, split_col - 1)], (255, 216, 178), (18, 16, 36)))
    elif active_spec is not None and rows >= 7:
        desc = f" {active_spec.name}: {active_spec.tagline}"
        overlays.append((rows - 3, 0, desc[: max(4, split_col - 1)], (205, 196, 232), (18, 16, 36)))

    if split_col < cols and active_spec is not None:
        room = max(1, cols - split_col - 2)
        badge = f" LIVE PREVIEW: {active_spec.name} [{preview_action}] "
        if feel == "buddy" and profile is not None:
            badge = f" {active_spec.name} "
            if profile.nickname not in active_spec.name:
                badge = f" {profile.nickname} the {active_spec.name} "
            overlays.append((1, split_col + 1, f" {profile.stars} {profile.rarity} "[:room], profile.color, (24, 20, 44)))
        overlays.append((0, split_col + 1, badge[:room], (255, 238, 184), (24, 20, 44)))

    footer = " ↑↓/jk Move · Space Toggle · a All · c Clear · m Mode · f Feel · b Scene · Enter Launch · q Quit"
    if rows >= 2:
        overlays.append((rows - 1, 0, footer[:cols].ljust(cols), (222, 232, 255), (26, 22, 50)))

    return canvas, overlays


def run_picker(
    session: TerminalSession,
    renderer: RendererProtocol,
    registry: CharacterRegistry,
    initial_selected: Optional[List[str]] = None,
    initial_mode: str = "stage",
    initial_scene: str = "sakura",
    on_frame: Optional[Callable[[], None]] = None,
    initial_feel: str = "buddy",
) -> Optional[PickerResult]:
    """Show the full-screen multi-select picker and return user choices or None if quit."""
    registry.reload()
    specs = registry.all()
    if not specs:
        return None

    selected: Set[str] = set(initial_selected or ["kitsune", "ronin", "slime"])
    selected &= {s.id for s in specs}
    cursor = 0
    mode = initial_mode if initial_mode in ("stage", "grid") else "stage"
    scene_id = initial_scene if initial_scene in SCENES else SCENE_ORDER[0]
    feel = initial_feel
    profiles = {s.id: roll_profile(s.id, s.name, s.kind) for s in specs}

    renderer.invalidate()
    start = time.monotonic()

    while True:
        if on_frame is not None:
            on_frame()
        if session.consume_resize():
            renderer.invalidate()

        cols, rows = get_size()
        px_w, px_h = renderer.preferred_canvas_size(cols, rows)
        t = time.monotonic() - start
        canvas, overlays = _render_picker_canvas(
            cols, rows, px_w, px_h, specs, cursor, selected, mode, scene_id, t,
            feel=feel, profile=profiles[specs[cursor].id],
        )
        renderer.present(canvas, overlays=overlays, cols=cols, rows=rows)

        key = read_key(timeout=0.045)
        if key is None:
            continue
        if key in ("q", "ESC", "CTRL_C"):
            return None
        if key in ("UP", "k"):
            cursor = (cursor - 1) % len(specs)
        elif key in ("DOWN", "j"):
            cursor = (cursor + 1) % len(specs)
        elif key == "SPACE":
            cid = specs[cursor].id
            if cid in selected:
                selected.remove(cid)
            else:
                selected.add(cid)
        elif key == "a":
            selected = {s.id for s in specs}
        elif key == "c":
            selected.clear()
        elif key == "m":
            mode = "grid" if mode == "stage" else "stage"
        elif key == "f":
            feel = "lively" if feel == "buddy" else "buddy"
        elif key == "b":
            idx = SCENE_ORDER.index(scene_id)
            scene_id = SCENE_ORDER[(idx + 1) % len(SCENE_ORDER)]
        elif key == "ENTER":
            if selected:
                ordered = [s.id for s in specs if s.id in selected]
            else:
                ordered = [specs[cursor].id]
            return PickerResult(selected_ids=ordered, mode=mode, scene_id=scene_id, feel=feel)
