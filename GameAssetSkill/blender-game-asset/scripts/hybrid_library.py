"""Prepare a local project recipe from a vetted catalog, without copying old scene bindings."""
import argparse
import copy
import json
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hybrid_manifest import digest, fields, label, local_file, many, require, validate

BINDINGS = {"targets", "placements", "avoid", "replace", "simplify"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_new(path, data):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")


def catalog(base, recipe, out):
    """Create a small portable index beside a checked recipe. Do not copy any old transforms."""
    require(out.parent == recipe.parent and out.suffix == ".json", "put the new catalog beside the source recipe")
    doc, files = validate(base, recipe)
    rows = []
    for asset in doc["assets"]:
        parts = sorted({p["part"] for p in asset.get("placements", []) if p.get("part")})
        source = {k: v for k, v in asset.items() if k not in BINDINGS}
        if asset["license"] != "CC0-1.0":
            source.pop("rights_note", None)
            source["allow_pack"] = False
        rows.append(dict(source=source, used_parts=parts,
                         bytes=sum(files[p].stat().st_size for p in source["sha256"])))
    write_new(out, dict(catalog=1, entries=rows))
    print(f"{len(rows)} catalog entries. Keep the referenced relative file paths.")


def load_index(path):
    raw = read(path)
    fields(raw, ["catalog", "entries"])
    require(raw["catalog"] == 1, "unknown catalog schema")
    index = {}
    for row in many(raw["entries"]):
        fields(row, ["source", "used_parts", "bytes"])
        asset = row["source"]
        key = asset["id"]
        label(key)
        require(key not in index and not BINDINGS.intersection(asset), f"duplicate ID or scene binding: {key}")
        index[key] = row
    return index


def prepare(index_path, base, plan, out):
    """Pin only the requested materials/models to a new folder. Verify the copied package too."""
    require(not out.exists(), "choose a new project folder")
    require(base.is_file() and base.suffix.lower() == ".blend", "missing .blend base")
    index = load_index(index_path)
    choice = read(plan)
    fields(choice, ["assets"], ["limits"])
    result = dict(schema=1, base_sha256=digest(base), assets=[])
    if "limits" in choice:
        result["limits"] = choice["limits"]
    inputs = {}
    chosen = set()
    for use in many(choice["assets"]):
        key = use["id"]
        require(key in index and key not in chosen, f"missing or repeated asset: {key}")
        chosen.add(key)
        asset = copy.deepcopy(index[key]["source"])
        required = ["id"]
        if asset["license"] != "CC0-1.0":
            required += ["rights_note", "allow_pack"]
        if asset["kind"] == "pbr":
            fields(use, required + ["targets"], ["tile_m", "bump_m"])
        else:
            fields(use, required + ["placements"], ["avoid", "replace", "simplify"])
        asset.update(use)
        require(asset.get("allow_pack") is True, f"packaging rights not confirmed: {key}")
        if asset["license"] != "CC0-1.0":
            label(asset["rights_note"])
        result["assets"].append(asset)
        for name, expected in asset["sha256"].items():
            source = local_file(index_path.parent, name)
            require(name.casefold() != "recipe.json" and digest(source) == expected, f"invalid catalog file: {name}")
            inputs[name] = source
    out.mkdir(parents=True, exist_ok=False)
    for name, source in inputs.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with source.open("rb") as src, target.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    recipe = out / "recipe.json"
    write_new(recipe, result)
    validate(base, recipe)
    print(f"VERIFIED {len(chosen)} entries, {len(inputs)} files, {recipe}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="task", required=True)
    for task, names in (("index", ["base", "recipe", "catalog"]), ("list", ["catalog"]),
                        ("prepare", ["catalog", "base", "plan", "out"])):
        cmd = commands.add_parser(task)
        for name in names:
            cmd.add_argument(name, type=lambda s: Path(s).resolve())
    args = parser.parse_args()
    if args.task == "index":
        catalog(args.base, args.recipe, args.catalog)
    elif args.task == "list":
        for key, row in load_index(args.catalog).items():
            item = row["source"]
            kind = item.get("scan_evidence", {}).get("scope", item["kind"])
            print(key, kind, item["license"], f"{row['bytes'] / 1048576:.1f} MiB", *row["used_parts"])
    else:
        prepare(args.catalog, args.base, args.plan, args.out)


if __name__ == "__main__":
    main()
