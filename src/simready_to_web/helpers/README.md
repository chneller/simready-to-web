# simready-to-web helpers

Node + Blender helpers packaged with `simready-to-web`.

```bash
cd "$(python -c 'import simready_to_web, pathlib; print(pathlib.Path(simready_to_web.__file__).parent / "helpers")')"
npm install
npx playwright install chromium   # only needed for --sheet / --thumbs
```

| File | Role |
|------|------|
| `usd_manifest.py` | Read USD world transforms via `usd-core` |
| `blender_safe.py` | Restore instance transforms, wire materials, export master GLB |
| `simplify.mjs` | Attribute-aware Meshopt simplification (normals + UVs + LockBorder) |
| `verify.mjs` | Bounds / WebP / Draco verification |
| `shoot.mjs` + `sheet.html` | Playwright + Three.js contact sheets & inventory thumbs |
