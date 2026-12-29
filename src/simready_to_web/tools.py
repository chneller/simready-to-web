"""Resolve external tooling (Blender, gltf-transform, Node)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from .paths import helpers_dir


class ToolingError(RuntimeError):
    pass


def blender_bin() -> Path:
    for key in ("SIMREADY_BLENDER", "BLENDER"):
        env = os.environ.get(key)
        if env and Path(env).exists():
            return Path(env)
    which = shutil.which("blender")
    if which:
        return Path(which)
    raise ToolingError(
        "Blender 4.x not found. Install Blender and put it on PATH, "
        "or set SIMREADY_BLENDER=/path/to/blender"
    )


def node_bin() -> Path:
    which = shutil.which("node")
    if which:
        return Path(which)
    raise ToolingError("Node.js not found. Install Node.js 18+.")


def gltf_transform_bin() -> Path:
    env = os.environ.get("SIMREADY_GLTF_TRANSFORM")
    if env and Path(env).exists():
        return Path(env)
    which = shutil.which("gltf-transform")
    if which:
        return Path(which)
    local = helpers_dir() / "node_modules" / ".bin" / "gltf-transform"
    if local.exists():
        return local
    raise ToolingError(
        "gltf-transform CLI not found. Run: "
        f"cd {helpers_dir()} && npm install   "
        "or: npm install -g @gltf-transform/cli"
    )


def helpers_node_env() -> dict[str, str]:
    """Ensure Node can resolve packages installed under helpers/."""
    helpers = helpers_dir()
    nm = helpers / "node_modules"
    parts = [str(nm)]
    existing = os.environ.get("NODE_PATH", "")
    if existing:
        parts.append(existing)
    return {
        "NODE_PATH": os.pathsep.join(parts),
    }
