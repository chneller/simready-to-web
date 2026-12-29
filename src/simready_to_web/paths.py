"""Package-relative path helpers (no hardcoded workspace paths)."""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from pathlib import Path


@lru_cache(maxsize=1)
def package_root() -> Path:
    """Filesystem path to the installed `simready_to_web` package."""
    return Path(str(resources.files("simready_to_web")))


def helpers_dir() -> Path:
    return package_root() / "helpers"


def data_dir() -> Path:
    return package_root() / "data"


def helper_file(name: str) -> Path:
    path = helpers_dir() / name
    if not path.exists():
        raise FileNotFoundError(f"Missing packaged helper: {path}")
    return path
