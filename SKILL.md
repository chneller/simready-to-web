---
name: simready-to-web
description: >-
  Export NVIDIA SimReady USD robotics assets to compact Three.js GLBs with Safe
  transform restoration, attribute-aware Meshopt simplification, WebP + Draco,
  optional contact sheets and inventory thumbs. Use when the user asks to search
  SimReady assets, estimate download size, or produce web-ready GLBs.
---

# simready-to-web

## When to use

- Searching the offline SimReady catalog (3,285 names)
- Estimating selective Hugging Face download cost
- Exporting Original / Safe / Balanced / Retro web GLBs for Three.js
- Rendering inventory thumbnails or batch contact sheets

## Prerequisites

```bash
simready-to-web doctor --json
```

Required: Python 3.10+, `usd-core`, Blender 4.x, Node.js, `@gltf-transform/cli`, `meshoptimizer`, `curl`.  
Optional: Playwright (for `--sheet` / `--thumbs`).

Helpers install:

```bash
cd "$(python -c 'import simready_to_web, pathlib; print(pathlib.Path(simready_to_web.__file__).parent/"helpers")')"
npm install && npx playwright install chromium
```

## Commands

### Search (offline)

```bash
simready-to-web search <query> [--category <prefix>] [--limit N] --json
```

### Dry-run download estimate

```bash
simready-to-web export <asset...> --dry-run --json
```

### Safe export

```bash
simready-to-web export <asset...> --preset safe --out ./out --thumbs --sheet --json
```

Presets (ladder: `original` → `safe` → `balanced` → `retro`):

- `original` — 512px WebP, **no Meshopt** (100% triangles); hero / close-up / lattice
- `safe` — 256px WebP, error 0.008, LockBorder (default)
- `balanced` — 192px WebP, slightly smaller
- `retro` — 128px WebP, PS2-leaning

Pick `--preset original` when the user needs full geometry fidelity (thin walls, lattices, inspection). Otherwise default to `safe`.

## Agent checklist

1. `doctor --json` → fix any `required` misses using each check’s `fix`
2. `search … --json` → pick asset names from `results`
3. `export … --dry-run --json` → confirm selective MB budget
4. `export … --preset safe --thumbs --sheet --json`
5. Inspect `out/sheet.png` / `out/thumbs/*.webp`
6. Never commit downloaded USD/GLB files

## Output contract (`export --json`)

```json
{
  "ok": true,
  "preset": "safe",
  "out": "/abs/path/out",
  "items": [{"asset": "…", "status": "ok", "final_glb_kb": 86.4, "safe_tris": 26364}],
  "totals": {"final_glb_kb": 86.4, "average_final_glb_kb": 86.4, "ok": 1, "failed": 0},
  "thumbs": [{"asset": "…", "thumb": "…"}],
  "sheet": "/abs/path/out/sheet.png"
}
```

Stdout = JSON only. Stderr = progress (`PROCESS`, `SHEET`, …).
