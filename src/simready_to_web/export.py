"""Safe USD → GLB export pipeline (selective download + transform restore)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from . import download as dl
from .glb import glb_stats
from .paths import helper_file, helpers_dir
from .presets import Preset, resolve_preset, simplification_options
from .tools import ToolingError, blender_bin, gltf_transform_bin, helpers_node_env, node_bin
from .util import eprint, run_cmd, write_json


def _convert_binary_usd_layers(python_exe: str, asset_dir: Path) -> None:
    """Export binary .usd/.usdc layers to text under asset_dir/.usd_text for Blender."""
    sd = asset_dir / "simready_usd"
    layers = list(sd.rglob("*.usd")) + list(sd.rglob("*.usdc"))
    if not layers:
        return
    textdir = asset_dir / ".usd_text"
    textdir.mkdir(exist_ok=True)
    code = (
        "import sys, os\n"
        "from pxr import Sdf\n"
        "for p in sys.argv[2:]:\n"
        " l = Sdf.Layer.FindOrOpen(p)\n"
        " if l:\n"
        "  rel = os.path.relpath(p, sys.argv[1]).replace(os.sep, '__') + '.usda'\n"
        "  open(os.path.join(sys.argv[1], '.usd_text', rel), 'w').write(l.ExportToString())\n"
    )
    run_cmd([python_exe, "-c", code, str(asset_dir), *[str(p) for p in layers]])


def export_one(
    asset: str,
    *,
    out_dir: Path,
    raw_dir: Path,
    work_dir: Path,
    originals_dir: Path,
    preset_name: str = "safe",
    tex_size: int | None = None,
    webp_quality: int | None = None,
    error: float | None = None,
    offline: bool = False,
    max_mb: float = 200.0,
    tree_cache: Path | None = None,
) -> dict[str, Any]:
    """Export a single asset. Returns a machine-readable record."""
    import sys

    start = time.monotonic()
    preset = resolve_preset(
        preset_name, tex_size=tex_size, webp_quality=webp_quality, error=error, asset=asset
    )
    rec: dict[str, Any] = {
        "asset": asset,
        "preset": preset.to_dict(),
        "issues": [],
        "status": "pending",
    }
    eprint(f"PROCESS {asset} (preset={preset.name})")

    try:
        if not asset.replace("_", "").isalnum():
            raise ValueError(f"Invalid asset name: {asset}")

        final = out_dir / f"{asset}_{preset.name}.glb"
        master = originals_dir / f"{asset}_original.glb"
        out_dir.mkdir(parents=True, exist_ok=True)
        originals_dir.mkdir(parents=True, exist_ok=True)
        work_dir.mkdir(parents=True, exist_ok=True)

        dl_info = dl.download_asset(
            asset,
            raw_dir,
            cache_dir=tree_cache,
            offline=offline,
            max_mb=max_mb,
        )
        rec["selective_download_bytes"] = dl_info["selective_download_bytes"]
        rec["selective_download_mb"] = dl_info["selective_download_mb"]

        asset_dir = raw_dir / asset
        usd = dl.find_usd_root(asset_dir)
        manifest = work_dir / f"{asset}_usd.json"
        stage_report = work_dir / f"{asset}_blender.json"

        run_cmd(
            [sys.executable, str(helper_file("usd_manifest.py")), str(usd), str(manifest)],
            log=work_dir / f"{asset}_usd.log",
        )
        _convert_binary_usd_layers(sys.executable, asset_dir)

        run_cmd(
            [
                blender_bin(),
                "-b",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "--python",
                str(helper_file("blender_safe.py")),
                "--",
                str(usd),
                str(master),
                str(asset_dir),
                str(stage_report),
                str(manifest),
            ],
            log=work_dir / f"{asset}_blender.log",
        )
        rec["validation"] = json.loads(stage_report.read_text(encoding="utf-8"))
        rec["original_tris"] = glb_stats(master)["tris"]

        simp = work_dir / f"{asset}_simplified.glb"
        resized = work_dir / f"{asset}_resized.glb"
        webp = work_dir / f"{asset}_webp.glb"
        opts = simplification_options(preset)
        rec["simplification"] = {
            "skipped": not preset.simplify,
            "relative_error": opts["error"],
            "lock_borders": opts["lock_borders"],
            "preserve_normals_and_uvs": opts["preserve_normals_and_uvs"],
            "ratio": opts["ratio"],
            "tex_size": preset.tex_size,
            "webp_quality": preset.webp_quality,
        }

        env = helpers_node_env()
        # original (and any simplify=False preset) keeps 100% of master triangles.
        mesh_src = master
        if preset.simplify:
            run_cmd(
                [
                    node_bin(),
                    str(helper_file("simplify.mjs")),
                    str(master),
                    str(simp),
                    json.dumps(opts),
                ],
                log=work_dir / f"{asset}_simplify.log",
                env=env,
                cwd=helpers_dir(),
            )
            mesh_src = simp
            rec["safe_tris"] = glb_stats(simp)["tris"]
        else:
            rec["safe_tris"] = rec["original_tris"]

        gt = gltf_transform_bin()
        size = str(preset.tex_size)
        for args in (
            ["resize", str(mesh_src), str(resized), "--width", size, "--height", size],
            ["webp", str(resized), str(webp), "--quality", str(preset.webp_quality)],
            ["draco", str(webp), str(final), "--method", "edgebreaker"],
        ):
            run_cmd([gt, *args], log=work_dir / f"{asset}_{args[0]}.log")

        verification = json.loads(
            run_cmd(
                [node_bin(), str(helper_file("verify.mjs")), str(master), str(final)],
                env=env,
                cwd=helpers_dir(),
            )
        )
        rec["verification"] = verification
        rec["safe_tris"] = verification["triangles"]
        rec["final_glb_bytes"] = final.stat().st_size
        rec["final_glb_kb"] = round(final.stat().st_size / 1024, 1)
        rec["output"] = str(final)

        for mat in rec["validation"].get("materials", []):
            for fix in mat.get("fixes", []):
                rec["issues"].append(f"{mat['name']}: {fix}")
            if mat.get("empty_image_nodes") and not mat.get("fixes"):
                rec["issues"].append(f"{mat['name']}: unresolved empty image nodes")

        if not verification["bounds"]["passed"]:
            raise RuntimeError("Final geometry bounds exceed 2.5% of original extent")
        if not verification["textures"]["passed"]:
            raise RuntimeError("Final texture verification failed")
        if not verification["compression"]["draco"]:
            raise RuntimeError("Final Draco compression missing")

        for p in (simp, resized, webp):
            if p.exists():
                p.unlink()
        rec["status"] = "ok"
    except Exception as exc:  # noqa: BLE001 — record per-asset failure
        rec["status"] = "failed"
        rec["issues"].append(str(exc))
        eprint(f"FAILED {asset}: {exc}")

    rec["export_seconds"] = round(time.monotonic() - start, 3)
    return rec


def build_report(records: list[dict[str, Any]]) -> dict[str, Any]:
    ok = [x for x in records if x.get("status") == "ok"]
    return {
        "units": {
            "selective_download_mb": "1,000,000 bytes",
            "final_glb_kb": "1,024 bytes",
            "export_seconds": "download/cache check through final verification",
        },
        "items": records,
        "totals": {
            "selective_download_bytes": sum(x.get("selective_download_bytes", 0) for x in records),
            "selective_download_mb": round(
                sum(x.get("selective_download_bytes", 0) for x in records) / 1e6, 3
            ),
            "original_tris": sum(x.get("original_tris", 0) for x in records),
            "safe_tris": sum(x.get("safe_tris", 0) for x in records),
            "final_glb_bytes": sum(x.get("final_glb_bytes", 0) for x in records),
            "final_glb_kb": round(sum(x.get("final_glb_bytes", 0) for x in records) / 1024, 1),
            "average_final_glb_kb": round(
                sum(x.get("final_glb_bytes", 0) for x in ok) / 1024 / max(1, len(ok)), 1
            ),
            "export_seconds": round(sum(x.get("export_seconds", 0) for x in records), 3),
            "ok": len(ok),
            "failed": sum(1 for x in records if x.get("status") == "failed"),
        },
    }


def dry_run_batch(
    assets: list[str],
    *,
    offline: bool = False,
    tree_cache: Path | None = None,
) -> dict[str, Any]:
    items = []
    for asset in assets:
        eprint(f"DRY-RUN {asset}")
        try:
            info = dl.dry_run_asset(asset, cache_dir=tree_cache, offline=offline)
            info["status"] = "ok"
        except Exception as exc:  # noqa: BLE001
            info = {"asset": asset, "status": "failed", "error": str(exc)}
            eprint(f"FAILED {asset}: {exc}")
        items.append(info)

    ok = [x for x in items if x.get("status") == "ok"]
    return {
        "mode": "dry-run",
        "items": items,
        "totals": {
            "assets": len(items),
            "ok": len(ok),
            "failed": len(items) - len(ok),
            "selective_download_mb": round(sum(x.get("selective_download_mb", 0) for x in ok), 3),
            "full_download_mb": round(sum(x.get("full_download_mb", 0) for x in ok), 3),
            "savings_mb": round(sum(x.get("savings_mb", 0) for x in ok), 3),
        },
    }


def ensure_export_tooling() -> None:
    """Fail fast with a clear message if required tools are missing."""
    missing: list[str] = []
    try:
        blender_bin()
    except ToolingError as e:
        missing.append(str(e))
    try:
        node_bin()
    except ToolingError as e:
        missing.append(str(e))
    try:
        gltf_transform_bin()
    except ToolingError as e:
        missing.append(str(e))
    try:
        import pxr  # noqa: F401
    except ImportError:
        missing.append("usd-core (pxr) not installed. pip install 'simready-to-web[usd]'")
    if missing:
        raise ToolingError("Missing required tools:\n- " + "\n- ".join(missing))


# Re-export for typing convenience
__all__ = [
    "Preset",
    "build_report",
    "dry_run_batch",
    "ensure_export_tooling",
    "export_one",
    "write_json",
]
