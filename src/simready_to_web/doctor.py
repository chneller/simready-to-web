"""Environment diagnostics for simready-to-web prerequisites."""

from __future__ import annotations

import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import __version__
from .paths import helpers_dir


@dataclass
class Check:
    id: str
    name: str
    ok: bool
    required: bool
    version: str | None = None
    path: str | None = None
    detail: str | None = None
    fix: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DoctorReport:
    ok: bool
    version: str
    python: str
    platform: str
    checks: list[Check] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "version": self.version,
            "python": self.python,
            "platform": self.platform,
            "checks": [c.to_dict() for c in self.checks],
        }


def _run(cmd: list[str], timeout: float = 20.0) -> tuple[int, str]:
    try:
        p = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout,
            check=False,
        )
        return p.returncode, (p.stdout or "").strip()
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, "timed out"


def _find_blender() -> tuple[str | None, str | None]:
    env = os.environ.get("SIMREADY_BLENDER") or os.environ.get("BLENDER")
    candidates: list[str] = []
    if env:
        candidates.append(env)
    which = shutil.which("blender")
    if which:
        candidates.append(which)
    # Common local installs from the seed tooling layout
    for pattern in (
        Path.home() / "blender" / "blender",
        Path("/usr/local/bin/blender"),
        Path("/opt/blender/blender"),
    ):
        if pattern.exists():
            candidates.append(str(pattern))
    for c in candidates:
        if Path(c).exists():
            code, out = _run([c, "--version"], timeout=30)
            if code == 0 and out:
                m = re.search(r"Blender\s+(\d+\.\d+(?:\.\d+)?)", out)
                return c, (m.group(1) if m else out.splitlines()[0])
    return None, None


def _node_module_ok(module: str) -> tuple[bool, str | None]:
    """Resolve a Node package from helpers/ or the process cwd."""
    code, out = _run(
        [
            "node",
            "-e",
            (
                "const {createRequire}=require('module');"
                f"const r=createRequire({json.dumps(str(helpers_dir() / 'package.json'))});"
                f"try{{const p=r.resolve({json.dumps(module)});console.log(p)}}"
                f"catch(e){{"
                f"try{{const r2=createRequire(process.cwd()+'/package.json');"
                f"console.log(r2.resolve({json.dumps(module)}))}}"
                f"catch(e2){{process.exit(2)}}"
                f"}}"
            ),
        ]
    )
    if code == 0 and out:
        return True, out.splitlines()[-1]
    return False, None


def run_doctor() -> DoctorReport:
    checks: list[Check] = []

    # Python
    py_ok = sys.version_info >= (3, 10)
    checks.append(
        Check(
            id="python",
            name="Python",
            ok=py_ok,
            required=True,
            version="{}.{}.{}".format(*sys.version_info[:3]),
            path=sys.executable,
            detail=None if py_ok else "Python 3.10+ is required",
            fix="Install Python 3.10 or newer: https://www.python.org/downloads/",
        )
    )

    # usd-core (pxr)
    pxr_spec = importlib.util.find_spec("pxr")
    pxr_version = None
    if pxr_spec:
        code, out = _run([sys.executable, "-c", "from pxr import Usd; print(getattr(Usd,'__version__', 'ok'))"])
        if code == 0:
            pxr_version = out.splitlines()[-1]
    checks.append(
        Check(
            id="usd_core",
            name="usd-core (pxr)",
            ok=pxr_spec is not None,
            required=True,
            version=pxr_version,
            detail="Used to read USD stage transforms before Blender import",
            fix="pip install 'simready-to-web[usd]'   # or: pip install usd-core",
        )
    )

    # Blender 4.x
    blender_path, blender_ver = _find_blender()
    blender_ok = False
    if blender_path and blender_ver:
        m = re.match(r"(\d+)", blender_ver)
        blender_ok = bool(m and int(m.group(1)) >= 4)
    checks.append(
        Check(
            id="blender",
            name="Blender 4.x",
            ok=blender_ok,
            required=True,
            version=blender_ver,
            path=blender_path,
            detail="Headless USD import + GLB master export",
            fix=(
                "Install Blender 4.x and ensure `blender` is on PATH, "
                "or set SIMREADY_BLENDER=/path/to/blender"
            ),
        )
    )

    # Node.js
    node_path = shutil.which("node")
    node_ver = None
    if node_path:
        code, out = _run([node_path, "--version"])
        if code == 0:
            node_ver = out.lstrip("v")
    node_ok = bool(node_path and node_ver)
    checks.append(
        Check(
            id="nodejs",
            name="Node.js",
            ok=node_ok,
            required=True,
            version=node_ver,
            path=node_path,
            fix="Install Node.js 18+: https://nodejs.org/",
        )
    )

    # gltf-transform CLI
    gt = shutil.which("gltf-transform")
    gt_ver = None
    if gt:
        code, out = _run([gt, "--version"])
        if code == 0 and out:
            gt_ver = out.splitlines()[0]
    # Also accept local npx / helpers node_modules binary
    if not gt:
        local = helpers_dir() / "node_modules" / ".bin" / "gltf-transform"
        if local.exists():
            gt = str(local)
            code, out = _run([gt, "--version"])
            if code == 0 and out:
                gt_ver = out.splitlines()[0]
    checks.append(
        Check(
            id="gltf_transform",
            name="@gltf-transform/cli",
            ok=bool(gt),
            required=True,
            version=gt_ver,
            path=gt,
            fix=(
                "npm install -g @gltf-transform/cli\n"
                "  # or from the helpers folder:\n"
                f"  cd {helpers_dir()} && npm install"
            ),
        )
    )

    # meshoptimizer
    mesh_ok, mesh_path = (False, None)
    if node_ok:
        mesh_ok, mesh_path = _node_module_ok("meshoptimizer")
    checks.append(
        Check(
            id="meshoptimizer",
            name="meshoptimizer",
            ok=mesh_ok,
            required=True,
            path=mesh_path,
            detail="Attribute-aware Meshopt simplification",
            fix=f"cd {helpers_dir()} && npm install",
        )
    )

    # Playwright (optional — sheet / thumbs)
    pw_ok = False
    pw_ver = None
    if node_ok:
        code, out = _run(
            [
                "node",
                "-e",
                (
                    "const {createRequire}=require('module');"
                    f"const r=createRequire({json.dumps(str(helpers_dir() / 'package.json'))});"
                    "try{const p=require(r.resolve('playwright/package.json'));"
                    "console.log(p.version)}catch(e){"
                    "try{const r2=createRequire(process.cwd()+'/package.json');"
                    "console.log(require(r2.resolve('playwright/package.json')).version)}"
                    "catch(e2){process.exit(2)}}"
                ),
            ]
        )
        if code == 0 and out:
            pw_ok = True
            pw_ver = out.splitlines()[-1]
    checks.append(
        Check(
            id="playwright",
            name="Playwright",
            ok=pw_ok,
            required=False,
            version=pw_ver,
            detail="Optional. Required for --sheet / --thumbs Three.js renders",
            fix=(
                f"cd {helpers_dir()} && npm install && npx playwright install chromium"
            ),
        )
    )

    # curl (selective HF downloads)
    curl = shutil.which("curl")
    checks.append(
        Check(
            id="curl",
            name="curl",
            ok=bool(curl),
            required=True,
            path=curl,
            fix="Install curl via your OS package manager",
        )
    )

    required_ok = all(c.ok for c in checks if c.required)
    return DoctorReport(
        ok=required_ok,
        version=__version__,
        python="{}.{}.{}".format(*sys.version_info[:3]),
        platform=platform.platform(),
        checks=checks,
    )


def format_doctor_text(report: DoctorReport) -> str:
    lines = [
        f"simready-to-web {report.version} doctor",
        f"Python {report.python} · {report.platform}",
        "",
    ]
    for c in report.checks:
        mark = "OK" if c.ok else ("MISS" if c.required else "OPT")
        ver = f" {c.version}" if c.version else ""
        path = f" ({c.path})" if c.path else ""
        req = "required" if c.required else "optional"
        lines.append(f"[{mark}] {c.name}{ver}{path}  [{req}]")
        if c.detail:
            lines.append(f"       {c.detail}")
        if not c.ok and c.fix:
            for fix_line in c.fix.splitlines():
                lines.append(f"       fix: {fix_line}")
    lines.append("")
    lines.append("Overall: " + ("ready" if report.ok else "missing required tools"))
    return "\n".join(lines)
