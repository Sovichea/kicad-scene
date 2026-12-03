#!/usr/bin/env python3
"""Validate engineering fidelity of the V1 catalog and native KiCad round trips."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def iter_records(root: Path):
    manifest = load_json(root / "manifest.json")
    for kind in ("symbols", "footprints"):
        category = load_json(root / manifest["indexes"][kind]["path"])
        for library in category["libraries"]:
            index = load_json(root / library["path"])
            for record in index["items"]:
                yield kind, record, root / record["path"]


def validate_symbols(records: list[tuple[dict, Path]]) -> dict:
    report = {"checked": 0, "native_hash_errors": [], "pin_errors": [], "metadata_errors": [], "derived": 0, "multi_unit": 0, "alternate_styles": 0, "alternate_functions": 0, "missing_reference": 0, "missing_value": 0}
    for record, path in records:
        report["checked"] += 1
        obj = load_json(path)
        native = obj.get("native", {})
        if sha_text(native.get("text", "")) != native.get("sha256"):
            if len(report["native_hash_errors"]) < 20:
                report["native_hash_errors"].append(obj["id"])
        geometry = obj.get("geometry", {})
        groups = geometry.get("groups", [])
        pins = [pin for group in groups for pin in group.get("pins", [])]
        numbers = {pin.get("number") for pin in pins if pin.get("number")}
        for pin in pins:
            if not all(key in pin for key in ("number", "name", "electrical_type", "at", "length_mm")):
                if len(report["pin_errors"]) < 20:
                    report["pin_errors"].append({"id": obj["id"], "pin": pin})
                break
            report["alternate_functions"] += len(pin.get("alternates", []))
        meta = obj.get("metadata", {})
        if meta.get("pin_count") != len(numbers):
            if len(report["metadata_errors"]) < 20:
                report["metadata_errors"].append({"id": obj["id"], "pin_count": meta.get("pin_count"), "actual": len(numbers)})
        units = max([group.get("unit", 0) for group in groups] + [1])
        styles = sorted({group.get("style", 1) for group in groups if group.get("style")}) or [1]
        if meta.get("unit_count") != units or meta.get("body_styles") != styles:
            if len(report["metadata_errors"]) < 20:
                report["metadata_errors"].append({"id": obj["id"], "unit_count": meta.get("unit_count"), "actual_units": units, "styles": meta.get("body_styles"), "actual_styles": styles})
        if units > 1:
            report["multi_unit"] += 1
        if len(styles) > 1:
            report["alternate_styles"] += 1
        props = {node[1] for node in geometry.get("properties", []) if isinstance(node, list) and len(node) > 1}
        if "Reference" not in props:
            report["missing_reference"] += 1
        if "Value" not in props:
            report["missing_value"] += 1
        if meta.get("extends"):
            report["derived"] += 1
            base_path = record.get("base_scene")
            if not base_path or not (path.parents[3] / base_path).is_file():
                if len(report["metadata_errors"]) < 20:
                    report["metadata_errors"].append({"id": obj["id"], "base_scene": base_path})
    return report


def validate_footprints(records: list[tuple[dict, Path]]) -> dict:
    report = {"checked": 0, "native_hash_errors": [], "pad_errors": [], "pad_number_errors": [], "custom_pads": 0, "slotted_drills": 0, "models": 0, "zones": 0, "graphics": 0}
    for record, path in records:
        report["checked"] += 1
        obj = load_json(path)
        native = obj.get("native", {})
        if native.get("sha256") != native.get("source", {}).get("sha256"):
            if len(report["native_hash_errors"]) < 20:
                report["native_hash_errors"].append(obj["id"])
        geometry = obj.get("geometry", {})
        pads = geometry.get("pads", [])
        for pad in pads:
            if not all(key in pad for key in ("number", "type", "shape", "at", "size_mm", "layers")):
                if len(report["pad_errors"]) < 20:
                    report["pad_errors"].append({"id": obj["id"], "pad": pad})
                break
            if pad.get("shape") == "custom":
                report["custom_pads"] += 1
            drill = pad.get("drill", [])
            if any(str(item).lower() in ("oval", "slot") for item in drill):
                report["slotted_drills"] += 1
        pad_numbers = sorted(set(geometry.get("pad_numbers", [])))
        declared = sorted({pad.get("number") for pad in pads if pad.get("number") and pad.get("type") != "np_thru_hole" and any(layer == "*.Cu" or str(layer).endswith(".Cu") for layer in pad.get("layers", []))})
        if pad_numbers != declared:
            if len(report["pad_number_errors"]) < 20:
                report["pad_number_errors"].append({"id": obj["id"], "declared": pad_numbers, "actual": declared})
        report["models"] += len(geometry.get("models", []))
        report["zones"] += sum(1 for graphic in geometry.get("graphics", []) if isinstance(graphic, list) and graphic and graphic[0] == "zone")
        report["graphics"] += len(geometry.get("graphics", []))
    return report


def native_round_trip(root: Path, kicad_cli: str, symbol_ids: list[str], footprint_ids: list[str]) -> dict:
    records = {record["id"]: (kind, record, path) for kind, record, path in iter_records(root)}
    result = {"symbols": [], "footprints": [], "errors": []}
    if not shutil.which(kicad_cli) and not Path(kicad_cli).is_file():
        result["errors"].append("kicad-cli not found")
        return result
    with tempfile.TemporaryDirectory(prefix="library-native-") as work:
        work = Path(work)
        symbol_nodes = []
        headers = []
        for symbol_id in symbol_ids:
            if symbol_id not in records:
                result["errors"].append("missing symbol " + symbol_id)
                continue
            obj = load_json(records[symbol_id][2])
            symbol_nodes.append(obj["native"]["text"])
            headers = obj["native"]["header"]
            parent = obj.get("metadata", {}).get("extends")
            if parent and parent in records:
                base = load_json(records[parent][2])
                symbol_nodes.insert(0, base["native"]["text"])
        if symbol_nodes:
            library_text = "(kicad_symbol_lib " + " ".join(headers) + "\n" + "\n".join(symbol_nodes) + "\n)\n"
            library_path = work / "roundtrip.kicad_sym"
            library_path.write_text(library_text, encoding="utf-8", newline="\n")
            out = work / "symbol-svg"
            out.mkdir()
            proc = subprocess.run([kicad_cli, "sym", "export", "svg", "--output", str(out), str(library_path)], text=True, capture_output=True)
            svgs = list(out.glob("*.svg")) if out.is_dir() else []
            result["symbols"].append({"ids": symbol_ids, "exit_code": proc.returncode, "svg_count": len(svgs), "stderr": proc.stderr[-1000:]})
        footprint_dir = work / "roundtrip.pretty"
        footprint_dir.mkdir()
        footprint_names = []
        for footprint_id in footprint_ids:
            if footprint_id not in records:
                result["errors"].append("missing footprint " + footprint_id)
                continue
            obj = load_json(records[footprint_id][2])
            name = footprint_id.split(":", 1)[1]
            footprint_names.append(name)
            (footprint_dir / (name + ".kicad_mod")).write_text(obj["native"]["text"], encoding="utf-8", newline="\n")
        if footprint_names:
            out = work / "footprint-svg"
            out.mkdir()
            proc = subprocess.run([kicad_cli, "fp", "export", "svg", "--output", str(out), str(footprint_dir)], text=True, capture_output=True)
            svgs = list(out.glob("*.svg")) if out.is_dir() else []
            result["footprints"].append({"ids": footprint_ids, "exit_code": proc.returncode, "svg_count": len(svgs), "stderr": proc.stderr[-1000:]})
    return result


def pin_pad_audit(root: Path, symbol_records: list[tuple[dict, Path]], footprint_records: list[tuple[dict, Path]]) -> dict:
    footprints = {record["id"]: (record, path) for record, path in footprint_records}
    cache = {}
    result = {"pairs": 0, "exact": 0, "missing_pins": 0, "extra_pads": 0, "duplicate_pad_numbers": 0, "unresolved": 0, "examples": []}
    for record, path in symbol_records:
        footprint_id = record.get("footprint", "")
        if not footprint_id:
            continue
        result["pairs"] += 1
        if footprint_id not in footprints:
            result["unresolved"] += 1
            if len(result["examples"]) < 20:
                result["examples"].append({"symbol": record["id"], "footprint": footprint_id, "category": "unresolved"})
            continue
        if path not in cache:
            cache[path] = load_json(path)
        footprint_path = footprints[footprint_id][1]
        if footprint_path not in cache:
            cache[footprint_path] = load_json(footprint_path)
        symbol = cache[path]
        footprint = cache[footprint_path]
        pins = {pin.get("number") for group in symbol.get("geometry", {}).get("groups", []) for pin in group.get("pins", []) if pin.get("number")}
        pad_records = footprint.get("geometry", {}).get("pads", [])
        pads = {pad.get("number") for pad in pad_records if pad.get("number") and any(layer == "*.Cu" or str(layer).endswith(".Cu") for layer in pad.get("layers", []))}
        duplicate = len([pad for pad in pad_records if pad.get("number") and any(layer == "*.Cu" or str(layer).endswith(".Cu") for layer in pad.get("layers", []))]) != len(pads)
        if duplicate:
            result["duplicate_pad_numbers"] += 1
        if pins == pads:
            result["exact"] += 1
        else:
            missing = sorted(pins - pads)
            extra = sorted(pads - pins)
            if missing:
                result["missing_pins"] += 1
            if extra:
                result["extra_pads"] += 1
            if len(result["examples"]) < 20:
                result["examples"].append({"symbol": record["id"], "footprint": footprint_id, "missing": missing, "extra": extra, "duplicate_pads": duplicate})
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.catalog).resolve() / "api/v1"
    symbol_records = []
    footprint_records = []
    for kind, record, path in iter_records(root):
        (symbol_records if kind == "symbols" else footprint_records).append((record, path))
    symbols = validate_symbols(symbol_records)
    footprints = validate_footprints(footprint_records)
    pin_pad = pin_pad_audit(root, symbol_records, footprint_records)
    round_trip = native_round_trip(
        root,
        args.kicad_cli,
        ["Device:R", "Device:Filter_EMI_C", "Amplifier_Operational:LMV358", "MCU_Microchip_ATmega:ATmega328P-P"],
        ["Resistor_SMD:R_0603_1608Metric", "Package_DIP:DIP-28_W7.62mm", "MountingHole:MountingHole_3.2mm_M3", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12"],
    )
    report = {
        "schema": "library-fidelity-report/1",
        "catalog_id": load_json(root / "manifest.json").get("catalog_id"),
        "symbols": symbols,
        "footprints": footprints,
        "pin_pad": pin_pad,
        "native_round_trip": round_trip,
        "unpacked_support": {"installed_corpus": 0, "constructed_fixture": "covered by tests/test_library_compiler.py"},
        "status": "pass" if not symbols["native_hash_errors"] and not symbols["pin_errors"] and not symbols["metadata_errors"] and not footprints["native_hash_errors"] and not footprints["pad_errors"] and not footprints["pad_number_errors"] and not round_trip["errors"] and all(item.get("exit_code") == 0 and item.get("svg_count") for item in round_trip["symbols"] + round_trip["footprints"]) else "fail",
    }
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({key: report[key] for key in ("status", "symbols", "footprints", "pin_pad", "native_round_trip")}, indent=2)[:6000])
    return 0 if report["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
