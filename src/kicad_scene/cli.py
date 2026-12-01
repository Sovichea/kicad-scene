"""Command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from . import libfp, libsym, pcb, project, rules, rules_lib, sch, select
from .part import check as parity_check
from .part import load_spec
from .report import estimate_tokens, findings_text, index_text, report
from .scene import Box, Scene, load_scene_json


def load_any(path) -> Scene:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".kicad_pro":
        return project.load(path)
    if suffix == ".kicad_sch":
        return sch.load(path)
    if suffix == ".kicad_pcb":
        return pcb.load(path)
    if suffix == ".kicad_sym":
        return libsym.load(path)
    if suffix == ".pretty" or path.is_dir():
        return libfp.load(path)
    if suffix == ".kicad_mod":
        return libfp.load(path)
    if suffix == ".json":
        return load_scene_json(path)
    raise SystemExit(f"unsupported input: {path}")


def lint_scene(scene: Scene, options: rules.Options) -> Scene:
    kinds = {doc.kind for doc in scene.docs}
    if kinds and kinds <= {"symbols", "footprints"}:
        return rules_lib.lint(scene, options)
    return rules.lint(scene, options)


def options_from(args) -> rules.Options:
    options = rules.Options()
    for name in ("clearance", "copper_edge", "hole_clearance", "hole_to_hole", "min_drill", "min_silk_text"):
        value = getattr(args, name, None)
        if value is not None:
            setattr(options, name, value)
    options.ignore = set(args.ignore or [])
    options.ignore_uids = set(args.ignore_uid or [])
    return options


def print_findings(scene: Scene, args) -> None:
    if args.format == "json":
        print(json.dumps([finding.to_dict() for finding in scene.sorted_findings()], ensure_ascii=False, indent=1))
    elif args.format == "md":
        print(report(scene))
    else:
        print(findings_text(scene, args.min_severity))


def cmd_build(args) -> int:
    scene = load_any(args.input)
    lint_scene(scene, options_from(args))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    scene.write_json(out / "scene.json", full=True)
    (out / "index.json").write_text(json.dumps(scene.index(), ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    (out / "findings.json").write_text(
        json.dumps([finding.to_dict() for finding in scene.sorted_findings()], ensure_ascii=False, indent=1),
        encoding="utf-8",
        newline="\n",
    )
    (out / "findings.txt").write_text(findings_text(scene, "info"), encoding="utf-8", newline="\n")
    (out / "report.md").write_text(report(scene), encoding="utf-8", newline="\n")
    (out / "scene.kicadscn").write_text(scene.dsl(), encoding="utf-8", newline="\n")
    print(index_text(scene))
    print()
    print(f"wrote {out / 'scene.json'}, {out / 'report.md'} and {out / 'scene.kicadscn'}")
    return 0


def cmd_lint(args) -> int:
    scene = load_any(args.input)
    lint_scene(scene, options_from(args))
    print_findings(scene, args)
    errors = sum(1 for finding in scene.findings if finding.severity == "error")
    return 1 if errors and not args.no_fail else 0


def cmd_lib(args) -> int:
    scene = load_any(args.input)
    rules_lib.lint(scene, options_from(args))
    print_findings(scene, args)
    return 0


def cmd_part(args) -> int:
    symbol_path, symbol_name = _split_ref(args.symbol)
    footprint_path, footprint_name = _split_ref(args.footprint)
    symbol_scene = libsym.load(symbol_path)
    footprint_scene = libfp.load(footprint_path)
    result = parity_check(symbol_scene, symbol_name, footprint_scene, footprint_name, load_spec(args.spec))
    if args.format == "json":
        print(json.dumps(result.to_dict(), indent=1))
    else:
        print(f"symbol {result.symbol}  pins {len(result.symbol_pins)}")
        print(f"footprint {result.footprint}  pads {len(result.footprint_pads)}")
        if not result.issues:
            print("parity: ok")
        for issue in result.issues:
            print(f"{issue['severity']:<5} {issue['message']}")
    return 0 if result.ok else 1


def _split_ref(value: str):
    if ":" not in value:
        raise SystemExit(f"expected path:name, got {value!r}")
    path, name = value.rsplit(":", 1)
    return path, name


def cmd_zoom(args) -> int:
    scene = load_any(args.input)
    if not scene.findings:
        lint_scene(scene, options_from(args))
    if args.near:
        center = select.resolve_center(scene, args.near)
        area = select.area_around(center, args.radius)
    else:
        area = select.parse_area(args.area, scene.docs[0]) or scene.docs[0].bbox()
    print(select.zoom(scene, area, args.doc, args.limit))
    return 0


def cmd_map(args) -> int:
    scene = load_any(args.input)
    doc = args.doc or scene.docs[0].name
    area = select.parse_area(args.area, scene.doc(doc))
    print(select.ascii_map(scene, doc, area, args.width))
    return 0


def cmd_tokens(args) -> int:
    scene = load_any(args.input)
    lint_scene(scene, options_from(args))
    payloads = {
        "index": index_text(scene),
        "findings": findings_text(scene, "info"),
        "report": report(scene),
        "scene dsl": scene.dsl(),
        "scene json": json.dumps(scene.to_dict(full=True), ensure_ascii=False, separators=(",", ":")),
    }
    if args.near:
        center = select.resolve_center(scene, args.near)
        payloads["zoom"] = select.zoom(scene, select.area_around(center, args.radius))
    print(f"{'surface':<12} {'chars':>9} {'est tokens':>10}")
    for name, text in payloads.items():
        print(f"{name:<12} {len(text):>9} {estimate_tokens(text):>10}")
    return 0


def cmd_diff(args) -> int:
    before = load_scene_json(args.before)
    after = load_scene_json(args.after)
    before_items = {item.uid: item for item in before.items}
    after_items = {item.uid: item for item in after.items}
    added = [item for uid, item in after_items.items() if uid not in before_items]
    removed = [item for uid, item in before_items.items() if uid not in after_items]
    moved = []
    for uid in before_items.keys() & after_items.keys():
        old = before_items[uid]
        new = after_items[uid]
        if (old.box.rounded(2) != new.box.rounded(2)) or old.text != new.text:
            moved.append((old, new))
    before_findings = {finding.id: finding for finding in before.findings}
    after_findings = {finding.id: finding for finding in after.findings}
    new_findings = [finding for fid, finding in after_findings.items() if fid not in before_findings]
    resolved = [finding for fid, finding in before_findings.items() if fid not in after_findings]
    lines = [f"added {len(added)}  removed {len(removed)}  changed {len(moved)}  new findings {len(new_findings)}  resolved {len(resolved)}"]
    for item in added[:args.limit]:
        lines.append(f"+ {item.kind:<10} {item.label():<24} {item.box.rounded(2)}")
    for item in removed[:args.limit]:
        lines.append(f"- {item.kind:<10} {item.label():<24} {item.box.rounded(2)}")
    for old, new in moved[:args.limit]:
        lines.append(f"~ {old.kind:<10} {old.label():<24} {old.box.rounded(2)} -> {new.box.rounded(2)}")
    for finding in new_findings[:args.limit]:
        lines.append(f"! {finding.id} {finding.rule} {finding.doc}: {finding.message}")
    for finding in resolved[:args.limit]:
        lines.append(f"* {finding.id} {finding.rule} resolved")
    print("\n".join(lines))
    return 0


def cmd_verify(args) -> int:
    scene = load_any(args.input)
    lint_scene(scene, options_from(args))
    print(f"project {scene.project}")
    print(f"documents {len(scene.docs)}  items {sum(len(doc.items) for doc in scene.docs)}  findings {len(scene.findings)}  errors {len(scene.errors)}")
    if "pin_endpoints" in scene.meta:
        print(f"visible pins {scene.meta['pin_endpoints']['visible']}  matched {scene.meta['pin_endpoints']['matched']}  ratio {scene.meta.get('pin_match_ratio')}")
    for doc in scene.docs:
        if doc.kind == "board":
            print(f"board {doc.name}  footprints {sum(1 for item in doc.items if item.kind == 'footprint')}  pads {sum(1 for item in doc.items if item.kind == 'pad')}")
    for error in scene.errors[:10]:
        print(f"parse error: {error}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kicad-scene", description="KiCad design geometry as text and findings.")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(command):
        command.add_argument("input", help="KiCad project, schematic, board, symbol library or footprint library")
        command.add_argument("--format", choices=("text", "json", "md"), default="text")
        command.add_argument("--min-severity", choices=("error", "warn", "info"), default="info")
        command.add_argument("--ignore", action="append", default=[])
        command.add_argument("--ignore-uid", action="append", default=[])
        command.add_argument("--clearance", type=float)
        command.add_argument("--copper-edge", dest="copper_edge", type=float)
        command.add_argument("--hole-clearance", dest="hole_clearance", type=float)
        command.add_argument("--hole-to-hole", dest="hole_to_hole", type=float)
        command.add_argument("--min-drill", dest="min_drill", type=float)
        command.add_argument("--min-silk-text", dest="min_silk_text", type=float)

    build = sub.add_parser("build", help="write the scene, findings and report")
    common(build)
    build.add_argument("-o", "--output")
    build.set_defaults(func=cmd_build)

    lint = sub.add_parser("lint", help="print findings")
    common(lint)
    lint.add_argument("--no-fail", action="store_true")
    lint.set_defaults(func=cmd_lint)

    lib = sub.add_parser("lib", help="review a symbol or footprint library")
    common(lib)
    lib.set_defaults(func=cmd_lib)

    part = sub.add_parser("part", help="check symbol and footprint parity")
    part.add_argument("--symbol", required=True, help="path:SymbolName")
    part.add_argument("--footprint", required=True, help="path:FootprintName")
    part.add_argument("--spec", help="pin map JSON")
    part.add_argument("--format", choices=("text", "json"), default="text")
    part.set_defaults(func=cmd_part)

    zoom = sub.add_parser("zoom", help="text view of a region")
    common(zoom)
    zoom.add_argument("--near", help="reference, text or x,y")
    zoom.add_argument("--radius", type=float, default=12.0)
    zoom.add_argument("--area", help="x,y,w,h")
    zoom.add_argument("--doc")
    zoom.add_argument("--limit", type=int, default=400)
    zoom.set_defaults(func=cmd_zoom)

    ascii_map = sub.add_parser("map", help="coarse ASCII layout")
    common(ascii_map)
    ascii_map.add_argument("--doc")
    ascii_map.add_argument("--area", help="x,y,w,h")
    ascii_map.add_argument("--width", type=int, default=96)
    ascii_map.set_defaults(func=cmd_map)

    tokens = sub.add_parser("tokens", help="measure the text surfaces")
    common(tokens)
    tokens.add_argument("--near")
    tokens.add_argument("--radius", type=float, default=12.0)
    tokens.set_defaults(func=cmd_tokens)

    diff = sub.add_parser("diff", help="compare two scene JSON files")
    diff.add_argument("before")
    diff.add_argument("after")
    diff.add_argument("--limit", type=int, default=40)
    diff.set_defaults(func=cmd_diff)

    verify = sub.add_parser("verify", help="print parser self-checks")
    common(verify)
    verify.set_defaults(func=cmd_verify)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "build" and not getattr(args, "output", None):
        path = Path(args.input)
        args.output = str(Path("outputs") / path.stem)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
