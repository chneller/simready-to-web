"""Export pipeline unit tests (mocked tooling)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from simready_to_web import export as export_mod
from simready_to_web.presets import resolve_preset


def _write_fake_glb(path: Path, *, tris: int = 100) -> None:
    """Minimal stand-in file so pathlib.stat / cleanup succeed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"glTF" + tris.to_bytes(4, "little") + b"\x00" * 12)


@pytest.fixture
def export_dirs(tmp_path: Path) -> dict[str, Path]:
    return {
        "out": tmp_path / "glb",
        "raw": tmp_path / "raw",
        "work": tmp_path / "work",
        "originals": tmp_path / "originals",
    }


def _patch_common(monkeypatch: pytest.MonkeyPatch, *, tris_fn) -> None:
    monkeypatch.setattr(
        export_mod.dl,
        "download_asset",
        lambda *a, **k: {"selective_download_bytes": 1_000_000, "selective_download_mb": 1.0},
    )
    monkeypatch.setattr(
        export_mod.dl,
        "find_usd_root",
        lambda asset_dir: asset_dir / "simready_usd" / "asset.usda",
    )
    monkeypatch.setattr(export_mod, "blender_bin", lambda: "blender")
    monkeypatch.setattr(export_mod, "node_bin", lambda: "node")
    monkeypatch.setattr(export_mod, "gltf_transform_bin", lambda: "gltf-transform")
    monkeypatch.setattr(export_mod, "helpers_node_env", lambda: None)
    monkeypatch.setattr(export_mod, "helpers_dir", lambda: Path("."))
    monkeypatch.setattr(export_mod, "helper_file", lambda name: Path(name))
    monkeypatch.setattr(export_mod, "_convert_binary_usd_layers", lambda *a, **k: None)
    monkeypatch.setattr(export_mod, "glb_stats", tris_fn)


def _seed_usd(raw_dir: Path, asset: str) -> None:
    usd_root = raw_dir / asset / "simready_usd"
    usd_root.mkdir(parents=True)
    (usd_root / "asset.usda").write_text("#usda 1.0\n", encoding="utf-8")


def test_original_skips_meshopt_simplify(
    monkeypatch: pytest.MonkeyPatch, export_dirs: dict[str, Path]
):
    asset = "drum_steel_a01"
    master = export_dirs["originals"] / f"{asset}_original.glb"
    final = export_dirs["out"] / f"{asset}_original.glb"
    calls: list[list[str]] = []

    _patch_common(monkeypatch, tris_fn=lambda path: {"tris": 42_000})

    def fake_run_cmd(cmd: list[str], **kwargs: Any) -> str:
        calls.append([str(c) for c in cmd])
        joined = " ".join(str(c) for c in cmd)
        if "blender_safe.py" in joined:
            _write_fake_glb(master, tris=42_000)
            Path(cmd[cmd.index("--") + 4]).write_text(
                json.dumps({"materials": []}), encoding="utf-8"
            )
            return ""
        if "usd_manifest.py" in joined:
            Path(cmd[3]).write_text("{}", encoding="utf-8")
            return ""
        if cmd and str(cmd[0]) == "gltf-transform":
            _write_fake_glb(Path(cmd[3]))
            return ""
        if "verify.mjs" in joined:
            return json.dumps(
                {
                    "bounds": {"passed": True},
                    "textures": {"passed": True},
                    "compression": {"draco": True},
                    "triangles": 42_000,
                }
            )
        return ""

    monkeypatch.setattr(export_mod, "run_cmd", fake_run_cmd)
    _seed_usd(export_dirs["raw"], asset)

    rec = export_mod.export_one(
        asset,
        out_dir=export_dirs["out"],
        raw_dir=export_dirs["raw"],
        work_dir=export_dirs["work"],
        originals_dir=export_dirs["originals"],
        preset_name="original",
    )

    assert rec["status"] == "ok", rec.get("issues")
    assert rec["preset"]["name"] == "original"
    assert rec["preset"]["simplify"] is False
    assert rec["preset"]["tex_size"] == 512
    assert rec["simplification"]["skipped"] is True
    assert rec["original_tris"] == 42_000
    assert rec["safe_tris"] == 42_000
    assert final.exists()

    joined_calls = [" ".join(c) for c in calls]
    assert not any("simplify.mjs" in line for line in joined_calls)
    assert any("verify.mjs" in line for line in joined_calls)
    assert any(line.startswith("gltf-transform resize") for line in joined_calls)
    assert any(line.startswith("gltf-transform webp") for line in joined_calls)
    assert any(line.startswith("gltf-transform draco") for line in joined_calls)

    resize = next(c for c in calls if c and c[0] == "gltf-transform" and c[1] == "resize")
    assert Path(resize[2]) == master
    assert "--width" in resize and "512" in resize


def test_safe_still_runs_simplify(monkeypatch: pytest.MonkeyPatch, export_dirs: dict[str, Path]):
    asset = "drum_steel_a01"
    master = export_dirs["originals"] / f"{asset}_original.glb"
    calls: list[list[str]] = []

    _patch_common(
        monkeypatch,
        tris_fn=lambda path: {"tris": 10_000 if "simplified" in path.name else 42_000},
    )

    def fake_run_cmd(cmd: list[str], **kwargs: Any) -> str:
        calls.append([str(c) for c in cmd])
        joined = " ".join(str(c) for c in cmd)
        if "blender_safe.py" in joined:
            _write_fake_glb(master)
            Path(cmd[cmd.index("--") + 4]).write_text(
                json.dumps({"materials": []}), encoding="utf-8"
            )
            return ""
        if "usd_manifest.py" in joined:
            Path(cmd[3]).write_text("{}", encoding="utf-8")
            return ""
        if "simplify.mjs" in joined:
            _write_fake_glb(Path(cmd[3]))
            return ""
        if cmd and str(cmd[0]) == "gltf-transform":
            _write_fake_glb(Path(cmd[3]))
            return ""
        if "verify.mjs" in joined:
            return json.dumps(
                {
                    "bounds": {"passed": True},
                    "textures": {"passed": True},
                    "compression": {"draco": True},
                    "triangles": 10_000,
                }
            )
        return ""

    monkeypatch.setattr(export_mod, "run_cmd", fake_run_cmd)
    _seed_usd(export_dirs["raw"], asset)

    rec = export_mod.export_one(
        asset,
        out_dir=export_dirs["out"],
        raw_dir=export_dirs["raw"],
        work_dir=export_dirs["work"],
        originals_dir=export_dirs["originals"],
        preset_name="safe",
    )

    assert rec["status"] == "ok", rec.get("issues")
    assert rec["simplification"]["skipped"] is False
    assert resolve_preset("safe").simplify is True
    assert any("simplify.mjs" in " ".join(c) for c in calls)
