"""Preset resolution tests."""

from __future__ import annotations

import pytest

from simready_to_web.presets import (
    ASSET_ERROR_OVERRIDES,
    PRESETS,
    list_presets,
    resolve_preset,
    simplification_options,
)


def test_three_presets():
    names = [p.name for p in list_presets()]
    assert names == ["safe", "balanced", "retro"]
    assert set(PRESETS) == {"safe", "balanced", "retro"}


def test_safe_defaults_match_verified_pipeline():
    p = resolve_preset("safe")
    assert p.tex_size == 256
    assert p.webp_quality == 82
    assert p.error == 0.008
    assert p.lock_borders is True
    assert p.preserve_normals_and_uvs is True


def test_balanced_and_retro_sizes():
    assert resolve_preset("balanced").tex_size == 192
    assert resolve_preset("retro").tex_size == 128


def test_cli_overrides():
    p = resolve_preset("safe", tex_size=128, webp_quality=70, error=0.05)
    assert p.tex_size == 128
    assert p.webp_quality == 70
    assert p.error == 0.05


def test_ibc_error_override():
    p = resolve_preset("safe", asset="ibcTank_a02")
    assert p.error == ASSET_ERROR_OVERRIDES["ibcTank_a02"] == 0.003
    # Explicit --error wins
    p2 = resolve_preset("safe", asset="ibcTank_a02", error=0.01)
    assert p2.error == 0.01


def test_unknown_preset():
    with pytest.raises(ValueError, match="Unknown preset"):
        resolve_preset("ultra")


def test_simplification_options_lock_border():
    opts = simplification_options(resolve_preset("safe"))
    assert "LockBorder" in opts["flags"]
    assert opts["weight"] == 1.0
    assert opts["uv"] == 1.0
    assert opts["error"] == 0.008
