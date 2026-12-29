"""Small shared helpers."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence


def eprint(*args: Any, **kwargs: Any) -> None:
    """Progress / diagnostics go to stderr so --json stdout stays clean."""
    kwargs.setdefault("file", sys.stderr)
    print(*args, **kwargs)


def run_cmd(
    cmd: Sequence[str | Path],
    *,
    log: Path | None = None,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> str:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    proc = subprocess.run(
        [str(x) for x in cmd],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=merged,
        cwd=str(cwd) if cwd else None,
        check=False,
    )
    if log is not None:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(proc.stdout or "", encoding="utf-8")
    if proc.returncode:
        tail = (proc.stdout or "")[-4000:]
        raise RuntimeError(f"Command failed ({proc.returncode}): {cmd}\n{tail}")
    return proc.stdout or ""


def which(name: str) -> str | None:
    return shutil.which(name)


def dump_json(payload: Any, *, indent: int | None = 2) -> str:
    return json.dumps(payload, indent=indent, sort_keys=False)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_json(payload) + "\n", encoding="utf-8")
