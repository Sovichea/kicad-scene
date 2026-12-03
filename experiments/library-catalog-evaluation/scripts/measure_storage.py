#!/usr/bin/env python3
"""Measure V1 catalog storage and estimate deduplicated/native-first sizes."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from collections import defaultdict
from pathlib import Path


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def encoded(value) -> int:
    return len(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def pair_bytes(key: str, value) -> int:
    return encoded(key) + 1 + encoded(value)


def sha_json(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def iter_catalog(root: Path):
    manifest = load_json(root / "manifest.json")
    index_files = [root / "manifest.json"]
    object_records = []
    for kind in ("symbols", "footprints"):
        category_path = root / manifest["indexes"][kind]["path"]
        index_files.append(category_path)
        category = load_json(category_path)
        for library in category["libraries"]:
            library_path = root / library["path"]
            index_files.append(library_path)
            index = load_json(library_path)
            for record in index["items"]:
                object_records.append((kind, record["id"], library["id"], record, root / record["path"]))
    return manifest, index_files, object_records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.catalog).resolve() / "api/v1"
    manifest, index_files, object_records = iter_catalog(root)

    totals = defaultdict(int)
    object_sizes = []
    largest_objects = []
    library_sizes = defaultdict(int)
    geometry_hashes = {}
    geometry_fields = defaultdict(lambda: {"total": 0, "hashes": {}})
    metadata_hashes = {}
    native_text_hashes = {}
    object_hash_duplicates = 0
    malformed = []
    hash_fields = 0
    provenance_path_bytes = 0

    for kind, object_id, library, record, path in object_records:
        file_bytes = path.stat().st_size
        obj = load_json(path)
        compact = encoded(obj) + 1
        if compact != file_bytes:
            malformed.append({"id": object_id, "file_bytes": file_bytes, "compact_bytes": compact})
        native = obj.get("native", {})
        native_text = native.get("text", "")
        native_text_bytes = encoded(native_text)
        native_pair = pair_bytes("native", native)
        geometry_pair = pair_bytes("geometry", obj.get("geometry", {}))
        metadata_pair = pair_bytes("metadata", obj.get("metadata", {}))
        envelope_keys = ("coordinates", "id", "kind", "library", "name", "schema")
        envelope_pair = sum(pair_bytes(key, obj.get(key)) for key in envelope_keys if key in obj)
        punctuation = 2 + max(0, len(obj) - 1)
        component_sum = native_text_bytes + (native_pair - native_text_bytes) + geometry_pair + metadata_pair + envelope_pair + punctuation
        other = file_bytes - component_sum
        totals["objects"] += 1
        totals["object_bytes"] += file_bytes
        totals["native_text"] += native_text_bytes
        totals["native_envelope"] += native_pair - native_text_bytes
        totals["geometry"] += geometry_pair
        totals["metadata"] += metadata_pair
        totals["object_envelope"] += envelope_pair
        totals["punctuation"] += punctuation
        totals["other"] += other
        object_sizes.append(file_bytes)
        library_sizes[(kind, library)] += file_bytes
        largest_objects.append((file_bytes, object_id, kind))
        geometry_hash = sha_json(obj.get("geometry", {}))
        for field, value in obj.get("geometry", {}).items():
            field_bytes = encoded(value)
            field_entry = geometry_fields[(kind, field)]
            field_entry["total"] += field_bytes
            field_entry["hashes"].setdefault(sha_json(value), []).append(field_bytes)
        metadata_hash = sha_json(obj.get("metadata", {}))
        text_hash = hashlib.sha256(native_text.encode("utf-8")).hexdigest()
        geometry_hashes.setdefault(geometry_hash, []).append(geometry_pair)
        metadata_hashes.setdefault(metadata_hash, []).append(metadata_pair)
        native_text_hashes.setdefault(text_hash, []).append(native_text_bytes)
        if len(native_text) and len(native.get("sha256", "")) == 64:
            hash_fields += 1
        source = native.get("source", {})
        provenance_path_bytes += len(source.get("path", "").encode("utf-8"))
        if "sha256" in source:
            hash_fields += 1

    index_bytes = sum(path.stat().st_size for path in index_files)
    sources_path = root / manifest["sources"]["path"]
    sources_bytes = sources_path.stat().st_size
    total_bytes = totals["object_bytes"] + index_bytes + sources_bytes

    def duplicates(entries):
        unique = len(entries)
        occurrences = sum(len(values) for values in entries.values())
        duplicate_bytes = sum(sum(values[1:]) for values in entries.values())
        return {
            "unique": unique,
            "occurrences": occurrences,
            "duplicates": occurrences - unique,
            "duplicate_bytes": duplicate_bytes,
            "unique_bytes": sum(values[0] for values in entries.values()),
        }

    geometry_dup = duplicates(geometry_hashes)
    metadata_dup = duplicates(metadata_hashes)
    native_dup = duplicates(native_text_hashes)
    field_duplicates = {}
    field_duplicate_bytes = 0
    field_duplicate_count = 0
    for (kind, field), entry in geometry_fields.items():
        duplicate_bytes = sum(sum(values[1:]) for values in entry["hashes"].values())
        duplicate_count = sum(len(values) - 1 for values in entry["hashes"].values())
        field_duplicate_bytes += duplicate_bytes
        field_duplicate_count += duplicate_count
        field_duplicates[f"{kind}.{field}"] = {
            "total_value_bytes": entry["total"],
            "unique_value_bytes": sum(values[0] for values in entry["hashes"].values()),
            "duplicate_value_bytes": duplicate_bytes,
            "unique_signatures": len(entry["hashes"]),
            "duplicate_occurrences": duplicate_count,
        }
    v2_savings = field_duplicate_bytes + metadata_dup["duplicate_bytes"] + native_dup["duplicate_bytes"]
    ref_overhead = (field_duplicate_count + metadata_dup["duplicates"] + native_dup["duplicates"]) * 90
    blob_index_overhead = (sum(entry["unique_signatures"] for entry in field_duplicates.values()) + metadata_dup["unique"] + native_dup["unique"]) * 140
    v2_estimate = total_bytes - v2_savings + ref_overhead + blob_index_overhead
    v3_estimate = total_bytes - totals["geometry"]
    object_sizes.sort()
    p95 = object_sizes[min(len(object_sizes) - 1, int(round(0.95 * (len(object_sizes) - 1))))]
    breakdown = {
        "total_bytes": total_bytes,
        "objects": totals["objects"],
        "files": len(object_records) + len(index_files) + 1,
        "native_text_bytes": totals["native_text"],
        "native_envelope_bytes": totals["native_envelope"],
        "geometry_bytes": totals["geometry"],
        "metadata_bytes": totals["metadata"],
        "object_envelope_bytes": totals["object_envelope"],
        "punctuation_bytes": totals["punctuation"],
        "object_other_bytes": totals["other"],
        "index_bytes": index_bytes,
        "source_inventory_bytes": sources_bytes,
        "object_bytes": totals["object_bytes"],
    }
    subset = {
        "integrity_hash_payload_bytes": hash_fields * 64,
        "provenance_path_bytes": provenance_path_bytes,
    }
    report = {
        "schema": "library-storage-breakdown/1",
        "catalog": str(root.parent),
        "catalog_id": manifest.get("catalog_id"),
        "input_bytes": 245786815 + 165727749,
        "breakdown": breakdown,
        "subset_measures": subset,
        "ratios": {
            "catalog_to_input": round(total_bytes / (245786815 + 165727749), 4),
            "object_to_input": round(totals["object_bytes"] / (245786815 + 165727749), 4),
        },
        "object_size_bytes": {
            "count": len(object_sizes),
            "mean": round(statistics.fmean(object_sizes), 1),
            "median": object_sizes[len(object_sizes) // 2],
            "p95": p95,
            "max": object_sizes[-1],
        },
        "largest_objects": [
            {"bytes": size, "id": object_id, "kind": kind}
            for size, object_id, kind in sorted(largest_objects, reverse=True)[:25]
        ],
        "largest_libraries": [
            {"kind": kind, "library": library, "object_bytes": size}
            for (kind, library), size in sorted(library_sizes.items(), key=lambda item: item[1], reverse=True)[:25]
        ],
        "duplicates": {
            "geometry": geometry_dup,
            "geometry_fields": field_duplicates,
            "metadata": metadata_dup,
            "native_text": native_dup,
        },
        "estimates": {
            "v2_deduplicated_bytes": v2_estimate,
            "v2_savings_bytes": v2_savings,
            "v2_reference_overhead_bytes": ref_overhead + blob_index_overhead,
            "v3_native_first_bytes": v3_estimate,
            "v3_savings_bytes": total_bytes - v3_estimate,
        },
        "malformed_objects": malformed[:20],
    }
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "total_bytes": total_bytes,
        "object_bytes": totals["object_bytes"],
        "geometry_bytes": totals["geometry"],
        "native_text_bytes": totals["native_text"],
        "v2_bytes": v2_estimate,
        "v3_bytes": v3_estimate,
        "report": str(out),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
