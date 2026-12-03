#!/usr/bin/env python3
"""Benchmark compressed package retrieval with and without sharding."""

from __future__ import annotations

import argparse
import json
import statistics
import time
import tracemalloc
from pathlib import Path

from kicad_scene import catalog_package as cp


def load_package(root: Path) -> tuple[dict, dict]:
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    fields = None
    records = None
    raw = cp.decompress((root / manifest["search"]["path"]).read_bytes(), manifest["search"]["uncompressed_bytes"] + 1)
    search = json.loads(raw)
    fields = {name: index for index, name in enumerate(search["fields"])}
    records = {}
    for row in search["records"]:
        kind = "symbols" if row[fields["kind"]] == "symbol" else "footprints"
        records[(kind, row[fields["id"]])] = row[fields["locator"]]
    return manifest, records


def percentile(values: list[float], ratio: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, int(round(ratio * (len(ordered) - 1)))))]


def bench(fn, repeats: int = 10, reset=None) -> dict:
    if reset:
        reset()
    tracemalloc.start()
    start = time.perf_counter()
    fn()
    cold = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    warm = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        warm.append(time.perf_counter() - start)
    return {"cold_ms": round(cold * 1000, 3), "median_ms": round(statistics.median(warm) * 1000, 3), "p95_ms": round(percentile(warm, 0.95) * 1000, 3), "peak_bytes": peak}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--search-index-bytes", type=int, default=0)
    args = parser.parse_args()
    root = Path(args.package).resolve()
    manifest, records = load_package(root)
    search_raw = cp.decompress((root / manifest["search"]["path"]).read_bytes(), manifest["search"]["uncompressed_bytes"] + 1)
    search_load = bench(lambda: json.loads(search_raw), repeats=5)
    search_load["uncompressed_bytes"] = len(search_raw)
    search_load["compressed_bytes"] = manifest["search"]["compressed_bytes"]

    cache = {}

    def read(kind: str, item: str) -> dict:
        if (kind, item) not in cache:
            locator = records[(kind, item)]
            raw = cp.decompress((root / locator).read_bytes())
            library = json.loads(raw)
            for obj in library["objects"]:
                cache[(kind, obj["id"])] = obj
        return cache[(kind, item)]

    fixture = json.loads(Path("experiments/library-catalog-evaluation/fixtures/representative-components.json").read_text(encoding="utf-8"))["ids"]
    complex_footprint = next((item for (kind, item) in records if kind == "footprints" and item.startswith("Package_BGA:")), "Package_BGA:BGA-1.0mm-484_23.0x23.0mm")
    workloads = {
        "resistor": [("symbols", "Device:R"), ("footprints", "Resistor_SMD:R_0603_1608Metric")],
        "complex_mcu": [("symbols", "MCU_Microchip_ATmega:ATmega328P-P"), ("footprints", "Package_DIP:DIP-28_W7.62mm")],
        "derived_symbol": [("symbols", "Device:Filter_EMI_C")],
        "multi_unit": [("symbols", "Amplifier_Operational:LMV358")],
        "complex_footprint": [("footprints", complex_footprint)],
        "twenty_distinct": [(kind, item) for kind, item in [("symbols", row) for row in fixture[:4]] + [("footprints", row) for row in fixture[4:]]],
        "uno_components": [(kind, item) for kind, item in [("symbols", "MCU_Microchip_ATmega:ATmega328P-P"), ("symbols", "Device:R"), ("symbols", "Device:C"), ("symbols", "Switch:SW_Push"), ("footprints", "Package_DIP:DIP-28_W7.62mm"), ("footprints", "Resistor_SMD:R_0603_1608Metric")] if (kind, item) in records],
        "repeated_resistor": [("symbols", "Device:R")] * 20,
        "symbol_and_footprint": [("symbols", "Device:R"), ("footprints", "Resistor_SMD:R_0603_1608Metric")],
    }
    missing = {name: [item for kind, item in items if (kind, item) not in records] for name, items in workloads.items()}
    results = {}
    for name, items in workloads.items():
        available = [(kind, item) for kind, item in items if (kind, item) in records]
        results[name] = {"requested": len(items), "available": len(available), "missing": missing[name]}
        results[name]["retrieval"] = bench(lambda available=available: [read(kind, item) for kind, item in available], reset=lambda: cache.clear())

    largest = max(manifest["libraries"]["symbols"], key=lambda item: item["uncompressed_bytes"])
    largest_item = next((item for (kind, item) in records if kind == "symbols" and item.startswith(largest["name"] + ":")), None)
    largest_result = None
    if largest_item:
        largest_result = {"id": largest_item, "library": largest["name"], "library_uncompressed_bytes": largest["uncompressed_bytes"], "library_compressed_bytes": largest["compressed_bytes"], "retrieval": bench(lambda: read("symbols", largest_item), reset=lambda: cache.clear())}

    payload = {
        "schema": "compressed-catalog-retrieval/1",
        "package": str(root),
        "package_id": manifest.get("package_id"),
        "compression": manifest.get("compression"),
        "distribution_bytes": sum(path.stat().st_size for path in root.rglob("*") if path.is_file()),
        "files": sum(1 for path in root.rglob("*") if path.is_file()),
        "search_index": search_load,
        "workloads": results,
        "largest_library": largest_result,
        "notes": [
            "Cold retrieval includes compressed file read, Brotli decompression, JSON parse and in-process object lookup.",
            "Warm retrieval reuses the decompressed library or shard object cache.",
            "Timings are local filesystem and in-process CPU measurements, not network measurements.",
        ],
    }
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"search": search_load, "workloads": {name: data["retrieval"] for name, data in results.items()}, "largest": largest_result}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
