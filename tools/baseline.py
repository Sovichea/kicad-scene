"""Record a reproducible baseline of the scene parser and lint surfaces.

Run with the system Python:

    python tools/baseline.py

The output is `outputs/baseline/baseline.json` plus a Markdown summary.  It
reads existing validation/stress artifacts when they are present and measures
representative targets directly.  It never writes to a KiCad design.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
import tracemalloc
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kicad_scene import libfp, libsym, pcb, project, rules, rules_lib, sch  # noqa: E402
from kicad_scene.report import estimate_tokens, findings_text, index_text, report  # noqa: E402

KICAD = Path(r"C:/Program Files/KiCad/10.0")
DEFAULT_TARGETS = [
    ("ct200h", Path(r"C:/Users/Sovichea/Documents/esp32h2-obd2-ct200h/kicad/ct200h-dongle.kicad_pro")),
    ("brd4270b-sch", ROOT / "demo/brd4270b/brd4270b.kicad_sch"),
    ("brd4270b-pcb", ROOT / "demo/brd4270b/brd4270b.kicad_pcb"),
    ("kicad-vme-wren", Path(r"C:/Program Files/KiCad/10.0/share/kicad/demos/vme-wren/vme-wren.kicad_pro")),
    ("kicad-stm32h7-symbols", Path(r"C:/Program Files/KiCad/10.0/share/kicad/symbols/MCU_ST_STM32H7.kicad_sym")),
    ("kicad-bga-footprints", Path(r"C:/Program Files/KiCad/10.0/share/kicad/footprints/Package_BGA.pretty")),
]


def load_any(path: Path):
    suffix = path.suffix.lower()
    if suffix == ".kicad_pro":
        return project.load(path), rules.lint
    if suffix == ".kicad_sch":
        return sch.load(path), rules.lint
    if suffix == ".kicad_pcb":
        return pcb.load(path), rules.lint
    if suffix == ".kicad_sym":
        return libsym.load(path), rules_lib.lint
    if suffix == ".pretty" or path.is_dir():
        return libfp.load(path), rules_lib.lint
    raise ValueError(f"unsupported baseline target: {path}")


def measure(label: str, path: Path):
    record = {"label": label, "path": str(path), "available": path.exists()}
    if not path.exists():
        return record
    tracemalloc.start()
    start = time.perf_counter()
    try:
        scene, lint = load_any(path)
        lint(scene, rules.Options())
        elapsed = time.perf_counter() - start
        _, peak = tracemalloc.get_traced_memory()
        findings = Counter(f"{finding.rule}/{finding.severity}" for finding in scene.findings)
        record.update(
            {
                "ok": True,
                "seconds": round(elapsed, 3),
                "peak_mb": round(peak / (1024 * 1024), 2),
                "docs": len(scene.docs),
                "items": sum(len(doc.items) for doc in scene.docs),
                "findings": len(scene.findings),
                "findings_by_rule": dict(sorted(findings.items())),
                "parse_errors": len(scene.errors),
            }
        )
        payloads = {
            "index": index_text(scene),
            "findings": findings_text(scene, "info", limit=max(1, len(scene.findings))),
            "report": report(scene),
            "dsl": scene.dsl(),
        }
        if record["items"] <= 50000:
            payloads["json"] = json.dumps(scene.to_dict(full=True), ensure_ascii=False, separators=(",", ":"))
        else:
            record["json_skipped"] = "target has more than 50,000 items"
        record["tokens"] = {name: estimate_tokens(text) for name, text in payloads.items()}
        record["chars"] = {name: len(text) for name, text in payloads.items()}
    except Exception as exc:  # pragma: no cover - diagnostic path
        record.update({"ok": False, "error": repr(exc), "seconds": round(time.perf_counter() - start, 3)})
    finally:
        tracemalloc.stop()
    return record


def git_revision() -> dict:
    try:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip()
        return {"head": head, "dirty": bool(dirty)}
    except Exception as exc:  # pragma: no cover
        return {"error": repr(exc)}


def versions() -> dict:
    result = {"python": platform.python_version(), "platform": platform.platform()}
    cli = KICAD / "bin/kicad-cli.exe"
    if cli.exists():
        try:
            result["kicad_cli"] = subprocess.check_output([str(cli), "version"], text=True).strip()
        except Exception as exc:
            result["kicad_cli_error"] = repr(exc)
    try:
        import pcbnew  # type: ignore

        result["pcbnew"] = pcbnew.Version()
    except Exception:
        result["pcbnew"] = "not available in this interpreter"
    return result


def existing_validation() -> dict | None:
    path = ROOT / "outputs/baseline/validation-ct200h/validation.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def existing_stress() -> dict:
    result = {}
    for name in ("stress-demos", "stress-symbols", "stress-footprints"):
        path = ROOT / f"outputs/baseline/{name}/results.json"
        if not path.exists():
            continue
        records = json.loads(path.read_text(encoding="utf-8"))
        result[name] = {
            "targets": len(records),
            "loaded": sum(1 for record in records if record.get("ok")),
            "items": sum(record.get("items", 0) for record in records),
            "findings": sum(record.get("findings", 0) for record in records),
            "parse_errors": sum(record.get("errors", 0) for record in records),
            "seconds": round(sum(record.get("seconds", 0) for record in records), 1),
        }
    return result


def markdown(payload: dict) -> str:
    lines = ["# Baseline", "", f"- git: `{payload['git'].get('head')}` dirty={payload['git'].get('dirty')}"]
    for key, value in payload["versions"].items():
        lines.append(f"- {key}: {value}")
    lines.append("")
    lines.append("## Targets")
    lines.append("")
    lines.append("| target | items | findings | errors | seconds | peak MB | index tokens | findings tokens |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for record in payload["targets"]:
        if not record.get("ok"):
            lines.append(f"| {record['label']} | - | - | - | - | - | - | - |")
            continue
        tokens = record.get("tokens", {})
        lines.append(
            f"| {record['label']} | {record['items']} | {record['findings']} | {record['parse_errors']} | "
            f"{record['seconds']} | {record['peak_mb']} | {tokens.get('index', '-')} | {tokens.get('findings', '-')} |"
        )
    if payload.get("validation"):
        validation = payload["validation"]
        lines.extend(
            [
                "",
                "## CT200h validation",
                "",
                f"- documents: {validation['documents']}",
                f"- items: {validation['items']}",
                f"- pins: {validation['pin_endpoints']['matched']}/{validation['pin_endpoints']['visible']}",
                f"- pads: {validation['geometry']['pads']} max error {validation['geometry']['pad_max_error']} mm",
                f"- refs: {validation['geometry']['visible_refs']} max error {validation['geometry']['ref_text_max_error']} mm",
                f"- DRC: {validation['drc']['matched']}/{validation['drc']['total']}",
                f"- text overlaps: {validation['text_overlaps']['matched']}/{validation['text_overlaps']['truth']}",
            ]
        )
    if payload.get("stress"):
        lines.extend(["", "## Stress corpus", "", "| corpus | targets | loaded | items | findings | errors | seconds |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"])
        for name, entry in payload["stress"].items():
            lines.append(
                f"| {name} | {entry['targets']} | {entry['loaded']} | {entry['items']} | {entry['findings']} | "
                f"{entry['parse_errors']} | {entry['seconds']} |"
            )
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="outputs/baseline")
    parser.add_argument("--target", action="append", default=[])
    args = parser.parse_args(argv)
    targets = [(Path(value).stem, Path(value)) for value in args.target] if args.target else DEFAULT_TARGETS
    payload = {
        "git": git_revision(),
        "versions": versions(),
        "targets": [measure(label, path) for label, path in targets],
        "validation": existing_validation(),
        "stress": existing_stress(),
    }
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    (output / "baseline.json").write_text(json.dumps(payload, indent=1), encoding="utf-8", newline="\n")
    text = markdown(payload)
    (output / "baseline.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
