"""Terminal session management, input decoding, and 24-bit half-block ANSI renderer."""

from __future__ import annotations

import os
import select
import shutil
import signal
import sys
import termios
import tty
from dataclasses import dataclass
from typing import Callable, Optional, Sequence, Tuple

import numpy as np

RGB = Tuple[int, int, int]
Overlay = Tuple[int, int, str, RGB, Optional[RGB]]

SYNC_BEGIN = "\x1b[?2026h"
SYNC_END = "\x1b[?2026l"
ALT_ENTER = "\x1b[?1049h"
ALT_EXIT = "\x1b[?1049l"
CURSOR_HIDE = "\x1b[?25l"
CURSOR_SHOW = "\x1b[?25h"
RESET_ALL = "\x1b[0m"


def get_size() -> Tuple[int, int]:
    """Return (cols, rows) of the current terminal, falling back safely."""
    size = shutil.get_terminal_size(fallback=(80, 24))
    cols = max(20, size.columns)
    rows = max(8, size.lines)
    return cols, rows


class TerminalSession:
    """Context manager for raw tty mode, alternate screen, hidden cursor, and SIGWINCH."""

    def __init__(self, stream: Optional[object] = None) -> None:
        self.stream = stream if stream is not None else sys.stdout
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
                self.stream.write(RESET_ALL + CURSOR_SHOW + ALT_EXIT)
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
    if b in (10, 13):
        return "ENTER"
    if b == 32:
        return "SPACE"
    if b in (8, 127):
        return "BACKSPACE"
    if b == 27:
        # Check briefly for CSI/SS3 sequence bytes following ESC.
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
        # Drain remaining UTF-8 bytes if present.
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

    def __init__(self) -> None:
        self._prev_frame: Optional[np.ndarray] = None
        self._prev_shape: Optional[Tuple[int, int]] = None
        self._prev_overlay_rows: set[int] = set()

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
    ) -> str:
        """Convert an RGB uint8 array of shape (2*rows, cols, 3) into ANSI escape output."""
        if frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError(f"Expected (H, W, 3) RGB frame, got {frame.shape}")
        if frame.shape[0] % 2 != 0:
            raise ValueError(f"Frame height must be even for half-block rendering, got {frame.shape[0]}")

        height, cols, _ = frame.shape
        rows = height // 2

        if frame.dtype != np.uint8:
            frame = np.clip(frame, 0, 255).astype(np.uint8)

        # Pack RGB into 24-bit integer per pixel for fast row equality and run-length coalescing.
        packed = (
            (frame[:, :, 0].astype(np.uint32) << 16)
            | (frame[:, :, 1].astype(np.uint32) << 8)
            | frame[:, :, 2].astype(np.uint32)
        )
        top_rows = packed[0::2]
        bot_rows = packed[1::2]

        shape_changed = self._prev_shape != (rows, cols)
        full_redraw = force_full or shape_changed or self._prev_frame is None

        overlay_by_row: dict[int, list[Overlay]] = {}
        if overlays:
            for ov in overlays:
                r = ov[0]
                if 0 <= r < rows:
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
            changed_mask = np.ones(rows, dtype=bool)

        out: list[str] = [SYNC_BEGIN]
        if shape_changed or force_full:
            out.append("\x1b[H")

        top_list = top_rows.tolist()
        bot_list = bot_rows.tolist()

        for r in range(rows):
            if not (changed_mask[r] or r in dirty_overlay_rows):
                continue

            out.append(f"\x1b[{r + 1};1H")
            t_row = top_list[r]
            b_row = bot_list[r]

            last_fg = -1
            last_bg = -1
            c = 0
            while c < cols:
                fg = t_row[c]
                bg = b_row[c]
                run_start = c
                c += 1
                while c < cols and t_row[c] == fg and b_row[c] == bg:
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
                for _, col, text, fg_rgb, bg_rgb in overlay_by_row[r]:
                    if col >= cols or not text:
                        continue
                    clipped = text[: max(0, cols - col)]
                    if not clipped:
                        continue
                    if bg_rgb is None:
                        # Use the average of top/bottom pixels under the first cell as backdrop.
                        sample_col = max(0, min(cols - 1, col))
                        px = top_list[r][sample_col]
                        bg_rgb = ((px >> 16) & 255, (px >> 8) & 255, px & 255)
                    out.append(
                        f"\x1b[{r + 1};{col + 1}H"
                        f"\x1b[38;2;{fg_rgb[0]};{fg_rgb[1]};{fg_rgb[2]};"
                        f"48;2;{bg_rgb[0]};{bg_rgb[1]};{bg_rgb[2]}m{clipped}"
                    )

        out.append(RESET_ALL)
        out.append(SYNC_END)

        self._prev_frame = packed
        self._prev_shape = (rows, cols)
        self._prev_overlay_rows = current_overlay_rows
        return "".join(out)

    def present(
        self,
        frame: np.ndarray,
        overlays: Optional[Sequence[Overlay]] = None,
        force_full: bool = False,
        stream: Optional[object] = None,
    ) -> None:
        """Render frame and flush it to stdout (or provided stream)."""
        target = stream if stream is not None else sys.stdout
        payload = self.render_to_ansi(frame, overlays=overlays, force_full=force_full)
        target.write(payload)
        target.flush()
