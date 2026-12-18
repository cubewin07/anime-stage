"""Full-screen interactive multi-select TUI with live HD animated character preview."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Protocol, Set

import numpy as np

from anime_stage.buddy import TICK_S, BuddyProfile, idle_pose, roll_profile
from anime_stage.characters import CharacterRegistry, CharacterSpec
from anime_stage.layouts import _draw_ground_shadow, snap_pixel_sprite_height
from anime_stage.scenes import SCENE_ORDER, SCENES, render_scene
from anime_stage.sprites import alpha_blit, cover_crop_resize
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
    profiles: Optional[Dict[str, BuddyProfile]] = None,
) -> tuple[np.ndarray, List[Overlay]]:
    """Build pixel-aligned split-pane canvas (live preview on right) and text overlays."""
    canvas = np.zeros((px_h, px_w, 3), dtype=np.uint8)

    split_col = max(28, min(cols - 18, int(cols * 0.52))) if cols >= 54 else cols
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
    max_visible = max(1, rows - 7)
    scroll = max(0, min(cursor - max_visible + 1, max(0, len(specs) - max_visible)))
    if scroll > cursor:
        scroll = cursor

    active_spec = specs[cursor] if specs else None
    for idx in range(scroll, min(len(specs), scroll + max_visible)):
        screen_row = list_start_row + (idx - scroll)
        if idx == cursor and screen_row < rows - 2:
            y0 = int(round(screen_row * px_h / max(1, rows)))
            y1 = int(round((screen_row + 1) * px_h / max(1, rows)))
            canvas[y0:y1, 1 : max(2, split_px - 1)] = np.array([62, 48, 108], dtype=np.uint8)

    # Right panel: live animated preview of the highlighted character!
    if split_col < cols and active_spec is not None:
        prev_w = max(8, px_w - split_px)
        prev_h = max(8, footer_px)
        preview_scene = active_spec.default_scene if active_spec.kind == "builtin" else scene_id
        if active_spec.kind == "custom":
            raw = active_spec.sample_custom_frame(t)
            panel = cover_crop_resize(raw, prev_w, prev_h)
        else:
            panel = render_scene(preview_scene, prev_h, prev_w, t)
            preview_actions = ("idle", "dance", "signature", "jump", "wave")
            preview_action = preview_actions[int(t / 2.2) % len(preview_actions)]
            buddy_pose = idle_pose(int(t / TICK_S)) if feel == "buddy" else None
            if buddy_pose is not None:
                preview_action = "idle"
            sprite_h = snap_pixel_sprite_height(
                max(14, int(round(prev_h * 0.64))), max(14, prev_h - 4)
            )
            sprite = active_spec.render_sprite(
                target_h=sprite_h,
                t=t,
                walking=(preview_action == "walk"),
                special=0.0,
                facing=1,
                action=preview_action,
                buddy_pose=buddy_pose,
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
                max(2, int(round(sw * 0.25))),
                max(1, int(round(sh * 0.045))),
                intensity=0.28,
            )
            alpha_blit(panel, sprite, (prev_w - sw) // 2, foot_y - jump_lift - sh + 1)

        canvas[:prev_h, split_px:] = panel
        div_w = max(1, px_w // 260)
        canvas[:prev_h, split_px : min(px_w, split_px + div_w)] = np.array([92, 74, 152], dtype=np.uint8)

    overlays: List[Overlay] = []
    title = " ✦ ANIME STAGE — PICK CHARACTERS ✦"
    overlays.append((0, 0, title.ljust(split_col)[:split_col], (255, 214, 242), (34, 28, 66)))

    meta_line = (
        f" Selected: {len(selected)}/{len(specs)}  "
        f"Mode: {mode.upper()}  Feel: {feel.upper()}  Scene: {SCENES[scene_id].name}"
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

    if active_spec is not None and rows >= 7:
        desc_row = rows - 3
        desc = f" {active_spec.name}: {active_spec.tagline}"
        overlays.append((desc_row, 0, desc[: max(4, split_col - 1)], (205, 196, 232), (18, 16, 36)))

    if split_col < cols and active_spec is not None:
        profile = (profiles or {}).get(active_spec.id) if feel == "buddy" else None
        name = profile.nickname if profile is not None else active_spec.name
        badge = f" LIVE PREVIEW: {name} "
        room = max(1, cols - split_col - 2)
        overlays.append((0, split_col + 1, badge[:room], (255, 238, 184), (24, 20, 44)))
        if profile is not None and len(badge) < room:
            stars = f"{profile.stars} "[: room - len(badge)]
            overlays.append((0, split_col + 1 + len(badge), stars, profile.color, (24, 20, 44)))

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
    feel = initial_feel if initial_feel in ("buddy", "lively") else "buddy"
    profiles = {s.id: roll_profile(s.id, name=s.name, kind=s.kind) for s in specs}

    renderer.invalidate()
    start = time.monotonic()

    while True:
        if session.consume_resize():
            renderer.invalidate()

        cols, rows = get_size()
        px_w, px_h = renderer.preferred_canvas_size(cols, rows)
        t = time.monotonic() - start
        canvas, overlays = _render_picker_canvas(
            cols, rows, px_w, px_h, specs, cursor, selected, mode, scene_id, t,
            feel=feel,
            profiles=profiles,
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
