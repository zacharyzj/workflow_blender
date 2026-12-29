"""Offline fixture for the hybrid pipeline. Run with Python, optionally --blender /path/to/blender."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

SCRIPT = Path(__file__).resolve()
SKILL = SCRIPT.parents[1] / "GameAssetSkill" / "blender-game-asset"
sys.dont_write_bytecode = True


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def write(file, obj):
    file.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8")


def fixture(root):
    """Generate tiny, purpose-built test data, including a millimetre baseline."""
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(4, -5, 6))
    obj = bpy.context.object
    obj.name = "Insert"
    obj.data.materials.append(bpy.data.materials.new("InsertMat"))
    bpy.ops.export_scene.gltf(filepath=str(root / "insert.glb"), export_format="GLB")
    bpy.ops.export_scene.gltf(filepath=str(root / "insert.gltf"), export_format="GLTF_SEPARATE")
    # The child's world matrix cannot be flattened to a single TRS transform.
    bpy.ops.object.empty_add()
    anchor = bpy.context.object
    anchor.scale = (2, 1, 1)
    obj.parent = anchor
    obj.location = (0, 0, 0)
    obj.rotation_euler.z = .78
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=str(root / "group.glb"), export_format="GLB")
    # Two cubes touch along one edge. Welding would connect four faces there.
    import bmesh
    from mathutils import Vector
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    copied = bmesh.ops.duplicate(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:])
    verts = [v for v in copied["geom"] if isinstance(v, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=verts, vec=Vector((1, 1, 0)))
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=str(root / "touching.glb"), export_format="GLB")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.scale_length = .001
    bpy.ops.mesh.primitive_cube_add(size=1000)
    panel = bpy.context.object
    panel.name = "Panel"
    paint = bpy.data.materials.new("Paint")
    paint.use_nodes = True
    panel.data.materials.append(paint)
    other = panel.copy()
    other.name = "Other"
    other.location.x = 2000
    scene.collection.objects.link(other)
    bpy.ops.object.empty_add(location=(0, 1000, 0))
    anchor = bpy.context.object
    anchor.name = "Assembly"
    bpy.ops.mesh.primitive_cube_add(size=200)
    proxy = bpy.context.object
    proxy.name = "Proxy"
    proxy.data.materials.append(bpy.data.materials.new("Greybox"))
    proxy.parent = anchor
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "base.blend"))
    for name, color in [("albedo", (.31, .51, .07)), ("rough", (.27,) * 3),
                        ("normal", (.5, .5, 1)), ("metal", (.2,) * 3),
                        ("height", (.41,) * 3), ("opacity", (1,) * 3)]:
        img = bpy.data.images.new(name, width=4, height=4, alpha=False)
        img.generated_color = (*color, 1)
        img.file_format = "PNG"
        img.filepath_raw = str(root / (name + ".png"))
        img.save()


def make_recipe(root):
    meta = {"source": "tests/hybrid_smoke.py", "author": "Local test", "license": "Project",
            "rights_note": "Generated during the test for local packing", "allow_pack": True,
            "license_ref": "See fixture()"}
    maps = dict(base_color="albedo.png", roughness="rough.png", normal_gl="normal.png",
                height="height.png", metallic="metal.png")
    pbr = dict(meta, id="coat", kind="pbr", maps=maps, tile_m=[.5, .25], bump_m=.001,
               targets=[dict(objects=["Panel"], materials=["Paint"], mapping="box_m"),
                        dict(objects=["Other"], materials=["Paint"], mapping="uv", uv_layer="UVMap",
                             blend_below_m=[-.3, .1])],
               sha256={f: sha(root / f) for f in maps.values()})
    model = dict(meta, id="fixture", kind="model", file="insert.glb", avoid=["Panel", "Other"],
                 placements=[dict(at_m=[0, 1, -.1], height_m=.2), dict(at_m=[2, 3, .25], height_m=.6, yaw_deg=90)],
                 replace=[dict(object="Proxy", materials=["Greybox"], faces=6)],
                 opacity={"InsertMat": "opacity.png"},
                 sha256={f: sha(root / f) for f in ["insert.glb", "opacity.png"]})
    return dict(schema=1, base_sha256=sha(root / "base.blend"), assets=[pbr, model],
                limits=dict(unique_triangles=12, placed_triangles=24, materials=3))


def inspect(root):
    import bpy
    scene = bpy.context.scene
    panel, other = scene.objects["Panel"], scene.objects["Other"]
    assert panel.data != other.data
    assert panel.data.uv_layers.active.name == "UVMap"
    assert "Hybrid_m" not in other.data.uv_layers
    uv = panel.data.uv_layers["Hybrid_m"]
    us, vs = zip(*(item.vector[:] for item in uv.uv))
    assert abs(max(us)-min(us)-2) < 1e-5 and abs(max(vs)-min(vs)-4) < 1e-5
    assert len(scene.objects["Proxy"].data.polygons) == 0
    assets = sorted([o for o in scene.objects if o.get("hybrid_id")], key=lambda o: o["hybrid_index"])
    assert len(assets) == 2 and assets[0].data == assets[1].data and assets[0].parent.name == "Assembly"
    for obj, location, height in zip(assets, [(0, 1000, 0), (2000, 3000, 550)], [200, 600]):
        assert max(abs(a-b) for a, b in zip(obj.matrix_world.translation, location)) < .005
        assert abs(obj.dimensions.z - height) < .005
    other_nt = other.material_slots[0].material.node_tree
    assert any(n.type == "MIX_SHADER" for n in other_nt.nodes)
    nt = panel.material_slots[0].material.node_tree
    shader = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    assert all(shader.inputs[k].is_linked for k in ["Base Color", "Normal", "Metallic", "Roughness"])
    assert shader.inputs["Normal"].links[0].from_node.type == "BUMP"
    normal = next(n for n in nt.nodes if n.type == "NORMAL_MAP")
    assert normal.uv_map == "Hybrid_m"
    assert not list(bpy.utils.blend_paths(absolute=True, packed=False))
    assert all(i.packed_file for i in bpy.data.images if i.source == "FILE")
    print("HYBRID_FIXTURE_OK")


def test(args):
    tool = args.skill.resolve() / "scripts" / "hybrid.py"
    sys.path.insert(0, str(tool.parent))
    from hybrid_manifest import validate
    from hybrid_library import catalog, load_index, prepare
    binary = shutil.which(str(args.blender))
    if not binary:
        raise SystemExit("Pass --blender /path/to/blender")

    def run(script, *argv, blend=None, error=None):
        cmd = [binary, "--background", "--factory-startup", "--disable-autoexec"]
        if blend:
            cmd.append(str(blend))
        cmd += ["--python-exit-code", "1", "--python", str(script), "--", *map(str, argv)]
        r = subprocess.run(cmd, capture_output=True)
        log = (r.stdout + r.stderr).decode("utf-8", "replace")
        if error:
            assert r.returncode != 0 and error in log, log[-1600:]
        elif r.returncode:
            raise AssertionError(log[-1600:])
        return log

    with TemporaryDirectory(prefix="blender-hybrid-") as tmp:
        root = Path(tmp)
        run(SCRIPT, "fixture", root)
        base = root / "base.blend"
        recipe = root / "manifest.json"
        doc = make_recipe(root)
        original = sha(base)
        # Catalogs pin the files but never carry the old object's names or transforms.
        write(recipe, doc)
        library = root / "library.json"
        catalog(base, recipe, library)
        entry = load_index(library)["fixture"]["source"]
        assert not entry["allow_pack"] and not {"replace", "avoid", "placements", "rights_note"}.intersection(entry)
        plan = root / "plan.json"
        row = {"id": "fixture", "placements": [{"at_m": [1, 0, .5], "height_m": .75}]}
        write(plan, {"assets": [row]})
        selected = root / "selected"
        try:
            prepare(library, base, plan, selected)
        except ValueError as e:
            assert "rights_note" in str(e)
        else:
            raise AssertionError("private project approval was reused")
        assert not selected.exists()
        row.update(allow_pack=True, rights_note="Local fixture authorized for this run")
        write(plan, {"assets": [row]})
        prepare(library, base, plan, selected)
        chosen, paths = validate(base, selected / "recipe.json")
        selected_model, = chosen["assets"]
        assert set(paths) == {"insert.glb", "opacity.png"}
        assert selected_model["placements"] == row["placements"] and "replace" not in selected_model
        assert selected_model["rights_note"] == row["rights_note"]
        broken = json.loads(library.read_text(encoding="utf8"))
        broken["entries"][1]["source"]["sha256"]["insert.glb"] = "0" * 64
        bad_index = root / "bad_library.json"
        write(bad_index, broken)
        try:
            prepare(bad_index, base, plan, root / "invalid_lib")
        except ValueError as e:
            assert "invalid catalog file" in str(e)
        else:
            raise AssertionError("catalog integrity check skipped")
        assert not (root / "invalid_lib").exists()

        def reject(bad, msg):
            write(recipe, bad)
            try:
                validate(base, recipe)
            except (ValueError, FileNotFoundError) as e:
                assert msg in str(e), e
            else:
                raise AssertionError(f"unexpected acceptance: {msg}")

        for key, value, msg in [("kind", "scan", "scan_evidence"), ("author", "", "metadata"),
                                ("allow_pack", False, "packaging"), ("source", "<资产页>", "metadata"), ("license", "unknown", "metadata"),
                                ("sha256", {}, "sidecars"), ("file", "../insert.glb", "relative paths"),
                                ("placements", [{"at_m": [0, 0, 0], "height_m": -1}], "positive")]:
            bad = copy.deepcopy(doc)
            bad["assets"][1][key] = value
            reject(bad, msg)
        bad = copy.deepcopy(doc)
        bad["assets"][0]["sha256"]["albedo.png"] = "0" * 64
        reject(bad, "SHA-256 mismatch")
        bad = copy.deepcopy(doc)
        maps = bad["assets"][0]["maps"]
        maps["normal_dx"] = maps.pop("normal_gl")
        reject(bad, "normal_dx")
        bad = copy.deepcopy(doc)
        bad["assets"][0]["maps"]["roughness"] = "rock_arm_2k.png"
        reject(bad, "unpacked channel")
        bad = copy.deepcopy(doc)
        bad["assets"][0]["maps"]["normal_gl"] = "door_nor_dx.jpg"
        reject(bad, "DirectX")
        bad = copy.deepcopy(doc)
        bad["base_sha256"] = "f" * 64
        reject(bad, "base SHA")
        separate = copy.deepcopy(doc)
        model = separate["assets"][1]
        model["file"] = "insert.gltf"
        model["sha256"] = {p: sha(root / p) for p in ["insert.gltf", "opacity.png"]}
        reject(separate, "sidecars")
        side = json.loads((root / "insert.gltf").read_text())["buffers"][0]["uri"]
        model["sha256"][side] = sha(root / side)
        write(recipe, separate)
        validate(base, recipe)
        gltf = json.loads((root / "insert.gltf").read_text())
        gltf["buffers"][0]["uri"] = "%2e%2e/outside.bin"
        write(root / "insert.gltf", gltf)
        reject(separate, "non-local glTF URI")

        out = root / "result"
        bad = copy.deepcopy(doc)
        bad["assets"][1]["replace"][0]["faces"] = 5
        write(recipe, bad)
        run(tool, base, recipe, out, error="proxy faces")
        bad = copy.deepcopy(doc)
        bad["assets"][1]["placements"][0]["at_m"] = [0, .5, -.1]
        write(recipe, bad)
        run(tool, base, recipe, out, error="forbidden surface overlap")
        assert not out.exists()
        bad = copy.deepcopy(doc)
        bad["limits"]["placed_triangles"] = 23
        write(recipe, bad)
        run(tool, base, recipe, out, error="budget exceeded")
        assert not out.exists()
        write(recipe, doc)
        run(tool, base, recipe, out)
        report = json.loads((out / "report.json").read_text(encoding="utf8"))
        assert report["reopened"] and report["base_unchanged"] and not report["remaining_external_paths"]
        assert sha(out / "recipe.json") == sha(recipe) == report["recipe_sha256"]
        assert report["imported"]["unique_triangles"] == 12 and report["imported"]["placed_triangles"] == 24
        assert report["output_sha256"] == sha(out / "hybrid.blend")
        assert len(report["imported"]["images"]) == 6
        assert report["clearance"][0]["intersections"] == 0 and report["clearance"][0]["mesh_objects"] == 2
        inventory = root / "inventory.json"
        write(inventory, {})
        run(tool.parent / "audit.py", out / "hybrid.blend", inventory, root / "audit")
        stock = json.loads((root / "audit" / "report.json").read_text(encoding="utf8"))["inventory"]
        mats = {item["name"]: item["materials"] for item in stock["items"]}
        assert mats["Panel"] == ["Hybrid | coat | 00"] and mats["Other"] == ["Hybrid | coat | 01"]
        group = copy.deepcopy(doc)
        model = group["assets"][1]
        model["file"] = "group.glb"
        model["sha256"].pop("insert.glb")
        model["sha256"]["group.glb"] = sha(root / "group.glb")
        write(recipe, group)
        run(tool, base, recipe, root / "group")
        info = json.loads((root / "group" / "report.json").read_text(encoding="utf8"))
        lo, hi = info["models"][0]["placements"][0]["bounds_m"]
        assert abs((hi[0]-lo[0]) / (hi[1]-lo[1]) - 2) < 1e-4
        model["simplify"] = {"Insert": .55}
        write(recipe, group)
        run(tool, base, recipe, root / "light")
        info = json.loads((root / "light" / "report.json").read_text(encoding="utf8"))
        change = info["models"][0]["simplified"][0]
        assert change["raw"]["boundary_edges"] > 0
        for stage in ("stitched", "output"):
            assert not any(change[stage][k] for k in ("boundary_edges", "invalid_edges", "split_vertices"))
        assert 0 < info["imported"]["unique_triangles"] < 12
        assert info["imported"]["placed_triangles"] == 2 * info["imported"]["unique_triangles"]
        unsafe = copy.deepcopy(group)
        touching = unsafe["assets"][1]
        touching["file"] = "touching.glb"
        touching["sha256"].pop("group.glb")
        touching["sha256"]["touching.glb"] = sha(root / "touching.glb")
        write(recipe, unsafe)
        run(tool, base, recipe, root / "unsafe", error="unsafe seam weld")
        assert not (root / "unsafe").exists()
        for f in root.glob("*.png"):
            f.rename(f.with_suffix(".hidden"))
        assert "HYBRID_FIXTURE_OK" in run(SCRIPT, "inspect", root, blend=out / "hybrid.blend")
        run(tool, base, recipe, out, error="choose a new output")
        assert original == sha(base)
        print("混合制作测试通过（素材库复用、清单与旁文件、拒绝错误输入、单位、UV、材质、实例、替换、禁穿、接缝与减面、预算、离线回读）")


if __name__ == "__main__":
    if "--" in sys.argv:
        action, folder = sys.argv[sys.argv.index("--") + 1:]
        {"fixture": fixture, "inspect": inspect}[action](Path(folder))
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("--blender", default="blender")
        parser.add_argument("--skill", type=Path, default=SKILL)
        test(parser.parse_args())
