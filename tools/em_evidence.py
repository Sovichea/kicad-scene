#!/usr/bin/env python3
"""Validate the electromechanical evidence contract and committed evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "electromechanical" / "evidence-contract.json"
INDEX = ROOT / "electromechanical" / "evidence-index.json"

ALLOWED_STATES = {
    "available", "executed", "passed", "failed", "blocked",
    "pending", "not_applicable", "illustrative",
}
ALLOWED_CLASSES = {
    "native_observation", "analytical",
    "simulation_with_assumed_parameters",
    "simulation_with_extracted_parameters",
    "simulation_with_assumed_material",
    "simulation_with_extracted_geometry",
    "observed_geometry_plus_exact_cad_boolean",
    "full_wave_simulation_with_extracted_geometry",
    "four_port_full_wave_simulation_with_extracted_geometry",
    "simulation_with_extracted_geometry_and_assumed_shunt_tcr",
    "physical_measurement", "illustrative",
}
GENERATED_DIRS = {"scene", "__pycache__", ".git", "build", "dist", "outputs"}
GENERATED_SUFFIXES = {".stl", ".gcode", ".log", ".svg"}
TEXT_SUFFIXES = {
    ".json", ".md", ".py", ".txt", ".cir", ".inp", ".ini", ".csv",
    ".kicad_pcb", ".kicad_sch", ".kicad_pro", ".kicad_prl",
    ".kicad_sym", ".kicad_mod", ".step", ".stp", ".xml",
}
FINGERPRINT_ALGORITHM = "sha256-normalized-text-v2"
FAILED_STATES = {"failed", "blocked"}
PENDING_STATES = {"pending", "available", "executed"}


def canonical_bytes(path: Path) -> bytes:
    suffix = path.suffix.lower()
    if suffix == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            return json.dumps(
                data, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode("utf-8")
        except Exception:
            pass
    if suffix in TEXT_SUFFIXES:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            return path.read_bytes()
        return text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    return path.read_bytes()


def sha256(path: Path) -> str:
    return hashlib.sha256(canonical_bytes(path)).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return (root / path).resolve() if not path.is_absolute() else path.resolve()


def posix(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root).as_posix()


def finite(value) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(finite(item) for item in value)
    if isinstance(value, dict):
        return all(finite(item) for item in value.values())
    return True


def finite_number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def get_path(data, path):
    current = data
    parts = path if isinstance(path, list) else path.split(".")
    for part in parts:
        if isinstance(current, list):
            current = current[int(part)]
        elif isinstance(current, dict):
            current = current[part]
        else:
            raise KeyError(part)
    return current


def collect_inputs(root: Path, entry: dict) -> list[Path]:
    pattern_path = resolve(root, entry["pattern"])
    pattern = load_json(pattern_path)
    collected = [pattern_path]
    for group in pattern.get("native", {}).values():
        if isinstance(group, dict):
            for value in group.values():
                if isinstance(value, str):
                    collected.append(pattern_path.parent / value)
        elif isinstance(group, str):
            collected.append(pattern_path.parent / group)
    for value in pattern.get("generators", []):
        collected.append(pattern_path.parent / value)
    for value in entry.get("inputs", []):
        collected.append(root / value)

    files = []
    seen = set()

    def add(path: Path) -> None:
        path = path.resolve()
        if not path.is_file():
            return
        if any(part in GENERATED_DIRS for part in path.parts):
            return
        if path.suffix.lower() in GENERATED_SUFFIXES:
            return
        if path in seen:
            return
        seen.add(path)
        files.append(path)

    for path in collected:
        path = path.resolve()
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                add(child)
        else:
            add(path)
    return sorted(files)


def fingerprint(files: list[Path], root: Path = ROOT) -> str:
    lines = []
    for path in files:
        lines.append(f"{posix(root, path)}\0{sha256(path)}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def validate_report(root: Path, spec: dict, defects: list[dict], errors: list[str], label: str):
    path = resolve(root, spec["path"])
    if not path.is_file():
        errors.append(f"{label}: missing report {spec['path']}")
        return
    try:
        data = load_json(path)
    except Exception as exc:
        errors.append(f"{label}: invalid report JSON {spec['path']}: {exc}")
        return
    if data.get("coordinate_units") != "mm":
        errors.append(f"{label}: report {spec['path']} is not in mm")
    if not isinstance(data.get("kicad_version"), str) or not data["kicad_version"]:
        errors.append(f"{label}: report {spec['path']} has no KiCad version")
    if not isinstance(data.get("source"), str) or not data["source"]:
        errors.append(f"{label}: report {spec['path']} has no source")
    if spec.get("geometry"):
        geometry = resolve(root, spec["geometry"])
        if not geometry.is_file():
            errors.append(f"{label}: missing geometry {spec['geometry']}")
        elif spec.get("geometry_sha256") != sha256(geometry):
            errors.append(
                f"{label}: stale geometry hash for {spec['geometry']}; "
                "regenerate the report and the contract"
            )
    kind = spec.get("kind")
    if kind == "erc":
        sheets = data.get("sheets")
        if not isinstance(sheets, list):
            errors.append(f"{label}: ERC report {spec['path']} has no sheets collection")
            return
        counts = Counter()
        for sheet in sheets:
            if not isinstance(sheet, dict) or not isinstance(sheet.get("violations"), list):
                errors.append(
                    f"{label}: ERC report {spec['path']} has a sheet without violations"
                )
                continue
            for violation in sheet["violations"]:
                counts[violation.get("type")] += 1
        matching = [item for item in defects if item.get("report") == spec["path"]]
        for defect in matching:
            if counts[defect["type"]] != defect["count"]:
                errors.append(
                    f"{label}: {spec['path']} has {counts[defect['type']]} "
                    f"{defect['type']} findings, expected {defect['count']}"
                )
        expected = sum(item["count"] for item in matching)
        actual = sum(counts.values()) - expected
        if actual != spec.get("violations", 0):
            errors.append(
                f"{label}: {spec['path']} has {actual} unexpected ERC findings, "
                f"expected {spec.get('violations', 0)}"
            )
    elif kind == "drc":
        for key, field in (
            ("violations", "violations"),
            ("unconnected_items", "unconnected"),
            ("schematic_parity", "parity"),
        ):
            collection = data.get(key)
            if not isinstance(collection, list):
                errors.append(
                    f"{label}: DRC report {spec['path']} has no {key} collection"
                )
                continue
            if len(collection) != spec.get(field, 0):
                errors.append(
                    f"{label}: {spec['path']} has {len(collection)} {key}, "
                    f"expected {spec.get(field, 0)}"
                )
    else:
        errors.append(f"{label}: unknown report kind {kind!r}")


def validate_assertions(data, assertions: list[dict], errors: list[str], label: str,
                        enforce_bounds: bool = True):
    for assertion in assertions:
        dotted = assertion["path"]
        try:
            value = get_path(data, dotted)
        except (KeyError, IndexError, ValueError):
            errors.append(f"{label}: missing assertion path {dotted}")
            continue
        if "is_true" in assertion:
            if value is not assertion["is_true"]:
                errors.append(
                    f"{label}: {dotted}={value!r} is not {assertion['is_true']!r}"
                )
            continue
        if "equals" in assertion:
            if value != assertion["equals"]:
                errors.append(
                    f"{label}: {dotted}={value!r} is not {assertion['equals']!r}"
                )
            continue
        if not finite_number(value):
            errors.append(f"{label}: assertion {dotted} is not a finite number")
            continue
        if not enforce_bounds:
            continue
        if "min" in assertion and value < assertion["min"]:
            errors.append(
                f"{label}: {dotted}={value} is below {assertion['min']}"
            )
        if "max" in assertion and value > assertion["max"]:
            errors.append(
                f"{label}: {dotted}={value} is above {assertion['max']}"
            )


def validate_check(root: Path, pattern_id: str, check_id: str, check: dict, errors: list[str]):
    label = f"{pattern_id}.{check_id}"
    status = check.get("status")
    if status not in ALLOWED_STATES:
        errors.append(f"{label}: invalid status {status!r}")
    evidence_class = check.get("evidence_class")
    if evidence_class not in ALLOWED_CLASSES:
        errors.append(f"{label}: invalid evidence class {evidence_class!r}")
    has_evidence = bool(check.get("evidence") or check.get("reports") or check.get("files"))
    if status in {"passed", "executed", "available", "illustrative"} and not has_evidence:
        errors.append(f"{label}: status {status} has no referenced evidence")
    if status in {"failed", "blocked", "pending", "not_applicable"} and not check.get("notes"):
        errors.append(f"{label}: status {status} has no explanatory note")

    defects = check.get("expected_defects", [])
    for report in check.get("reports", []):
        validate_report(root, report, defects, errors, label)

    json_data = None
    for value in check.get("evidence", []):
        path = resolve(root, value)
        if not path.is_file():
            errors.append(f"{label}: missing evidence {value}")
            continue
        if path.suffix.lower() == ".json":
            try:
                data = load_json(path)
            except Exception as exc:
                errors.append(f"{label}: invalid evidence JSON {value}: {exc}")
                continue
            if not finite(data):
                errors.append(f"{label}: non-finite number in {value}")
            if data.get("schema") in {"em-evidence/1", "em-assembly/1", "em-slicer/1"}:
                if data.get("evidence_class") not in ALLOWED_CLASSES:
                    errors.append(f"{label}: {value} has no valid evidence_class")
            if json_data is None:
                json_data = data
            if data.get("pattern") not in (None, pattern_id):
                errors.append(
                    f"{label}: {value} belongs to {data.get('pattern')}, not {pattern_id}"
                )
            if status == "passed" and data.get("status") in FAILED_STATES:
                errors.append(
                    f"{label}: status passed contradicts evidence status "
                    f"{data.get('status')!r}"
                )

    if check.get("required_keys"):
        if json_data is None:
            errors.append(f"{label}: required_keys without JSON evidence")
        else:
            for key in check["required_keys"]:
                if key not in json_data:
                    errors.append(f"{label}: evidence is missing required key {key}")

    if check.get("assertions"):
        if json_data is None:
            errors.append(f"{label}: assertions without JSON evidence")
        else:
            validate_assertions(
                json_data, check["assertions"], errors, label,
                enforce_bounds=status == "passed",
            )

    kind = check.get("kind")
    if kind == "files":
        for value in check.get("files", []):
            path = resolve(root, value)
            if not path.is_file():
                errors.append(f"{label}: missing file {value}")
            elif path.stat().st_size == 0:
                errors.append(f"{label}: empty file {value}")
    elif kind == "assembly_static":
        if json_data is None:
            errors.append(f"{label}: assembly check without JSON evidence")
        else:
            tolerance = check.get("tolerance_mm3", 0.001)
            interference = json_data.get("interference", {})
            for key in ("pcb_vs_base_mm3", "pcb_vs_lid_mm3", "usb_plug_vs_base_mm3"):
                value = interference.get(key)
                if not finite_number(value):
                    errors.append(f"{label}: interference.{key} is not a finite number")
                elif value > tolerance:
                    errors.append(
                        f"{label}: interference.{key}={value} exceeds {tolerance}"
                    )
            if json_data.get("pass", {}).get("static_interference") is not True:
                errors.append(f"{label}: static_interference is not recorded as pass")
    elif kind == "assembly_motion":
        if json_data is None:
            errors.append(f"{label}: assembly motion check without JSON evidence")
        else:
            tolerance = check.get("tolerance_mm3", 0.001)
            motion = json_data.get("assembly_motion")
            if not isinstance(motion, list) or not motion:
                errors.append(f"{label}: no assembly_motion collection")
            else:
                values = [item.get("base_interference_mm3") for item in motion]
                if not all(finite_number(value) for value in values):
                    errors.append(f"{label}: non-finite assembly motion value")
                else:
                    maximum = max(values)
                    if status == "passed" and maximum > tolerance:
                        errors.append(
                            f"{label}: status passed but assembly motion reaches "
                            f"{maximum} mm3"
                        )
                    if status in FAILED_STATES and maximum <= tolerance:
                        errors.append(
                            f"{label}: status {status} but assembly motion is "
                            f"{maximum} mm3"
                        )
    elif kind == "p11_connectivity":
        if json_data is None:
            errors.append(f"{label}: connectivity check without JSON evidence")
        else:
            variants = json_data.get("variants", {})
            for name in ("kelvin", "shared"):
                connectivity = variants.get(name, {}).get("connectivity", {})
                pads = connectivity.get("pads", {})
                checks = connectivity.get("checks", {})
                if checks.get("all_checks") is not True:
                    errors.append(f"{label}: {name} connectivity checks did not pass")
                if not all(
                    finite_number(pads.get(key, {}).get("connected_tracks"))
                    for key in ("R1.1", "R1.2", "R1.3", "R1.4", "J1.1", "J1.2", "J2.1", "J2.2")
                ):
                    errors.append(f"{label}: {name} connectivity pad data is incomplete")
                    continue
                if name == "kelvin":
                    if pads["R1.2"]["connected_tracks"] < 1 or pads["R1.3"]["connected_tracks"] < 1:
                        errors.append(f"{label}: kelvin sense pads are not connected")
                    if pads["J2.1"]["net"] != "SENSE_P" or pads["J2.2"]["net"] != "SENSE_N":
                        errors.append(f"{label}: kelvin connector is not on the sense nets")
                else:
                    if pads["R1.2"]["connected_tracks"] != 0 or pads["R1.3"]["connected_tracks"] != 0:
                        errors.append(f"{label}: shared sense pads must remain floating")
                    if pads["J2.1"]["net"] != "FORCE_P" or pads["J2.2"]["net"] != "FORCE_N":
                        errors.append(f"{label}: shared taps are not on the force nets")
    elif kind == "component_coverage":
        if json_data is None:
            errors.append(f"{label}: coverage check without JSON evidence")
        else:
            coverage = json_data.get("component_model_coverage", {})
            if coverage.get("missing_component_detected") is not True:
                errors.append(f"{label}: missing component was not detected")
            if coverage.get("all_models_present") is not True:
                errors.append(f"{label}: one or more component models are missing")
            if coverage.get("missing_sma_detected") is not True:
                errors.append(f"{label}: the missing-SMA fixture was not detected")
            if not finite_number(coverage.get("component_volume_mm3")) or coverage.get(
                "component_volume_mm3"
            ) <= 0:
                errors.append(f"{label}: component volume is not positive")
    elif kind == "slicer":
        if json_data is None:
            errors.append(f"{label}: slicer check without JSON evidence")
        else:
            parts = json_data.get("parts", {})
            if not isinstance(parts, dict) or not parts:
                errors.append(f"{label}: slicer evidence has no parts")
            for name, part in parts.items():
                if not isinstance(part, dict):
                    errors.append(f"{label}: slicer part {name} is not an object")
                    continue
                if not finite_number(part.get("layer_count")) or part["layer_count"] <= 0:
                    errors.append(f"{label}: slicer part {name} has no layers")
                if not finite_number(part.get("filament_g")) or part["filament_g"] <= 0:
                    errors.append(f"{label}: slicer part {name} has no filament")
        for value in check.get("files", []):
            path = resolve(root, value)
            if not path.is_file():
                errors.append(f"{label}: missing slicer output {value}")
            elif path.stat().st_size == 0:
                errors.append(f"{label}: empty slicer output {value}")


def derive_gate(checks: dict, required: list[str]) -> str:
    states = [checks[check_id]["status"] for check_id in required]
    if any(state in FAILED_STATES for state in states):
        return "blocked"
    if any(state in PENDING_STATES for state in states):
        return "partial"
    if all(state in {"passed", "not_applicable"} for state in states):
        return "validated"
    if any(state == "illustrative" for state in states):
        return "illustrative"
    return "available"


def validate_pattern(root: Path, pattern_id: str, entry: dict, strict: bool, errors: list[str]):
    pattern_path = resolve(root, entry["pattern"])
    if not pattern_path.is_file():
        errors.append(f"{pattern_id}: missing pattern {entry['pattern']}")
        return
    try:
        pattern = load_json(pattern_path)
    except Exception as exc:
        errors.append(f"{pattern_id}: invalid pattern JSON: {exc}")
        return
    if pattern.get("id") != pattern_id:
        errors.append(f"{pattern_id}: pattern id is {pattern.get('id')!r}")
    if pattern.get("schema") != "em-pattern/1":
        errors.append(f"{pattern_id}: unexpected pattern schema {pattern.get('schema')!r}")
    if pattern.get("status") != entry["gate"]:
        errors.append(
            f"{pattern_id}: pattern status {pattern.get('status')!r} "
            f"does not match gate {entry['gate']!r}"
        )
    validation = pattern.get("validation", {})
    if validation.get("status") != entry["gate"]:
        errors.append(
            f"{pattern_id}: validation status {validation.get('status')!r} "
            f"does not match gate {entry['gate']!r}"
        )
    if not validation.get("checks"):
        errors.append(f"{pattern_id}: validation has no narrative checks")

    required = entry.get("required_checks", [])
    if not required:
        errors.append(f"{pattern_id}: no required checks")
    if len(required) != len(set(required)):
        errors.append(f"{pattern_id}: duplicate required check")
    for check_id in required:
        if check_id not in entry.get("checks", {}):
            errors.append(f"{pattern_id}: missing required check {check_id}")
    for check_id, check in entry.get("checks", {}).items():
        validate_check(root, pattern_id, check_id, check, errors)

    present = [entry["checks"][check_id]["status"] for check_id in required if check_id in entry["checks"]]
    if len(present) == len(required):
        derived = derive_gate(entry["checks"], required)
        if derived != entry["gate"]:
            errors.append(
                f"{pattern_id}: gate {entry['gate']!r} contradicts checks ({derived!r})"
            )

    files = collect_inputs(root, entry)
    current = [posix(root, path) for path in files]
    if current != entry.get("input_paths"):
        errors.append(
            f"{pattern_id}: input list changed; rebuild the contract or update input_paths"
        )
    missing = [path for path in files if not path.is_file()]
    if missing:
        errors.append(f"{pattern_id}: missing input {missing[0]}")
    else:
        computed = fingerprint(files, root)
        if entry.get("input_fingerprint") != computed:
            errors.append(
                f"{pattern_id}: stale input fingerprint; rebuild the contract "
                "after regenerating evidence"
            )

    if strict and entry["gate"] != "validated":
        errors.append(f"{pattern_id}: strict completion requires validated, got {entry['gate']}")


def build_index(contract: dict) -> dict:
    records = []
    for pattern_id in sorted(contract["patterns"]):
        entry = contract["patterns"][pattern_id]
        evidence = entry.get("evidence")
        checks = {
            check_id: check["status"]
            for check_id, check in entry.get("checks", {}).items()
        }
        evidence_files = []
        if evidence:
            evidence_files.append(evidence)
        for check in entry.get("checks", {}).values():
            evidence_files.extend(check.get("evidence", []))
            evidence_files.extend(report["path"] for report in check.get("reports", []))
        records.append({
            "pattern": pattern_id,
            "gate": entry["gate"],
            "evidence": evidence,
            "input_fingerprint": entry.get("input_fingerprint"),
            "checks": checks,
            "files": sorted(set(evidence_files)),
            "physical_pending": entry.get("physical_pending", []),
        })
    return {
        "schema": "em-evidence-index/2",
        "count": len(records),
        "records": records,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--strict", action="store_true",
                        help="require every pattern gate to be validated")
    parser.add_argument("--write-index", action="store_true",
                        help="rewrite the committed evidence index")
    parser.add_argument("--write-fingerprints", action="store_true",
                        help="refresh input paths and fingerprints in the contract")
    args = parser.parse_args(argv)

    errors: list[str] = []
    try:
        contract = load_json(CONTRACT)
    except Exception as exc:
        print(f"cannot read {CONTRACT}: {exc}", file=sys.stderr)
        return 1
    if contract.get("schema") != "em-evidence-contract/1":
        errors.append(f"contract: unexpected schema {contract.get('schema')!r}")
    if contract.get("fingerprint_algorithm") != FINGERPRINT_ALGORITHM:
        errors.append(
            "contract: fingerprint algorithm is "
            f"{contract.get('fingerprint_algorithm')!r}, expected "
            f"{FINGERPRINT_ALGORITHM!r}"
        )
    if set(contract.get("states", [])) != ALLOWED_STATES:
        errors.append("contract: state list is not canonical")
    if set(contract.get("evidence_classes", [])) != ALLOWED_CLASSES:
        errors.append("contract: evidence class list is not canonical")

    changed = False
    for pattern_id, entry in sorted(contract.get("patterns", {}).items()):
        if args.write_fingerprints:
            files = collect_inputs(ROOT, entry)
            entry["input_paths"] = [posix(ROOT, path) for path in files]
            entry["input_fingerprint"] = fingerprint(files, ROOT)
            changed = True
        validate_pattern(ROOT, pattern_id, entry, args.strict, errors)

    if changed:
        CONTRACT.write_text(json.dumps(contract, indent=2) + "\n", encoding="utf-8")

    index = build_index(contract)
    if args.write_index:
        INDEX.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    else:
        try:
            committed = load_json(INDEX)
        except Exception as exc:
            errors.append(f"evidence index is missing or invalid: {exc}")
        else:
            if committed != index:
                errors.append(
                    "evidence index is stale; run python tools/em_evidence.py --write-index"
                )

    gates = {
        pattern_id: entry["gate"]
        for pattern_id, entry in sorted(contract.get("patterns", {}).items())
    }
    if args.json:
        print(json.dumps({
            "errors": errors,
            "gates": gates,
            "records": index["records"],
        }, indent=2))
    else:
        print(f"evidence_patterns={len(gates)} errors={len(errors)}")
        for pattern_id, gate in gates.items():
            print(f"{pattern_id}: {gate}")
        for error in errors:
            print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
