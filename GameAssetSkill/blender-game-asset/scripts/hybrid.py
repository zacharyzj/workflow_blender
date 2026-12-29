"""Assemble a static hybrid asset on a copy, then reopen and verify. See references/hybrid.md."""
import json
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hybrid_manifest import digest, require, validate

VERSION = "1.1.0"
UV = "Hybrid_m"


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8")


def open_blend(path):
    status = bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    require("FINISHED" in status, f"cannot open {path}")
    return bpy.context.scene


def stats(meshes):
    def tris(me):
        return len(me.loops) - 2 * len(me.polygons)

    return {"mesh_objects": len(meshes), "mesh_data": len(set(meshes)),
            "unique_triangles": sum(map(tris, set(meshes))), "placed_triangles": sum(map(tris, meshes))}


def inventory(scene):
    counts = stats([o.data for o in scene.objects if o.type == "MESH"])
    counts["materials"] = len({s.material for o in scene.objects for s in o.material_slots if s.material})
    counts["image_files"] = sum(i.source == "FILE" and i.users > 0 for i in bpy.data.images)
    return counts


def static_mesh(scene, name):
    o = scene.objects.get(name)
    require(o and o.type == "MESH" and not o.library and not o.data.library,
            f"expected local mesh: {name}")
    return o


def unshare(obj):
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    return obj.data


def remove_proxy(scene, spec, unit):
    """Only remove whole disconnected, unrigged mesh islands on the working copy."""
    obj = static_mesh(scene, spec["object"])
    ancestor = obj.parent
    while ancestor:
        require(ancestor.type == "EMPTY" and ancestor.instance_type == "NONE" and
                not (ancestor.constraints or ancestor.animation_data or ancestor.rigid_body),
                f"non-static proxy parent: {ancestor.name}")
        ancestor = ancestor.parent
    require(not (obj.data.shape_keys or obj.vertex_groups or obj.animation_data or obj.data.animation_data
                 or obj.constraints or obj.children or obj.rigid_body)
            and all(m.type in {"BEVEL", "WEIGHTED_NORMAL"} for m in obj.modifiers),
            f"proxy has other dependencies: {obj.name}")
    me = unshare(obj)
    names = set(spec["materials"])
    slots = {i for i, s in enumerate(obj.material_slots) if s.material and s.material.name in names}
    require(names == {obj.material_slots[i].material.name for i in slots}, "missing proxy material")
    limits = spec.get("bounds_m")
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        def inside(v):
            p = (obj.matrix_world @ v.co) * unit
            return all(limits[i] <= p[i] <= limits[i + 3] for i in range(3))
        chosen = {f for f in bm.faces if f.material_index in slots and
                  (not limits or all(inside(v) for v in f.verts))}
        require(len(chosen) == spec["faces"], f"{obj.name}: found {len(chosen)} proxy faces")
        verts = {v for f in chosen for v in f.verts}
        require(all(f in chosen for v in verts for f in v.link_faces) and
                all(e.link_faces for v in verts for e in v.link_edges), "proxy touches retained geometry")
        count = sum(len(f.verts) - 2 for f in chosen)
        bmesh.ops.delete(bm, geom=list(verts), context="VERTS")
        bm.to_mesh(me)
        me.update()
        return {**spec, "removed_triangles": count}
    finally:
        bm.free()


def metric_uv(obj, indices, asset, target, unit, created):
    """Write per-corner, world-metre box coordinates without changing existing UVs."""
    me = unshare(obj)
    if obj.name not in created:
        require(UV not in me.uv_layers, f"{obj.name}: reserved UV name {UV} already exists")
        prev = me.uv_layers.active_index if len(me.uv_layers) else None
        uv = me.uv_layers.new(name=UV, do_init=False)
        require(uv and uv.name == UV, f"no free UV layer: {obj.name}")
        if prev is not None:
            me.uv_layers.active_index = prev
        created.add(obj.name)
    uv = me.uv_layers[UV]
    mat = obj.matrix_world
    normal_matrix = mat.to_3x3().inverted().transposed()
    angle = math.radians(target.get("rotate_deg", 0))
    c, s = math.cos(angle), math.sin(angle)
    w, h = asset["tile_m"]
    dx, dy = target.get("offset_uv", [0, 0])
    faces = 0
    for face in me.polygons:
        if face.material_index not in indices:
            continue
        n = normal_matrix @ face.normal
        axis = max(range(3), key=lambda k: abs(n[k]))
        sign = math.copysign(1, n[axis])
        for li in face.loop_indices:
            x, y, z = (mat @ me.vertices[me.loops[li].vertex_index].co) * unit
            u, v = ((sign * y, z), (-sign * x, z), (sign * x, y))[axis]
            uv.uv[li].vector = ((u * c - v * s) / w + dx, (u * s + v * c) / h + dy)
        faces += 1
    require(faces, f"no matching faces: {obj.name}")
    me.update()
    return UV


def new_node(nt, typename, x, y):
    node = nt.nodes.new("ShaderNode" + typename)
    node.location = x, y
    return node


def texture(nt, img, x, y):
    node = new_node(nt, "TexImage", x, y)
    node.image = img
    node.width = 230
    return node


def packed_image(path, space):
    img = bpy.data.images.load(str(path), check_existing=False)
    img.colorspace_settings.name = space
    require(min(img.size) > 0, f"image decode error: {path}")
    img.pack()
    require(img.packed_file, f"could not pack: {path}")
    return img


def surface(asset, target, layer, maps, index, unit):
    name = f"Hybrid | {asset['id']} | {index:02d}"
    if "blend_below_m" in target:
        base = bpy.data.materials.get(target["materials"][0])
        require(base and base.node_tree, f"expected a node material: {name}")
        material = base.copy()
        material.name = name
        nt = material.node_tree
        outputs = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output]
        require(len(outputs) == 1 and outputs[0].inputs["Surface"].is_linked,
                f"expected one surface output: {base.name}")
        out = outputs[0]
        previous = out.inputs["Surface"].links[0].from_socket
        for node in nt.nodes:
            if not node.parent:
                node.location.y += 1480
        out.location = 1240, 320
    else:
        material = bpy.data.materials.new(name)
        if not material.node_tree:
            material.use_nodes = True
        nt = material.node_tree
        nt.nodes.clear()
        out = new_node(nt, "OutputMaterial", 470, 280)
    material["hybrid_id"] = asset["id"]
    link = nt.links.new
    uv = new_node(nt, "UVMap", -1100, 0)
    uv.uv_map = layer
    bs = new_node(nt, "BsdfPrincipled", 120, 280)
    if "blend_below_m" in target:
        lower, upper = target["blend_below_m"]
        pos = new_node(nt, "NewGeometry", -460, 793)
        split = new_node(nt, "SeparateXYZ", -222, 793)
        zone = new_node(nt, "MapRange", 40, 793)
        zone.label = "Elevation • world Z"
        zone.clamp = True
        zone.interpolation_type = "SMOOTHERSTEP"
        zone.inputs["From Min"].default_value = lower / unit
        zone.inputs["From Max"].default_value = upper / unit
        mix = new_node(nt, "MixShader", 865, 327)
        link(pos.outputs["Position"], split.inputs[0])
        link(split.outputs["Z"], zone.inputs[0])
        link(zone.outputs[0], mix.inputs[0])
        link(bs.outputs[0], mix.inputs[1])
        link(previous, mix.inputs[2])
        link(mix.outputs[0], out.inputs["Surface"])
    else:
        link(bs.outputs[0], out.inputs["Surface"])
    data = {}
    for i, (key, image) in enumerate(maps.items()):
        node = texture(nt, image, -824, 450 - i * 333)
        node.label = key
        link(uv.outputs[0], node.inputs["Vector"])
        data[key] = node.outputs["Color"]
    color = data["base_color"]
    if "tint" in target:
        tint = new_node(nt, "MixRGB", -405, 445)
        tint.blend_type = "MULTIPLY"
        tint.inputs[0].default_value = 1
        tint.inputs[2].default_value = (*target["tint"], 1)
        link(color, tint.inputs[1])
        color = tint.outputs[0]
    link(color, bs.inputs["Base Color"])
    link(data["roughness"], bs.inputs["Roughness"])
    if "metallic" in data:
        link(data["metallic"], bs.inputs["Metallic"])
    normal = new_node(nt, "NormalMap", -424, -212)
    normal.space = "TANGENT"
    normal.uv_map = layer
    normal.inputs["Strength"].default_value = target.get("normal_strength", 1)
    link(data["normal_gl"], normal.inputs["Color"])
    result = normal.outputs["Normal"]
    if "height" in data:
        bump = new_node(nt, "Bump", -166, -332)
        bump.inputs["Distance"].default_value = asset["bump_m"] / unit
        link(result, bump.inputs["Normal"])
        link(data["height"], bump.inputs["Height"])
        result = bump.outputs["Normal"]
    link(result, bs.inputs["Normal"])
    return material


def apply_pbr(scene, asset, files, unit, created, touched):
    maps = {k: packed_image(files[path], "sRGB" if k == "base_color" else "Non-Color")
            for k, path in asset["maps"].items()}
    changed = []
    for i, target in enumerate(asset["targets"]):
        layer = target.get("uv_layer", UV)
        mat = surface(asset, target, layer, maps, i, unit)
        names = set(target["materials"])
        for name in target["objects"]:
            obj = static_mesh(scene, name)
            hits = {j: slot.material.name for j, slot in enumerate(obj.material_slots)
                    if slot.material and slot.material.name in names}
            require(set(hits.values()) == names, f"{name}: missing material or duplicate target")
            require(set(hits) <= {p.material_index for p in obj.data.polygons}, f"{name}: empty slots")
            if target["mapping"] == "box_m":
                metric_uv(obj, hits, asset, target, unit, created)
            require(layer in obj.data.uv_layers, f"{name}: missing UV {layer}")
            for slot, old in hits.items():
                require((name, slot) not in touched, f"duplicate slot: {name}/{slot}")
                touched.add((name, slot))
                obj.material_slots[slot].link = "OBJECT"
                obj.material_slots[slot].material = mat
                changed.append(dict(object=name, slot=slot, original=old, material=mat.name, uv=layer))
    return {"id": asset["id"], "bindings": changed, "images": {k: v.name for k, v in maps.items()}}


def bounds(meshes, transform=None):
    """Exact transformed vertex bounds, also used to check centimetre/mm scenes."""
    lows, highs = [], []
    for obj in meshes:
        pts = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
        obj.data.vertices.foreach_get("co", pts)
        m = np.array(obj.matrix_world if transform is None else transform @ obj.matrix_world)
        pts = pts.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
        lows.append(pts.min(axis=0))
        highs.append(pts.max(axis=0))
    return np.min(lows, axis=0), np.max(highs, axis=0)


def static_transform(source):
    """A rotated child under a non-uniform scale may have shear, which Blender TRS loses."""
    world = source.matrix_world.copy()
    linear = world.to_3x3()
    require(linear.determinant() != 0, f"singular source transform: {source.name}")
    trs = Matrix.LocRotScale(*world.decompose())
    residual = trs.to_3x3().inverted() @ linear
    if np.allclose(np.array(residual), np.eye(3), rtol=1e-6, atol=1e-6):
        return source.data, world
    require(residual.determinant() > 0, f"invalid shear: {source.name}")
    mesh = source.data.copy()
    if mesh.has_custom_normals:
        n = np.empty(len(mesh.loops) * 3, dtype=np.float32)
        mesh.corner_normals.foreach_get("vector", n)
        n = n.reshape(-1, 3) @ np.linalg.inv(np.array(residual))
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)
    mesh.transform(residual.to_4x4())
    mesh.update()
    if mesh.has_custom_normals:
        mesh.normals_split_custom_set(n.tolist())
    return mesh, trs


def attach_masks(asset, materials, files):
    changed = {}
    for name, path in asset.get("opacity", {}).items():
        matches = [m for m in materials if m.name == name]
        require(len(matches) == 1, f"missing or ambiguous mask material {name}")
        mat = matches[0]
        nt = mat.node_tree
        shaders = [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"]
        require(len(shaders) == 1, f"no unique Principled shader: {name}")
        bs = shaders[0]
        img = packed_image(files[path], "Non-Color")
        node = texture(nt, img, bs.location.x - 700, bs.location.y - 855)
        node.label = "opacity"
        nt.links.new(node.outputs["Color"], bs.inputs["Alpha"])
        changed[name] = img.name
    return changed


def topology(bm):
    return dict(vertices=len(bm.verts), faces=len(bm.faces),
                boundary_edges=sum(e.is_boundary for e in bm.edges),
                invalid_edges=sum(not e.is_manifold and not e.is_boundary for e in bm.edges),
                split_vertices=sum(not v.is_manifold for v in bm.verts))


def stitch(obj, unit):
    """UV/normal splits in glTF can crack during edge collapse. Keep UV data on loops."""
    obj.data = obj.data.copy()
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        raw = topology(bm)
        scale = max(abs(x) for x in obj.matrix_world.to_scale()) * unit
        require(scale > 0, f"degenerate scale: {obj.name}")
        tolerance = min(1e-6, 1e-6 / scale)
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=tolerance)
        stitched = topology(bm)
        require(stitched["faces"] == raw["faces"] and not stitched["invalid_edges"]
                and (stitched["boundary_edges"] or not stitched["split_vertices"]),
                f"unsafe seam weld: remove {obj.name} from simplify")
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()
    return raw, stitched, tolerance


def simplify(meshes, asset, unit):
    """Reduce once per named input, before creating any linked copies."""
    items = []
    by_name = {o.name: o for o in meshes}
    used = {p.get("part") for p in asset["placements"]}
    for name, ratio in asset.get("simplify", {}).items():
        require(name in by_name and (None in used or name in used), f"unused decimation target: {name}")
        obj = by_name[name]
        before = stats([obj.data])["unique_triangles"]
        raw, stitched, tolerance = stitch(obj, unit)
        modifier = obj.modifiers.new("Hybrid simplification", "DECIMATE")
        modifier.decimate_type = "COLLAPSE"
        modifier.ratio = ratio
        modifier.use_collapse_triangulate = True
        graph = bpy.context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph), preserve_all_data_layers=True,
                                              depsgraph=graph)
        obj.modifiers.remove(modifier)
        after = stats([mesh])["unique_triangles"]
        require(0 < after < before and len(mesh.uv_layers) == len(obj.data.uv_layers) and
                list(mesh.materials) == list(obj.data.materials), f"unusable simplification: {name}")
        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            output = topology(bm)
        finally:
            bm.free()
        require(not output["invalid_edges"] and output["boundary_edges"] <= stitched["boundary_edges"]
                and output["split_vertices"] <= stitched["split_vertices"],
                f"unsafe collapse: increase ratio or remove {name} from simplify")
        obj.data = mesh
        items.append(dict(part=name, ratio=ratio, before=before, after=after,
                          weld_distance_local=tolerance, raw=raw, stitched=stitched, output=output))
    return items


def place(scene, asset, files, unit, container):
    key = asset["id"]
    old = set(bpy.data.objects)
    old_materials = set(bpy.data.materials)
    status = bpy.ops.import_scene.gltf(filepath=str(files[asset["file"]]), import_pack_images=True)
    require("FINISHED" in status, f"import failed: {key}")
    bpy.context.view_layer.update()
    imported = set(bpy.data.objects) - old
    meshes = sorted((o for o in imported if o.type == "MESH"), key=lambda o: o.name)
    require(meshes and all(len(o.data.polygons) and len(o.data.uv_layers) and
                           not o.data.shape_keys and not o.modifiers for o in meshes),
            f"{key}: expected static meshes with UVs")
    materials = {s.material for o in meshes for s in o.material_slots if s.material}
    require(materials and not materials.intersection(old_materials), f"{key}: missing or shared material")
    reduced = simplify(meshes, asset, unit)
    opacity = attach_masks(asset, materials, files)
    for mat in materials:
        mat["hybrid_id"] = key
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE":
                require(n.image and min(n.image.size) > 0, f"missing texture: {mat.name}")
                if not n.image.packed_file:
                    n.image.pack()
    group = bpy.data.collections.new("Hybrid | " + key)
    container.children.link(group)
    group["source"] = asset["source"]
    group["license"] = asset["license"]
    group["kind"] = asset["kind"]
    parents = {scene.objects[spec["object"]].parent for spec in asset.get("replace", [])}
    require(len(parents) < 2, f"{key}: split replacements by assembly")
    parent = next(iter(parents), None)
    prepared = {}
    records, linked, cache = [], [], {}
    for index, spot in enumerate(asset["placements"]):
        part = spot.get("part")
        if part not in cache:
            selection = [o for o in meshes if part is None or part == o.name]
            require(selection and (not part or len(selection) == 1), f"{key}: missing part {part}")
            lo, hi = bounds(selection)
            pivot = (lo + hi) / 2
            pivot[2] = lo[2]
            cache[part] = selection, Vector(pivot), float(hi[2] - lo[2])
        selection, pivot, height = cache[part]
        require(height > 0 or "height_m" not in spot, f"{key}: flat mesh, use scale")
        scale = spot["height_m"] / unit / height if "height_m" in spot else spot.get("scale", 1)
        transform = (Matrix.Translation(Vector(spot["at_m"]) / unit)
                     @ Matrix.Rotation(math.radians(spot.get("yaw_deg", 0)), 4, "Z")
                     @ Matrix.Scale(scale, 4) @ Matrix.Translation(-pivot))
        names = []
        for source in selection:
            if source not in prepared:
                prepared[source] = static_transform(source)
            mesh, matrix = prepared[source]
            obj = bpy.data.objects.new(f"HY_{key}_{index:04d}_{source.name}", mesh)
            group.objects.link(obj)
            if parent:
                obj.parent = parent
                obj.matrix_parent_inverse = parent.matrix_world.inverted()
            obj.matrix_world = transform @ matrix
            obj["hybrid_id"] = key
            obj["hybrid_index"] = index
            obj["hybrid_part"] = source.name
            names.append(obj.name)
            linked.append(obj.data)
        expected = (np.array(bounds(selection, transform)) * unit).tolist()
        records.append(dict(index=index, objects=names, height_m=height * scale * unit,
                            at_m=spot["at_m"], bounds_m=expected))
    for obj in imported:
        bpy.data.objects.remove(obj, do_unlink=True)
    return {"id": key, "kind": asset["kind"], "collection": group.name, "opacity": opacity,
            "placements": records, "simplified": reduced, **stats(linked)}


def clearance(scene, doc, models):
    """Optional pairwise surface checks on the current evaluated frame, before and after saving."""
    graph = bpy.context.evaluated_depsgraph_get()
    rules = {a["id"]: a["avoid"] for a in doc["assets"] if a.get("avoid")}
    targets = {}
    trees = {}
    checks = []

    def box(obj):
        points = [obj.matrix_world @ Vector(p) for p in obj.bound_box]
        return [[op(p[i] for p in points) for i in range(3)] for op in (min, max)]

    def tree(obj):
        vertices = [obj.matrix_world @ p.co for p in obj.data.vertices]
        triangles = [tuple(t.vertices) for t in obj.data.loop_triangles]
        require(triangles, f"empty evaluated surface: {obj.name}")
        return BVHTree.FromPolygons(vertices, triangles, all_triangles=True)

    for model in models:
        key = model["id"]
        names = rules.get(key)
        if not names:
            continue
        for name in names:
            if name not in targets:
                target = static_mesh(scene, name).evaluated_get(graph)
                require(len(target.data.polygons), f"empty avoidance target: {name}")
                targets[name] = (target, box(target))
        tested = 0
        for spot in model["placements"]:
            for item in spot["objects"]:
                obj = scene.objects[item].evaluated_get(graph)
                a = box(obj)
                mesh_tree = None
                for name in names:
                    other, b = targets[name]
                    if any(a[0][i] > b[1][i] or b[0][i] > a[1][i] for i in range(3)):
                        continue
                    tested += 1
                    if name not in trees:
                        trees[name] = tree(other)
                    if mesh_tree is None:
                        mesh_tree = tree(obj)
                    hits = mesh_tree.overlap(trees[name])
                    require(not hits, f"forbidden surface overlap: {item} / {name} ({len(hits)} pairs)")
        checks.append(dict(id=key, targets=names, mesh_objects=model["mesh_objects"],
                           candidate_pairs=tested, intersections=0, frame=scene.frame_current))
    return checks


def added_cost(scene, pbr, models):
    added = [scene.objects[name].data for model in models for item in model["placements"]
             for name in item["objects"]]
    names = {link["material"] for result in pbr for link in result["bindings"]}
    mats = {bpy.data.materials[name] for name in names}
    model_mats = {m for me in set(added) for m in me.materials if m}
    mats.update(model_mats)
    images = {n.image for m in model_mats for n in m.node_tree.nodes if n.type == "TEX_IMAGE"}
    images.update(bpy.data.images[name] for row in pbr for name in row["images"].values())
    require(all(i and i.packed_file and min(i.size) > 0 for i in images), "missing packed image")
    return {**stats(added), "materials": len(mats), "packed_image_bytes": sum(i.packed_file.size for i in images),
            "images": {i.name: {"size": list(i.size), "space": i.colorspace_settings.name,
                                "packed_bytes": i.packed_file.size} for i in sorted(images, key=lambda x: x.name)}}


def verify(scene, pbr, models, cost, unit):
    require(added_cost(scene, pbr, models) == cost, "reopened cost or image mismatch")
    for result in pbr:
        for key, name in result["images"].items():
            space = "sRGB" if key == "base_color" else "Non-Color"
            require(bpy.data.images[name].colorspace_settings.name == space, f"color space: {key}")
        for link in result["bindings"]:
            obj = scene.objects[link["object"]]
            require(obj.material_slots[link["slot"]].material.name == link["material"] and
                    link["uv"] in obj.data.uv_layers, f"reopened binding mismatch: {obj.name}")
    for model in models:
        by_part = {}
        for item in model["placements"]:
            objects = [scene.objects[name] for name in item["objects"]]
            lo, hi = bounds(objects)
            delta = np.max(np.abs(np.array([lo, hi]) * unit - np.array(item["bounds_m"])))
            require(delta < 0.0001, f"XYZ bounds mismatch: {objects[0].name} {delta:.6f} m")
            require(abs(float(hi[2] - lo[2]) * unit - item["height_m"]) < 0.0001
                    and abs(float(lo[2]) * unit - item["at_m"][2]) < 0.0001,
                    f"height or anchor mismatch: {objects[0].name}")
            for obj in objects:
                part = obj["hybrid_part"]
                require(by_part.setdefault(part, obj.data) == obj.data, f"broken instance: {obj.name}")
    return True


def build(base, recipe, out):
    require(not out.exists(), f"choose a new output folder: {out}")
    recipe_hash = digest(recipe)
    doc, files = validate(base, recipe)
    scene = open_blend(base)
    unit = scene.unit_settings.scale_length
    require(unit > 0, "invalid scene scale")
    before = inventory(scene)
    pbr, models, removed = [], [], []
    created, touched = set(), set()
    container = None
    for asset in doc["assets"]:
        for spec in asset.get("replace", []):
            removed.append(remove_proxy(scene, spec, unit))
    for asset in doc["assets"]:
        if asset["kind"] == "pbr":
            pbr.append(apply_pbr(scene, asset, files, unit, created, touched))
    for asset in doc["assets"]:
        if asset["kind"] != "pbr":
            if container is None:
                container = bpy.data.collections.new("Hybrid | Linked assets")
                scene.collection.children.link(container)
            models.append(place(scene, asset, files, unit, container))
    bpy.context.view_layer.update()
    checks = clearance(scene, doc, models)
    cost = added_cost(scene, pbr, models)
    for key, ceiling in doc.get("limits", {}).items():
        require(cost[key] <= ceiling, f"budget exceeded for {key}: {cost[key]} > {ceiling}")
    require(recipe_hash == digest(recipe) and doc == validate(base, recipe)[0], "changed input")
    out.mkdir(parents=True, exist_ok=False)
    result = out / "hybrid.blend"
    # Keep credits and the exact build recipe with a detached .blend as well.
    record = bpy.data.texts.new("Hybrid | recipe.json")
    record.write(json.dumps(doc, ensure_ascii=False, indent=2))
    record.use_fake_user = True
    record_name = record.name
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    status = bpy.ops.wm.save_as_mainfile(filepath=str(result), compress=True, relative_remap=True)
    require("FINISHED" in status, "save failed")
    scene = open_blend(result)
    require(json.loads(bpy.data.texts[record_name].as_string()) == doc, "embedded recipe mismatch")
    verified = verify(scene, pbr, models, cost, unit)
    require(checks == clearance(scene, doc, models), "surface check changed on reopen")
    require(digest(base) == doc["base_sha256"], "baseline changed")
    report = dict(version=VERSION, blender=bpy.app.version_string, base=base.name, base_unchanged=True, embedded_recipe=record_name,
                  base_sha256=doc["base_sha256"], recipe_sha256=recipe_hash, output_sha256=digest(result),
                  output_bytes=result.stat().st_size, metres_per_unit=unit, reopened=verified,
                  before=before, after=inventory(scene), imported=cost, pbr=pbr, models=models,
                  removed_proxies=removed, clearance=checks, limits=doc.get("limits", {}),
                  remaining_external_paths=list(bpy.utils.blend_paths(absolute=True, packed=False)))
    (out / "recipe.json").write_bytes(recipe.read_bytes())
    dump(out / "report.json", report)
    print("HYBRID_VERIFIED", result, "new images", len(cost["images"]),
          "new placed triangles", cost["placed_triangles"], flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    require(bpy.app.background and len(args) == 3,
            "blender -b --factory-startup --disable-autoexec --python-exit-code 1 "
            "--python hybrid.py -- base.blend recipe.json new-directory")
    build(*(Path(a).resolve() for a in args))
