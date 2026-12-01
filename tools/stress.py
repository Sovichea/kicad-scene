"""Load and lint a corpus of KiCad projects and libraries.

Example:

    python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/demos" \
        "C:/Program Files/KiCad/10.0/share/kicad/symbols" \
        "C:/Program Files/KiCad/10.0/share/kicad/footprints"
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kicad_scene import libfp, libsym, pcb, project, rules, rules_lib, sch  # noqa: E402
from kicad_scene.scene import Box  # noqa: E402


def targets(root: Path):
    if root.is_file():
        yield root
        return
    projects = {path.parent for path in root.rglob("*.kicad_pro")}
    for path in sorted(root.rglob("*")):
        suffix = path.suffix.lower()
        if suffix == ".kicad_pro":
            yield path
        elif suffix == ".kicad_pcb" and path.parent not in projects:
            yield path
        elif suffix == ".kicad_sym":
            yield path
        elif suffix == ".pretty" and path.is_dir():
            yield path
        elif suffix == ".kicad_mod" and not any(part.endswith(".pretty") for part in path.parts):
            yield path


def load_and_lint(path: Path):
    suffix = path.suffix.lower()
    start = time.perf_counter()
    if suffix == ".kicad_pro":
        scene = project.load(path)
        rules.lint(scene)
    elif suffix == ".kicad_pcb":
        scene = pcb.load(path)
        rules.lint(scene)
    elif suffix == ".kicad_sym":
        scene = libsym.load(path)
        rules_lib.lint(scene)
    elif suffix == ".kicad_mod":
        scene = libfp.load(path)
        rules_lib.lint(scene)
    elif suffix == ".pretty":
        scene = libfp.load(path)
        rules_lib.lint(scene)
    else:
        raise ValueError(f"unsupported {path}")
    return scene, time.perf_counter() - start


def main(argv):
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("roots", nargs="*")
    parser.add_argument("--output", default="outputs/stress")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args(argv)
    roots = args.roots or [r"C:/Program Files/KiCad/10.0/share/kicad/demos"]
    results = []
    for root in map(Path, roots):
        for path in targets(root):
            if args.limit and len(results) >= args.limit:
                break
            record = {"path": str(path), "kind": path.suffix.lower(), "ok": False}
            try:
                scene, seconds = load_and_lint(path)
                counts = Counter(finding.rule for finding in scene.findings)
                items = sum(len(doc.items) for doc in scene.docs)
                record.update(
                    {
                        "ok": True,
                        "seconds": round(seconds, 3),
                        "docs": len(scene.docs),
                        "items": items,
                        "findings": len(scene.findings),
                        "errors": len(scene.errors),
                        "error_sample": scene.errors[:3],
                        "rules": dict(counts.most_common(8)),
                    }
                )
                print(f"ok   {seconds:6.2f}s {items:6} items {len(scene.findings):5} findings  {path}", flush=True)
            except Exception as error:
                record["exception"] = f"{type(error).__name__}: {error}"
                print(f"FAIL {path}: {record['exception']}", flush=True)
            results.append(record)
        if args.limit and len(results) >= args.limit:
            break
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    (output / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    ok = sum(1 for record in results if record["ok"])
    print(f"\n{ok}/{len(results)} loaded", flush=True)
    _summary(results, output / "summary.md")
    return 0 if ok == len(results) else 1


def _summary(results, path: Path):
    lines = ["# Stress corpus", "", f"- targets: {len(results)}", f"- loaded: {sum(1 for r in results if r['ok'])}", ""]
    lines.append("| target | kind | items | findings | parse errors | seconds |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: |")
    for record in results:
        if not record.get("ok"):
            lines.append(f"| {Path(record['path']).name} | {record['kind']} | - | - | FAIL | - |")
            continue
        lines.append(
            f"| {Path(record['path']).name} | {record['kind']} | {record.get('items', 0)} | "
            f"{record.get('findings', 0)} | {record.get('errors', 0)} | {record.get('seconds', 0)} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
