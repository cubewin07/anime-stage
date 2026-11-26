"""Tests for custom animated GIF import, registry discovery, and Stage/Grid playback."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from anime_stage.characters import CharacterAgent, CharacterRegistry
from anime_stage.importer import import_character, list_custom_characters, remove_custom_character
from anime_stage.layouts import render_grid_frame, render_stage_frame


def _make_synthetic_gif(path: Path) -> Path:
    frames = []
    for i in range(4):
        img = Image.new("RGBA", (48, 48), (0, 255, 0, 255))
        draw = ImageDraw.Draw(img)
        x = 8 + i * 6
        draw.ellipse([x, 12, x + 18, 36], fill=(255, 90 + i * 30, 180, 255))
        frames.append(img.convert("RGB"))
    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        duration=80,
        loop=0,
    )
    return path


def test_import_discover_render_and_remove_gif(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg_dir = tmp_path / "cfg"
    monkeypatch.setenv("ANIME_STAGE_CONFIG_DIR", str(cfg_dir))

    gif_path = _make_synthetic_gif(tmp_path / "chibi_test.gif")
    out_dir = import_character(
        gif_path,
        name="Chibi Test",
        char_id="chibi-test",
        chroma_key=(0, 255, 0),
        tolerance=40,
    )
    assert (out_dir / "manifest.json").exists()
    assert (out_dir / "frames.npz").exists()

    custom_list = list_custom_characters()
    assert len(custom_list) == 1
    assert custom_list[0]["id"] == "chibi-test"
    assert custom_list[0]["frame_count"] == 4
    assert custom_list[0]["has_alpha"] is True

    reg = CharacterRegistry()
    spec = reg.get("chibi-test")
    assert spec is not None and spec.kind == "custom"

    # Verify animated playback in both Stage and Grid layouts.
    agents = CharacterAgent.create_group([spec])
    stage_0 = render_stage_frame(agents, "sakura", 80, 48, 0.0)
    stage_1 = render_stage_frame(agents, "sakura", 80, 48, 0.16)
    assert stage_0.shape == (48, 80, 3)
    assert not np.array_equal(stage_0, stage_1)

    grid_0 = render_grid_frame([spec], "cyber", 80, 48, 0.0)
    grid_1 = render_grid_frame([spec], "cyber", 80, 48, 0.16)
    assert grid_0.shape == (48, 80, 3)
    assert not np.array_equal(grid_0, grid_1)

    assert remove_custom_character("chibi-test") is True
    assert list_custom_characters() == []
    reg.reload()
    assert reg.get("chibi-test") is None
