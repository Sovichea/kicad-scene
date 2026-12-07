"""Offline compiler for the static, progressively retrieved scene library.

Native text is the preservation layer. Structured geometry is a versioned
projection, not a native writer or electrical approval. No KiCad installation
or third-party Python packages are needed to run the compiler.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path, PurePosixPath

from .version import TOOL_VERSION

SCHEMA = "kicad-scene-library/1"
OBJECT = "kicad-scene-library-object/1"
INDEX = "kicad-scene-library-index/1"
COMPILER = TOOL_VERSION
TOKEN = re.compile(r'\s+|[()]|"(?:\\.|[^"\\])*"|[^\s()"]+', re.S)
UNIT = re.compile(r"_(\d+)_(\d+)$")
ESCAPES = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}


class CatalogError(ValueError):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def parse(text):
    """Decode one native tree and record exact spans of root children.

    Unlike rendering-oriented parsers, preserve unknown escape sequences in
    decoded atoms; the unmodified native text is always retained separately.
    """
    stack, spans, root = [], [], None
    end = 1 if text.startswith("\ufeff") else 0
    for match in TOKEN.finditer(text, end):
        if match.start() != end:
            raise CatalogError(f"invalid token at character {end}")
        end = match.end()
        token = match.group()
        if token.isspace():
            continue
        if root is not None:
            raise CatalogError("trailing expression")
        if token == "(":
            stack.append(([], match.start()))
        elif token == ")":
            if not stack:
                raise CatalogError("unexpected closing parenthesis")
            node, start = stack.pop()
            if stack:
                stack[-1][0].append(node)
                if len(stack) == 1:
                    spans.append((node, start, end))
            else:
                root = node
        else:
            if not stack:
                raise CatalogError("atom outside root expression")
            if token.startswith('"'):
                token = re.sub(r"\\(.)", lambda m: ESCAPES.get(m[1], m[0]), token[1:-1], flags=re.S)
            stack[-1][0].append(token)
    if end != len(text) or stack or root is None:
        raise CatalogError("incomplete expression")
    return root, spans


def tag(node):
    return node[0] if isinstance(node, list) and node else None


def children(node, key):
    return [x for x in node[1:] if tag(x) == key]


def child(node, key):
    return next(iter(children(node, key)), [])


def val(node, key, default=""):
    c = child(node, key)
    return c[1] if len(c) > 1 else default


def flag(node, key):
    c = child(node, key)
    if c:
        return len(c) == 1 or c[1] not in ("no", "false", "0")
    # Older native files encode boolean flags as bare atoms (e.g. pin hide).
    return any(isinstance(x, str) and x == key for x in node[1:])


def numeric(values):
    out = [float(x) for x in values]
    if not all(math.isfinite(x) for x in out):
        raise CatalogError("nonfinite geometry")
    return out


def pose(node):
    raw = child(node, "at")[1:]
    # Native footprint poses may include an unlocked marker after coordinates.
    if raw and raw[-1] == "unlocked":
        raw = raw[:-1]
    a = numeric(raw)
    if not a:
        return [0.0, 0.0, 0.0]
    if len(a) not in (2, 3):
        raise CatalogError("invalid at coordinates")
    return a + ([0.0] if len(a) == 2 else [])


def key(name):
    # ASCII, case-insensitive filesystem safe, bounded length; hash prevents
    # collisions for different Unicode, punctuation, case and reserved names.
    slug = re.sub(r"[^A-Za-z0-9_.+-]+", "_", name).strip(". ")[:48] or "item"
    return f"x-{slug}--{sha(name.encode('utf-8'))[:16]}"


def item_path(kind, library, name):
    return f"{kind}/{key(library)}/items/{key(name)}.json"


def properties(node):
    return {x[1]: x for x in children(node, "property") if len(x) >= 3}


def field(props, name, default=""):
    return props[name][2] if name in props else default


def pin_record(p):
    if len(p) < 3:
        raise CatalogError("missing pin type/style")
    return {"number": val(p, "number"), "name": val(p, "name"),
            "electrical_type": p[1], "style": p[2], "at": pose(p),
            "length_mm": numeric([val(p, "length", "0")])[0],
            "hidden": flag(p, "hide"), "alternates": children(p, "alternate"),
            "attributes": [x for x in p[3:] if isinstance(x, list) and tag(x) not in {"at", "length", "hide", "alternate"}]}


def symbol_geometry(base):
    groups = []
    # Common root-level geometry is possible, retain it as unit/style 0.
    def group(node, unit, style, name):
        pins = [pin_record(p) for p in children(node, "pin")]
        graphics = [x for x in node[2:] if tag(x) in
                    {"arc", "circle", "curve", "polyline", "rectangle", "text", "text_box", "line", "polygon", "bezier"}]
        return {"name": name, "unit": unit, "style": style,
                "unit_name": val(node, "unit_name"), "pins": pins, "graphics": graphics}
    common = group(base, 0, 0, base[1])
    if common["pins"] or common["graphics"]:
        groups.append(common)
    for sub in children(base, "symbol"):
        match = UNIT.search(sub[1]) if len(sub) > 1 else None
        if not match:
            raise CatalogError("unrecognized symbol unit identifier")
        groups.append(group(sub, int(match[1]), int(match[2]), sub[1]))
    return groups


def discover(root, kind):
    """Official packed/unpacked symbols and .pretty footprints, shallow only."""
    if not root.is_dir():
        raise CatalogError(f"missing {kind} directory: {root}")
    result = {}
    for p in sorted(root.iterdir(), key=lambda x: x.name):
        files = None
        if kind == "symbols":
            if p.is_file() and p.suffix == ".kicad_sym":
                files = [p]
            elif p.is_dir() and p.suffix == ".kicad_symdir":
                files = sorted(p.glob("*.kicad_sym"))
        elif p.is_dir() and p.suffix == ".pretty":
            files = sorted(p.glob("*.kicad_mod"))
        if files is None:
            continue
        if p.stem in result:
            raise CatalogError(f"duplicate library {p.stem}")
        if not files:
            raise CatalogError(f"empty library {p.name}")
        for file in files:
            if not file.resolve().is_relative_to(root.resolve()):
                raise CatalogError(f"source escapes library root: {file.name}")
        result[p.stem] = files
    if not result:
        raise CatalogError(f"no {kind} libraries found")
    return result


def native_source(path, root):
    data = path.read_bytes()
    return data.decode("utf-8"), {"path": path.relative_to(root).as_posix(),
                                  "sha256": sha(data), "bytes": len(data)}


def symbol_records(library, files, root, sources):
    definitions = {}
    for file in files:
        text, source = native_source(file, root)
        sources.append({"kind": "symbols", **source})
        tree, spans = parse(text)
        if tag(tree) != "kicad_symbol_lib":
            raise CatalogError(f"not a symbol library: {source['path']}")
        header = [text[a:b] for node, a, b in spans if tag(node) != "symbol"]
        entries = [(node, a, b) for node, a, b in spans if tag(node) == "symbol"]
        if not entries:
            raise CatalogError(f"no symbols: {source['path']}")
        for node, a, b in entries:
            if len(node) < 2 or not isinstance(node[1], str) or not node[1]:
                raise CatalogError("missing symbol name")
            name = node[1]
            if name in definitions:
                raise CatalogError(f"duplicate symbol {library}:{name}")
            definitions[name] = (node, text[a:b], header, source)
    memo = {}

    def resolve(name, chain=()):
        if name in memo:
            return memo[name]
        if name in chain:
            raise CatalogError("symbol inheritance cycle: " + " -> ".join((*chain, name)))
        if name not in definitions:
            raise CatalogError(f"missing base symbol {library}:{name}")
        node = definitions[name][0]
        parent = val(node, "extends")
        if parent and parent not in definitions and parent.startswith(library + ":"):
            parent = parent[len(library) + 1:]
        if parent:
            base, props, attrs = resolve(parent, (*chain, name))
            if any(tag(x) in {"symbol", "pin", "arc", "circle", "curve", "polyline", "rectangle", "text", "text_box", "line", "polygon", "bezier"} for x in node[2:]):
                raise CatalogError(f"derived geometry override is unsupported: {library}:{name}")
            props, attrs = dict(props), list(attrs)
        else:
            base, props, attrs = node, {}, []
        props.update(properties(node))
        # Preserve parent metadata and explicit child override, including empty fields.
        own_attrs = [x for x in node[2:] if isinstance(x, list) and tag(x) not in
                     {"property", "symbol", "extends", "pin", "arc", "circle", "curve", "polyline", "rectangle", "text", "text_box", "line", "polygon", "bezier"}]
        own_tags = {tag(x) for x in own_attrs}
        attrs = [x for x in attrs if tag(x) not in own_tags] + own_attrs
        memo[name] = base, props, attrs
        return memo[name]

    for name in sorted(definitions):
        node, raw, header, source = definitions[name]
        base, props, attrs = resolve(name)
        groups = symbol_geometry(base)
        numbers = sorted({p["number"] for g in groups for p in g["pins"] if p["number"]})
        parent = val(node, "extends")
        if parent and parent not in definitions and parent.startswith(library + ":"):
            parent = parent[len(library) + 1:]
        meta = {"description": field(props, "Description", field(props, "ki_description")),
                "keywords": field(props, "ki_keywords"), "reference": field(props, "Reference"),
                "value": field(props, "Value"), "datasheet": field(props, "Datasheet"),
                "footprint": field(props, "Footprint"),
                "footprint_filters": field(props, "ki_fp_filters").split(),
                "pin_count": len(numbers), "unit_count": max([g["unit"] for g in groups] + [1]),
                "body_styles": sorted({g["style"] for g in groups if g["style"]}) or [1]}
        if parent:
            meta["extends"] = f"{library}:{parent}"
            meta["base_scene"] = item_path("symbols", library, parent)
        yield {"schema": OBJECT, "kind": "symbol", "id": f"{library}:{name}",
               "library": library, "name": name, "metadata": meta,
               "coordinates": {"units": "mm", "space": "native symbol local, y up"},
               "geometry": {"groups": groups, "properties": list(props.values()),
                            "attributes": attrs, "pin_numbers": numbers},
               "native": {"text": raw, "header": header, "sha256": sha(raw.encode("utf-8")), "source": source}}


def pad_record(p):
    if len(p) < 4:
        raise CatalogError("malformed pad")
    drill = child(p, "drill")
    size = numeric(child(p, "size")[1:])
    if len(size) != 2 or min(size) <= 0:
        raise CatalogError("invalid pad size")
    return {"number": p[1], "type": p[2], "shape": p[3], "at": pose(p),
            "size_mm": size, "layers": child(p, "layers")[1:],
            "drill": drill[1:] if drill else [],
            "geometry_options": [x for x in p[4:] if isinstance(x, list) and tag(x) not in {"at", "size", "layers", "drill"}]}


def footprint_records(library, files, root, sources):
    for file in files:
        text, source = native_source(file, root)
        sources.append({"kind": "footprints", **source})
        node, _ = parse(text)
        if tag(node) not in ("footprint", "module") or len(node) < 2:
            raise CatalogError(f"not a footprint: {source['path']}")
        name = file.stem
        pads = [pad_record(p) for p in children(node, "pad")]
        electrical = sorted({p["number"] for p in pads if p["number"] and p["type"] != "np_thru_hole" and
                             any(l == "*.Cu" or l.endswith(".Cu") for l in p["layers"])})
        meta = {"description": val(node, "descr"), "keywords": val(node, "tags"),
                "pad_count": len(pads), "electrical_pad_count": len(electrical),
                "mounting": sorted({p["type"] for p in pads}), "model_count": len(children(node, "model"))}
        yield {"schema": OBJECT, "kind": "footprint", "id": f"{library}:{name}",
               "library": library, "name": name, "metadata": meta,
               "coordinates": {"units": "mm", "space": "native footprint local, y down"},
               "geometry": {"native_name": node[1], "pads": pads, "pad_numbers": electrical,
                            "graphics": [x for x in node[2:] if isinstance(x, list) and (str(tag(x)).startswith("fp_") or tag(x) in {"zone", "dimension", "image"})],
                            "properties": children(node, "property"), "models": children(node, "model"),
                            "attributes": [x for x in node[2:] if isinstance(x, list) and not str(tag(x)).startswith("fp_") and tag(x) not in {"pad", "zone", "dimension", "image", "property", "model"}]},
               "native": {"text": text, "sha256": source["sha256"], "source": source}}


def write(root, rel, value):
    data = encoded(value)
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)
    return {"path": rel, "sha256": sha(data), "bytes": len(data)}


def build(symbols, footprints, output, source_version="unspecified", symbol_libraries=(), footprint_libraries=(), progress=None):
    symbols, footprints, output = (Path(p).resolve() for p in (symbols, footprints, output))
    if output.exists():
        raise CatalogError("output already exists; choose a new directory")
    if any(output.is_relative_to(p) or p.is_relative_to(output) for p in (symbols, footprints)):
        raise CatalogError("output must be separate from source roots")
    output.parent.mkdir(parents=True, exist_ok=True)
    sources, errors, counts, top = [], [], {}, {}
    footprint_paths = {}
    catalog = output / "api/v1"
    catalog.mkdir(parents=True)
    report = {"schema": SCHEMA, "status": "incomplete", "counts": counts, "errors": errors}
    try:
        for kind, root, selected, loader in (("footprints", footprints, footprint_libraries, footprint_records),
                                               ("symbols", symbols, symbol_libraries, symbol_records)):
            libs = discover(root, kind)
            if selected:
                missing = set(selected) - set(libs)
                if missing:
                    raise CatalogError(f"unknown {kind} libraries: {', '.join(sorted(missing))}")
                libs = {k: v for k, v in libs.items() if k in selected}
            entries, total = [], 0
            for library, files in libs.items():
                if progress:
                    progress(f"{kind}: {library} ({len(files)} source files)")
                records = []
                try:
                    for obj in loader(library, files, root, sources):
                        rel = item_path(kind, library, obj["name"])
                        if kind == "footprints":
                            footprint_paths[obj["id"]] = rel
                        else:
                            declared = obj["metadata"]["footprint"]
                            obj["metadata"]["footprint_status"] = (
                                "in_catalog" if declared in footprint_paths else
                                "not_in_catalog" if declared else "not_declared")
                            if declared in footprint_paths:
                                obj["metadata"]["footprint_scene"] = footprint_paths[declared]
                        desc = write(catalog, rel, obj)
                        records.append({"id": obj["id"], "name": obj["name"], **obj["metadata"], **desc})
                    idx = {"schema": INDEX, "kind": kind, "library": library, "count": len(records), "items": records}
                    desc = write(catalog, f"{kind}/{key(library)}/index.json", idx)
                    entries.append({"id": library, "label": library.replace("_", " "), "count": len(records), **desc})
                    total += len(records)
                except (OSError, ValueError, TypeError, IndexError, KeyError, RecursionError) as exc:
                    errors.append({"kind": kind, "library": library, "error": str(exc)})
            counts[kind] = {"libraries": len(entries), "objects": total}
            top[kind] = write(catalog, f"{kind}/index.json", {"schema": INDEX, "kind": kind, "count": total, "libraries": entries})
        if errors:
            raise CatalogError("one or more libraries failed; manifest withheld")
        source_list = sorted(sources, key=lambda x: (x["kind"], x["path"]))
        source_desc = write(catalog, "sources.json", {"schema": SCHEMA, "files": source_list})
        manifest = {"schema": SCHEMA, "compiler_version": COMPILER, "source_version": source_version,
                    "scope": "filtered" if symbol_libraries or footprint_libraries else "all_discovered_libraries",
                    "path_base": "relative to manifest directory", "counts": counts,
                    "indexes": top, "sources": source_desc}
        manifest["catalog_id"] = catalog_identity(manifest)
        # Verify the complete graph before exposing a manifest.
        verify_manifest(catalog, manifest)
        write(catalog, "manifest.json", manifest)
        report["status"] = "complete"
        report["catalog_id"] = manifest["catalog_id"]
    except (OSError, ValueError, TypeError, IndexError, KeyError, RecursionError) as exc:
        errors.append({"error": str(exc)})
    report["source_files"] = len(sources)
    report["generated_bytes"] = sum(p.stat().st_size for p in catalog.rglob("*.json"))
    write(output, "build-report.json", report)
    return report


def catalog_identity(manifest):
    return sha(encoded({k: v for k, v in manifest.items() if k != "catalog_id"}))


def verify_manifest(root, manifest):
    if manifest.get("schema") != SCHEMA:
        raise CatalogError("unknown catalog schema")
    seen = set()
    def read(desc):
        rel = desc["path"]
        pure = PurePosixPath(rel)
        if pure.is_absolute() or ".." in pure.parts or "\\" in rel or not pure.parts or ":" in rel:
            raise CatalogError("unsafe catalog path")
        path = root / rel
        if not path.resolve().is_relative_to(root.resolve()) or rel in seen:
            raise CatalogError("duplicate or escaping catalog path")
        seen.add(rel)
        data = path.read_bytes()
        if len(data) != desc["bytes"] or sha(data) != desc["sha256"]:
            raise CatalogError(f"hash/size mismatch: {rel}")
        return json.loads(data)
    source_data = read(manifest["sources"])
    source_files = source_data["files"]
    source_map = {(f["kind"], f["path"]): f for f in source_files}
    if source_data["schema"] != SCHEMA or len(source_map) != len(source_files):
        raise CatalogError("invalid source inventory")
    if manifest["catalog_id"] != catalog_identity(manifest):
        raise CatalogError("catalog identity mismatch")
    totals, footprint_paths = {}, {}
    for kind in ("footprints", "symbols"):
        top = read(manifest["indexes"][kind])
        if top["schema"] != INDEX or top["kind"] != kind:
            raise CatalogError("wrong top index schema/kind")
        ids, total = set(), 0
        for lib in top["libraries"]:
            idx = read(lib)
            if idx["schema"] != INDEX or idx["kind"] != kind or idx["library"] != lib["id"] or idx["count"] != len(idx["items"]) or lib["count"] != idx["count"]:
                raise CatalogError("library index mismatch")
            local_paths = {i["path"] for i in idx["items"]}
            for rec in idx["items"]:
                obj = read(rec)
                if obj["schema"] != OBJECT or obj["kind"] + "s" != kind or obj["library"] != lib["id"] or obj["id"] != rec["id"] or obj["name"] != rec["name"] or obj["id"] in ids:
                    raise CatalogError("object identity mismatch")
                if rec["path"] != item_path(kind, obj["library"], obj["name"]):
                    raise CatalogError("object path mismatch")
                if any(rec.get(k) != v for k, v in obj["metadata"].items()):
                    raise CatalogError("object metadata mismatch")
                if sha(obj["native"]["text"].encode("utf-8")) != obj["native"]["sha256"]:
                    raise CatalogError("native text hash mismatch")
                native_source = obj["native"]["source"]
                if source_map.get((kind, native_source["path"])) != {"kind": kind, **native_source}:
                    raise CatalogError("source inventory mismatch")
                if kind == "footprints":
                    if obj["native"]["sha256"] != native_source["sha256"]:
                        raise CatalogError("footprint source hash mismatch")
                    footprint_paths[obj["id"]] = rec["path"]
                else:
                    declared = rec["footprint"]
                    expected = footprint_paths.get(declared)
                    status = "in_catalog" if expected else "not_in_catalog" if declared else "not_declared"
                    if rec.get("footprint_scene") != expected or rec.get("footprint_status") != status:
                        raise CatalogError("declared footprint link mismatch")
                if "base_scene" in rec and rec["base_scene"] not in local_paths:
                    raise CatalogError("missing base scene")
                ids.add(obj["id"])
            total += len(idx["items"])
        if top["count"] != total or manifest["counts"][kind] != {"libraries": len(top["libraries"]), "objects": total}:
            raise CatalogError("catalog count mismatch")
        totals[kind] = total
    return {"status": "verified", "objects": totals, "verified_files": len(seen)}


def verify(output):
    root = Path(output).resolve() / "api/v1"
    return verify_manifest(root, json.loads((root / "manifest.json").read_bytes()))


def add_parser(sub):
    parser = sub.add_parser("library", help="compile and verify a local static library catalog")
    commands = parser.add_subparsers(dest="library_command", required=True)
    b = commands.add_parser("build", help="convert installed symbol and footprint libraries")
    b.add_argument("--symbols", required=True, type=Path)
    b.add_argument("--footprints", required=True, type=Path)
    b.add_argument("--output", required=True, type=Path)
    b.add_argument("--source-version", default="unspecified")
    b.add_argument("--symbol-library", action="append", default=[])
    b.add_argument("--footprint-library", action="append", default=[])
    b.set_defaults(func=command)
    v = commands.add_parser("verify", help="validate a generated static catalog")
    v.add_argument("output", type=Path)
    v.set_defaults(func=command)
    p = commands.add_parser("package", help="build a deterministic compressed catalog package")
    p.add_argument("catalog", type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--quality", type=int, default=6)
    p.add_argument("--lgwin", type=int, default=22)
    p.add_argument("--shard-bytes", type=int, default=0)
    p.add_argument("--shard-min-bytes", type=int, default=0)
    p.add_argument("--source-revision", default="")
    p.set_defaults(func=command)
    pv = commands.add_parser("package-verify", help="verify a compressed catalog package")
    pv.add_argument("package", type=Path)
    pv.add_argument("--original", type=Path)
    pv.set_defaults(func=command)
    return parser


def command(args):
    try:
        if args.library_command == "build":
            result = build(args.symbols, args.footprints, args.output, args.source_version,
                           args.symbol_library, args.footprint_library,
                           progress=lambda s: print(s, file=sys.stderr, flush=True))
        elif args.library_command == "verify":
            result = verify(args.output)
        else:
            from . import catalog_package
            if args.library_command == "package":
                result = catalog_package.build_package(args.catalog, args.output, args.quality, args.lgwin, args.shard_bytes, args.shard_min_bytes, args.source_revision)
            else:
                result = catalog_package.verify_package(args.package, args.original)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] in ("complete", "verified") else 2
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"library: {exc}", file=sys.stderr)
        return 2


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m kicad_scene.library")
    add_parser(parser.add_subparsers(required=True))
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
