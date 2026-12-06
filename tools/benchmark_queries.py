"""Deterministic tool-surface benchmark for spatial queries and probe.

This measures engine time and agent-facing tokens.  It is not an AI-model
benchmark; model trials require a separate harness and identical instructions.

The probe timing deliberately includes ``probe.probe()`` itself, not only the
report formatter.  Every surface is repeated; the report records median and
95th-percentile engine time, peak Python memory, scene size and output tokens.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kicad_scene import pcb, probe, project, rules, select, spatial, suggestion  # noqa: E402
from kicad_scene.report import estimate_tokens, findings_text  # noqa: E402

DEMO = ROOT / "tests/fixtures/native/minimal.kicad_pcb"
SUGGEST_FIXTURE = ROOT / "tests/fixtures/suggest/suggest.kicad_pcb"


def options_for(path: Path) -> rules.Options:
    values, sources, warnings, unsupported = project.design_rules(path)
    options = rules.Options()
    for key, value in values.items():
        setattr(options, key, value)
    options.sources.update(sources)
    options.warnings.extend(warnings)
    options.unsupported.extend(unsupported)
    return options


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * fraction))))
    return ordered[index]


def total_memory_gb() -> float | None:
    try:
        if os.name == "nt":
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("length", ctypes.c_ulong),
                    ("memory_load", ctypes.c_ulong),
                    ("total_phys", ctypes.c_ulonglong),
                    ("avail_phys", ctypes.c_ulonglong),
                    ("total_page_file", ctypes.c_ulonglong),
                    ("avail_page_file", ctypes.c_ulonglong),
                    ("total_virtual", ctypes.c_ulonglong),
                    ("avail_virtual", ctypes.c_ulonglong),
                    ("avail_extended_virtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.length = ctypes.sizeof(MemoryStatus)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return round(status.total_phys / (1024**3), 1)
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        return round(pages * page_size / (1024**3), 1)
    except Exception:
        return None


def kicad_version() -> str | None:
    candidates = [os.environ.get("KICAD_CLI"), r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            try:
                return subprocess.check_output([candidate, "version"], text=True, timeout=10).strip()
            except Exception:
                return None
    return None


def revision() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=10).strip()
    except Exception:
        return "unknown"


def source_fingerprint(path: Path) -> dict:
    data = path.read_bytes()
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def measure(engine, formatter, repeat: int) -> dict:
    engine_times: list[float] = []
    format_times: list[float] = []
    text = ""
    detail = None
    for _ in range(repeat):
        start = time.perf_counter()
        result = engine()
        engine_times.append(time.perf_counter() - start)
        start = time.perf_counter()
        text = formatter(result)
        format_times.append(time.perf_counter() - start)
        detail = result
    # Memory is measured in a separate traced run so tracing overhead does not
    # inflate the reported engine time.
    tracemalloc.start()
    instance = engine()
    text = formatter(instance)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return {
        "engine_seconds_median": round(statistics.median(engine_times), 6),
        "engine_seconds_p95": round(percentile(engine_times, 0.95), 6),
        "format_seconds_median": round(statistics.median(format_times), 6),
        "peak_bytes": peak,
        "chars": len(text),
        "tokens": estimate_tokens(text),
        "preview": text.splitlines()[:4],
        "repetitions": repeat,
        "timing_method": "untraced engine and formatter; peak memory from one traced run",
        "_detail": detail,
    }


def cold_cli(path: Path, command: list[str], repeat: int) -> dict:
    times: list[float] = []
    text = ""
    for _ in range(repeat):
        start = time.perf_counter()
        result = subprocess.run(
            [sys.executable, "-m", "kicad_scene", *command],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )
        times.append(time.perf_counter() - start)
        text = result.stdout + result.stderr
    return {
        "seconds_median": round(statistics.median(times), 4),
        "seconds_p95": round(percentile(times, 0.95), 4),
        "chars": len(text),
        "tokens": estimate_tokens(text),
        "repetitions": repeat,
    }


def resolve_target(scene, near: str):
    try:
        return select.resolve_item(scene, near)
    except LookupError:
        for item in scene.items:
            if item.kind == "footprint" and item.ref:
                return item
    raise SystemExit(f"no resolvable target {near!r}")


def resolve_pair(scene, pair: tuple[str, str]):
    try:
        return select.resolve_item(scene, pair[0]), select.resolve_item(scene, pair[1])
    except LookupError:
        pads = [item for item in scene.items if item.kind == "pad"]
        if len(pads) >= 2:
            return pads[0], pads[1]
        texts = [item for item in scene.items if item.kind in ("text", "field")]
        if pads and texts:
            return pads[0], texts[0]
    raise SystemExit(f"no resolvable pair {pair!r}")


def run(path: Path, near: str, pair: tuple[str, str], probe_at: tuple[float, float], probe_rotation: float, repeat: int) -> dict:
    scene = pcb.load(path) if path.suffix == ".kicad_pcb" else project.load(path)
    options = options_for(path)
    rules.lint(scene, options)
    target = resolve_target(scene, near)
    first, second = resolve_pair(scene, pair)
    labels = {"near": target.label(), "pair": [first.label(), second.label()]}
    records: dict[str, dict] = {}

    def lint_engine():
        scene.findings = []
        rules.lint(scene, options)
        return scene

    def add(label, engine, formatter):
        record = measure(engine, formatter, repeat)
        detail = record.pop("_detail", None)
        if label == "space" and detail is not None:
            record["candidates_checked"] = detail[1]
            record["candidates_returned"] = len(detail[0])
        if label == "probe" and detail is not None:
            record["probe_evaluations"] = len(detail.review.changes)
        if label == "suggest" and detail is not None:
            record["status"] = detail.status
            record["checks"] = detail.checks
            record["candidates_returned"] = len(detail.suggestions)
        records[label] = record

    add("lint", lint_engine, lambda result: findings_text(result, "info", limit=max(1, len(result.findings))))
    add("zoom", lambda: select.zoom(scene, select.area_around(target.box.center, 10), limit=120), lambda text: text)
    add("nearest", lambda: spatial.nearest(scene, target, limit=5, layers=("F.Cu",)), lambda result: spatial.nearest_text(target, result))
    add("distance", lambda: spatial.measure(first, second), lambda result: spatial.distance_text(result))
    add(
        "space",
        lambda: spatial.space(scene, target, radius=8, width=2, height=1, layer="F.SilkS", limit=5),
        lambda result: spatial.space_text(target, result[0], result[1], 2, 1, "F.SilkS"),
    )
    add(
        "probe",
        lambda: probe.probe(scene, target, at=probe_at, rotation=probe_rotation, options=options),
        lambda result: probe.probe_text(result),
    )
    supported = [
        finding
        for finding in scene.findings
        if finding.rule in suggestion.SUPPORTED_RULES and any(scene.item(uid) for uid in finding.uids)
    ]
    if supported:
        add(
            "suggest",
            lambda: suggestion.evaluate(scene, supported[0], options, radius=2.0, step=1.0),
            lambda result: suggestion.suggest_text(
                supported[0],
                list(result.suggestions),
                result.checks,
                status=result.status,
                detail=result.detail,
            ),
        )
    cold_repeat = min(3, repeat)
    records["cold_cli_lint"] = cold_cli(path, ["lint", str(path), "--no-fail"], cold_repeat)
    records["cold_cli_nearest"] = cold_cli(
        path, ["nearest", str(path), "--ref", target.ref or near, "--layer", "F.Cu", "--limit", "5"], cold_repeat
    )
    return {
        "design": str(path),
        "source": source_fingerprint(path),
        "items": sum(len(doc.items) for doc in scene.docs),
        "findings": len(scene.findings),
        "rules": options.describe(),
        "labels": labels,
        "surfaces": records,
    }


def run_suggest_fixture(repeat: int) -> dict:
    """A stable design with one representative finding for each board text rule."""
    path = SUGGEST_FIXTURE
    scene = pcb.load(path)
    options = rules.Options()
    rules.lint(scene, options)
    supported = [
        finding
        for finding in scene.findings
        if finding.rule in suggestion.SUPPORTED_RULES and finding.rule.startswith("PCB-")
    ]
    if not supported:
        return {"design": str(path), "source": source_fingerprint(path), "error": "no supported suggestions"}
    finding = supported[0]
    record = measure(
        lambda: suggestion.evaluate(scene, finding, options, radius=5.0, step=1.0),
        lambda result: suggestion.suggest_text(
            finding,
            list(result.suggestions),
            result.checks,
            status=result.status,
            detail=result.detail,
        ),
        repeat,
    )
    detail = record.pop("_detail", None)
    record["status"] = detail.status if detail is not None else ""
    record["checks"] = detail.checks if detail is not None else 0
    record["candidates_returned"] = len(detail.suggestions) if detail is not None else 0
    return {
        "design": str(path),
        "source": source_fingerprint(path),
        "items": sum(len(doc.items) for doc in scene.docs),
        "findings": len(scene.findings),
        "finding": finding.id,
        "rule": finding.rule,
        "surfaces": {"suggest": record},
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", action="append", default=[], help="KiCad project or board; defaults to a small native regression fixture")
    parser.add_argument("--near", default="R1")
    parser.add_argument("--pair", default="R1,R2")
    parser.add_argument("--probe-at", default="12,12")
    parser.add_argument("--probe-rotation", type=float, default=90.0)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--output", default="outputs/benchmark")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be >= 1")
    projects = [Path(value).resolve() for value in args.project] if args.project else [DEMO]
    probe_at = tuple(float(value) for value in args.probe_at.split(","))
    pair = tuple(value.strip() for value in args.pair.split(","))
    payload = {
        "metadata": {
            "revision": revision(),
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "processor": platform.processor() or platform.machine(),
            "cpu_count": os.cpu_count(),
            "memory_gb": total_memory_gb(),
            "kicad": kicad_version(),
            "repetitions": args.repeat,
            "parameters": {
                "near": args.near,
                "pair": list(pair),
                "probe_at": list(probe_at),
                "probe_rotation": args.probe_rotation,
            },
        },
        "designs": [run(path, args.near, pair, probe_at, args.probe_rotation, args.repeat) for path in projects],
        "suggest_design": run_suggest_fixture(args.repeat),
    }
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    (output / "query-benchmark.json").write_text(json.dumps(payload, indent=1), encoding="utf-8", newline="\n")
    lines = ["# Query benchmark", "", f"Revision: `{payload['metadata']['revision']}`", "", "| design | surface | median s | p95 s | peak bytes | chars | est tokens |", "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    designs = [*payload["designs"], payload["suggest_design"]]
    for design in designs:
        for surface, record in design.get("surfaces", {}).items():
            lines.append(
                f"| {Path(design['design']).name} | {surface} | {record.get('engine_seconds_median', record.get('seconds_median'))} | "
                f"{record.get('engine_seconds_p95', record.get('seconds_p95'))} | {record.get('peak_bytes', '-')} | {record['chars']} | {record['tokens']} |"
            )
    (output / "query-benchmark.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
