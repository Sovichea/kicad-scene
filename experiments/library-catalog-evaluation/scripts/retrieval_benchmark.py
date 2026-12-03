#!/usr/bin/env python3
"""Benchmark representative V1, V2 and V3 retrieval workloads."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import statistics
import time
from pathlib import Path

from kicad_scene import library


def compact(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value) -> str:
    return hashlib.sha256(compact(value)).hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def catalog_records(root: Path) -> tuple[dict, list[tuple[str, dict, Path]]]:
    manifest = load_json(root / "manifest.json")
    records = {}
    ordered = []
    for kind in ("symbols", "footprints"):
        category = load_json(root / manifest["indexes"][kind]["path"])
        for lib in category["libraries"]:
            index = load_json(root / lib["path"])
            for record in index["items"]:
                path = root / record["path"]
                records[record["id"]] = (kind, record, path)
                ordered.append((kind, record, path))
    return manifest, ordered


def percentile(values: list[float], ratio: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(ratio * (len(ordered) - 1)))))
    return ordered[index]


def measure(fn, repeats: int = 12, reset=None) -> dict:
    if reset:
        reset()
    start = time.perf_counter()
    fn()
    cold = time.perf_counter() - start
    warm = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        warm.append(time.perf_counter() - start)
    return {
        "cold_ms": round(cold * 1000, 3),
        "median_ms": round(statistics.median(warm) * 1000, 3),
        "p95_ms": round(percentile(warm, 0.95) * 1000, 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--kicad-root", default="C:/Program Files/KiCad/10.0/share/kicad")
    parser.add_argument("--output", required=True)
    parser.add_argument("--fixture", default="outputs/library-v2-fixture")
    args = parser.parse_args()
    root = Path(args.catalog).resolve() / "api/v1"
    kicad = Path(args.kicad_root).resolve()
    symbols_root = kicad / "symbols"
    footprints_root = kicad / "footprints"
    manifest, ordered = catalog_records(root)
    by_id = {record["id"]: (kind, record, path) for kind, record, path in ordered}

    resistor = "Device:R"
    resistor_fp = "Resistor_SMD:R_0603_1608Metric"
    mcu = "MCU_Microchip_ATmega:ATmega328P-P"
    mcu_fp = "Package_DIP:DIP-28_W7.62mm"
    derived = "Device:Filter_EMI_C"
    multi = "Amplifier_Operational:LMV358"
    complex_fp = max((record for kind, record, path in ordered if kind == "footprints"), key=lambda record: record["bytes"])["id"]
    rng = random.Random(20261203)
    twenty = rng.sample([record["id"] for _, record, _ in by_id.values() if record["id"] != resistor], 20)
    uno_ids = set()
    source_fixture_path = Path("experiments/uno-synthesis/source-fixture.json")
    if source_fixture_path.is_file():
        fixture = load_json(source_fixture_path)
        for entry in fixture.get("symbols", {}).values():
            if entry.get("id"):
                uno_ids.add(entry["id"])
        for entry in fixture.get("footprints", {}).values():
            if entry.get("id"):
                uno_ids.add(entry["id"])
    workloads = {
        "resistor": [resistor, resistor_fp],
        "complex_mcu": [mcu, mcu_fp],
        "derived_symbol": [derived],
        "multi_unit": [multi],
        "complex_footprint": [complex_fp],
        "twenty_distinct": twenty,
        "uno_components": sorted(uno_ids),
        "repeated_resistor": [resistor] * 20,
        "symbol_and_footprint": [resistor, resistor_fp],
    }

    selected = {item for values in workloads.values() for item in values if item in by_id}
    v2_dir = Path(args.fixture).resolve()
    if v2_dir.exists():
        shutil.rmtree(v2_dir)
    (v2_dir / "objects").mkdir(parents=True)
    (v2_dir / "blobs").mkdir()
    seen = {}
    v2_objects = {}
    for kind, record, path in ordered:
        obj = load_json(path)
        geometry = obj.get("geometry", {})
        transformed = {}
        refs = {}
        for key, value in geometry.items():
            field_hash = digest(value)
            if field_hash in seen:
                transformed[key] = {"ref": field_hash}
                refs[field_hash] = seen[field_hash]
            else:
                seen[field_hash] = path
                transformed[key] = value
        if record["id"] in selected:
            v2 = dict(obj)
            v2["geometry"] = transformed
            v2_objects[record["id"]] = v2
            for field_hash, first_path in refs.items():
                first = load_json(first_path)
                for key, value in first.get("geometry", {}).items():
                    if digest(value) == field_hash:
                        blob_path = v2_dir / "blobs" / (field_hash + ".json")
                        if not blob_path.exists():
                            blob_path.write_bytes(compact(value) + b"\n")
                        break
            name = hashlib.sha256(record["id"].encode()).hexdigest()[:16]
            (v2_dir / "objects" / (name + ".json")).write_bytes(compact(v2) + b"\n")

    def v1_read(item):
        kind, record, path = by_id[item]
        return load_json(path)

    def v2_read(item):
        kind, record, path = by_id[item]
        name = hashlib.sha256(item.encode()).hexdigest()[:16]
        obj = load_json(v2_dir / "objects" / (name + ".json"))
        geometry = {}
        for key, value in obj.get("geometry", {}).items():
            if isinstance(value, dict) and "ref" in value:
                geometry[key] = load_json(v2_dir / "blobs" / (value["ref"] + ".json"))
            else:
                geometry[key] = value
        obj["geometry"] = geometry
        return obj

    symbol_cache = {}
    footprint_cache = {}

    def v3_read(item):
        kind, record, path = by_id[item]
        lib, name = item.split(":", 1)
        if kind == "symbols":
            if lib not in symbol_cache:
                source = symbols_root / f"{lib}.kicad_sym"
                symbol_cache[lib] = {entry["id"]: entry for entry in library.symbol_records(lib, [source], symbols_root, [])}
            return symbol_cache[lib][item]
        if item not in footprint_cache:
            source = footprints_root / f"{lib}.pretty" / f"{name}.kicad_mod"
            footprint_cache[item] = next(iter(library.footprint_records(lib, [source], footprints_root, [])))
        return footprint_cache[item]

    readers = {"v1": v1_read, "v2": v2_read, "v3": v3_read}
    results = {}
    for name, ids in workloads.items():
        available = [item for item in ids if item in by_id]
        missing = [item for item in ids if item not in by_id]
        results[name] = {"requested": len(ids), "available": len(available), "missing": missing, "variants": {}}
        for variant, reader in readers.items():
            reset = (lambda: (symbol_cache.clear(), footprint_cache.clear())) if variant == "v3" else None
            results[name]["variants"][variant] = measure(lambda ids=available, reader=reader: [reader(item) for item in ids], reset=reset)

    payload = {
        "schema": "library-retrieval-benchmark/1",
        "catalog": str(root.parent),
        "catalog_id": manifest.get("catalog_id"),
        "fixture": str(v2_dir),
        "workloads": results,
        "notes": [
            "V1 reads and parses one expanded object JSON per requested component.",
            "V2 reads the transformed object and any referenced geometry blobs; the fixture contains only selected representative objects.",
            "V3 parses the original packed symbol library or footprint file on cold retrieval and reuses an in-process cache on warm retrieval.",
            "Timings are local filesystem and in-process parser measurements, not network measurements.",
        ],
    }
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({name: {variant: values["median_ms"] for variant, values in data["variants"].items()} for name, data in results.items()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
