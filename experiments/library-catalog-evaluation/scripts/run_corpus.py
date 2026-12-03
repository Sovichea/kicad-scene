#!/usr/bin/env python3
"""Compile and validate a complete installed KiCad library corpus.

The report intentionally contains compact evidence only. The generated catalog
stays outside Git history.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:
    import psutil
except ImportError:  # pragma: no cover - optional measurement dependency
    psutil = None


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def run_measured(command: list[str], cwd: Path, log_path: Path) -> dict:
    start = time.perf_counter()
    peak_rss = 0
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with log_path.open("w", encoding="utf-8", newline="\n") as log:
            process = subprocess.Popen(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, text=True)
            while process.poll() is None:
                if psutil is not None:
                    try:
                        root = psutil.Process(process.pid)
                        rss = root.memory_info().rss
                        for child in root.children(recursive=True):
                            rss += child.memory_info().rss
                        peak_rss = max(peak_rss, rss)
                    except psutil.Error:
                        pass
                time.sleep(0.2)
    except FileNotFoundError:
        return {
            "command": command,
            "exit_code": 127,
            "elapsed_seconds": round(time.perf_counter() - start, 3),
            "peak_rss_bytes": None,
            "log": str(log_path),
            "error": f"command not found: {command[0]}",
        }
    return {
        "command": command,
        "exit_code": process.returncode,
        "elapsed_seconds": round(time.perf_counter() - start, 3),
        "peak_rss_bytes": peak_rss or None,
        "log": str(log_path),
    }


def run_capture(command: list[str], cwd: Path) -> dict:
    start = time.perf_counter()
    try:
        result = subprocess.run(command, cwd=cwd, text=True, capture_output=True, check=False)
    except FileNotFoundError:
        return {
            "command": command,
            "exit_code": 127,
            "elapsed_seconds": round(time.perf_counter() - start, 3),
            "stdout": "",
            "stderr": f"command not found: {command[0]}",
        }
    return {
        "command": command,
        "exit_code": result.returncode,
        "elapsed_seconds": round(time.perf_counter() - start, 3),
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


def inventory(root: Path) -> dict:
    symbols = root / "symbols"
    footprints = root / "footprints"
    packed = sorted(symbols.glob("*.kicad_sym")) if symbols.is_dir() else []
    unpacked = sorted(path for path in symbols.glob("*.kicad_symdir") if path.is_dir()) if symbols.is_dir() else []
    legacy = sorted(symbols.glob("*.lib")) if symbols.is_dir() else []
    pretty = sorted(path for path in footprints.glob("*.pretty") if path.is_dir()) if footprints.is_dir() else []
    footprint_files = sorted(path for folder in pretty for path in folder.glob("*.kicad_mod"))
    return {
        "symbols": {
            "packed_libraries": len(packed),
            "unpacked_libraries": len(unpacked),
            "legacy_libraries": len(legacy),
            "source_bytes": sum(path.stat().st_size for path in packed),
            "packed_examples": [path.name for path in packed[:5]],
            "unpacked_examples": [path.name for path in unpacked[:5]],
        },
        "footprints": {
            "libraries": len(pretty),
            "source_files": len(footprint_files),
            "source_bytes": sum(path.stat().st_size for path in footprint_files),
        },
        "unsupported": {
            "legacy_symbol_files": len(legacy),
            "non_conventional_symbol_entries": len([p for p in symbols.iterdir() if p.is_file() and p.suffix not in (".kicad_sym", ".lib")]) if symbols.is_dir() else 0,
            "non_pretty_footprint_entries": len([p for p in footprints.iterdir() if p.is_file()]) if footprints.is_dir() else 0,
        },
    }


def object_records(output: Path) -> dict:
    root = output / "api/v1"
    manifest = load_json(root / "manifest.json")
    records = {"symbols": [], "footprints": []}
    for kind in ("symbols", "footprints"):
        category = load_json(root / manifest["indexes"][kind]["path"])
        for library in category["libraries"]:
            index = load_json(root / library["path"])
            records[kind].extend(index["items"])
    return {"root": root, "manifest": manifest, "records": records}


def object_path(root: Path, record: dict) -> Path:
    return root / record["path"]


def analyze_catalog(output: Path, sample_size: int) -> dict:
    loaded = object_records(output)
    root, manifest, records = loaded["root"], loaded["manifest"], loaded["records"]
    rng = random.Random(20261203)
    symbol_records = records["symbols"]
    footprint_records = records["footprints"]
    all_records = symbol_records + footprint_records

    inherited = [record for record in symbol_records if "extends" in record]
    inheritance = {"total": len(inherited), "resolved": 0, "unresolved": [], "pinless": [], "native_extends_missing": []}
    for record in inherited:
        base_id = record["extends"]
        base_rel = record.get("base_scene")
        if not base_rel:
            inheritance["unresolved"].append({"id": record["id"], "base": base_id, "reason": "missing base_scene"})
            continue
        base_path = root / base_rel
        if not base_path.is_file():
            inheritance["unresolved"].append({"id": record["id"], "base": base_id, "reason": "base_scene file missing"})
            continue
        base = load_json(base_path)
        if base.get("id") != base_id:
            inheritance["unresolved"].append({"id": record["id"], "base": base_id, "reason": f"base id mismatch: {base.get('id')}"})
            continue
        derived = load_json(object_path(root, record))
        pins = sum(len(group.get("pins", [])) for group in derived.get("geometry", {}).get("groups", []))
        if pins == 0:
            inheritance["pinless"].append(record["id"])
        extends_text = f'(extends "{base_id.split(":", 1)[-1]}")'
        if extends_text not in derived.get("native", {}).get("text", ""):
            inheritance["native_extends_missing"].append(record["id"])
        inheritance["resolved"] += 1

    sample = rng.sample(all_records, min(sample_size, len(all_records))) if all_records else []
    native = {"sampled": len(sample), "hash_mismatches": [], "missing": []}
    retrieval = []
    for record in sample:
        path = object_path(root, record)
        if not path.is_file():
            native["missing"].append(record["id"])
            continue
        start = time.perf_counter()
        obj = load_json(path)
        retrieval.append(time.perf_counter() - start)
        payload = obj.get("native", {})
        text = payload.get("text", "")
        if sha256_bytes(text.encode("utf-8")) != payload.get("sha256"):
            native["hash_mismatches"].append(record["id"])
    retrieval.sort()
    if retrieval:
        def percentile(value: float) -> float:
            return retrieval[min(len(retrieval) - 1, max(0, int(round(value * (len(retrieval) - 1)))))]
        retrieval_summary = {
            "samples": len(retrieval),
            "mean_ms": round(sum(retrieval) / len(retrieval) * 1000, 3),
            "median_ms": round(percentile(0.5) * 1000, 3),
            "p95_ms": round(percentile(0.95) * 1000, 3),
            "max_ms": round(retrieval[-1] * 1000, 3),
        }
    else:
        retrieval_summary = {"samples": 0}

    footprint_by_id = {record["id"]: record for record in footprint_records}
    pairs = [record for record in symbol_records if record.get("footprint") in footprint_by_id]
    pair_sample = rng.sample(pairs, min(sample_size, len(pairs))) if pairs else []
    pin_pad = {"candidates": len(pairs), "sampled": len(pair_sample), "matches": 0, "mismatches": [], "read_errors": []}
    for record in pair_sample:
        try:
            symbol = load_json(object_path(root, record))
            footprint = load_json(object_path(root, footprint_by_id[record["footprint"]]))
            symbol_pins = sorted({pin["number"] for group in symbol.get("geometry", {}).get("groups", []) for pin in group.get("pins", []) if pin.get("number")})
            pad_numbers = sorted(set(footprint.get("geometry", {}).get("pad_numbers", [])))
            if symbol_pins == pad_numbers:
                pin_pad["matches"] += 1
            elif len(pin_pad["mismatches"]) < 20:
                pin_pad["mismatches"].append({"symbol": record["id"], "footprint": record["footprint"], "symbol_pins": symbol_pins, "footprint_pads": pad_numbers})
        except (OSError, ValueError, KeyError) as exc:
            if len(pin_pad["read_errors"]) < 20:
                pin_pad["read_errors"].append({"symbol": record["id"], "error": str(exc)})

    sources = load_json(root / manifest["sources"]["path"]) if "sources" in manifest else {"files": []}
    return {
        "catalog_id": manifest.get("catalog_id"),
        "schema": manifest.get("schema"),
        "compiler_version": manifest.get("compiler_version"),
        "source_version": manifest.get("source_version"),
        "counts": manifest.get("counts"),
        "source_files": len(sources.get("files", [])),
        "inheritance": inheritance,
        "native_preservation": native,
        "retrieval": retrieval_summary,
        "pin_pad": pin_pad,
    }


def authoring_check(output: Path) -> dict:
    script = """
import {openCatalog} from './packages/authoring/catalog-node.mjs';
import {renderLibraryObject} from './packages/renderer/dist/index.js';
const catalog = openCatalog(process.argv[1]);
const ids = ['Device:R', 'MCU_Microchip_ATmega:ATmega328P-P', 'Connector_Generic:Conn_01x06'];
const symbols = ids.map(id => {
  const symbol = catalog.symbol(id);
  const pins = symbol.object.geometry.groups.flatMap(group => group.pins).length;
  const render = renderLibraryObject(symbol.object, {unit: 1, style: 1, padding: 0, showFields: false});
  return {id, pins, svg: render.svg.startsWith('<svg'), bounds: render.bounds};
});
const pair = catalog.pair('MCU_Microchip_ATmega:ATmega328P-P', 'Package_DIP:DIP-28_W7.62mm');
console.log(JSON.stringify({symbols, pair}));
"""
    result = run_capture(["node", "--input-type=module", "-e", script, str(output / "api/v1")], Path.cwd())
    if result["exit_code"] == 0 and result["stdout"]:
        try:
            result["result"] = json.loads(result["stdout"].splitlines()[-1])
        except json.JSONDecodeError:
            pass
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kicad-root", default="C:/Program Files/KiCad/10.0/share/kicad")
    parser.add_argument("--output", required=True, help="new catalog output directory")
    parser.add_argument("--report-dir", default="experiments/library-catalog-evaluation")
    parser.add_argument("--source-version", default="kicad-10.0.8-installed")
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--sample-size", type=int, default=200)
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--skip-verify", action="store_true")
    parser.add_argument("--skip-render", action="store_true")
    parser.add_argument("--skip-authoring", action="store_true")
    args = parser.parse_args()

    root = Path(args.kicad_root).resolve()
    output = Path(args.output).resolve()
    report_dir = Path(args.report_dir).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    work_dir = output.parent / (output.name + "-validation")
    work_dir.mkdir(parents=True, exist_ok=True)
    repo = Path.cwd()
    report = {
        "schema": "library-corpus-validation/1",
        "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "os": f"{platform.system()} {platform.release()} {platform.machine()}",
        "python": sys.version.split()[0],
        "kicad_root": str(root),
        "source_version": args.source_version,
        "inventory": inventory(root),
    }

    version = run_capture([args.kicad_cli, "version"], repo)
    report["kicad_version"] = version["stdout"] or version["stderr"]
    report["kicad_version_command"] = version

    if not args.skip_build:
        build = run_measured([
            sys.executable, "-m", "kicad_scene", "library", "build",
            "--symbols", str(root / "symbols"),
            "--footprints", str(root / "footprints"),
            "--output", str(output),
            "--source-version", args.source_version,
        ], repo, work_dir / "build.log")
        report["build"] = build
        if build["exit_code"] != 0:
            write_json(report_dir / "report.json", report)
            print(json.dumps({"status": "build_failed", "exit_code": build["exit_code"], "log": build["log"]}, indent=2))
            return 2

    build_report_path = output / "build-report.json"
    if build_report_path.is_file():
        report["build_report"] = load_json(build_report_path)
    report["output_bytes"] = sum(path.stat().st_size for path in output.rglob("*") if path.is_file())

    if not args.skip_verify:
        verify = run_measured([sys.executable, "-m", "kicad_scene", "library", "verify", str(output)], repo, work_dir / "verify.log")
        report["verify"] = verify
        if verify["exit_code"] != 0:
            write_json(report_dir / "report.json", report)
            print(json.dumps({"status": "verify_failed", "exit_code": verify["exit_code"], "log": verify["log"]}, indent=2))
            return 2

    report["catalog"] = analyze_catalog(output, args.sample_size)

    if not args.skip_render:
        render_report_path = work_dir / "render.json"
        render = run_measured(["node", "tools/check_library_rendering.mjs", str(output), str(render_report_path)], repo, work_dir / "render.log")
        report["renderer"] = render
        if render_report_path.is_file():
            rendered = load_json(render_report_path)
            report["renderer"]["summary"] = {
                "counts": rendered.get("counts"),
                "error_count": rendered.get("error_count"),
                "warning_categories": len(rendered.get("warnings", {})),
                "elapsed_seconds": rendered.get("elapsed_seconds"),
                "error_examples": rendered.get("errors", [])[:10],
            }

    if not args.skip_authoring:
        report["authoring"] = authoring_check(output)
    report["provenance"] = {
        "symbols": "https://gitlab.com/kicad/libraries/kicad-symbols",
        "footprints": "https://gitlab.com/kicad/libraries/kicad-footprints",
        "license": "KiCad official libraries are distributed under CC BY-SA 4.0 with the KiCad Libraries Exception; verify upstream notices before redistribution.",
        "local_license_files": [str(path) for path in (root / "symbols").glob("*LICENSE*")] + [str(path) for path in (root / "footprints").glob("*LICENSE*")],
    }
    report["limitations"] = [
        "The installed KiCad 10.0.8 corpus contains packed .kicad_sym libraries only; no installed .kicad_symdir corpus was available. Unpacked support is covered by the constructed regression fixture.",
        "Declared symbol-to-footprint links are associations, not electrical compatibility or pin-pad parity guarantees. The sample reports mismatches without changing source libraries.",
        "The renderer check validates SVG envelopes, bounds and warnings; it does not claim native eeschema visual equivalence.",
        "3D models are not copied. Project-local and private libraries are outside this installed-corpus run.",
        "No generated catalog is committed or published. Only compact reports and scripts belong in the repository.",
    ]
    report["recommendations"] = [
        "Freeze library-object/1 after reviewing inheritance and pin-pad mismatch examples; do not change preserved native text.",
        "Keep source-version user supplied and retain per-file SHA-256 inventory for provenance.",
        "Treat custom pad and graphic projection coverage as a separate fidelity gate before public catalog publication.",
        "Audit upstream KiCad library licensing and attribution in the distribution repository before publishing any catalog.",
    ]

    write_json(report_dir / "report.json", report)
    print(json.dumps({
        "status": "complete",
        "catalog_id": report.get("catalog", {}).get("catalog_id"),
        "counts": report.get("catalog", {}).get("counts"),
        "output_bytes": report.get("output_bytes"),
        "build_seconds": report.get("build", {}).get("elapsed_seconds"),
        "verify_seconds": report.get("verify", {}).get("elapsed_seconds"),
        "renderer_errors": report.get("renderer", {}).get("summary", {}).get("error_count"),
        "report": str(report_dir / "report.json"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
