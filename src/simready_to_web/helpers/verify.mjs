/**
 * Verify Safe GLB bounds / WebP textures / Draco against the unsimplified master.
 * Usage: node verify.mjs <original.glb> <final.glb>
 */
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);

function resolveDep(name) {
  try {
    return require.resolve(name);
  } catch {
    const fromCwd = createRequire(path.join(process.cwd(), "package.json"));
    return fromCwd.resolve(name);
  }
}

const { NodeIO } = await import(resolveDep("@gltf-transform/core"));
const { ALL_EXTENSIONS } = await import(resolveDep("@gltf-transform/extensions"));
const { getBounds } = await import(resolveDep("@gltf-transform/functions"));
const draco = (await import(resolveDep("draco3dgltf"))).default;

const io = new NodeIO()
  .registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({ "draco3d.decoder": await draco.createDecoderModule() });

const [orig, final] = await Promise.all(process.argv.slice(2).map((p) => io.read(p)));
const bounds = (d) => getBounds(d.getRoot().getDefaultScene() || d.getRoot().listScenes()[0]);
const a = bounds(orig);
const b = bounds(final);
const extent = Math.max(...a.max.map((x, i) => x - a.min[i]));
const delta = Math.max(
  ...["min", "max"].flatMap((k) => a[k].map((x, i) => Math.abs(x - b[k][i])))
);
const root = final.getRoot();
const textures = root.listTextures().map((t) => ({ mime: t.getMimeType(), size: t.getSize() }));
const prims = root.listMeshes().flatMap((m) => m.listPrimitives());
console.log(
  JSON.stringify({
    bounds: {
      original: a,
      final: b,
      max_absolute_delta: delta,
      relative_delta: delta / (extent || 1),
      passed: delta / (extent || 1) <= 0.025,
    },
    textures: {
      items: textures,
      // Presets use 128 / 192 / 256 — never above 256.
      passed: textures.every(
        (t) => t.mime === "image/webp" && t.size && t.size[0] <= 256 && t.size[1] <= 256
      ),
    },
    compression: {
      draco: root.listExtensionsUsed().some((e) => e.extensionName === "KHR_draco_mesh_compression"),
      primitives: prims.length,
    },
    triangles: prims.reduce(
      (n, p) => n + (p.getIndices()?.getCount() || p.getAttribute("POSITION").getCount()) / 3,
      0
    ),
  })
);
