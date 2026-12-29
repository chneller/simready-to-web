"""Offline catalog index over the bundled NVIDIA SimReady asset name list."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any, Iterable


_VARIANT_RE = re.compile(r"_[a-z]\d{2}$", re.IGNORECASE)


@dataclass(frozen=True)
class CatalogEntry:
    name: str
    category: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def category_for(name: str) -> str:
    """Derive a stable prefix category from an asset name."""
    base = _VARIANT_RE.sub("", name)
    if "_" in base:
        return base.split("_", 1)[0]
    # camelCase fallback: split before the first capital after index 0
    m = re.match(r"^([a-z]+|[A-Z][a-z0-9]*)", base)
    return m.group(1) if m else base


def _read_assets_txt() -> list[str]:
    root = resources.files("simready_to_web").joinpath("data")
    text = root.joinpath("assets.txt").read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip()]


@lru_cache(maxsize=1)
def load_catalog() -> tuple[CatalogEntry, ...]:
    return tuple(CatalogEntry(name=n, category=category_for(n)) for n in _read_assets_txt())


def catalog_stats() -> dict[str, Any]:
    entries = load_catalog()
    categories: dict[str, int] = {}
    for e in entries:
        categories[e.category] = categories.get(e.category, 0) + 1
    return {
        "asset_count": len(entries),
        "category_count": len(categories),
        "categories": dict(sorted(categories.items(), key=lambda kv: (-kv[1], kv[0]))),
    }


def search(
    query: str,
    *,
    category: str | None = None,
    limit: int = 25,
) -> list[CatalogEntry]:
    """Case-insensitive substring search over the offline catalog."""
    if limit < 1:
        raise ValueError("--limit must be >= 1")
    q = (query or "").strip().lower()
    cat = (category or "").strip().lower() or None
    hits: list[CatalogEntry] = []
    for entry in load_catalog():
        if cat and not entry.category.lower().startswith(cat) and cat not in entry.category.lower():
            # Also allow matching the category prefix against the full name path.
            if not entry.name.lower().startswith(cat):
                continue
        if q and q not in entry.name.lower() and q not in entry.category.lower():
            continue
        hits.append(entry)
        if len(hits) >= limit:
            break
    return hits


def resolve_assets(
    names: Iterable[str],
    *,
    from_file: Path | None = None,
    require_catalog: bool = True,
) -> list[str]:
    """Collect and validate asset names from CLI args and/or a text file."""
    ordered: list[str] = []
    seen: set[str] = set()

    def add(raw: str) -> None:
        name = raw.strip()
        if not name or name.startswith("#"):
            return
        if not name.replace("_", "").isalnum():
            raise ValueError(f"Invalid asset name: {name!r}")
        if name not in seen:
            seen.add(name)
            ordered.append(name)

    for n in names:
        add(n)
    if from_file is not None:
        text = Path(from_file).read_text(encoding="utf-8")
        for line in text.splitlines():
            add(line)

    if not ordered:
        raise ValueError("No assets specified. Pass asset names or --from-file.")

    if require_catalog:
        known = {e.name for e in load_catalog()}
        unknown = [n for n in ordered if n not in known]
        if unknown:
            raise ValueError(
                "Unknown asset name(s) not in bundled catalog: " + ", ".join(unknown)
            )
    return ordered


def write_catalog_json(path: Path) -> dict[str, Any]:
    """Write a derived catalog JSON (name + category) for tooling."""
    entries = load_catalog()
    payload = {
        "source": "NVIDIA SimReady Assets (names only; CC BY 4.0 metadata index)",
        "asset_count": len(entries),
        "assets": [e.to_dict() for e in entries],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload
