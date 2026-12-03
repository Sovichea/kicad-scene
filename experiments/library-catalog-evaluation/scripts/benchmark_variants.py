#!/usr/bin/env python3
"""Build comparable V1, V2 and V3 serialized streams and compress them."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import zlib
from collections import defaultdict
from pathlib import Path

import brotli


def compact(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sha(value) -> str:
    return hashlib.sha256(compact(value)).hexdigest()


class Stream:
    def __init__(self):
        self.gzip = zlib.compressobj(level=6, wbits=31)
        self.brotli = brotli.Compressor(quality=5, lgwin=22)
        self.uncompressed = 0
        self.gzip_bytes = 0
        self.brotli_bytes = 0

    def write(self, data: bytes) -> None:
        self.uncompressed += len(data)
        self.gzip_bytes += len(self.gzip.compress(data))
        self.brotli_bytes += len(self.brotli.process(data))

    def close(self) -> None:
        self.gzip_bytes += len(self.gzip.flush())
        self.brotli_bytes += len(self.brotli.finish())


def iter_objects(root: Path):
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    index_paths = [root / "manifest.json", root / "sources.json"]
    for kind in ("symbols", "footprints"):
        category_path = root / manifest["indexes"][kind]["path"]
        index_paths.append(category_path)
        category = json.loads(category_path.read_text(encoding="utf-8"))
        for library in category["libraries"]:
            library_path = root / library["path"]
            index_paths.append(library_path)
            index = json.loads(library_path.read_text(encoding="utf-8"))
            for record in index["items"]:
                yield kind, record, root / record["path"], index_paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--corpus-report", default="experiments/library-catalog-evaluation/report.json")
    args = parser.parse_args()
    root = Path(args.catalog).resolve() / "api/v1"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    index_paths = [root / "manifest.json", root / "sources.json"]
    records = []
    for kind in ("symbols", "footprints"):
        category_path = root / manifest["indexes"][kind]["path"]
        index_paths.append(category_path)
        category = json.loads(category_path.read_text(encoding="utf-8"))
        for library in category["libraries"]:
            library_path = root / library["path"]
            index_paths.append(library_path)
            index = json.loads(library_path.read_text(encoding="utf-8"))
            for record in index["items"]:
                records.append((kind, record, root / record["path"]))
    index_bytes = b"".join(path.read_bytes() for path in sorted(set(index_paths)))

    start = time.perf_counter()
    geometry_hashes = {}
    geometry_bytes = 0
    metadata_bytes = 0
    native_bytes = 0
    for kind, record, path in records:
        obj = json.loads(path.read_text(encoding="utf-8"))
        if "geometry" in obj:
            geometry_bytes += len(compact(obj["geometry"]))
            for key, value in obj["geometry"].items():
                geometry_hashes.setdefault(sha(value), []).append(len(compact(value)))
        metadata_bytes += len(compact(obj.get("metadata", {})))
        native_bytes += len(compact(obj.get("native", {})))
    pass1_seconds = time.perf_counter() - start

    streams = {"v1": Stream(), "v2": Stream(), "v3": Stream()}
    for stream in streams.values():
        stream.write(index_bytes)
    seen = set()
    start = time.perf_counter()
    for kind, record, path in records:
        obj = json.loads(path.read_text(encoding="utf-8"))
        v1 = compact(obj) + b"\n"
        v2_obj = dict(obj)
        v2_geometry = {}
        for key, value in obj.get("geometry", {}).items():
            digest = sha(value)
            if digest in seen:
                v2_geometry[key] = {"ref": digest}
            else:
                v2_geometry[key] = value
                seen.add(digest)
        v2_obj["geometry"] = v2_geometry
        v3_obj = {key: value for key, value in obj.items() if key != "geometry"}
        streams["v1"].write(v1)
        streams["v2"].write(compact(v2_obj) + b"\n")
        streams["v3"].write(compact(v3_obj) + b"\n")
    for stream in streams.values():
        stream.close()
    pass2_seconds = time.perf_counter() - start

    corpus = {}
    corpus_path = Path(args.corpus_report)
    if corpus_path.is_file():
        corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    payload = {
        "schema": "library-variant-benchmark/1",
        "catalog": str(root.parent),
        "catalog_id": manifest.get("catalog_id"),
        "counts": manifest.get("counts"),
        "input_bytes": 245786815 + 165727749,
        "v1": {
            "description": "expanded JSON objects with exact native text and resolved geometry",
            "uncompressed_bytes": streams["v1"].uncompressed,
            "gzip_bytes": streams["v1"].gzip_bytes,
            "brotli_bytes": streams["v1"].brotli_bytes,
            "build_seconds": corpus.get("build", {}).get("elapsed_seconds"),
            "peak_rss_bytes": corpus.get("build", {}).get("peak_rss_bytes"),
        },
        "v2": {
            "description": "content-addressed geometry fields, first occurrence inline, duplicates by reference",
            "uncompressed_bytes": streams["v2"].uncompressed,
            "gzip_bytes": streams["v2"].gzip_bytes,
            "brotli_bytes": streams["v2"].brotli_bytes,
            "duplicate_geometry_bytes": sum(sum(values[1:]) for values in geometry_hashes.values()),
            "unique_geometry_bytes": sum(values[0] for values in geometry_hashes.values()),
        },
        "v3": {
            "description": "native-first JSON objects with normalized geometry removed and resolved on demand",
            "uncompressed_bytes": streams["v3"].uncompressed,
            "gzip_bytes": streams["v3"].gzip_bytes,
            "brotli_bytes": streams["v3"].brotli_bytes,
            "native_definitions_bytes": native_bytes,
            "metadata_bytes": metadata_bytes,
        },
        "measurement": {
            "pass1_seconds": round(pass1_seconds, 3),
            "pass2_seconds": round(pass2_seconds, 3),
        },
        "notes": [
            "Compressed streams concatenate catalog files without tar or directory metadata.",
            "V2 deduplicates each geometry subfield by canonical JSON hash; native definitions and metadata remain per object.",
            "V3 removes normalized geometry but keeps per-object native text and metadata; it does not include the runtime parser cache.",
        ],
    }
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({key: payload[key] for key in ("v1", "v2", "v3", "measurement")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
