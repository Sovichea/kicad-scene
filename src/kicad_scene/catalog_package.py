"""Deterministic compressed distribution packaging for library-v1 catalogs.

The package is a transport layer only. Object records remain the stabilized
``kicad-scene-library-object/1`` records produced by the compiler.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import brotli

PACKAGE_SCHEMA = "kicad-scene-library-package/1"
LIBRARY_SCHEMA = "kicad-scene-library-package-library/1"
INDEX_SCHEMA = "kicad-scene-library-package-index/1"
SEARCH_SCHEMA = "kicad-scene-library-package-search/1"
SOURCE_SCHEMA = "kicad-scene-library/1"
DEFAULT_QUALITY = 6
DEFAULT_LGWIN = 22
MAX_UNCOMPRESSED = 128 * 1024 * 1024


class PackageError(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def canonical_file(value) -> bytes:
    return canonical(value) + b"\n"


def compress(data: bytes, quality: int = DEFAULT_QUALITY, lgwin: int = DEFAULT_LGWIN) -> bytes:
    return brotli.compress(data, mode=brotli.MODE_GENERIC, quality=quality, lgwin=lgwin)


def decompress(data: bytes, limit: int = MAX_UNCOMPRESSED) -> bytes:
    if not isinstance(data, (bytes, bytearray)):
        raise PackageError("compressed payload must be bytes")
    if len(data) > limit:
        raise PackageError("compressed payload exceeds size limit")
    out = brotli.decompress(bytes(data))
    if len(out) > limit:
        raise PackageError("decompressed payload exceeds size limit")
    return out


def descriptor(path: str, compressed: bytes, uncompressed: bytes, **extra) -> dict:
    payload = {
        "path": path,
        "compressed_bytes": len(compressed),
        "uncompressed_bytes": len(uncompressed),
        "compressed_sha256": sha256(compressed),
        "uncompressed_sha256": sha256(uncompressed),
    }
    payload.update(extra)
    return payload


def source_root(path: Path) -> Path:
    path = path.resolve()
    return path / "api/v1" if (path / "api/v1").is_dir() else path


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _object_payload(object_path: Path) -> tuple[dict, bytes]:
    raw = object_path.read_bytes()
    obj = json.loads(raw)
    expected = canonical_file(obj)
    if raw.replace(b"\r\n", b"\n") != expected:
        raise PackageError(f"object is not canonical: {object_path}")
    return obj, expected


def _make_search_record(kind: str, record: dict, library: str, locator: str) -> list:
    pin_count = record.get("electrical_pad_count") if kind == "footprints" else record.get("pin_count", 0)
    return [
        record["id"],
        "footprint" if kind == "footprints" else "symbol",
        record.get("description", ""),
        record.get("keywords", ""),
        int(pin_count or 0),
        record.get("footprint", ""),
        library,
        locator,
        record.get("name", record["id"].split(":", 1)[-1]),
    ]


def _shard_objects(items: list[tuple[dict, bytes, str]], shard_bytes: int) -> list[list[tuple[dict, bytes, str]]]:
    shards = []
    current = []
    size = 0
    for entry in items:
        entry_size = len(entry[1])
        if current and size + entry_size > shard_bytes:
            shards.append(current)
            current = []
            size = 0
        current.append(entry)
        size += entry_size
        if entry_size > shard_bytes:
            shards.append(current)
            current = []
            size = 0
    if current:
        shards.append(current)
    return shards


def build_package(catalog_dir, output_dir, quality: int = DEFAULT_QUALITY, lgwin: int = DEFAULT_LGWIN, shard_bytes: int = 0, shard_min_bytes: int = 0, source_revision: str = "") -> dict:
    if not 0 <= quality <= 11:
        raise PackageError("Brotli quality must be between 0 and 11")
    if not 10 <= lgwin <= 24:
        raise PackageError("Brotli lgwin must be between 10 and 24")
    if shard_bytes < 0 or shard_min_bytes < 0:
        raise PackageError("shard sizes must not be negative")
    source = source_root(Path(catalog_dir))
    output = Path(output_dir).resolve()
    if output.exists():
        raise PackageError("package output already exists; choose a new directory")
    manifest = load_json(source / "manifest.json")
    if manifest.get("schema") != SOURCE_SCHEMA:
        raise PackageError(f"unsupported source catalog schema {manifest.get('schema')!r}")
    output.mkdir(parents=True)
    (output / "symbols").mkdir()
    (output / "footprints").mkdir()

    search_records = []
    library_sets = {}
    object_total = 0
    for kind in ("symbols", "footprints"):
        category = load_json(source / manifest["indexes"][kind]["path"])
        libraries = []
        for library in category["libraries"]:
            index = load_json(source / library["path"])
            entries = []
            for record in index["items"]:
                obj, raw = _object_payload(source / record["path"])
                if obj.get("id") != record["id"] or obj.get("library") != library["id"]:
                    raise PackageError(f"object identity mismatch: {record['id']}")
                entries.append((obj, raw, record["id"]))
            entries.sort(key=lambda item: item[2])
            object_total += len(entries)
            total_uncompressed = sum(len(raw) for _, raw, _ in entries)
            use_shards = bool(shard_bytes and total_uncompressed > max(shard_bytes, shard_min_bytes))
            library_descriptor = {
                "name": library["id"],
                "kind": "footprints" if kind == "footprints" else "symbols",
                "object_count": len(entries),
                "uncompressed_object_bytes": total_uncompressed,
                "objects": {},
            }
            if use_shards:
                shards = _shard_objects(entries, shard_bytes)
                shard_descriptors = []
                for number, shard in enumerate(shards):
                    path = f"{kind}/{library['id']}/{number:03d}.json.br"
                    payload = canonical_file({
                        "schema": LIBRARY_SCHEMA,
                        "kind": "footprints" if kind == "footprints" else "symbols",
                        "library": library["id"],
                        "objects": [obj for obj, _, _ in shard],
                    })
                    packed = compress(payload, quality, lgwin)
                    target = output / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(packed)
                    shard_descriptors.append(descriptor(path, packed, payload, object_count=len(shard), index=number))
                    for obj, _, _ in shard:
                        library_descriptor["objects"][obj["id"]] = path
                library_descriptor["shards"] = shard_descriptors
                library_descriptor["path"] = f"{kind}/{library['id']}/"
                library_descriptor["compressed_bytes"] = sum(item["compressed_bytes"] for item in shard_descriptors)
                library_descriptor["uncompressed_bytes"] = sum(item["uncompressed_bytes"] for item in shard_descriptors)
            else:
                path = f"{kind}/{library['id']}.json.br"
                payload = canonical_file({
                    "schema": LIBRARY_SCHEMA,
                    "kind": "footprints" if kind == "footprints" else "symbols",
                    "library": library["id"],
                    "objects": [obj for obj, _, _ in entries],
                })
                packed = compress(payload, quality, lgwin)
                (output / path).write_bytes(packed)
                library_descriptor.update(descriptor(path, packed, payload, object_count=len(entries)))
                for obj, _, _ in entries:
                    library_descriptor["objects"][obj["id"]] = path
            libraries.append(library_descriptor)
            for record in index["items"]:
                locator = library_descriptor["objects"][record["id"]]
                search_records.append(_make_search_record(kind, record, library["id"], locator))
        libraries.sort(key=lambda item: item["name"])
        library_sets[kind] = libraries
        index_payload = canonical_file({
            "schema": INDEX_SCHEMA,
            "kind": kind,
            "catalog_id": manifest["catalog_id"],
            "libraries": libraries,
        })
        index_packed = compress(index_payload, quality, lgwin)
        (output / kind / "index.json.br").write_bytes(index_packed)
        library_sets[kind + "_index"] = descriptor(f"{kind}/index.json.br", index_packed, index_payload)

    search_records.sort(key=lambda row: row[0])
    search_payload = canonical_file({
        "schema": SEARCH_SCHEMA,
        "catalog_id": manifest["catalog_id"],
        "fields": ["id", "kind", "description", "keywords", "pin_count", "footprint", "library", "locator", "name"],
        "records": search_records,
    })
    search_packed = compress(search_payload, quality, lgwin)
    (output / "search.json.br").write_bytes(search_packed)

    sources_path = source / manifest["sources"]["path"]
    sources_bytes = sources_path.read_bytes()
    provenance_packed = compress(sources_bytes, quality, lgwin)
    (output / "provenance.json.br").write_bytes(provenance_packed)

    package_manifest = {
        "schema": PACKAGE_SCHEMA,
        "catalog_id": manifest["catalog_id"],
        "source_version": manifest.get("source_version", "unspecified"),
        "compiler_version": manifest.get("compiler_version", "unspecified"),
        "source_schema": manifest.get("schema"),
        "source_revision": source_revision,
        "counts": {
            "symbols": sum(item["object_count"] for item in library_sets["symbols"]),
            "footprints": sum(item["object_count"] for item in library_sets["footprints"]),
            "symbol_libraries": len(library_sets["symbols"]),
            "footprint_libraries": len(library_sets["footprints"]),
        },
        "compression": {"algorithm": "brotli", "quality": quality, "lgwin": lgwin, "independent_streams": True, "shard_bytes": shard_bytes, "shard_min_bytes": shard_min_bytes},
        "search": descriptor("search.json.br", search_packed, search_payload),
        "provenance": descriptor("provenance.json.br", provenance_packed, sources_bytes),
        "indexes": {
            "symbols": library_sets["symbols_index"],
            "footprints": library_sets["footprints_index"],
        },
        "libraries": {
            "symbols": [{key: value for key, value in item.items() if key != "objects"} for item in library_sets["symbols"]],
            "footprints": [{key: value for key, value in item.items() if key != "objects"} for item in library_sets["footprints"]],
        },
    }
    package_manifest["package_id"] = sha256(canonical(package_manifest))
    (output / "manifest.json").write_text(json.dumps(package_manifest, ensure_ascii=False, sort_keys=True, indent=1) + "\n", encoding="utf-8", newline="\n")
    result = {
        "status": "complete",
        "schema": PACKAGE_SCHEMA,
        "package_id": package_manifest["package_id"],
        "catalog_id": package_manifest["catalog_id"],
        "counts": package_manifest["counts"],
        "compression": package_manifest["compression"],
        "search": package_manifest["search"],
        "generated_bytes": sum(path.stat().st_size for path in output.rglob("*") if path.is_file()),
        "files": sum(1 for path in output.rglob("*") if path.is_file()),
        "objects": object_total,
    }
    return result


def _read_descriptor(root: Path, desc: dict) -> bytes:
    rel = desc.get("path", "")
    if not rel or rel.startswith("/") or ".." in Path(rel).parts or "\\" in rel:
        raise PackageError(f"unsafe package path {rel!r}")
    path = root / rel
    data = path.read_bytes()
    if len(data) != desc["compressed_bytes"] or sha256(data) != desc["compressed_sha256"]:
        raise PackageError(f"compressed descriptor mismatch: {rel}")
    raw = decompress(data, desc["uncompressed_bytes"] + 1)
    if len(raw) != desc["uncompressed_bytes"] or sha256(raw) != desc["uncompressed_sha256"]:
        raise PackageError(f"uncompressed descriptor mismatch: {rel}")
    return raw


def verify_package(package_dir, original_dir=None) -> dict:
    root = Path(package_dir).resolve()
    manifest = load_json(root / "manifest.json")
    if manifest.get("schema") != PACKAGE_SCHEMA:
        raise PackageError(f"unsupported package schema {manifest.get('schema')!r}")
    claimed = manifest.pop("package_id", None)
    if claimed != sha256(canonical(manifest)):
        raise PackageError("package_id mismatch")
    manifest["package_id"] = claimed
    counts = {"symbols": 0, "footprints": 0, "libraries": 0}
    ids = set()
    locators = {}
    original = source_root(Path(original_dir)) if original_dir else None
    original_objects = {}
    original_records = {}
    if original is not None:
        source_manifest = load_json(original / "manifest.json")
        for kind in ("symbols", "footprints"):
            category = load_json(original / source_manifest["indexes"][kind]["path"])
            for library in category["libraries"]:
                index = load_json(original / library["path"])
                for record in index["items"]:
                    original_objects[(kind, record["id"])] = original / record["path"]
                    original_records[(kind, record["id"])] = (record, library["id"])
    for kind in ("symbols", "footprints"):
        index_raw = _read_descriptor(root, manifest["indexes"][kind])
        index = json.loads(index_raw)
        if index.get("schema") != INDEX_SCHEMA or index.get("catalog_id") != manifest["catalog_id"]:
            raise PackageError(f"invalid {kind} index")
        if index.get("kind") != kind:
            raise PackageError(f"index kind mismatch: {kind}")
        manifest_libraries = {item["name"]: item for item in manifest["libraries"][kind]}
        for library in index["libraries"]:
            counts["libraries"] += 1
            if library["name"] not in manifest_libraries:
                raise PackageError(f"library not in manifest: {library['name']}")
            descriptors = library.get("shards") or [library]
            objects = []
            for desc in descriptors:
                raw = _read_descriptor(root, desc)
                payload = json.loads(raw)
                if payload.get("schema") != LIBRARY_SCHEMA or payload.get("library") != library["name"] or payload.get("kind") != kind:
                    raise PackageError(f"invalid library payload: {library['name']}")
                objects.extend(payload.get("objects", []))
            if len(objects) != library["object_count"]:
                raise PackageError(f"object count mismatch: {library['name']}")
            for obj in objects:
                identity = (kind, obj.get("id"))
                if identity in ids:
                    raise PackageError(f"duplicate object: {obj.get('id')}")
                ids.add(identity)
                locator = library.get("objects", {}).get(obj.get("id"))
                if not locator:
                    raise PackageError(f"object locator missing: {obj.get('id')}")
                locators[(obj.get("kind"), obj.get("id"))] = locator
                if obj.get("library") != library["name"] or obj.get("kind") != ("footprint" if kind == "footprints" else "symbol"):
                    raise PackageError(f"object identity mismatch: {obj.get('id')}")
                native = obj.get("native", {})
                if sha256(native.get("text", "").encode("utf-8")) != native.get("sha256"):
                    raise PackageError(f"native hash mismatch: {obj.get('id')}")
                if original is not None:
                    source_path = original_objects.get((kind, obj.get("id")))
                    if source_path is None or source_path.read_bytes().replace(b"\r\n", b"\n") != canonical_file(obj):
                        raise PackageError(f"object differs from source catalog: {obj.get('id')}")
            counts[kind] += len(objects)
    search_raw = _read_descriptor(root, manifest["search"])
    search = json.loads(search_raw)
    fields = ["id", "kind", "description", "keywords", "pin_count", "footprint", "library", "locator", "name"]
    if search.get("catalog_id") != manifest["catalog_id"] or search.get("fields") != fields:
        raise PackageError("search index contract mismatch")
    if len(search.get("records", [])) != counts["symbols"] + counts["footprints"]:
        raise PackageError("search index count mismatch")
    seen_search = set()
    for row in search["records"]:
        if not isinstance(row, list) or len(row) != len(fields):
            raise PackageError("invalid search record")
        record = dict(zip(fields, row))
        identity = (record.get("kind"), record.get("id"))
        if identity in seen_search:
            raise PackageError(f"duplicate search record: {record.get('id')}")
        seen_search.add(identity)
        if identity not in locators or record.get("locator") != locators[identity]:
            raise PackageError(f"search locator mismatch: {record.get('id')}")
        if original is not None:
            source_kind = "symbols" if identity[0] == "symbol" else "footprints"
            source_record = original_records.get((source_kind, identity[1]))
            if source_record is None:
                raise PackageError(f"search record not in source catalog: {identity[1]}")
            expected = _make_search_record(source_kind, source_record[0], source_record[1], locators[identity])
            if row != expected:
                raise PackageError(f"search metadata differs from source catalog: {identity[1]}")
    _read_descriptor(root, manifest["provenance"])
    if counts["symbols"] != manifest["counts"]["symbols"] or counts["footprints"] != manifest["counts"]["footprints"] or counts["libraries"] != manifest["counts"]["symbol_libraries"] + manifest["counts"]["footprint_libraries"]:
        raise PackageError("manifest count mismatch")
    return {"status": "verified", "package_id": claimed, "catalog_id": manifest["catalog_id"], "counts": counts, "files": sum(1 for path in root.rglob("*") if path.is_file())}
