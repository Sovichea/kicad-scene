"""Deterministic tool-surface benchmark for spatial queries and probe.

This measures engine time and agent-facing tokens.  It is not an AI-model
benchmark; model trials require a separate harness and identical instructions.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kicad_scene import pcb, probe, project, rules, select, spatial  # noqa: E402
from kicad_scene.report import estimate_tokens, findings_text  # noqa: E402

DEMO = ROOT / "demo/brd4270b/brd4270b.kicad_pcb"
CT200H = Path(r"C:/Users/Sovichea/Documents/esp32h2-obd2-ct200h/kicad/ct200h-dongle.kicad_pro")


def options_for(path: Path) -> rules.Options:
    values, _, _, _ = project.design_rules(path)
    options = rules.Options()
    for key, value in values.items():
        setattr(options, key, value)
    return options


def timed(func):
    start = time.perf_counter()
    text = func()
    return text, round(time.perf_counter() - start, 4)


def run(path: Path, near: str, pair: tuple[str, str]):
    scene = pcb.load(path) if path.suffix == ".kicad_pcb" else project.load(path)
    options = options_for(path)
    rules.lint(scene, options)
    target = select.resolve_item(scene, near)
    other = select.resolve_item(scene, pair[0])
    second = select.resolve_item(scene, pair[1])
    records = {}

    def add(label, func):
        text, seconds = timed(func)
        records[label] = {
            "chars": len(text),
            "tokens": estimate_tokens(text),
            "seconds": seconds,
            "preview": text.splitlines()[:4],
        }

    add("lint", lambda: findings_text(scene, "info", limit=max(1, len(scene.findings))))
    add("zoom", lambda: select.zoom(scene, select.area_around(target.box.center, 10), limit=120))
    add("nearest", lambda: spatial.nearest_text(target, spatial.nearest(scene, target, limit=5, layers=("F.Cu",))))
    add("distance", lambda: spatial.distance_text(spatial.measure(other, second)))
    add("space", lambda: spatial.space_text(target, *spatial.space(scene, target, radius=8, width=2, height=1, layer="F.SilkS", limit=5), 2, 1, "F.SilkS"))
    probe_target = select.resolve_item(scene, near)
    probe_result = probe.probe(scene, probe_target, at=(55, 40), options=options)
    add("probe", lambda: probe.probe_text(probe_result))
    return records


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="outputs/benchmark")
    args = parser.parse_args(argv)
    payload = {"demo": run(DEMO, "U1", ("C12", "C13")), "ct200h": run(CT200H, "U1", ("U1.1", "C1.1"))}
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    (output / "query-benchmark.json").write_text(json.dumps(payload, indent=1), encoding="utf-8", newline="\n")
    lines = ["# Query benchmark", "", "| design | surface | chars | est tokens | seconds |", "| --- | --- | ---: | ---: | ---: |"]
    for design, records in payload.items():
        for surface, record in records.items():
            lines.append(f"| {design} | {surface} | {record['chars']} | {record['tokens']} | {record['seconds']} |")
    (output / "query-benchmark.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
