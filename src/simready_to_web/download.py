"""Selective Hugging Face download for NVIDIA SimReady assets."""

from __future__ import annotations

import concurrent.futures
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .util import run_cmd

HF_DATASET = "nvidia/simready-assets"
HF_ROOT = f"https://huggingface.co/datasets/{HF_DATASET}"
HF_API = f"https://huggingface.co/api/datasets/{HF_DATASET}/tree/main/"

# Skip bulky / non-render payloads. Selective download is the key size win.
SKIP_SUBSTRINGS = (
    "/source_assets/",
    "/.thumbs/",
    "/.metadata/",
    "/runnables/",
    "instances_mujoco",
    "instances_newton",
    "instances_physx",
    "/payloads/MuJoCo/",
    "/payloads/Newton/",
    "/payloads/PhysX/",
)


def should_skip(path: str) -> bool:
    needle = "/" + path if not path.startswith("/") else path
    return any(s in needle for s in SKIP_SUBSTRINGS)


def fetch_tree(asset: str, *, cache_dir: Path | None = None, offline: bool = False) -> list[dict[str, Any]]:
    """List the Hugging Face file tree for one asset (with pagination + cache)."""
    cache_path = None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path = cache_dir / f"{asset}.json"
        if offline:
            if not cache_path.exists():
                raise RuntimeError(f"Offline tree manifest unavailable: {asset}")
            return json.loads(cache_path.read_text(encoding="utf-8"))
        if cache_path.exists() and not offline:
            # Prefer a fresh listing when online; fall through.
            pass

    if offline:
        raise RuntimeError(f"Offline tree manifest unavailable: {asset}")

    url = HF_API + urllib.parse.quote(asset) + "?recursive=true&limit=1000"
    files: list[dict[str, Any]] = []
    while url:
        with urllib.request.urlopen(url, timeout=90) as resp:
            files.extend(json.load(resp))
            link = resp.headers.get("Link", "")
        match = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = match.group(1) if match else None

    if cache_path is not None:
        cache_path.write_text(json.dumps(files, indent=2), encoding="utf-8")
    return files


def summarize_tree(files: list[dict[str, Any]]) -> dict[str, Any]:
    all_files = [x for x in files if x.get("type") == "file"]
    selected = [x for x in all_files if not should_skip(x.get("path", ""))]
    full_bytes = sum(int(x.get("size") or 0) for x in all_files)
    selected_bytes = sum(int(x.get("size") or 0) for x in selected)
    return {
        "file_count_full": len(all_files),
        "file_count_selected": len(selected),
        "full_bytes": full_bytes,
        "full_mb": round(full_bytes / 1e6, 3),
        "selective_bytes": selected_bytes,
        "selective_mb": round(selected_bytes / 1e6, 3),
        "skipped_bytes": full_bytes - selected_bytes,
        "skipped_mb": round((full_bytes - selected_bytes) / 1e6, 3),
        "selected_files": selected,
    }


def dry_run_asset(
    asset: str,
    *,
    cache_dir: Path | None = None,
    offline: bool = False,
) -> dict[str, Any]:
    files = fetch_tree(asset, cache_dir=cache_dir, offline=offline)
    summary = summarize_tree(files)
    return {
        "asset": asset,
        "selective_download_mb": summary["selective_mb"],
        "full_download_mb": summary["full_mb"],
        "savings_mb": summary["skipped_mb"],
        "file_count_selected": summary["file_count_selected"],
        "file_count_full": summary["file_count_full"],
    }


def download_asset(
    asset: str,
    dest_dir: Path,
    *,
    cache_dir: Path | None = None,
    offline: bool = False,
    max_mb: float = 200.0,
    workers: int = 6,
) -> dict[str, Any]:
    """Download selected files for an asset into dest_dir/<asset>/..."""
    files = fetch_tree(asset, cache_dir=cache_dir, offline=offline)
    summary = summarize_tree(files)
    selected = summary["selected_files"]
    if not selected:
        raise RuntimeError(f"No selected files for {asset}")
    size = summary["selective_bytes"]
    if size > max_mb * 1e6:
        raise RuntimeError(
            f"{asset} selected size {size / 1e6:.2f} MB exceeds --max-mb {max_mb}"
        )

    root = dest_dir / asset
    root.mkdir(parents=True, exist_ok=True)

    def get(entry: dict[str, Any]) -> None:
        path = entry["path"]
        # HF paths are "<asset>/..."
        rel = path.split("/", 1)[1] if "/" in path else path
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        expected = int(entry.get("size") or 0)
        if dst.exists() and dst.stat().st_size == expected:
            return
        if offline:
            raise RuntimeError(f"Offline file missing or wrong size: {dst}")
        tmp = dst.with_name(dst.name + ".part")
        url = HF_ROOT + "/resolve/main/" + urllib.parse.quote(path)
        run_cmd(["curl", "-fLsS", "--retry", "3", "-o", str(tmp), url])
        if tmp.stat().st_size != expected:
            raise RuntimeError(f"Download size mismatch: {dst}")
        tmp.replace(dst)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(get, selected))

    return {
        "asset": asset,
        "selective_download_bytes": size,
        "selective_download_mb": round(size / 1e6, 3),
        "full_download_mb": summary["full_mb"],
        "file_count_selected": summary["file_count_selected"],
        "path": str(root),
    }


def find_usd_root(asset_dir: Path) -> Path:
    """Pick the preferred SimReady USD entrypoint under simready_usd/."""
    sd = asset_dir / "simready_usd"
    if not sd.is_dir():
        raise RuntimeError(f"Missing simready_usd/ under {asset_dir}")
    candidates = sorted(
        p for p in sd.iterdir() if p.suffix.lower() in {".usd", ".usda", ".usdc"}
    )
    if not candidates:
        raise RuntimeError(f"No USD root found in {sd}")
    preferred = [p for p in candidates if p.name.startswith("sm_")]
    return (preferred or candidates)[0]
