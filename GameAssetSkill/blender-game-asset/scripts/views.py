"""Matched camera diagnostics in a throwaway Blender process. Run after measurements."""
import math
from pathlib import Path
import re

import bpy
from mathutils import Vector


def _point_at(scene, data, xyz, target):
    obj = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(obj)
    obj.location = xyz
    obj.rotation_euler = (target - xyz).to_track_quat("-Z", "Y").to_euler()
    return obj


def _studio(scene, camera, target, span):
    """One reproducible three-light setup, scaled to the subject's framing."""
    for obj in scene.objects:
        if obj.type == "LIGHT":
            obj.hide_render = True
    scene.world = bpy.data.worlds.new("Review background")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.105, 0.139, 0.19, 1)
    bg.inputs["Strength"].default_value = 0.52
    # Camera coordinates, +Z points back toward the lens.
    rot = camera.rotation_euler.to_quaternion()
    for name, pos, watts, width, color in [
        ("Key", (-1.1, 1.35, 1.6), 110, 1.25, (1.0, 0.91, 0.82)),
        ("Fill", (1.6, 0.25, 1.1), 55, 1.45, (0.74, 0.86, 1.0)),
        ("Rim", (0.62, 1.15, -1.1), 125, 0.85, (1.0, 0.88, 0.65)),
    ]:
        data = bpy.data.lights.new("Review " + name, "AREA")
        data.energy, data.size, data.color = watts * span ** 2, width * span, color
        _point_at(scene, data, target + (rot @ Vector(pos)) * span, target)


def capture(spec, out: Path):
    """Make PNGs and return JSON metadata. Discard the in-memory scene afterwards."""
    scene, layer = bpy.context.scene, bpy.context.view_layer
    target, offset = Vector(spec["target"]), Vector(spec["offset"])
    name = spec.get("name", "view")
    projection = spec.get("projection", "ORTHO")
    frames = spec.get("frames", [scene.frame_current])
    modes = spec.get("modes", ["original", "clay"])
    width, height = spec.get("size", [720, 560])
    samples = spec.get("samples", 4)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError("View name may contain Latin letters, digits, '_' and '-' only")
    if len(target) != 3 or len(offset) != 3 or not offset.length:
        raise ValueError("Use a three-dimensional target and a nonzero camera offset")
    if not frames or any(type(f) is not int for f in frames) or len(set(frames)) != len(frames):
        raise ValueError("Provide distinct integer frames")
    if not modes or not set(modes) <= {"original", "clay"} or len(set(modes)) != len(modes):
        raise ValueError("Use original and/or clay")
    if not all(type(n) is int and n > 0 for n in [width, height, samples]) or min(width, height) < 4:
        raise ValueError("Invalid size or sample count")

    data = bpy.data.cameras.new("Review camera")
    if projection == "ORTHO" and spec["ortho_scale"] > 0:
        data.ortho_scale = span = float(spec["ortho_scale"])
        optics = {"ortho_scale": data.ortho_scale}
    elif projection == "PERSP" and 0 < spec["fov_deg"] < 180:
        data.sensor_fit = "HORIZONTAL"
        data.angle = math.radians(spec["fov_deg"])
        span = 2 * offset.length * math.tan(data.angle / 2)
        optics = {"fov_deg": round(math.degrees(data.angle), 5)}
    else:
        raise ValueError("Select ORTHO with a positive ortho_scale or PERSP with fov_deg")
    data.type = projection
    data.clip_start = min(0.01, offset.length / 1000)
    data.clip_end = max(100, offset.length + 100 * span)
    camera = _point_at(scene, data, target + offset, target)
    for marker in scene.timeline_markers:
        if marker.camera:
            marker.camera = None
    scene.camera = camera
    _studio(scene, camera, target, span)

    r = scene.render
    r.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 4
    scene.cycles.seed = 17
    scene.cycles.use_animated_seed = False
    r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    r.film_transparent = r.use_border = r.use_motion_blur = False
    r.use_compositing = r.use_sequencer = r.use_multiview = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure, scene.view_settings.gamma = 0, 1
    clay = bpy.data.materials.new("Review diffuse")
    clay.use_nodes = True
    bsdf = clay.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.46, 0.46, 0.46, 1)
    bsdf.inputs["Roughness"].default_value = 0.77

    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    images = []
    for frame in frames:
        scene.frame_set(frame)
        for mode in modes:
            path = out / f"{name}_f{frame:04d}_{mode}.png"
            if path.exists() or path.is_symlink():
                raise FileExistsError(f"Select a new review directory: {path}")
            layer.material_override = clay if mode == "clay" else None
            layer.update()
            r.filepath = str(path)
            result = bpy.ops.render.render(write_still=True, layer=layer.name)
            if "FINISHED" not in result or not path.is_file() or path.stat().st_size == 0:
                raise RuntimeError(f"Render failed: {path}")
            images.append({"frame": frame, "mode": mode, "file": path.name})
    return {
        "name": name, "projection": projection, **optics,
        "target": list(target), "offset": list(offset), "size": [width, height],
        "samples": samples, "engine": "Cycles CPU", "studio": "3 area lights / AgX",
        "images": images,
    }
