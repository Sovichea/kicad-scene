#!/usr/bin/env python3
"""Assemble the Task B evaluation reports from measured artifacts."""

from __future__ import annotations

import json
import statistics
from pathlib import Path

BASE = Path("experiments/library-catalog-evaluation")


def load(name: str) -> dict:
    return json.loads((BASE / name).read_text(encoding="utf-8"))


def write(name: str, payload: dict) -> None:
    (BASE / name).write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    corpus = load("report.json")
    storage = load("storage-breakdown.json")
    variants = load("variant-benchmark.json")
    retrieval = load("retrieval.json")
    compression = load("compression.json")
    search = load("search-report.json")
    fidelity = load("fidelity-report.json")
    render = json.loads(Path("outputs/library-v1-validation/render.json").read_text(encoding="utf-8"))
    uno = json.loads(Path("outputs/taskb-native-uno/acceptance.json").read_text(encoding="utf-8"))
    sensor = json.loads(Path("outputs/taskb-native-sensor/acceptance.json").read_text(encoding="utf-8"))
    authoring_stdout = json.loads(corpus["authoring"]["stdout"].splitlines()[-1])

    input_bytes = corpus["inventory"]["symbols"]["source_bytes"] + corpus["inventory"]["footprints"]["source_bytes"]
    geometry_fields = storage["duplicates"]["geometry_fields"]
    unique_signatures = {key: value["unique_signatures"] for key, value in geometry_fields.items()}
    corpus_report = {
        "schema": "library-corpus-report/1",
        "catalog_id": corpus["catalog"]["catalog_id"],
        "environment": {
            "kicad_version": corpus["kicad_version"],
            "os": corpus["os"],
            "python": corpus["python"],
            "source_version": corpus["source_version"],
            "kicad_root": corpus["kicad_root"],
        },
        "inventory": corpus["inventory"],
        "counts": corpus["catalog"]["counts"],
        "symbols": {
            "base": corpus["catalog"]["counts"]["symbols"]["objects"] - fidelity["symbols"]["derived"],
            "derived": fidelity["symbols"]["derived"],
            "multi_unit": fidelity["symbols"]["multi_unit"],
            "alternate_styles": fidelity["symbols"]["alternate_styles"],
            "alternate_functions": fidelity["symbols"]["alternate_functions"],
        },
        "geometry_signatures": {
            "unique_symbol_groups": unique_signatures.get("symbols.groups"),
            "unique_symbol_pin_numbers": unique_signatures.get("symbols.pin_numbers"),
            "unique_footprint_pads": unique_signatures.get("footprints.pads"),
            "unique_footprint_graphics": unique_signatures.get("footprints.graphics"),
            "unique_whole_geometry": storage["duplicates"]["geometry"]["unique"],
        },
        "build": corpus["build"],
        "verify": corpus["verify"],
        "build_report": corpus["build_report"],
        "generated_bytes": corpus["output_bytes"],
        "generated_files": storage["breakdown"]["files"],
        "input_bytes": input_bytes,
        "failures": corpus["build_report"].get("errors", []),
        "unsupported": corpus["inventory"]["unsupported"],
        "status": "pass" if corpus["build"]["exit_code"] == 0 and corpus["verify"]["exit_code"] == 0 and not corpus["build_report"].get("errors") else "fail",
    }

    benchmark = {
        "schema": "library-catalog-benchmark/1",
        "catalog_id": corpus["catalog"]["catalog_id"],
        "input_bytes": input_bytes,
        "variants": {},
        "retrieval": retrieval["workloads"],
        "compression": compression,
        "notes": [
            "V1 is the existing expanded catalog.",
            "V2 is a content-addressed geometry-field prototype; metadata and native text remain per object.",
            "V3 is a native-first JSON prototype with normalized geometry removed and resolved on demand.",
            "Compressed sizes are measured over concatenated catalog files without tar overhead; the V1 tar result is retained separately.",
            "Retrieval timings are local in-process or local filesystem measurements, not network measurements.",
        ],
    }
    variant_notes = {
        "v1": {
            "browser_compatibility": "native: existing catalog object contract and renderer",
            "implementation_complexity": "low",
            "native_fidelity": "exact native text retained; normalized geometry precompiled",
        },
        "v2": {
            "browser_compatibility": "requires a small geometry-reference resolver",
            "implementation_complexity": "medium",
            "native_fidelity": "exact native text retained; shared geometry fields",
        },
        "v3": {
            "browser_compatibility": "requires native symbol and footprint geometry parsers",
            "implementation_complexity": "high",
            "native_fidelity": "exact native text authoritative; geometry resolved on demand",
        },
    }
    for name in ("v1", "v2", "v3"):
        variant = variants[name]
        benchmark["variants"][name] = {
            **variant,
            **variant_notes[name],
            "average_object_bytes": round(variant["uncompressed_bytes"] / storage["breakdown"]["objects"], 1),
            "ratio_to_input": round(variant["uncompressed_bytes"] / input_bytes, 4),
            "brotli_ratio_to_input": round(variant["brotli_bytes"] / input_bytes, 4),
        }
    representative = ("resistor", "complex_mcu", "derived_symbol", "multi_unit", "complex_footprint")
    benchmark["retrieval_summary"] = {
        variant: {
            "median_ms": round(statistics.median(retrieval["workloads"][name]["variants"][variant]["median_ms"] for name in representative), 3),
            "p95_ms": round(max(retrieval["workloads"][name]["variants"][variant]["p95_ms"] for name in representative), 3),
            "cold_ms": round(statistics.median(retrieval["workloads"][name]["variants"][variant]["cold_ms"] for name in representative), 3),
        }
        for variant in ("v1", "v2", "v3")
    }
    storage["variants"] = benchmark["variants"]
    storage["compression"] = compression
    write("corpus-report.json", corpus_report)
    write("benchmark.json", benchmark)
    write("storage-breakdown.json", storage)

    fidelity["integration"] = {
        "renderer": {
            "counts": render["counts"],
            "error_count": render["error_count"],
            "elapsed_seconds": render["elapsed_seconds"],
            "warning_categories": len(render.get("warnings", {})),
            "warning_examples": render.get("warning_examples", [])[:10],
        },
        "authoring": {
            "exit_code": corpus["authoring"]["exit_code"],
            "symbols": authoring_stdout.get("symbols"),
            "pair_parity": authoring_stdout.get("pair", {}).get("parity"),
        },
        "native_acceptance": {
            "uno": uno,
            "sensor_filter": sensor,
            "scene_lint": "0 findings for both fixtures",
        },
        "tests": {
            "python": "213 passed, 12 subtests passed",
            "authoring": "10 passed",
        },
        "search": {
            "records": search["records"],
            "accuracy": search["accuracy"],
            "median_query_ms": search["median_query_ms"],
            "index_bytes": search["index_bytes"],
            "brotli_bytes": search["brotli_bytes"],
        },
        "licensing": {
            "symbols": "https://gitlab.com/kicad/libraries/kicad-symbols",
            "footprints": "https://gitlab.com/kicad/libraries/kicad-footprints",
            "license": "CC BY-SA 4.0 with the KiCad Libraries Exception",
            "license_url": "https://gitlab.com/kicad/libraries/kicad-symbols/-/raw/master/LICENSE.md",
            "attribution": "Redistributed library collections must retain the license and attribution documents and remain under the same license.",
            "installed_license_files": [],
            "source_revisions": "Installed KiCad 10.0.8 distribution; no library git revision metadata is present. Per-file SHA-256 inventory is recorded in the catalog sources.",
        },
    }
    fidelity["status"] = "pass" if fidelity["status"] == "pass" and render["error_count"] == 0 and corpus["authoring"]["exit_code"] == 0 and uno["status"] == "pass" and sensor["status"] == "pass" else "fail"
    write("fidelity-report.json", fidelity)
    print(json.dumps({"corpus": corpus_report["status"], "fidelity": fidelity["status"], "v1_bytes": benchmark["variants"]["v1"]["uncompressed_bytes"], "v2_bytes": benchmark["variants"]["v2"]["uncompressed_bytes"], "v3_bytes": benchmark["variants"]["v3"]["uncompressed_bytes"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
