"""Build a two-metre paving sample with one scanned branch and render the reopened copy.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
    --python examples/try_library.py -- path/to/library.json new-output-directory
"""
from pathlib import Path
import sys

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "GameAssetSkill" / "blender-game-asset" / "scripts"))
from hybrid import build
from hybrid_library import prepare


def sample_scene(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    bpy.ops.mesh.primitive_plane_add(size=2)
    ground = bpy.context.object
    ground.name = "Courtyard"
    ground.data.materials.append(bpy.data.materials.new("Gravel"))

    scene.world = bpy.data.worlds.new("Sky")
    scene.world.color = (0.35, 0.39, 0.47)
    bpy.ops.object.light_add(type="AREA", location=(-1.8, 1.4, 2.1))
    key = bpy.context.object
    key.data.energy = 250
    key.data.size = 0.85
    key.data.color = (1.0, 0.88, 0.72)
    key.rotation_euler = (-key.location).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.object.camera_add(location=(-0.68, -0.78, 1.61))
    camera = bpy.context.object
    camera.rotation_euler = (Vector((0, 0, 0.07)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = 58
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 960, 640
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.wm.save_as_mainfile(filepath=str(path))


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not bpy.app.background or len(args) != 2:
        raise SystemExit("Run in Blender background mode with -- library.json new-output-directory")
    catalog, out = (Path(arg).resolve() for arg in args)
    if not catalog.is_file():
        raise FileNotFoundError(catalog)
    out.mkdir(parents=True, exist_ok=False)
    base = out / "Base.blend"
    sample_scene(base)
    prepare(catalog, base, HERE / "stone-branch.plan.json", out / "inputs")
    build(base, out / "inputs" / "recipe.json", out / "build")
    # build() leaves the verified copy open. Render that exact file.
    preview = out / "preview.png"
    bpy.context.scene.render.filepath = str(preview)
    if "FINISHED" not in bpy.ops.render.render(write_still=True) or not preview.is_file():
        raise RuntimeError("Sample preview was not saved")
    print("LIBRARY_SAMPLE_READY", preview)


if __name__ == "__main__":
    main()
