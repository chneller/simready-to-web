# Blender-side Safe USD import + GLB master export (run headless in Blender 4.x).
# Usage: blender -b --factory-startup --python blender_safe.py -- <usd> <out.glb> <asset_dir> <report.json> <manifest.json>
import bpy, sys, os, json, re, mathutils

argv = sys.argv[sys.argv.index("--") + 1:]
if len(argv) < 5:
    raise SystemExit("usage: blender_safe.py -- <usd> <out.glb> <asset_dir> <report.json> <manifest.json>")
src, out, asset_dir, report_path, manifest_path = argv[:5]
rep = {"src": src, "materials": [], "notes": []}

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.usd_import(filepath=src)

manifest = json.load(open(manifest_path))
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
if not meshes: raise SystemExit("no meshes imported")
rep["transforms"] = []
used = set()
bpy.context.view_layer.update()
for o in meshes:
    candidates = [x for x in manifest["meshes"] if (x["name"] == o.name or x["name"] == re.sub(r"\.\d{3}$", "", o.name)) and x["path"] not in used]
    if len(candidates) != 1:
        raise RuntimeError("ambiguous or missing USD mesh match: %s (%d)" % (o.name, len(candidates)))
    x = candidates[0]; used.add(x["path"])
    if len(o.data.vertices) != x["vertices"]:
        raise RuntimeError("vertex count mismatch %s: %d != %d" % (o.name,len(o.data.vertices),x["vertices"]))
    max_point_error = max((abs(float(v.co[i]) - x["points"][j][i]) for j,v in enumerate(o.data.vertices) for i in range(3)), default=0.0)
    if max_point_error > 1e-5: raise RuntimeError("USD mesh points mismatch %s: %g" % (o.name,max_point_error))
    before = o.matrix_world.copy()
    target = mathutils.Matrix(x["matrix"])
    # Blender USD importer converts Y-up stages to Z-up; account for stage units.
    if manifest["up"] == "Y":
        target = mathutils.Matrix.Rotation(1.5707963267948966, 4, "X") @ target
    target = mathutils.Matrix.Scale(manifest["meters"], 4) @ target
    o.parent = None
    o.matrix_world = target
    delta = max(abs(before[i][j]-target[i][j]) for i in range(4) for j in range(4))
    rep["transforms"].append(dict(name=o.name, usd_path=x["path"], max_matrix_correction=delta, usd_matrix=x["matrix"], vertices=x["vertices"], max_point_error=max_point_error))
missing = [x["path"] for x in manifest["meshes"] if x["path"] not in used]
if missing: raise RuntimeError("USD meshes not imported: " + str(missing))
for o in list(bpy.data.objects):
    if o.type != "MESH": bpy.data.objects.remove(o, do_unlink=True)
bpy.context.view_layer.update()
bpy.ops.object.select_all(action="DESELECT")
for o in meshes: o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

def tris():
    t = 0
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.data.calc_loop_triangles()
            t += len(o.data.loop_triangles)
    return t
rep["tris_imported"] = tris()

stripped = 0
for o in meshes:
    me = o.data
    for attr in list(me.color_attributes):
        me.color_attributes.remove(attr); stripped += 1
rep["color_attributes_stripped"] = stripped

def classify(path):
    n = os.path.basename(path).lower()
    if any(k in n for k in ['_alb', 'albedo', 'basecolor', 'base_color', 'diffuse']):
        return 'albedo'
    if any(k in n for k in ['_nor', 'normal', '_nrm']):
        return 'normal'
    if any(k in n for k in ['_orm', 'orm']):
        return 'orm'
    return 'other'

# ---- authored texture references per material, read from the USD layers ----
def _usd_text():
    txt = []
    base = os.path.join(asset_dir, 'simready_usd')
    for root, _, files in os.walk(base):
        if '/source_assets' in root or '/.thumbs' in root or '/runnables' in root:
            continue
        for f in files:
            p = os.path.join(root, f)
            if f.endswith('.usda'):
                txt.append((p, open(p, errors='ignore').read()))
            # binary .usd layers are converted to text by batch_export.py (venv usd-core)
    extra = os.path.join(asset_dir, '.usd_text')
    if os.path.isdir(extra):
        for f in os.listdir(extra):
            txt.append((os.path.join(base, f[:-5]), open(os.path.join(extra, f), errors='ignore').read()))
    return txt
USD_TEXT = _usd_text()

def material_blocks(mat_name):
    blocks = []
    for p, t in USD_TEXT:
        m = re.search(r'def Material "' + re.escape(mat_name) + r'"', t)
        if not m:
            continue
        nxt = re.search(r'\n    def (Material|Scope|Xform) "', t[m.end():])
        end = m.end() + nxt.start() if nxt else len(t)
        blocks.append((p, t[m.start():end]))
    return blocks

def authored_textures(mat_name):
    res = {}
    for p, blk in material_blocks(mat_name):
        for ref in re.findall(r'@([^@]+\.(?:png|jpg|jpeg|tif|tga|exr))@', blk, flags=re.I):
            kind = classify(ref)
            full = os.path.normpath(os.path.join(os.path.dirname(p), ref))
            if '/source_assets/' in full:
                alt = full.replace('/source_assets/', '/Textures/')
                full = alt if os.path.exists(alt) else full
            if kind in ('albedo', 'normal', 'orm') and kind not in res and os.path.exists(full):
                res[kind] = full
    return res

def omni_constants(mat_name):
    out = {}
    for p, blk in material_blocks(mat_name):
        mm = re.search(r'inputs:metallic_constant = ([0-9.]+)', blk)
        rr = re.search(r'inputs:reflection_roughness_constant = ([0-9.]+)', blk)
        if mm: out['metallic'] = float(mm.group(1))
        if rr: out['roughness'] = float(rr.group(1))
    return out

def principled(m):
    if not m.use_nodes:
        m.use_nodes = True
    nt = m.node_tree
    b = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if b is None:
        b = nt.nodes.new('ShaderNodeBsdfPrincipled')
        outp = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None) or nt.nodes.new('ShaderNodeOutputMaterial')
        nt.links.new(b.outputs['BSDF'], outp.inputs['Surface'])
    return b

def linked_image(sock):
    seen = set()
    stack = [l.from_node for l in sock.links]
    while stack:
        n = stack.pop()
        if n.name in seen:
            continue
        seen.add(n.name)
        if n.type == 'TEX_IMAGE':
            if n.image is not None and n.image.size[0] > 0:
                return n.image
            continue
        for i in n.inputs:
            stack += [l.from_node for l in i.links]
    return None

used_mats = []
for o in meshes:
    for s in o.material_slots:
        if s.material and s.material not in used_mats:
            used_mats.append(s.material)

for m in used_mats:
    b = principled(m)
    nt = m.node_tree
    info = {"name": m.name, "status": "UsdPreviewSurface", "fixes": []}
    base_img = linked_image(b.inputs['Base Color'])
    empty_nodes = [n for n in nt.nodes if n.type == 'TEX_IMAGE' and (n.image is None or n.image.size[0] == 0)]
    info["empty_image_nodes"] = len(empty_nodes)
    authored = authored_textures(m.name)
    info["authored"] = {k: os.path.basename(v) for k, v in authored.items()}

    if base_img is None:
        if authored.get('albedo'):
            img = bpy.data.images.load(authored['albedo'], check_existing=True)
            img.colorspace_settings.name = 'sRGB'
            t = nt.nodes.new('ShaderNodeTexImage'); t.image = img
            nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
            info["fixes"].append("wired albedo " + os.path.basename(authored['albedo']))
            info["status"] = "fallback (albedo wired)"
        else:
            info["status"] = "UsdPreviewSurface, constant base color (no albedo authored)"
    if not linked_image(b.inputs['Normal']) and authored.get('normal') and not any(
            n.type == 'TEX_IMAGE' and n.image and classify(n.image.name) == 'normal' for n in nt.nodes):
        img = bpy.data.images.load(authored['normal'], check_existing=True)
        img.colorspace_settings.name = 'Non-Color'
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = img
        nmn = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(t.outputs['Color'], nmn.inputs['Color'])
        nt.links.new(nmn.outputs['Normal'], b.inputs['Normal'])
        info["fixes"].append("wired normal " + os.path.basename(authored['normal']))
        info["status"] = "fallback (normal wired)"
    if empty_nodes:
        if authored.get('orm'):
            img = bpy.data.images.load(authored['orm'], check_existing=True)
            img.colorspace_settings.name = 'Non-Color'
            for n in empty_nodes:
                n.image = img
            info["fixes"].append("filled empty ORM node with " + os.path.basename(authored['orm']))
        else:
            for sock_name in ('Roughness', 'Metallic'):
                for l in list(b.inputs[sock_name].links):
                    nt.links.remove(l)
            consts = omni_constants(m.name)
            nm = m.name.lower()
            default_metal = 1.0 if ('metal' in nm or 'steel' in nm) and 'painted' not in nm else 0.0
            b.inputs['Metallic'].default_value = consts.get('metallic', default_metal)
            b.inputs['Roughness'].default_value = consts.get('roughness', 0.5)
            info["fixes"].append("ORM shader has no file in source; unlinked, metallic=%.2f roughness=%.2f" % (
                b.inputs['Metallic'].default_value, b.inputs['Roughness'].default_value))
    if re.search(r'(^|_)trans(?:__|$)', m.name.lower()):
        if 'Transmission Weight' in b.inputs:
            b.inputs['Transmission Weight'].default_value = 1.0
        b.inputs['Alpha'].default_value = 0.3
        b.inputs['Roughness'].default_value = min(b.inputs['Roughness'].default_value, 0.15)
        info["fixes"].append("transparent/OmniGlass material: transmission=1, alpha=0.3")
    rep["materials"].append(info)

bpy.ops.export_scene.gltf(
    filepath=out, export_format='GLB', export_materials='EXPORT', export_image_format='AUTO',
    export_texcoords=True, export_normals=True, export_tangents=False,
    export_vertex_color='NONE', export_yup=True, export_apply=True,
)
rep["tris_exported"] = tris()
rep["master_bytes"] = os.path.getsize(out)
json.dump(rep, open(report_path, 'w'), indent=1)
print("STAGE_OK")
