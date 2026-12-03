#!/usr/bin/env python3
"""Build and benchmark a compact discovery index for the full catalog."""

from __future__ import annotations

import argparse
import json
import statistics
import time
import tracemalloc
import zlib
from pathlib import Path

import brotli


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def percentile(values: list[float], ratio: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, int(round(ratio * (len(ordered) - 1)))))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--index", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.catalog).resolve() / "api/v1"
    manifest = load_json(root / "manifest.json")
    records = []
    start = time.perf_counter()
    for kind in ("symbols", "footprints"):
        category = load_json(root / manifest["indexes"][kind]["path"])
        for lib in category["libraries"]:
            index = load_json(root / lib["path"])
            for record in index["items"]:
                records.append([
                    record["id"],
                    kind,
                    record.get("description", ""),
                    record.get("keywords", ""),
                    record.get("pin_count", 0),
                    record.get("footprint", ""),
                    record["path"],
                ])
    build_seconds = time.perf_counter() - start
    payload = {
        "schema": "library-search-index/1",
        "catalog_id": manifest.get("catalog_id"),
        "fields": ["id", "kind", "description", "keywords", "pin_count", "footprint", "path"],
        "records": records,
    }
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    index_path = Path(args.index)
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_bytes(data + b"\n")
    gzip_bytes = len(zlib.compress(data, level=6))
    brotli_bytes = len(brotli.compress(data, quality=5))

    tracemalloc.start()
    start = time.perf_counter()
    loaded = json.loads(index_path.read_text(encoding="utf-8"))
    load_seconds = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    rows = loaded["records"]
    fields = {name: position for position, name in enumerate(loaded["fields"])}

    def search(query: str, limit: int = 5, kind: str = "", min_pins: int = 0, footprint: str = "") -> list[list]:
        needle = query.lower().strip()
        scored = []
        for row in rows:
            if kind and row[fields["kind"]] != kind:
                continue
            if min_pins and row[fields["pin_count"]] < min_pins:
                continue
            if footprint and footprint.lower() not in row[fields["footprint"]].lower():
                continue
            ident = row[fields["id"]].lower()
            name = ident.split(":", 1)[-1]
            description = row[fields["description"]].lower()
            keywords = row[fields["keywords"]].lower()
            score = 0
            if needle == ident:
                score = 100
            elif needle and needle in name:
                score = 80 if name.startswith(needle) else 60
            elif needle and needle in keywords:
                score = 40
            elif needle and needle in description:
                score = 20
            elif all(part in (ident + " " + description + " " + keywords) for part in needle.split()):
                score = 10
            if score:
                scored.append((score, row))
        scored.sort(key=lambda item: (-item[0], item[1][fields["id"]]))
        return [row for _, row in scored[:limit]]

    queries = [
        {"name": "exact_resistor", "query": "Device:R", "expected": "Device:R"},
        {"name": "mcu_prefix", "query": "ATmega328P", "expected": "MCU_Microchip_ATmega:ATmega328P-P"},
        {"name": "resistor_0603", "query": "resistor 0603", "expected": "R_0603"},
        {"name": "usb_c", "query": "USB-C", "expected": "USB_C_Receptacle"},
        {"name": "lqfp48", "query": "LQFP-48", "expected": "LQFP-48"},
        {"name": "opamp", "query": "opamp", "expected": "Amplifier_Operational"},
        {"name": "push_switch", "query": "SW_Push", "expected": "SW_Push"},
        {"name": "i2c_eeprom", "query": "I2C EEPROM", "expected": "CAT24C"},
        {"name": "filtered_header", "query": "Conn_01x", "expected": "Conn_01x", "kind": "symbols", "min_pins": 4},
        {"name": "filtered_footprint", "query": "R_0603", "expected": "R_0603", "kind": "footprints"},
    ]
    query_results = []
    for query in queries:
        timings = []
        result = None
        for _ in range(30):
            start = time.perf_counter()
            result = search(query["query"], kind=query.get("kind", ""), min_pins=query.get("min_pins", 0), footprint=query.get("footprint", ""))
            timings.append((time.perf_counter() - start) * 1000)
        ids = [row[fields["id"]] for row in result]
        query_results.append({
            "name": query["name"],
            "query": query["query"],
            "expected": query["expected"],
            "top": ids,
            "hit": any(query["expected"].lower() in item.lower() for item in ids),
            "median_ms": round(statistics.median(timings), 3),
            "p95_ms": round(percentile(timings, 0.95), 3),
            "result_bytes": len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")),
        })

    report = {
        "schema": "library-search-report/1",
        "catalog_id": manifest.get("catalog_id"),
        "index": str(index_path),
        "records": len(rows),
        "index_bytes": len(data),
        "gzip_bytes": gzip_bytes,
        "brotli_bytes": brotli_bytes,
        "build_seconds": round(build_seconds, 3),
        "load_seconds": round(load_seconds, 4),
        "peak_load_bytes": peak,
        "queries": query_results,
        "accuracy": round(sum(1 for query in query_results if query["hit"]) / len(query_results), 3),
        "browser_compatibility": "static JSON arrays with discovery fields only; no geometry, native parser or backend required",
        "median_query_ms": round(statistics.median(query["median_ms"] for query in query_results), 3),
        "p95_query_ms": round(percentile([query["p95_ms"] for query in query_results], 0.95), 3),
        "average_result_bytes": round(statistics.fmean(query["result_bytes"] for query in query_results), 1),
        "notes": [
            "The index contains discovery fields only, never geometry or native definitions.",
            "Queries are exact, prefix, keyword, description and metadata-filter matches with a bounded top-5 result.",
            "Latency is local in-process CPU time, not network time.",
        ],
    }
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
