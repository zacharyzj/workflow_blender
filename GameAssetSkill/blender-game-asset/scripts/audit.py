"""Run in background Blender. See references/audit.md for the JSON contract."""
import csv
import hashlib
import json
import math
import struct
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

VERSION = "1.1.0"
PASS, FAIL, GAP = "通过", "需修改", "证据不足"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(f.read()).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8")


def load_scene(path):
    ext = path.suffix.lower()
    if ext == ".blend":
        result = bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if ext == ".glb":
            result = bpy.ops.import_scene.gltf(filepath=str(path))
        elif ext == ".fbx":
            result = bpy.ops.import_scene.fbx(filepath=str(path))
        else:
            raise ValueError("Expected .blend, .glb or .fbx")
    if "FINISHED" not in result:
        raise RuntimeError("Could not read asset")
    bpy.context.view_layer.update()
    return bpy.context.scene


def glb_stats(path):
    with path.open("rb") as f:
        magic, version, total, n, kind = struct.unpack("<4sIIII", f.read(20))
        if magic != b"glTF" or version != 2 or total != path.stat().st_size or kind != 0x4E4F534A:
            raise ValueError("Expected glTF 2.0 binary with JSON first")
        model = json.loads(f.read(n))
    return dict(mesh_nodes=sum("mesh" in n for n in model.get("nodes", [])),
                primitives=sum(len(m["primitives"]) for m in model.get("meshes", [])),
                animations=len(model.get("animations", [])), materials=len(model.get("materials", [])))


def meshes(scene):
    return [o for o in scene.objects if o.type == "MESH" and o.visible_get() and not o.hide_render]


def group(o):
    while o:
        if o.get("fit_part"):
            return str(o["fit_part"])
        if o.name.startswith("ANCHOR."):
            return o.name[7:]
        o = o.parent
    return None


def world(obj, dg):
    ev = obj.evaluated_get(dg)
    mesh = ev.data
    mat = np.asarray(ev.matrix_world, dtype=np.float64)
    xyz = np.empty(3 * len(mesh.vertices), dtype=np.float32)
    mesh.vertices.foreach_get("co", xyz)
    return mesh, xyz.reshape(-1, 3) @ mat[:3, :3].T + mat[:3, 3]


def tree(m, pts):
    m.calc_loop_triangles()
    tri = np.empty(3 * len(m.loop_triangles), dtype=np.int32)
    m.loop_triangles.foreach_get("vertices", tri)
    if not tri.size:
        raise ValueError("No triangles: " + m.name)
    return BVHTree.FromPolygons(pts.tolist(), tri.reshape(-1, 3).tolist(), all_triangles=True)


def inventory(objs, unit):
    dg = bpy.context.evaluated_depsgraph_get()
    low, high, materials, items = [], [], set(), []
    for obj in objs:
        m, pts = world(obj, dg)
        if len(pts):
            low.append(pts.min(axis=0))
            high.append(pts.max(axis=0))
        names = [slot.material.name for slot in obj.evaluated_get(dg).material_slots if slot.material]
        materials.update(names)
        m.calc_loop_triangles()
        items.append(dict(name=obj.name, part=group(obj), vertices=len(pts),
                          triangles=len(m.loop_triangles), uv_layers=len(m.uv_layers), materials=names))
    dims = ((np.max(high, axis=0) - np.min(low, axis=0)) * unit).round(5).tolist() if low else None
    return dict(dimensions_mm=dims, meshes=len(items), triangles=sum(t["triangles"] for t in items),
                materials=len(materials), uv_meshes=sum(bool(t["uv_layers"]) for t in items), items=items)


def vec(x, label):
    a = np.asarray(x, dtype=float)
    if a.shape != (3,) or not np.isfinite(a).all():
        raise ValueError(label + " needs three finite numbers")
    return a


def positive(x):
    if not math.isfinite(x) or x <= 0:
        raise ValueError("Expected positive, finite number")
    return x


def snapshot(objs):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    return {o.name: world(o, dg)[1] for o in objs}


def worst(a, b, unit, target=None, travel=None):
    best, offender = 0.0, None
    for name, v in a.items():
        if name not in b or b[name].shape != v.shape:
            raise ValueError("Topology changed: " + name)
        d = b[name] - v
        if name == target:
            d -= travel
        error = float(np.linalg.norm(d, axis=1).max(initial=0)) * unit
        if error > best:
            best, offender = error, name
    return round(best, 8), offender


def projection(button, panel, unit, axis, source):
    dg = bpy.context.evaluated_depsgraph_get()
    hits, trees = [], []
    for o in (button, panel):
        bv = tree(*world(o, dg))
        trees.append(bv)
        hit = bv.ray_cast(Vector(source), Vector(axis))[0]
        if hit is None:
            raise ValueError("Centre ray missed " + o.name)
        hits.append(np.array(hit))
    return dict(face_above_panel_mm=round(float((hits[1] - hits[0]) @ axis) * unit, 5),
                intersecting_triangle_pairs=len(trees[0].overlap(trees[1])))


def press(test, objs, unit):
    name = test["name"]
    by_name = {o.name: o for o in objs}
    if name not in by_name:
        return dict(node=name, status=FAIL, reason="要求独立的可见网格节点，回读后未找到")
    obj = by_name[name]
    delta = vec(test["delta_mm"], "delta_mm") / unit
    length = positive(float(np.linalg.norm(delta)))
    axis = delta / length
    tol = positive(test.get("tolerance_mm", 0.01))
    if tol >= length * unit:
        raise ValueError("Tolerance must be smaller than travel")
    before = snapshot(objs)
    if not len(before[name]):
        return dict(node=name, status=FAIL, reason="空网格")
    basis = obj.matrix_basis.copy()
    data = dict(node=name, delta_mm=test["delta_mm"], tolerance_mm=tol)
    panel = by_name.get(test.get("panel"))
    missing = None
    try:
        if panel:
            start = before[name].mean(axis=0)
            start -= axis * (float(start @ axis) - float((before[name] @ axis).min()) + length + 1 / unit)
            data["rest"] = projection(obj, panel, unit, axis, start)
        elif "panel" in test:
            missing = "未找到面板网格"
        mat = obj.matrix_world.copy()
        mat.translation += Vector(delta)
        obj.matrix_world = mat
        after = snapshot(objs)
        data["travel_error_mm"] = worst({name: before[name]}, after, unit, name, delta)[0]
        others = {k: v for k, v in before.items() if k != name}
        data["neighbor_error_mm"], data["neighbor"] = worst(others, after, unit)
        if panel:
            data["pressed"] = projection(obj, panel, unit, axis, start)
    except ValueError as err:
        missing = str(err)
    finally:
        obj.matrix_basis = basis
        restored = snapshot(objs)
    data["reset_error_mm"] = worst(before, restored, unit)[0]
    failed = any(v > tol for k, v in data.items() if k.endswith("_error_mm"))
    if "min_face_mm" in test:
        if "pressed" in data:
            failed |= data["pressed"]["face_above_panel_mm"] < test["min_face_mm"]
        else:
            missing = missing or "缺少面板读数"
    data.update(status=FAIL if failed else GAP if missing else PASS, reason=missing)
    return data


def selector(key, active):
    mode, _, value = key.partition(":")
    if not value or mode not in {"mesh", "part"}:
        raise ValueError("Use mesh:object or part:group")
    return [o for o in active if (o.name if mode == "mesh" else group(o)) == value]


def runs(hits):
    intervals = []
    for frame in hits:
        if intervals and intervals[-1][1] + 1 == frame:
            intervals[-1][1] = frame
        else:
            intervals.append([frame, frame])
    return intervals


def scan(scene, cfg, out):
    first, last = cfg["frames"]
    if not (scene.frame_start <= first <= last <= scene.frame_end):
        raise ValueError("Frame range outside saved scene")
    pairs = cfg["pairs"]
    if not pairs:
        raise ValueError("No mesh pairs")
    results = []
    for a, b in pairs:
        results.append(dict(left=a, right=b, members=None, samples=0, peak_pairs=0,
                            peak_frame=None, hits=[], missing_frames=[]))
    with (out / "frames.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["frame", "left", "right", "triangle_pairs", "left_triangles", "right_triangles"])
        for frame in range(first, last + 1):
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            active = meshes(scene)
            dg = bpy.context.evaluated_depsgraph_get()
            cache = {}

            def bvh(o):
                if o.name not in cache:
                    cache[o.name] = tree(*world(o, dg))
                return cache[o.name]

            for item in results:
                a, b = item["left"], item["right"]
                left, right = selector(a, active), selector(b, active)
                members = [sorted(o.name for o in side) for side in (left, right)]
                if not item["members"] and left and right:
                    item["members"] = members
                if not left or not right or members != item["members"] or set(left).intersection(right):
                    item["missing_frames"].append(frame)
                    writer.writerow([frame, a, b, "", "", ""])
                    continue
                count, lhits, rhits = 0, set(), set()
                try:
                    for lobj in left:
                        for robj in right:
                            matches = bvh(lobj).overlap(bvh(robj))
                            count += len(matches)
                            lhits.update((lobj.name, x) for x, y in matches)
                            rhits.update((robj.name, y) for x, y in matches)
                except ValueError:
                    item["missing_frames"].append(frame)
                    writer.writerow([frame, a, b, "", "", ""])
                    continue
                writer.writerow([frame, a, b, count, len(lhits), len(rhits)])
                item["samples"] += 1
                if count:
                    item["hits"].append(frame)
                    if count > item["peak_pairs"]:
                        item.update(peak_pairs=count, peak_frame=frame)
    for item in results:
        hits = item.pop("hits")
        item.update(hit_frames=len(hits), intervals=runs(hits),
                    status=FAIL if hits else GAP if item["missing_frames"] else PASS)
    return results


def check_order(test, objs, unit):
    """Project evaluated world AABB centres onto an explicit reading direction."""
    if set(test) != {"names", "axis"}:
        raise ValueError("order needs names and axis")
    names = test["names"]
    if not isinstance(names, list) or len(names) < 2 or len(set(names)) != len(names):
        raise ValueError("Use an ordered list of at least two distinct mesh names")
    axis = vec(test["axis"], "axis")
    axis = axis / positive(float(np.linalg.norm(axis)))
    lookup = {o.name: o for o in objs}
    dg = bpy.context.evaluated_depsgraph_get()
    values = []
    missing = []
    for name in names:
        if name not in lookup:
            missing.append(name)
            continue
        pts = world(lookup[name], dg)[1]
        if not len(pts):
            missing.append(name)
            continue
        center = (pts.min(axis=0) + pts.max(axis=0)) * 0.5
        values.append(round(float(center @ axis) * unit, 5))
    if missing:
        return dict(names=names, missing=missing, status=GAP)
    return dict(names=names, positions_mm=values, axis=axis.tolist(),
                status=PASS if all(x < y for x, y in zip(values, values[1:])) else FAIL)


def evaluate(scene, spec, out):
    unit = 1000 * positive(scene.unit_settings.scale_length)
    objs = meshes(scene)
    metrics = inventory(objs, unit)
    rows = []
    if not metrics["triangles"]:
        rows.append(dict(check="visible_geometry", status=GAP))
    if "size_mm" in spec and metrics["dimensions_mm"]:
        target = vec(spec["size_mm"], "size_mm")
        tol = positive(spec.get("size_tol_mm", .1))
        error = float(abs(target - metrics["dimensions_mm"]).max())
        rows.append(dict(check="size", max_error_mm=round(error, 6), tolerance_mm=tol,
                         status=PASS if error <= tol else FAIL))
    if "max_triangles" in spec:
        rows.append(dict(check="triangles", limit=spec["max_triangles"],
                         status=PASS if metrics["triangles"] <= positive(spec["max_triangles"]) else FAIL))
    if spec.get("require_uv"):
        absent = [i["name"] for i in metrics["items"] if not i["uv_layers"]]
        rows.append(dict(check="uv_layers", missing=absent, status=FAIL if absent else PASS))
    if "order" in spec:
        rows.append(dict(check="order", **check_order(spec["order"], objs, unit)))
    for test in spec.get("press", []):
        extra = set(test) - {"name", "delta_mm", "panel", "tolerance_mm", "min_face_mm"}
        if extra or test.get("name") == test.get("panel"):
            raise ValueError("Check press fields and use distinct meshes: " + repr(test))
        rows.append(dict(check="press", **press(test, objs, unit)))
    if "forbid" in spec:
        if set(spec["forbid"]) != {"frames", "pairs"}:
            raise ValueError("forbid needs frames and pairs")
        for item in scan(scene, spec["forbid"], out):
            rows.append(dict(check="forbid", **item))
    statuses = {r["status"] for r in rows}
    status = FAIL if FAIL in statuses else GAP if not rows or GAP in statuses else PASS
    return dict(mm_per_unit=unit, inventory=metrics, checks=rows, automated=status)


def main():
    t0 = time.monotonic()
    asset, config, out = [Path(s).resolve() for s in sys.argv[sys.argv.index("--") + 1:]]
    spec = json.loads(config.read_text(encoding="utf-8-sig"))
    unknown = set(spec) - {"size_mm", "size_tol_mm", "max_triangles", "require_uv", "order", "press", "forbid", "views"}
    if unknown:
        raise ValueError("Unknown keys: " + repr(unknown))
    out.mkdir(parents=True, exist_ok=False)
    digest = sha(asset)
    scene = load_scene(asset)
    first = scene.frame_current
    result = dict(version=VERSION, source=asset.name, sha256=digest, blender=bpy.app.version_string,
                  frame=first, fps=scene.render.fps / scene.render.fps_base,
                  visual_review="待人工看图", engine="待验证")
    if asset.suffix.lower() == ".glb":
        result["glb"] = glb_stats(asset)
    dump(out / "recipe.json", spec)
    result.update(evaluate(scene, spec, out))
    scene.frame_set(first)
    result["measured_seconds"] = round(time.monotonic() - t0, 2)
    result["complete"] = False
    result["source_unchanged"] = digest == sha(asset)
    dump(out / "report.json", result)
    if spec.get("views"):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import views
        result["views"] = []
        for view in spec["views"]:
            result["views"].append(views.capture(view, out))
    result["source_unchanged"] = digest == sha(asset)
    result["seconds"] = round(time.monotonic() - t0, 2)
    result["complete"] = True
    if not result["source_unchanged"]:
        result["automated"] = GAP
    dump(out / "report.json", result)
    print("GAME_ASSET_REPORT", out / "report.json", result["automated"])


if __name__ == "__main__":
    main()
