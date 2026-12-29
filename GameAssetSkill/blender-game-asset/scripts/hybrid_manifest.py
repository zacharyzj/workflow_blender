"""Validate a local, pinned Blender hybrid build. Standard library only."""
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import struct
import sys
from urllib.parse import unquote, urlsplit


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fields(obj, required, optional=()):
    require(isinstance(obj, dict), "expected a JSON object")
    missing = set(required) - set(obj)
    extra = set(obj) - set(required) - set(optional)
    require(not missing and not extra, f"missing {sorted(missing)} / unexpected {sorted(extra)}")


def number(value, *, minimum=None, positive=False):
    require(type(value) in (float, int) and math.isfinite(value), f"invalid number: {value!r}")
    if positive:
        require(value > 0, "expected positive value")
    if minimum is not None:
        require(value >= minimum, f"value below {minimum}")


def vector(value, count, **kw):
    require(isinstance(value, list) and len(value) == count, f"expected {count} coordinates")
    for component in value:
        number(component, **kw)


def label(value):
    require(isinstance(value, str) and not re.fullmatch(r"<[^>]+>|＜[^＞]+＞", value.strip())
            and value.strip().lower() not in
            {"", "-", "unknown", "tbd", "todo", "n/a", "none", "未知", "待确认"}, "missing metadata")


def many(value):
    require(isinstance(value, list) and value, "expected a non-empty list")
    return value


def local_file(root, name):
    label(name)
    ref = PurePosixPath(name)
    require(not ref.is_absolute() and "\\" not in name and ":" not in name and ".." not in ref.parts
            and ref.as_posix() == name, f"use canonical relative paths: {name}")
    path = (root / ref).resolve(strict=True)
    require(path.is_relative_to(root) and path.is_file(), f"outside recipe folder: {name}")
    return path


def gltf_document(path):
    if path.suffix.lower() == ".gltf":
        return json.loads(path.read_text(encoding="utf-8-sig"))
    require(path.suffix.lower() == ".glb", "expected .glb or .gltf")
    with path.open("rb") as stream:
        magic, version, size, n, tag = struct.unpack("<4sIII4s", stream.read(20))
        require(magic == b"glTF" and version == 2 and size == path.stat().st_size and
                tag == b"JSON" and n <= size - 20, "malformed GLB header")
        return json.loads(stream.read(n).decode("utf-8"))


def model_files(asset, root):
    name = asset["file"]
    doc = gltf_document(local_file(root, name))
    require(doc.get("asset", {}).get("version") == "2.0" and doc.get("meshes"),
            "expected a glTF 2.0 mesh")
    require(not doc.get("animations") and not doc.get("skins") and
            not any(p.get("targets") for m in doc["meshes"] for p in m["primitives"]),
            "this workflow places static meshes only")
    paths = {name}
    for item in doc.get("buffers", []) + doc.get("images", []):
        if "uri" not in item or item["uri"].lower().startswith("data:"):
            continue
        uri = unquote(item["uri"], errors="strict")
        split = urlsplit(uri)
        require(not any((split.scheme, split.netloc, split.query, split.fragment))
                and not uri.startswith("/") and ".." not in PurePosixPath(uri).parts
                and "\\" not in uri and ":" not in uri, f"non-local glTF URI: {uri}")
        paths.add((PurePosixPath(name).parent / uri).as_posix())
    for spot in many(asset["placements"]):
        fields(spot, ["at_m"], ["height_m", "scale", "yaw_deg", "part"])
        vector(spot["at_m"], 3)
        require(not ("height_m" in spot and "scale" in spot), "use height_m or scale")
        number(spot.get("height_m", spot.get("scale", 1)), positive=True)
        number(spot.get("yaw_deg", 0))
        if "part" in spot:
            label(spot["part"])
    if "avoid" in asset:
        names = many(asset["avoid"])
        for name in names:
            label(name)
        require(len(names) == len(set(names)), "duplicate avoidance target")
    for match in asset.get("replace", []):
        fields(match, ["object", "materials", "faces"], ["bounds_m"])
        label(match["object"])
        for name in many(match["materials"]):
            label(name)
        require(type(match["faces"]) is int and match["faces"] > 0, "set expected proxy face count")
        if "bounds_m" in match:
            vector(match["bounds_m"], 6)
            b = match["bounds_m"]
            require(all(b[i] < b[i + 3] for i in range(3)), "inverted bounds")
    ratios = asset.get("simplify", {})
    require(isinstance(ratios, dict), "simplify maps mesh object names to ratios")
    for name, ratio in ratios.items():
        label(name)
        number(ratio, positive=True)
        require(ratio < 1, "decimation ratios must be below 1")
    masks = asset.get("opacity", {})
    require(isinstance(masks, dict), "opacity maps material names to files")
    for material, image in masks.items():
        label(material)
        paths.add(image)
    return paths


def pbr_files(asset):
    maps = asset["maps"]
    fields(maps, ["base_color", "roughness", "normal_gl"], ["metallic", "height"])
    for role in ("roughness", "metallic", "height"):
        if role in maps:
            require(not re.search(r"(?:^|[._ -])(?:arm|orm|rma|mra|metallicroughness)(?:$|[._ -])",
                                  PurePosixPath(maps[role]).name, re.I),
                    f"use an unpacked channel for {role}")
    require(not re.search(r"(?:nor|normal)[_ .-]?(?:dx|directx)|directx", maps["normal_gl"], re.I),
            "normal_gl names a DirectX normal, convert its green channel before use")
    require(len(set(maps.values())) == len(maps), "use separate, unpacked PBR maps")
    if "height" in maps:
        number(asset.get("bump_m"), positive=True)
    else:
        require("bump_m" not in asset, "bump_m requires a height map")
    vector(asset["tile_m"], 2, positive=True)
    for t in many(asset["targets"]):
        fields(t, ["objects", "materials", "mapping"],
               ["uv_layer", "rotate_deg", "offset_uv", "tint", "normal_strength", "blend_below_m"])
        for key in ("objects", "materials"):
            for name in many(t[key]):
                label(name)
            require(len(set(t[key])) == len(t[key]), f"duplicate {key}")
        require(t["mapping"] in ("box_m", "uv"), "use box_m or uv")
        if t["mapping"] == "uv":
            label(t.get("uv_layer"))
            require("rotate_deg" not in t and "offset_uv" not in t, "uv uses existing coordinates")
        else:
            require("uv_layer" not in t, "box_m creates a new layer")
            number(t.get("rotate_deg", 0))
            vector(t.get("offset_uv", [0, 0]), 2)
        if "blend_below_m" in t:
            band = t["blend_below_m"]
            vector(band, 2)
            require(len(t["materials"]) == 1 and band[0] < band[1],
                    "height blend expects a single base material and increasing metres")
        vector(t.get("tint", [1, 1, 1]), 3, minimum=0)
        number(t.get("normal_strength", 1), minimum=0)
    return set(maps.values())


def validate(base, recipe):
    require(base.is_file() and base.suffix.lower() == ".blend", "missing .blend baseline")
    doc = json.loads(recipe.read_text(encoding="utf-8-sig"))
    fields(doc, ["schema", "base_sha256", "assets"], ["limits"])
    require(type(doc["schema"]) is int and doc["schema"] == 1, "expected schema 1")
    require(digest(base) == doc["base_sha256"], "base SHA-256 mismatch")
    limits = doc.get("limits", {})
    fields(limits, [], ["unique_triangles", "placed_triangles", "packed_image_bytes", "materials"])
    for key, value in limits.items():
        require(type(value) is int and value >= 0, f"bad budget: {key}")
    seen, files = set(), {}
    root = recipe.resolve().parent
    for asset in many(doc["assets"]):
        kind = asset["kind"]
        common = ["id", "kind", "source", "author", "license", "license_ref", "allow_pack", "sha256"]
        require(kind in ("scan", "model", "pbr"), "use scan, model or pbr")
        optional = ["rights_note"]
        if kind == "pbr":
            fields(asset, common + ["maps", "tile_m", "targets"], optional + ["bump_m"])
        else:
            fields(asset, common + ["file", "placements"] +
                   (["scan_evidence"] if kind == "scan" else []), optional + ["opacity", "replace", "simplify", "avoid"])
        key = asset["id"]
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,36}", key) and key not in seen, f"bad or duplicate id: {key}")
        seen.add(key)
        for k in ("author", "source", "license", "license_ref"):
            label(asset[k])
        require(asset["allow_pack"] is True, f"packaging rights not confirmed: {key}")
        if asset["license"] != "CC0-1.0":
            label(asset.get("rights_note"))
        if kind == "scan":
            evidence = asset["scan_evidence"]
            fields(evidence, ["scope", "ref", "note"])
            require(evidence["scope"] in ("asset", "collection", "third_party"), "invalid scan evidence")
            for k in ("ref", "note"):
                label(evidence[k])
        needs = pbr_files(asset) if kind == "pbr" else model_files(asset, root)
        hashes = asset["sha256"]
        require(isinstance(hashes, dict) and set(hashes) == needs,
                f"hash list must match all input files and sidecars: {key}, expected {sorted(needs)}")
        for name, expected in hashes.items():
            file = local_file(root, name)
            if name != asset.get("file") and file.suffix.lower() != ".bin":
                require(file.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".exr", ".tif", ".tiff"),
                        f"unsupported image: {name}")
            require(digest(file) == expected, f"SHA-256 mismatch: {name}")
            files[name] = file
    return doc, files


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("python hybrid_manifest.py base.blend recipe.json")
    recipe, files = validate(*[Path(a).resolve(strict=True) for a in sys.argv[1:]])
    print(f"OK: {len(recipe['assets'])} assets, {len(files)} pinned files. Check rights separately.")
