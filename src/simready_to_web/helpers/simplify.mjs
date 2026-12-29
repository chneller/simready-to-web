/**
 * Attribute-aware Meshopt simplification preserving normals + UVs.
 * Usage: node simplify.mjs <input.glb> <output.glb> '<json-options>'
 */
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));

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
const { compactPrimitive } = await import(resolveDep("@gltf-transform/functions"));
const { MeshoptSimplifier: S } = await import(resolveDep("meshoptimizer"));

export const io = () => new NodeIO().registerExtensions(ALL_EXTENSIONS);

const isMain =
  process.argv[1] &&
  path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);

if (isMain) {
  await S.ready;
  const [input, output, json] = process.argv.slice(2);
  const opts = JSON.parse(json || "{}");
  const reader = io();
  const doc = await reader.read(input);
  for (const mesh of doc.getRoot().listMeshes()) {
    for (const prim of mesh.listPrimitives()) {
      const mat = prim.getMaterial()?.getName();
      const pos = prim.getAttribute("POSITION");
      const nor = prim.getAttribute("NORMAL");
      const uv = prim.getAttribute("TEXCOORD_0");
      const p = new Float32Array(pos.getArray());
      const n = nor?.getArray();
      const t = uv?.getArray();
      if (!nor || !prim.getIndices()) continue;
      const idx = new Uint32Array(prim.getIndices().getArray());
      const count = pos.getCount();
      const stride = 5;
      const attrs = new Float32Array(count * stride);
      for (let i = 0; i < count; i++) {
        attrs[i * stride] = n[i * 3];
        attrs[i * stride + 1] = n[i * 3 + 1];
        attrs[i * stride + 2] = n[i * 3 + 2];
        if (t) {
          attrs[i * stride + 3] = t[i * 2];
          attrs[i * stride + 4] = t[i * 2 + 1];
        }
      }
      const w = opts.weight ?? 1;
      const uw = opts.uv ?? 0;
      const per = opts.per?.[mesh.getName() + "|" + mat] || {};
      const err = per.error ?? opts.error ?? 0.001;
      const target = Math.floor(((per.ratio ?? opts.ratio ?? 0) * idx.length) / 3) * 3;
      let result;
      if (opts.update) {
        const dst = idx.slice();
        const [len] = S.simplifyWithUpdate(
          dst,
          p,
          3,
          attrs,
          stride,
          [w, w, w, uw, uw],
          null,
          target,
          err,
          opts.flags || []
        );
        result = dst.slice(0, len);
        pos.setArray(p);
        const nn = new Float32Array(count * 3);
        const tt = new Float32Array(count * 2);
        for (let i = 0; i < count; i++) {
          let x = attrs[i * stride];
          let y = attrs[i * stride + 1];
          let z = attrs[i * stride + 2];
          const l = Math.hypot(x, y, z) || 1;
          nn.set([x / l, y / l, z / l], i * 3);
          tt.set([attrs[i * stride + 3], attrs[i * stride + 4]], i * 2);
        }
        nor.setArray(nn);
        if (t) uv.setArray(tt);
      } else {
        [result] = S.simplifyWithAttributes(
          idx,
          p,
          3,
          attrs,
          stride,
          [w, w, w, uw, uw],
          null,
          target,
          err,
          opts.flags || []
        );
      }
      prim.getIndices().setArray(new Uint32Array(result));
      compactPrimitive(prim);
    }
  }
  await reader.write(output, doc);
  // silence unused local in package layouts without side effects
  void here;
}
