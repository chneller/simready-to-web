# simready-to-web

<p align="center">
  <strong>Turn NVIDIA's 506&nbsp;GB SimReady USD robotics assets into ~75&nbsp;KB Three.js GLBs — without broken lids or crushed meshes.</strong>
</p>

<p align="center">
  <img alt="MIT License" src="https://img.shields.io/badge/license-MIT-0ea5e9?style=flat-square">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776ab?style=flat-square">
  <img alt="Blender 4.x" src="https://img.shields.io/badge/Blender-4.x-e87d0d?style=flat-square">
  <img alt="Three.js" src="https://img.shields.io/badge/Three.js-r170+-000000?style=flat-square">
  <img alt="NVIDIA SimReady CC BY 4.0" src="https://img.shields.io/badge/SimReady%20previews-CC%20BY%204.0-76b900?style=flat-square">
</p>

<p align="center">
  <img src="docs/assets/batch10-safe.webp" alt="Ten SimReady assets exported in Safe mode — jerry can, fire extinguisher, IBC tank, bucket, pallet, drill, hammer, first-aid pouch, glass vial, monitor" width="100%">
</p>

<p align="center"><em>Safe preset · 256px WebP + Draco · Three.js contact sheet · 10 assets · 746.6&nbsp;KB total · 74.7&nbsp;KB avg</em></p>

---

## Why not just Blender → GLB?

Naïve USD→GLB pipelines fail on SimReady assets in two ways:

1. **Dropped instance transforms** — Blender’s USD importer often loses world matrices on instanced parts (lids, handles, corks). They collapse to the origin / base.
2. **Crushed thin walls** — generic decimation ignores normals, UVs, and borders, so ridges melt and shading breaks.

`simready-to-web` restores USD stage transforms before export, then runs **attribute-aware Meshopt** simplification (LockBorder + preserved normals/UVs), 256px WebP, and Draco.

<p align="center">
  <img src="docs/assets/drum-before-after.webp" alt="Steel drum comparison: corrected original, naïve decimation with dropped lid, Safe export" width="100%">
</p>

| Row | What you see | Size |
|-----|----------------|------|
| **Original corrected** | Full geometry, lid seated correctly | 249.8 KB |
| **Naïve regular decimation** | Lid dropped to the base; ridges deformed | 30.6 KB |
| **Safe** | Lid restored; ridge profile + normals preserved | 86.4 KB |

*(Sheet labels in the image may appear in Portuguese; the rows above are the English reading order.)*

---

## Verified benchmark (10 assets)

From [`docs/benchmark/batch10-safe-report.json`](docs/benchmark/batch10-safe-report.json):

| Metric | Value |
|--------|------:|
| Selective download (skips `source_assets/`) | **253.7 MB** |
| Total GLB output | **746.6 KB** |
| Average GLB | **74.7 KB** |
| Triangles | 571,534 → 112,782 (**−80.3%**) |
| Wall time | **53.6 s** |

No NVIDIA USD/GLB source files are redistributed in this repository — only the name catalog and CC BY 4.0 preview renders.

---

## Quickstart (3 commands)

```bash
pip install -e ".[usd]"
cd "$(python -c 'import simready_to_web, pathlib; print(pathlib.Path(simready_to_web.__file__).parent/"helpers")')" && npm install
simready-to-web doctor
```

Then export:

```bash
simready-to-web search drum --json
simready-to-web export drum_steel_a01 --preset safe --thumbs --sheet --json
```

Requires **Python 3.10+**, **Blender 4.x** on `PATH` (or `SIMREADY_BLENDER`), **Node.js 18+**, and `@gltf-transform/cli` + `meshoptimizer` (via the helpers `npm install`). Playwright is optional and only needed for `--sheet` / `--thumbs`.

---

## Presets

Four-step quality ladder (`original` → `safe` → `balanced` → `retro`):

| Preset | Tex | Meshopt | Intent |
|--------|----:|---------|--------|
| `original` | 512px | **off** (100% triangles) | Hero props, close-ups, thin lattices |
| `safe` (default) | 256px | error 0.008 | Production web / inventory quality |
| `balanced` | 192px | error 0.012 | Smaller files, still readable |
| `retro` | 128px | error 0.020 | PS2-leaning look; LockBorder keeps lids attached |

<p align="center">
  <img src="docs/assets/can-presets.webp" alt="Apple cider can at Regular, Intermediate, and PS2 preset quality levels" width="100%">
</p>

<p align="center"><em><code>grocery_appleCider_can_a01</code> — Regular ≈ safe (24.5&nbsp;KB) · Intermediate ≈ balanced (16.1&nbsp;KB) · PS2 ≈ retro (9.6&nbsp;KB), with <code>--lock-border</code> on the lid.</em></p>

---

## CLI reference

### `simready-to-web doctor [--json]`

Checks Python, `usd-core` (pxr), Blender 4.x, Node.js, `@gltf-transform/cli`, `meshoptimizer`, and optional Playwright — with exact remediation steps.

### `simready-to-web search <query> [--category <prefix>] [--limit N] [--json]`

Instant **offline** search over the bundled **3,285**-asset catalog. No Hugging Face API calls.

### `simready-to-web export <asset...> [options]`

| Flag | Meaning |
|------|---------|
| `--from-file <txt>` | One asset name per line |
| `--preset original\|safe\|balanced\|retro` | Quality ladder (default `safe`) |
| `--tex-size` / `--webp-quality` | Override texture encode |
| `--out ./out` | Output root (`glb/`, `report.json`, …) |
| `--thumbs` | Transparent 256×256 WebP inventory thumbs |
| `--sheet` | Three.js contact sheet of the batch |
| `--dry-run` | Estimate selective vs full download MB (no Blender) |
| `--offline` | Reuse cached HF trees + local raw files |
| `--json` | Machine-readable JSON on **stdout**; progress on **stderr** |

Exit codes: `0` ok · `1` all failed · `2` usage · `3` missing tools · `4` partial success.

---

## Using with AI agents

This repo is designed to be driven by coding agents (Cursor, Claude Code, Codex, …):

1. Read [`AGENTS.md`](AGENTS.md) / [`SKILL.md`](SKILL.md)
2. `simready-to-web doctor --json`
3. `simready-to-web search <query> --json`
4. `simready-to-web export … --dry-run --json` to budget download MB
5. `simready-to-web export … --thumbs --sheet --json` and inspect `out/sheet.png`

`--json` keeps stdout deterministic; diagnostics always go to stderr.

---

## How it works

1. **Selective HF download** — skips `source_assets/`, physics payloads, thumbs, runnables.
2. **USD manifest** — `usd-core` records each mesh’s world matrix.
3. **Blender Safe stage** — re-applies transforms (fixes dropped lids/handles/corks), wires materials, exports a master GLB.
4. **Attribute-aware Meshopt** — preserves normals + UVs; LockBorder protects open edges. Skipped entirely on `--preset original`.
5. **gltf-transform** — resize → WebP → Draco.
6. **Verify** — bounds within 2.5% of master, WebP textures, Draco present.
7. **Optional** — Three.js r170+ contact sheet + transparent inventory thumbs via Playwright.

---

## License & attribution

- **Code**: [MIT](LICENSE) © 2026 Christian Neller
- **Example preview renders** in `docs/assets/`: derived from [NVIDIA SimReady Assets](https://huggingface.co/datasets/nvidia/simready-assets), licensed **CC BY 4.0**. Attribution: *NVIDIA SimReady Assets*.
- **Catalog** (`assets.txt` / `catalog.json`): asset **names only** — no USD/GLB binaries are redistributed.

This project is not affiliated with or endorsed by NVIDIA.
