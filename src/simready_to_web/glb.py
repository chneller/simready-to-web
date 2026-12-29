"""Lightweight GLB inspection helpers (no Node required)."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any


def read_glb_json(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    if len(data) < 20 or data[0:4] != b"glTF":
        raise ValueError(f"Not a GLB file: {path}")
    length = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20 : 20 + length])


def triangle_count(path: Path) -> int:
    j = read_glb_json(path)
    accessors = j.get("accessors") or []
    total = 0
    for mesh in j.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            if "indices" in prim:
                total += accessors[prim["indices"]]["count"] // 3
            else:
                pos = prim["attributes"]["POSITION"]
                total += accessors[pos]["count"] // 3
    return total


def glb_stats(path: Path) -> dict[str, Any]:
    return {
        "path": str(path),
        "bytes": path.stat().st_size,
        "kb": round(path.stat().st_size / 1024, 1),
        "tris": triangle_count(path),
    }
