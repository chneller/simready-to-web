"""Three.js contact sheets and inventory thumbnails via Playwright."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .paths import helper_file, helpers_dir
from .tools import helpers_node_env, node_bin
from .util import eprint, run_cmd


def render_sheet(
    report_path: Path,
    glb_dir: Path,
    output: Path,
    *,
    title: str | None = None,
) -> Path:
    """Render a contact sheet PNG/WebP for the exported batch."""
    eprint(f"SHEET {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "report": str(report_path.resolve()),
        "glbDir": str(glb_dir.resolve()),
        "output": str(output.resolve()),
        "title": title or "SimReady · safe exports",
        "mode": "sheet",
    }
    run_cmd(
        [node_bin(), str(helper_file("shoot.mjs")), json.dumps(payload)],
        env=helpers_node_env(),
        cwd=helpers_dir(),
    )
    return output


def render_thumbs(
    items: list[dict[str, Any]],
    thumbs_dir: Path,
    *,
    size: int = 256,
) -> list[dict[str, Any]]:
    """Render transparent 256×256 WebP inventory thumbnails per GLB."""
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    for item in items:
        if item.get("status") != "ok" or not item.get("output"):
            continue
        glb = Path(item["output"])
        out = thumbs_dir / f"{item['asset']}.webp"
        eprint(f"THUMB {out.name}")
        payload = {
            "glb": str(glb.resolve()),
            "output": str(out.resolve()),
            "size": size,
            "mode": "thumb",
            "transparent": True,
        }
        run_cmd(
            [node_bin(), str(helper_file("shoot.mjs")), json.dumps(payload)],
            env=helpers_node_env(),
            cwd=helpers_dir(),
        )
        results.append(
            {
                "asset": item["asset"],
                "thumb": str(out),
                "bytes": out.stat().st_size if out.exists() else 0,
            }
        )
    return results
