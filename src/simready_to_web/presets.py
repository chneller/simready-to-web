"""Named export presets for Original / Safe / Balanced / Retro quality targets."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Preset:
    """Resolved export parameters for one named preset."""

    name: str
    error: float
    ratio: float
    tex_size: int
    webp_quality: int
    lock_borders: bool
    preserve_normals_and_uvs: bool
    normal_weight: float
    uv_weight: float
    description: str
    simplify: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Ladder: original (full tris) → safe (default) → balanced → retro.
# Verified Safe defaults match the seed pipeline (error 0.008, 256px WebP).
# Balanced / Retro lean toward the can multi-angle sheet trade-offs.
PRESETS: dict[str, Preset] = {
    "original": Preset(
        name="original",
        error=0.0,
        ratio=1.0,
        tex_size=512,
        webp_quality=85,
        lock_borders=True,
        preserve_normals_and_uvs=True,
        normal_weight=1.0,
        uv_weight=1.0,
        simplify=False,
        description=(
            "Full geometry (no Meshopt). 512px WebP + Draco — hero props, "
            "close-ups, thin lattices."
        ),
    ),
    "safe": Preset(
        name="safe",
        error=0.008,
        ratio=0.1,
        tex_size=256,
        webp_quality=82,
        lock_borders=True,
        preserve_normals_and_uvs=True,
        normal_weight=1.0,
        uv_weight=1.0,
        description="Default. Attribute-aware Meshopt + lock borders, 256px WebP, Draco.",
    ),
    "balanced": Preset(
        name="balanced",
        error=0.012,
        ratio=0.08,
        tex_size=192,
        webp_quality=78,
        lock_borders=True,
        preserve_normals_and_uvs=True,
        normal_weight=1.0,
        uv_weight=1.0,
        description="Slightly smaller target. Milder geometry + 192px WebP (PS2+).",
    ),
    "retro": Preset(
        name="retro",
        error=0.02,
        ratio=0.05,
        tex_size=128,
        webp_quality=72,
        lock_borders=True,
        preserve_normals_and_uvs=True,
        normal_weight=1.0,
        uv_weight=0.75,
        description="PS2-leaning. 128px textures + stronger decimation without crushing thin walls.",
    ),
}

PRESET_ORDER = ("original", "safe", "balanced", "retro")

# Closely layered surfaces (e.g. IBC tank outlet) need a tighter geometric tolerance.
ASSET_ERROR_OVERRIDES: dict[str, float] = {
    "ibcTank_a02": 0.003,
}


def list_presets() -> list[Preset]:
    return [PRESETS[k] for k in PRESET_ORDER]


def resolve_preset(
    name: str,
    *,
    tex_size: int | None = None,
    webp_quality: int | None = None,
    error: float | None = None,
    asset: str | None = None,
) -> Preset:
    """Resolve a named preset with optional CLI overrides."""
    key = (name or "safe").strip().lower()
    if key not in PRESETS:
        raise ValueError(
            f"Unknown preset {name!r}. Choose one of: {', '.join(PRESET_ORDER)}."
        )
    base = PRESETS[key]
    resolved_error = error if error is not None else base.error
    if error is None and asset and asset in ASSET_ERROR_OVERRIDES:
        resolved_error = ASSET_ERROR_OVERRIDES[asset]
    return Preset(
        name=base.name,
        error=resolved_error,
        ratio=base.ratio,
        tex_size=tex_size if tex_size is not None else base.tex_size,
        webp_quality=webp_quality if webp_quality is not None else base.webp_quality,
        lock_borders=base.lock_borders,
        preserve_normals_and_uvs=base.preserve_normals_and_uvs,
        normal_weight=base.normal_weight,
        uv_weight=base.uv_weight,
        description=base.description,
        simplify=base.simplify,
    )


def simplification_options(preset: Preset) -> dict[str, Any]:
    """Options payload passed to helpers/simplify.mjs."""
    flags: list[str] = []
    if preset.lock_borders:
        flags.append("LockBorder")
    return {
        "weight": preset.normal_weight,
        "uv": preset.uv_weight if preset.preserve_normals_and_uvs else 0.0,
        "error": preset.error,
        "ratio": preset.ratio,
        "update": False,
        "flags": flags,
        "preserve_normals_and_uvs": preset.preserve_normals_and_uvs,
        "lock_borders": preset.lock_borders,
        "simplify": preset.simplify,
    }
