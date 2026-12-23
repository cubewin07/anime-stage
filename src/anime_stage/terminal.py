"""Terminal session management, input decoding, Half-Block and Kitty Graphics HD renderers."""

from __future__ import annotations

import base64
import fcntl
import io
import math
import os
import select
import shutil
import signal
import struct
import sys
import termios
import tty
import zlib
from typing import Optional, Sequence, Tuple, Union

import numpy as np
from PIL import Image

from anime_stage.cells import char_width, clip

RGB = Tuple[int, int, int]
# (row, col, text, fg, bg[, attrs]). Without a bg, the picture stays visible behind the text.
# attrs are SGR parameters such as "3" (italic) or "1;3" (bold italic).
Overlay = Union[
    Tuple[int, int, str, RGB, Optional[RGB]],
    Tuple[int, int, str, RGB, Optional[RGB], str],
]

SYNC_BEGIN = "\x1b[?2026h"
SYNC_END = "\x1b[?2026l"
ALT_ENTER = "\x1b[?1049h"
ALT_EXIT = "\x1b[?1049l"
CURSOR_HIDE = "\x1b[?25l"
CURSOR_SHOW = "\x1b[?25h"
RESET_ALL = "\x1b[0m"
KITTY_DELETE_ALL = "\x1b_Ga=d,d=A,q=2\x1b\\"

_KITTY_TERM_PROGRAMS = {"herdr", "ghostty", "kitty", "wezterm"}


def _overlay_text(ov: Overlay, cols: int, default_bg: Optional[RGB]) -> str:
    """Escape sequence that prints an overlay, clipped to the screen."""
    row, col, text, fg, bg = ov[:5]
    attrs = ov[5] if len(ov) > 5 else ""  # type: ignore[misc]
    while col < 0 and text:
        col, text = col + char_width(text[0]), text[1:]
    text = clip(text, cols - col)
    if not text:
        return ""
    bg = default_bg if bg is None else bg
    sgr = f"0;{attrs};" if attrs else "0;"
    sgr += f"38;2;{fg[0]};{fg[1]};{fg[2]}"
    if bg is not None:
        sgr += f";48;2;{bg[0]};{bg[1]};{bg[2]}"
    return f"\x1b[{row + 1};{col + 1}H\x1b[{sgr}m{text}{RESET_ALL}"


def get_size() -> Tuple[int, int]:
    """Return (cols, rows) of the current terminal, falling back safely."""
    size = shutil.get_terminal_size(fallback=(80, 24))
    cols = max(20, size.columns)
    rows = max(8, size.lines)
    return cols, rows


def get_pixel_size() -> Tuple[int, int]:
    """Return (xpixel, ypixel) via TIOCGWINSZ ioctl, or (0, 0) if unavailable."""
    for stream in (sys.stdout, sys.stdin):
        try:
            fd = stream.fileno()
            if not os.isatty(fd):
                continue
            packed = fcntl.ioctl(fd, termios.TIOCGWINSZ, b"\x00" * 8)
            _rows, _cols, xpixel, ypixel = struct.unpack("HHHH", packed)
            if xpixel > 0 and ypixel > 0:
                return int(xpixel), int(ypixel)
        except (OSError, ValueError, struct.error):
            continue
    return 0, 0


def detect_renderer_mode(requested: str = "auto") -> str:
    """Resolve renderer backend ('kitty' or 'halfblock') from CLI choice and environment."""
    req = requested.lower().strip()
    if req in ("kitty", "halfblock"):
        return req

    term_prog = os.environ.get("TERM_PROGRAM", "").lower()
    in_tmux = bool(os.environ.get("TMUX"))
    if in_tmux and term_prog != "herdr":
        return "halfblock"

    if (
        term_prog in _KITTY_TERM_PROGRAMS
        or bool(os.environ.get("KITTY_WINDOW_ID"))
        or bool(os.environ.get("GHOSTTY_RESOURCES_DIR"))
    ):
        return "kitty"
    return "halfblock"


class TerminalSession:
    """Context manager for raw tty mode, alternate screen, hidden cursor, and SIGWINCH."""

    def __init__(self, stream: Optional[object] = None, clear_kitty: bool = True) -> None:
        self.stream = stream if stream is not None else sys.stdout
        self.clear_kitty = clear_kitty
        self.resized: bool = False
        self._stdin_fd: Optional[int] = None
        self._old_termios: Optional[list] = None
        self._old_sigwinch = None
        self._active: bool = False

    def _on_sigwinch(self, _signum: int, _frame: object) -> None:
        self.resized = True

    def consume_resize(self) -> bool:
        """Return whether a resize occurred since last check and reset the flag."""
        if self.resized:
            self.resized = False
            return True
        return False

    def __enter__(self) -> "TerminalSession":
        try:
            fd = sys.stdin.fileno()
            if os.isatty(fd):
                self._stdin_fd = fd
                self._old_termios = termios.tcgetattr(fd)
                tty.setcbreak(fd)
        except (OSError, ValueError, termios.error):
            self._stdin_fd = None
            self._old_termios = None

        try:
            self._old_sigwinch = signal.getsignal(signal.SIGWINCH)
            signal.signal(signal.SIGWINCH, self._on_sigwinch)
        except (ValueError, OSError, AttributeError):
            self._old_sigwinch = None

        self.stream.write(ALT_ENTER + CURSOR_HIDE + "\x1b[2J\x1b[H")
        self.stream.flush()
        self._active = True
        return self

    def __exit__(self, _exc_type: object, _exc_val: object, _exc_tb: object) -> None:
        if self._active:
            try:
                cleanup = RESET_ALL + (KITTY_DELETE_ALL if self.clear_kitty else "") + CURSOR_SHOW + ALT_EXIT
                self.stream.write(cleanup)
                self.stream.flush()
            except OSError:
                pass
            self._active = False

        if self._stdin_fd is not None and self._old_termios is not None:
            try:
                termios.tcsetattr(self._stdin_fd, termios.TCSADRAIN, self._old_termios)
            except (OSError, termios.error):
                pass
            self._old_termios = None

        if self._old_sigwinch is not None:
            try:
                signal.signal(signal.SIGWINCH, self._old_sigwinch)
            except (ValueError, OSError, AttributeError):
                pass
            self._old_sigwinch = None


def read_key(timeout: float = 0.0) -> Optional[str]:
    """Read a single key press non-blockingly, decoding common ANSI escape sequences."""
    try:
        fd = sys.stdin.fileno()
    except (OSError, ValueError):
        return None

    ready, _, _ = select.select([fd], [], [], max(0.0, timeout))
    if not ready:
        return None

    try:
        ch = os.read(fd, 1)
    except OSError:
        return None
    if not ch:
        return None

    b = ch[0]
    if b == 3:
        return "CTRL_C"
    if b == 9:
        return "TAB"
    if b in (10, 13):
        return "ENTER"
    if b == 32:
        return "SPACE"
    if b in (8, 127):
        return "BACKSPACE"
    if b == 27:
        seq = b""
        while len(seq) < 5:
            r2, _, _ = select.select([fd], [], [], 0.008)
            if not r2:
                break
            nxt = os.read(fd, 1)
            if not nxt:
                break
            seq += nxt
            if seq in (b"[A", b"OA"):
                return "UP"
            if seq in (b"[B", b"OB"):
                return "DOWN"
            if seq in (b"[C", b"OC"):
                return "RIGHT"
            if seq in (b"[D", b"OD"):
                return "LEFT"
            if seq.endswith(b"~") or (len(seq) >= 2 and 64 <= seq[-1] <= 126):
                break
        if not seq:
            return "ESC"
        return None

    if b >= 128:
        buf = bytearray([b])
        for _ in range(3):
            r2, _, _ = select.select([fd], [], [], 0.002)
            if not r2:
                break
            buf.extend(os.read(fd, 1))
        try:
            return buf.decode("utf-8", errors="ignore") or None
        except UnicodeDecodeError:
            return None

    return chr(b)


class HalfBlockRenderer:
    """Fast 24-bit TrueColor half-block (`▀`) terminal renderer with row diffing."""

    mode_name = "halfblock"

    def __init__(self) -> None:
        self._prev_frame: Optional[np.ndarray] = None
        self._prev_shape: Optional[Tuple[int, int]] = None
        self._prev_overlay_rows: set[int] = set()

    def preferred_canvas_size(self, cols: int, rows: int) -> Tuple[int, int]:
        """Return (px_w, px_h) matching 2 vertical pixels per cell."""
        return max(20, cols), max(16, rows * 2)

    def invalidate(self) -> None:
        """Force the next frame to redraw every row."""
        self._prev_frame = None
        self._prev_shape = None
        self._prev_overlay_rows.clear()

    def render_to_ansi(
        self,
        frame: np.ndarray,
        overlays: Optional[Sequence[Overlay]] = None,
        force_full: bool = False,
        cols: Optional[int] = None,
        rows: Optional[int] = None,
    ) -> str:
        """Convert an RGB uint8 array of shape (2*rows, cols, 3) into ANSI escape output."""
        if frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError(f"Expected (H, W, 3) RGB frame, got {frame.shape}")
        if frame.shape[0] % 2 != 0:
            raise ValueError(f"Frame height must be even for half-block rendering, got {frame.shape[0]}")

        height, frame_cols, _ = frame.shape
        frame_rows = height // 2

        if frame.dtype != np.uint8:
            frame = np.clip(frame, 0, 255).astype(np.uint8)

        packed = (
            (frame[:, :, 0].astype(np.uint32) << 16)
            | (frame[:, :, 1].astype(np.uint32) << 8)
            | frame[:, :, 2].astype(np.uint32)
        )
        top_rows = packed[0::2]
        bot_rows = packed[1::2]

        shape_changed = self._prev_shape != (frame_rows, frame_cols)
        full_redraw = force_full or shape_changed or self._prev_frame is None

        overlay_by_row: dict[int, list[Overlay]] = {}
        if overlays:
            for ov in overlays:
                r = ov[0]
                if 0 <= r < frame_rows:
                    overlay_by_row.setdefault(r, []).append(ov)

        current_overlay_rows = set(overlay_by_row.keys())
        dirty_overlay_rows = current_overlay_rows | self._prev_overlay_rows

        if not full_redraw and self._prev_frame is not None:
            prev_top = self._prev_frame[0::2]
            prev_bot = self._prev_frame[1::2]
            changed_mask = np.any(top_rows != prev_top, axis=1) | np.any(
                bot_rows != prev_bot, axis=1
            )
        else:
            changed_mask = np.ones(frame_rows, dtype=bool)

        out: list[str] = [SYNC_BEGIN]
        if shape_changed or force_full:
            out.append("\x1b[H")

        top_list = top_rows.tolist()
        bot_list = bot_rows.tolist()

        for r in range(frame_rows):
            if not (changed_mask[r] or r in dirty_overlay_rows):
                continue

            out.append(f"\x1b[{r + 1};1H")
            t_row = top_list[r]
            b_row = bot_list[r]

            last_fg = -1
            last_bg = -1
            c = 0
            while c < frame_cols:
                fg = t_row[c]
                bg = b_row[c]
                run_start = c
                c += 1
                while c < frame_cols and t_row[c] == fg and b_row[c] == bg:
                    c += 1

                if fg != last_fg and bg != last_bg:
                    out.append(
                        f"\x1b[38;2;{(fg >> 16) & 255};{(fg >> 8) & 255};{fg & 255};"
                        f"48;2;{(bg >> 16) & 255};{(bg >> 8) & 255};{bg & 255}m"
                    )
                    last_fg = fg
                    last_bg = bg
                elif fg != last_fg:
                    out.append(
                        f"\x1b[38;2;{(fg >> 16) & 255};{(fg >> 8) & 255};{fg & 255}m"
                    )
                    last_fg = fg
                elif bg != last_bg:
                    out.append(
                        f"\x1b[48;2;{(bg >> 16) & 255};{(bg >> 8) & 255};{bg & 255}m"
                    )
                    last_bg = bg

                out.append("▀" * (c - run_start))

            if r in overlay_by_row:
                for ov in overlay_by_row[r]:
                    px = top_list[r][max(0, min(frame_cols - 1, ov[1]))]
                    out.append(_overlay_text(ov, frame_cols, ((px >> 16) & 255, (px >> 8) & 255, px & 255)))

        out.append(RESET_ALL)
        out.append(SYNC_END)

        self._prev_frame = packed
        self._prev_shape = (frame_rows, frame_cols)
        self._prev_overlay_rows = current_overlay_rows
        return "".join(out)

    def present(
        self,
        frame: np.ndarray,
        overlays: Optional[Sequence[Overlay]] = None,
        force_full: bool = False,
        stream: Optional[object] = None,
        cols: Optional[int] = None,
        rows: Optional[int] = None,
    ) -> None:
        """Render frame and flush it to stdout (or provided stream)."""
        target = stream if stream is not None else sys.stdout
        payload = self.render_to_ansi(
            frame, overlays=overlays, force_full=force_full, cols=cols, rows=rows
        )
        target.write(payload)
        target.flush()


class KittyGraphicsRenderer:
    """Pixel-art Kitty Graphics Protocol renderer (Herdr / Ghostty / Kitty / WezTerm).

    Frames are rendered on a virtual canvas that divides the real pane size by a whole
    number, as finely as fits in ``retro_max_dim`` on the longest side, so one drawn pixel
    is always exactly 1x1, 2x2, 3x3 or 4x4 screen pixels and the terminal never has to
    resample the art. The frame is upscaled NEAREST by that factor, then transmitted as zlib-compressed raw RGB (``f=24,o=z``) or, optionally,
    PNG (``f=100``). Unchanged frames are not re-transmitted.
    """

    mode_name = "kitty"

    MIN_SCALE = 1
    MAX_SCALE = 4
    DEFAULT_SCALE = 2
    CHUNK_SIZE = 4096
    SCANLINE_LEVEL = 216
    # Kitty draws images over the background colour of cells unless z < -(2**30). Speech
    # bubbles need theirs: dark text straight on a night scene cannot be read.
    Z_INDEX = -(2**30) - 1

    def __init__(
        self,
        retro_max_dim: int = 640,
        pixel_scale: Optional[int] = None,
        crt_scanlines: bool = False,
        max_dim: Optional[int] = None,
        image_format: str = "zlib",
    ) -> None:
        resolved_dim = retro_max_dim if max_dim is None else max_dim
        self.retro_max_dim = max(64, resolved_dim)
        # Explicit integer override; None means auto-select from the pane pixel size.
        self.pixel_scale: Optional[int] = (
            None if pixel_scale is None else max(self.MIN_SCALE, min(self.MAX_SCALE, int(pixel_scale)))
        )
        self.crt_scanlines = crt_scanlines
        fmt = image_format.lower().strip()
        if fmt not in ("zlib", "png"):
            raise ValueError(f"image_format must be 'zlib' or 'png', got {image_format!r}")
        self.image_format = fmt
        self._prev_grid: Optional[Tuple[int, int]] = None
        self._prev_overlay_rows: set[int] = set()
        self._needs_reset: bool = True
        self._prev_image_key: Optional[tuple] = None
        self._auto_scale_key: Optional[tuple] = None
        self._auto_scale: int = self.DEFAULT_SCALE

    def preferred_canvas_size(self, cols: int, rows: int) -> Tuple[int, int]:
        """Virtual canvas size: the pane's own pixels divided by a whole number."""
        xpx, ypx = get_pixel_size()
        if xpx > 0 and ypx > 0:
            longest = max(xpx, ypx)
            scale = self.pixel_scale or max(1, math.ceil(longest / self.retro_max_dim))
            if scale <= self.MAX_SCALE and longest / scale <= self.retro_max_dim:
                # Rounded up: the overhanging pixels are cut off again by `_fit_to_pane`.
                return max(64, -(-xpx // scale)), max(64, -(-ypx // scale))
        else:
            xpx = max(20, cols)
            ypx = max(16, rows * 2)

        if xpx >= ypx:
            px_w = self.retro_max_dim
            px_h = int(round(self.retro_max_dim * (ypx / xpx)))
        else:
            px_h = self.retro_max_dim
            px_w = int(round(self.retro_max_dim * (xpx / ypx)))

        # Ensure even dimensions >= 64.
        px_w = max(64, (px_w + 1) & ~1)
        px_h = max(64, (px_h + 1) & ~1)
        return px_w, px_h

    def scale_for(self, frame_w: int, frame_h: int) -> int:
        """Return the integer upscale factor for a (frame_w, frame_h) canvas.

        Picks the factor whose output is closest to the real pane pixel size, clamped
        to MIN_SCALE..MAX_SCALE; an explicit ``pixel_scale`` always wins.
        """
        if self.pixel_scale is not None:
            return self.pixel_scale
        xpx, ypx = get_pixel_size()
        if xpx <= 0 or ypx <= 0 or frame_w <= 0 or frame_h <= 0:
            return self.DEFAULT_SCALE
        ratio = min(xpx / frame_w, ypx / frame_h)
        return max(self.MIN_SCALE, min(self.MAX_SCALE, int(round(ratio))))

    def invalidate(self) -> None:
        """Force full placement reset and image re-transmission on the next frame."""
        self._prev_grid = None
        self._prev_overlay_rows.clear()
        self._needs_reset = True
        self._prev_image_key = None
        self._auto_scale_key = None

    def _resolve_scale(self, frame_w: int, frame_h: int, grid: Tuple[int, int]) -> int:
        if self.pixel_scale is not None:
            return self.pixel_scale
        key = (frame_w, frame_h, grid)
        if self._auto_scale_key != key:
            self._auto_scale = self.scale_for(frame_w, frame_h)
            self._auto_scale_key = key
        return self._auto_scale

    def upscale(self, frame: np.ndarray, scale: int) -> np.ndarray:
        """NEAREST integer upscale with optional CRT scanlines (works at any factor)."""
        if scale > 1:
            h, w, _ = frame.shape
            wide = np.empty((h, w, scale, 3), dtype=np.uint8)
            wide[:] = frame[:, :, None, :]
            scaled = np.repeat(wide.reshape(h, w * scale, 3), scale, axis=0)
            if self.crt_scanlines:
                # Darken the last sub-row of every source pixel row.
                rows_sl = scaled[scale - 1 :: scale]
                scaled[scale - 1 :: scale] = (
                    rows_sl.astype(np.uint16) * self.SCANLINE_LEVEL // 255
                ).astype(np.uint8)
            return scaled
        if self.crt_scanlines:
            scaled = frame.copy()
            scaled[1::2] = (scaled[1::2].astype(np.uint16) * self.SCANLINE_LEVEL // 255).astype(
                np.uint8
            )
            return scaled
        return frame

    @staticmethod
    def _fit_to_pane(scaled: np.ndarray, scale: int) -> np.ndarray:
        """Cut an image that overhangs the pane by less than one drawn pixel to its exact size."""
        xpx, ypx = get_pixel_size()
        h, w, _ = scaled.shape
        if 0 <= w - xpx < scale and 0 <= h - ypx < scale:
            return scaled[:ypx, :xpx]
        return scaled

    def _encode(self, scaled: np.ndarray) -> Tuple[str, str]:
        """Return (header_fields, base64 payload) for the upscaled RGB image."""
        h, w, _ = scaled.shape
        if self.image_format == "png":
            buf = io.BytesIO()
            Image.fromarray(scaled).save(buf, format="PNG", compress_level=1)
            return "f=100", base64.b64encode(buf.getvalue()).decode("ascii")
        data = zlib.compress(np.ascontiguousarray(scaled).tobytes(), 1)
        return f"f=24,s={w},v={h},o=z", base64.b64encode(data).decode("ascii")

    def render_to_ansi(
        self,
        frame: np.ndarray,
        overlays: Optional[Sequence[Overlay]] = None,
        force_full: bool = False,
        cols: Optional[int] = None,
        rows: Optional[int] = None,
    ) -> str:
        """Upscale a retro pixel frame cleanly with NEAREST and transmit via Kitty protocol."""
        if frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError(f"Expected (H, W, 3) RGB frame, got {frame.shape}")
        if frame.dtype != np.uint8:
            frame = np.clip(frame, 0, 255).astype(np.uint8)
        frame = np.ascontiguousarray(frame)

        if cols is None or rows is None:
            t_cols, t_rows = get_size()
            cols = cols or t_cols
            rows = rows or t_rows

        grid = (cols, rows)
        frame_h, frame_w, _ = frame.shape
        scale = self._resolve_scale(frame_w, frame_h, grid)

        out: list[str] = [SYNC_BEGIN]
        grid_changed = self._prev_grid != grid
        reset = force_full or self._needs_reset or grid_changed
        if reset:
            out.append(KITTY_DELETE_ALL)
            out.append("\x1b[2J")
            self._needs_reset = False

        frame_bytes = frame.tobytes()
        image_key = (frame.shape, grid, scale, self.crt_scanlines, self.image_format)
        unchanged = (
            not reset
            and self._prev_image_key is not None
            and self._prev_image_key[0] == image_key
            and self._prev_image_key[1] == frame_bytes
        )

        if not unchanged:
            header, b64 = self._encode(self._fit_to_pane(self.upscale(frame, scale), scale))
            # Transmit image id=1 placement p=1 below all (cols, rows) cells.
            out.append("\x1b[1;1H")
            chunk_size = self.CHUNK_SIZE
            total_len = len(b64)
            offset = 0
            first = True
            while offset < total_len:
                chunk = b64[offset : offset + chunk_size]
                offset += chunk_size
                more = 1 if offset < total_len else 0
                if first:
                    out.append(
                        f"\x1b_Ga=T,{header},i=1,p=1,q=2,C=1,z={self.Z_INDEX},c={cols},r={rows},m={more};{chunk}\x1b\\"
                    )
                    first = False
                else:
                    out.append(f"\x1b_Gm={more};{chunk}\x1b\\")
            self._prev_image_key = (image_key, frame_bytes)

        overlay_by_row: dict[int, list[Overlay]] = {}
        if overlays:
            for ov in overlays:
                r = ov[0]
                if 0 <= r < rows:
                    overlay_by_row.setdefault(r, []).append(ov)

        current_overlay_rows = set(overlay_by_row.keys())
        stale_rows = self._prev_overlay_rows | current_overlay_rows
        for r in sorted(stale_rows):
            out.append(f"\x1b[{r + 1};1H{RESET_ALL}\x1b[2K")
            if r in overlay_by_row:
                out.extend(_overlay_text(ov, cols, None) for ov in overlay_by_row[r])

        out.append(RESET_ALL)
        out.append(SYNC_END)
        self._prev_grid = grid
        self._prev_overlay_rows = current_overlay_rows
        return "".join(out)

    def present(
        self,
        frame: np.ndarray,
        overlays: Optional[Sequence[Overlay]] = None,
        force_full: bool = False,
        stream: Optional[object] = None,
        cols: Optional[int] = None,
        rows: Optional[int] = None,
    ) -> None:
        """Render HD Kitty frame and flush it to stdout (or provided stream)."""
        target = stream if stream is not None else sys.stdout
        payload = self.render_to_ansi(
            frame, overlays=overlays, force_full=force_full, cols=cols, rows=rows
        )
        target.write(payload)
        target.flush()
