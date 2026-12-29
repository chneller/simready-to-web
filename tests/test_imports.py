"""Syntax / import smoke tests for the public package surface."""

from __future__ import annotations

import ast
from pathlib import Path

import simready_to_web
from simready_to_web import catalog, cli, doctor, download, export, glb, presets, render, tools


PKG = Path(simready_to_web.__file__).resolve().parent


def test_version():
    assert simready_to_web.__version__ == "0.1.0"


def test_public_modules_importable():
    assert catalog.load_catalog
    assert cli.main
    assert doctor.run_doctor
    assert download.should_skip
    assert export.build_report
    assert glb.triangle_count
    assert presets.resolve_preset
    assert render.render_sheet
    assert tools.node_bin


def test_all_python_files_parse():
    files = list(PKG.rglob("*.py"))
    assert files
    for path in files:
        source = path.read_text(encoding="utf-8")
        ast.parse(source, filename=str(path))


def test_helpers_present():
    helpers = PKG / "helpers"
    for name in (
        "blender_safe.py",
        "usd_manifest.py",
        "simplify.mjs",
        "verify.mjs",
        "shoot.mjs",
        "sheet.html",
        "package.json",
    ):
        assert (helpers / name).is_file(), name


def test_catalog_data_present():
    assert (PKG / "data" / "assets.txt").is_file()
    assert (PKG / "data" / "catalog.json").is_file()
