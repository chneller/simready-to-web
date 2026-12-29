"""CLI smoke tests: --help, search --json, doctor --json, dry-run formatting."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "simready_to_web", *args],
        cwd=str(ROOT),
        text=True,
        capture_output=True,
        check=check,
    )


def test_module_help():
    p = run_cli("--help")
    assert p.returncode == 0
    assert "doctor" in p.stdout
    assert "search" in p.stdout
    assert "export" in p.stdout


def test_version():
    p = run_cli("--version")
    assert p.returncode == 0
    assert "0.1.0" in p.stdout


def test_search_json_schema():
    p = run_cli("search", "drum", "--json")
    assert p.returncode == 0, p.stderr
    data = json.loads(p.stdout)
    assert data["query"] == "drum"
    assert data["catalog_asset_count"] == 3285
    assert data["count"] >= 1
    assert any(r["name"] == "drum_steel_a01" for r in data["results"])
    assert all("name" in r and "category" in r for r in data["results"])


def test_search_text_grouped():
    p = run_cli("search", "jerryCan", "--limit", "5")
    assert p.returncode == 0
    assert "jerryCan" in p.stdout or "tools_jerryCan" in p.stdout


def test_doctor_json_schema():
    p = run_cli("doctor", "--json")
    # May be exit 3 if Blender/usd missing in CI — still must emit valid JSON
    data = json.loads(p.stdout)
    assert "ok" in data
    assert "checks" in data
    assert isinstance(data["checks"], list)
    assert p.returncode in (0, 3)


def test_presets_json():
    p = run_cli("presets", "--json")
    assert p.returncode == 0
    data = json.loads(p.stdout)
    names = [x["name"] for x in data["presets"]]
    assert names == ["original", "safe", "balanced", "retro"]
    by_name = {x["name"]: x for x in data["presets"]}
    assert by_name["original"]["tex_size"] == 512
    assert by_name["original"]["simplify"] is False
    assert by_name["safe"]["simplify"] is True


def test_export_accepts_original_preset():
    from simready_to_web.cli import build_parser

    args = build_parser().parse_args(
        ["export", "drum_steel_a01", "--preset", "original", "--json"]
    )
    assert args.preset == "original"
    assert args.json is True


def test_export_requires_assets():
    p = run_cli("export", "--json")
    assert p.returncode == 2
    assert "error" in p.stderr.lower() or "No assets" in p.stderr


def test_export_unknown_asset():
    p = run_cli("export", "not_a_real_asset_zz99", "--json")
    assert p.returncode == 2
    assert "Unknown" in p.stderr


def test_export_dry_run_formatting_offline_missing_cache(tmp_path):
    """--dry-run --offline without a tree cache should fail the asset cleanly."""
    out = tmp_path / "out"
    p = run_cli(
        "export",
        "drum_steel_a01",
        "--dry-run",
        "--offline",
        "--out",
        str(out),
        "--json",
    )
    # Network-less offline without cache → failed item, valid JSON
    data = json.loads(p.stdout)
    assert data["mode"] == "dry-run"
    assert data["totals"]["assets"] == 1
    assert data["items"][0]["asset"] == "drum_steel_a01"
    assert data["items"][0]["status"] == "failed"
    assert "selective_download_mb" in data["totals"]
    assert p.returncode in (1, 4)


def test_export_help_lists_presets():
    p = run_cli("export", "--help")
    assert p.returncode == 0
    assert "original" in p.stdout
    assert "safe" in p.stdout
    assert "balanced" in p.stdout
    assert "retro" in p.stdout
    assert "no Meshopt" in p.stdout or "full triangles" in p.stdout
    assert "--dry-run" in p.stdout
    assert "--thumbs" in p.stdout
    assert "--sheet" in p.stdout
