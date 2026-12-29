# AGENTS.md — driving simready-to-web from a coding agent

This repository ships a CLI that coding agents (Cursor, Claude Code, Codex, etc.) can drive reliably via `--json`, deterministic exit codes, and an offline catalog.

## Hard rules

- **Do not commit NVIDIA SimReady USD/GLB binaries.** Only the name catalog and CC BY 4.0 preview sheets belong in git.
- Prefer `--json` for machine parsing. Progress and diagnostics always go to **stderr**.
- Run `doctor` before the first export in a new environment.

## Agent workflow

### 1. Prerequisites

```bash
simready-to-web doctor --json
```

Exit `0` = required tools present. Exit `3` = missing required tools (see each check’s `fix` field).

Install helpers once:

```bash
cd "$(python -c 'import simready_to_web, pathlib; print(pathlib.Path(simready_to_web.__file__).parent / "helpers")')"
npm install
npx playwright install chromium   # only if using --sheet / --thumbs
```

### 2. Search the offline catalog (no network)

```bash
simready-to-web search drum --json
simready-to-web search can --category grocery --limit 10 --json
```

Schema:

```json
{
  "query": "drum",
  "category": null,
  "limit": 25,
  "count": 3,
  "catalog_asset_count": 3285,
  "results": [{"name": "drum_steel_a01", "category": "drum"}]
}
```

### 3. Estimate download cost

```bash
simready-to-web export drum_steel_a01 tools_jerryCan_c01 --dry-run --json
```

Compares **selective** MB (skips `source_assets/`, etc.) vs **full** tree MB. Does not download or run Blender.

### 4. Export

```bash
simready-to-web export drum_steel_a01 --preset safe --out ./out --thumbs --sheet --json
```

Presets (ladder): `original` (512px, no Meshopt) → `safe` (default, 256px) → `balanced` (192px) → `retro` (128px).

Use `--preset original` for hero props, close-up inspection, or thin lattice meshes where every triangle must be kept. It still runs Safe USD transform restoration, 512px WebP, Draco, and GLB verification.

Useful paths after a successful run:

| Path | Contents |
|------|----------|
| `out/glb/<asset>_safe.glb` | Final Draco + WebP GLB |
| `out/report.json` | Full per-asset + totals report |
| `out/thumbs/<asset>.webp` | Transparent 256×256 inventory thumb |
| `out/sheet.png` | Batch contact sheet |

### 5. Visual inspection

Open `out/sheet.png` (or the WebP thumbs) and confirm lids/handles/corks are seated and ridges are not crushed. Compare against the documented drum before/after sheet in `docs/assets/drum-before-after.webp`.

## Exit codes

| Code | Meaning |
|-----:|---------|
| 0 | Success |
| 1 | All exports failed |
| 2 | Usage / validation error |
| 3 | Missing required tools |
| 4 | Partial success (some assets failed) |

## What not to do

- Do not hardcode `/workspace/...` paths — use the installed package helpers.
- Do not redistribute SimReady source assets in PRs or releases.
- Do not mention private game/project names in commits, docs, or issues.
