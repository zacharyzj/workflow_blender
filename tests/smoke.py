"""用临时场景测试实际审计脚本。运行 python tests/smoke.py [--blender 可执行文件路径]。"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

SCRIPT = Path(__file__).resolve()
AUDIT = SCRIPT.parents[1] / "GameAssetSkill/blender-game-asset/scripts/audit.py"
BUTTONS = ["Btn_01", "Btn_02", "Btn_03"]


def build_scene(path):
    """仅在 Blender 后台运行，场景坐标以毫米为单位。"""
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.scale_length = 0.001
    scene.frame_end = 5

    def cube(name, size, location):
        bpy.ops.mesh.primitive_cube_add(size=size, location=location)
        obj = bpy.context.object
        obj.name = name
        return obj

    cube("Body", 40, (0, 20, 0))["fit_part"] = "Case"
    for name, x in zip(BUTTONS, (-10, 0, 10)):
        cube(name, 4, (x, -4, 0))

    # 机壳顶面位于 z=20。探针穿过顶面两次，最后一帧仍相交。
    probe = cube("Probe", 2, (4, 10, 25))
    for frame, z in enumerate((25, 20, 20, 25, 20), 1):
        probe.location.z = z
        probe.keyframe_insert(data_path="location", frame=frame)
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=path)


def expect(actual, expected):
    if actual != expected:
        raise AssertionError(f"预期 {expected!r}，实际 {actual!r}")


def smoke(blender, root):
    asset = root / "scene.blend"

    def run(script, *args):
        subprocess.run([blender, "--background", "--factory-startup", "--disable-autoexec",
                        "--python-exit-code", "1", "--python", script, "--", *args],
                       cwd=root, check=True)

    run(SCRIPT, "--build-scene", asset)
    digest = hashlib.sha256(asset.read_bytes()).hexdigest()

    def audit(name, recipe, status):
        config, out = root / f"{name}.json", root / name
        config.write_text(json.dumps(recipe), encoding="utf-8")
        run(AUDIT, asset, config, out)
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
        expect((report["complete"], report["source_unchanged"]), (True, True))
        expect(report["sha256"], digest)
        expect(hashlib.sha256(asset.read_bytes()).hexdigest(), digest)
        expect(report["automated"], status)
        return report["checks"]

    press = [dict(name=b, delta_mm=[0, 2, 0], panel="Body", min_face_mm=0) for b in BUTTONS]
    rows = audit("buttons", dict(order=dict(names=BUTTONS, axis=[1, 0, 0]), press=press), "通过")
    expect([(r["check"], r["status"]) for r in rows], [("order", "通过")] + [("press", "通过")] * 3)
    for row in rows[1:]:
        expect((row["rest"]["face_above_panel_mm"], row["pressed"]["face_above_panel_mm"]), (6, 4))
        expect((row["neighbor_error_mm"], row["reset_error_mm"]), (0, 0))

    reverse = dict(order=dict(names=BUTTONS[::-1], axis=[1, 0, 0]))
    order, = audit("reversed", reverse, "需修改")
    expect((order["check"], order["status"]), ("order", "需修改"))

    def scan(part, status):
        rule = dict(frames=[1, 5], pairs=[["mesh:Probe", f"part:{part}"]])
        row, = audit(part, dict(forbid=rule), status)
        expect((row["check"], row["status"]), ("forbid", status))
        return row

    hit = scan("Case", "需修改")
    expect((hit["samples"], hit["intervals"], hit["missing_frames"]), (5, [[2, 3], [5, 5]], []))
    missing = scan("Missing", "证据不足")
    expect((missing["samples"], missing["missing_frames"]), (0, [1, 2, 3, 4, 5]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default="blender", help="Blender 可执行文件，默认从 PATH 查找")
    blender = shutil.which(parser.parse_args().blender)
    if not blender:
        parser.error("找不到 Blender，请用 --blender 指定可执行文件路径")
    with TemporaryDirectory() as tmp:
        smoke(Path(blender).resolve(), Path(tmp).resolve())
    print("冒烟测试通过（按压与顺序、顺序反转、逐帧碰撞、缺少部件）")


if __name__ == "__main__":
    if "--build-scene" in sys.argv:
        build_scene(sys.argv[-1])
    else:
        main()
