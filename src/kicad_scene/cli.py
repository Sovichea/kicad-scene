"""Command line interface."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

from . import (
    constraint_bundle,
    erc,
    fill_io,
    libfp,
    libsym,
    native,
    pagelayout,
    pcb,
    pcb_export,
    pcb_model,
    project,
    rules,
    rules_lib,
    sch,
    select,
    spatial,
)
from . import drc as drc_mod
from . import library as library_mod
from . import manufacturer as manufacturer_mod
from . import netlist as netlist_mod
from . import parity as parity_mod
from . import probe as probe_mod
from . import review as review_mod
from . import suggestion as suggestion_mod
from .part import check as parity_check
from .part import load_spec
from .report import estimate_tokens, findings_text, index_text, report
from .scene import Scene, SnapshotError, load_scene_json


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


def options_from(args, path=None) -> rules.Options:
    options = rules.Options()
    if path is not None:
        values, sources, warnings, unsupported = project.design_rules(path)
        for key, value in values.items():
            setattr(options, key, value)
        options.sources.update(sources)
        options.warnings.extend(warnings)
        options.unsupported.extend(unsupported)
    for name in ("clearance", "copper_edge", "hole_clearance", "hole_to_hole", "min_drill", "min_silk_text"):
        value = getattr(args, name, None)
        if value is not None:
            setattr(options, name, value)
            options.sources[name] = "cli"
    options.ignore = set(args.ignore or [])
    options.ignore_uids = set(args.ignore_uid or [])
    return options


def lint_with_options(scene: Scene, options: rules.Options) -> Scene:
    scene.meta["rule_config"] = options.describe()
    return lint_scene(scene, options)


def print_findings(scene: Scene, args) -> None:
    if args.format == "json":
        print(json.dumps([finding.to_dict() for finding in scene.sorted_findings()], ensure_ascii=False, indent=1))
    elif args.format == "md":
        print(report(scene))
    else:
        print(findings_text(scene, args.min_severity))


def strict_check(scene: Scene, operation: str) -> int:
    """Return 3 when strict mode cannot support the requested operation."""
    policy = scene.analysis_policy(operation)
    if not policy["blocking"]:
        return 0
    detail = policy["errors"] or policy["unsupported"] or policy["approximations"]
    print(
        f"incomplete analysis for {operation}: {policy['status']} ({len(detail)} item(s))",
        file=sys.stderr,
    )
    return 3



def cmd_build(args) -> int:
    scene = load_any(args.input)
    if getattr(args, "page_layout", None):
        pagelayout.apply_to_scene(scene, args.page_layout)
    lint_with_options(scene, options_from(args, args.input))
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
    if getattr(args, "strict", False):
        code = strict_check(scene, "build")
        if code:
            return code
        return 1 if any(finding.severity == "error" for finding in scene.findings) else 0
    return 0


def cmd_lint(args) -> int:
    scene = load_any(args.input)
    if getattr(args, "page_layout", None):
        pagelayout.apply_to_scene(scene, args.page_layout)
    lint_with_options(scene, options_from(args, args.input))
    print_findings(scene, args)
    if getattr(args, "strict", False):
        code = strict_check(scene, "lint")
        if code:
            return code
    errors = sum(1 for finding in scene.findings if finding.severity == "error")
    return 1 if errors and not args.no_fail else 0


def cmd_lib(args) -> int:
    scene = load_any(args.input)
    rules_lib.lint(scene, options_from(args, args.input))
    print_findings(scene, args)
    if getattr(args, "strict", False):
        code = strict_check(scene, "lint")
        if code:
            return code
    return 0


def _audit_output(result, output):
    text = json.dumps(result, indent=2) + "\n"
    if output:
        Path(output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return {"pass": 0, "fail": 1, "incomplete": 3}[result["status"]]


def cmd_package_check(args) -> int:
    from . import package_check
    return _audit_output(package_check.audit(args.input, args.procurement), args.output)


def cmd_placement_optimize(args) -> int:
    from .routing.placement import optimize_placement
    source, output, report_path = map(Path, (args.input, args.output, args.report))
    if len({p.resolve() for p in (source, output, report_path, Path(args.intent))}) != 4:
        raise ValueError("placement input, intent, candidate and report must be distinct")
    board = json.loads(source.read_text(encoding="utf-8"))
    intent = json.loads(Path(args.intent).read_text(encoding="utf-8"))
    candidate, report = optimize_placement(board, intent)
    output.write_text(json.dumps(candidate, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "winner", "baseline_links", "joined_links", "required_links")}))
    return 0 if report["status"] == "accepted" else 1


def cmd_group_audit(args) -> int:
    from .routing.group import audit_group
    from .routing.geometry import validate
    board = json.loads(Path(args.input).read_text(encoding="utf-8"))
    validate(board)
    intent = json.loads(Path(args.intent).read_text(encoding="utf-8"))
    route_report = json.loads(Path(args.route_report).read_text(encoding="utf-8"))
    reports = {r["id"]:r for r in route_report.get("groups") or []}
    results = []
    for spec in intent.get("groups") or []:
        result = reports.get(spec["id"])
        if result is None:
            results.append({"id":spec["id"],"status":"incomplete","reason":"missing group report"})
        else:
            results.append(audit_group(board,spec,result,require_final=True))
    status = ("fail" if any(r["status"]=="blocked" for r in results) else
              "incomplete" if not results or any(r["status"]!="accepted" for r in results) else "pass")
    return _audit_output({"schema":"pcb-group-audit/1","status":status,"groups":results},args.output)


def cmd_pair_audit(args) -> int:
    from . import pair_audit
    board = json.loads(Path(args.input).read_text(encoding="utf-8"))
    intent = json.loads(Path(args.intent).read_text(encoding="utf-8"))
    return _audit_output(pair_audit.audit(board, intent), args.output)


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
        lint_with_options(scene, options_from(args, args.input))
    if getattr(args, "strict", False):
        code = strict_check(scene, "query")
        if code:
            return code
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
    lint_with_options(scene, options_from(args, args.input))
    if getattr(args, "strict", False):
        code = strict_check(scene, "query")
        if code:
            return code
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
        if old.semantic_fingerprint() != new.semantic_fingerprint():
            moved.append((old, new))
    before_findings = {finding.id: finding for finding in before.findings}
    after_findings = {finding.id: finding for finding in after.findings}
    warnings = review_mod.snapshot_warnings(before, after)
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
    changes = review_mod.classify(before, after)
    counts = {status: 0 for status in review_mod.STATUS_ORDER}
    for change in changes:
        counts[change.status] += 1
    lines.append(
        "finding changes: "
        + "  ".join(f"{status} {counts[status]}" for status in ("new", "worsened", "improved", "resolved", "unchanged"))
    )
    for warning in warnings:
        lines.append(f"warning: {warning}")
    lines.append("hint: use `kicad-scene review before.json after.json` for measurement-aware changes")
    print("\n".join(lines))
    return 0


def cmd_review(args) -> int:
    before = load_scene_json(args.before)
    after = load_scene_json(args.after)
    result = review_mod.review(
        before,
        after,
        sheets=args.sheet,
        layers=args.layer,
        refs=args.ref,
        changed_only=args.changed,
        known_overhangs=args.known_overhang,
        margin=args.margin,
        linear_tolerance=args.tolerance,
        area_tolerance=args.area_tolerance,
    )
    if args.format == "json":
        print(json.dumps(review_mod.review_dict(result), ensure_ascii=False, indent=1))
    elif args.format == "md":
        print(review_mod.review_md(result, limit=args.limit))
    else:
        text = review_mod.review_text(result, expand=args.expand, geometry=args.geometry, limit=args.limit)
        print(text)
        if args.tokens:
            full = findings_text(after, "info", limit=max(1, len(after.findings)))
            focused_tokens = estimate_tokens(text)
            full_tokens = estimate_tokens(full)
            ratio = focused_tokens / full_tokens if full_tokens else 0.0
            print(f"tokens: review {focused_tokens}  full lint {full_tokens}  ratio {ratio:.1%}")
    if args.strict:
        for label, entry in (("before", before), ("after", after)):
            policy = entry.analysis_policy("review")
            if policy["blocking"]:
                print(
                    f"incomplete {label} snapshot: {policy['status']} ({len(policy['errors'] or policy['unsupported'] or policy['approximations'])} item(s))",
                    file=sys.stderr,
                )
                return 3
        if result.regressions:
            print(f"regressions: {len(result.regressions)}", file=sys.stderr)
            return 4
    return 0


def cmd_nearest(args) -> int:
    scene = load_any(args.input)
    if not scene.findings:
        lint_with_options(scene, options_from(args, args.input))
    if getattr(args, "strict", False):
        code = strict_check(scene, "query")
        if code:
            return code
    try:
        target = select.resolve_item(scene, args.ref, args.doc)
    except LookupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    neighbors = spatial.nearest(
        scene,
        target,
        limit=args.limit,
        layers=args.layer,
        kinds=args.kind,
        nets=args.net,
        doc=args.doc,
        exclude_descendants=not args.include_descendants,
    )
    if args.format == "json":
        print(json.dumps(
            {
                "target": target.label(),
                "uid": target.uid,
                "neighbors": [
                    {"label": entry.item.label(), "kind": entry.item.kind, "layer": entry.item.layer, "distance": entry.distance}
                    for entry in neighbors
                ],
            },
            indent=1,
        ))
    else:
        print(spatial.nearest_text(target, neighbors))
    return 0


def cmd_distance(args) -> int:
    scene = load_any(args.input)
    if getattr(args, "strict", False):
        code = strict_check(scene, "query")
        if code:
            return code
    try:
        first = select.resolve_item(scene, args.from_ref)
        second = select.resolve_item(scene, args.to_ref)
    except LookupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = spatial.measure(first, second)
    if args.format == "json":
        print(json.dumps(result, indent=1))
    else:
        print(spatial.distance_text(result))
    return 0


def cmd_space(args) -> int:
    scene = load_any(args.input)
    if not scene.findings:
        lint_with_options(scene, options_from(args, args.input))
    if getattr(args, "strict", False):
        code = strict_check(scene, "query")
        if code:
            return code
    try:
        target = select.resolve_item(scene, args.near, args.doc)
    except LookupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    candidates, checked = spatial.space(
        scene,
        target,
        radius=args.radius,
        width=args.width,
        height=args.height,
        layer=args.layer,
        limit=args.limit,
        step=args.step,
        clearance=args.clearance if args.clearance is not None else 0.2,
        edge_clearance=args.edge_clearance,
        exclude_uids=args.exclude_uid,
    )
    if args.format == "json":
        print(json.dumps(
            {
                "target": target.label(),
                "checked": checked,
                "candidates": [
                    {
                        "x": candidate.x,
                        "y": candidate.y,
                        "width": candidate.width,
                        "height": candidate.height,
                        "clearance": candidate.clearance,
                        "obstacles": [
                            {"label": item.label(), "kind": item.kind, "distance": distance}
                            for item, distance in candidate.obstacles
                        ],
                    }
                    for candidate in candidates
                ],
            },
            indent=1,
        ))
    else:
        print(spatial.space_text(target, candidates, checked, args.width, args.height, args.layer))
    return 0


def cmd_probe(args) -> int:
    scene = load_any(args.input)
    options = options_from(args, args.input)
    lint_with_options(scene, options)
    if getattr(args, "strict", False):
        code = strict_check(scene, "probe")
        if code:
            return code
    try:
        target = select.resolve_item(scene, args.ref, args.doc)
    except LookupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    at = None
    if args.at:
        try:
            values = [float(value) for value in args.at.split(",")]
        except ValueError as exc:
            print(f"error: --at must be x,y: {exc}", file=sys.stderr)
            return 2
        if len(values) != 2:
            print("error: --at must be x,y", file=sys.stderr)
            return 2
        at = (values[0], values[1])
    try:
        result = probe_mod.probe(scene, target, at=at, rotation=args.rotation, options=options)
    except probe_mod.ProbeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(probe_mod.probe_dict(result), indent=1))
    else:
        print(probe_mod.probe_text(result))
    return 0


def cmd_suggest(args) -> int:
    scene = load_any(args.input)
    options = options_from(args, args.input)
    lint_with_options(scene, options)
    if getattr(args, "strict", False):
        code = strict_check(scene, "suggest")
        if code:
            return code
    matches = [finding for finding in scene.findings if finding.id.startswith(args.finding)]
    if not matches:
        print(f"error: no finding matches {args.finding!r}", file=sys.stderr)
        return 2
    if len(matches) > 1:
        print(f"error: finding prefix is ambiguous ({len(matches)} matches)", file=sys.stderr)
        return 2
    outcome = suggestion_mod.evaluate(
        scene,
        matches[0],
        options,
        limit=args.limit,
        radius=args.radius,
        step=args.step,
        max_checks=args.max_checks,
    )
    if outcome.status == suggestion_mod.INCOMPLETE:
        print(f"error: {outcome.detail}", file=sys.stderr)
        return 3
    if outcome.status == suggestion_mod.UNSUPPORTED:
        print(f"error: {outcome.detail}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(outcome.to_dict(), indent=1))
    else:
        print(
            suggestion_mod.suggest_text(
                matches[0],
                list(outcome.suggestions),
                outcome.checks,
                status=outcome.status,
                detail=outcome.detail,
            )
        )
    return 0


def cmd_erc(args) -> int:
    try:
        result = erc.check(args.input)
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    print(json.dumps(result, indent=1) if args.format == "json" else erc.report_text(result))
    return erc.exit_code(result, args.strict)


def cmd_netlist(args) -> int:
    result = netlist_mod.build(args.input)
    if args.format == "text":
        text = (
            f"netlist {result['project']}: {result['sheets']} sheets, "
            f"{len(result['components'])} components, {len(result['nets'])} nets, "
            f"{sum(len(net['pins']) for net in result['nets'])} pins"
        )
        if result["unsupported"]:
            text += f", {len(result['unsupported'])} unsupported"
    else:
        text = json.dumps(result, indent=1)
    if args.output:
        Path(args.output).write_text(text + ("\n" if not text.endswith("\n") else ""), encoding="utf-8")
    else:
        print(text)
    return 3 if args.strict and result["unsupported"] else 0


def cmd_parity(args) -> int:
    result = parity_mod.check(args.input, board_path=args.board)
    text = json.dumps(result, indent=1) if args.format == "json" else parity_mod.report_text(result)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return parity_mod.exit_code(result, args.strict)


def cmd_drc(args) -> int:
    overrides = {
        key: value for key, value in {
            "clearance": args.clearance,
            "track_width": args.min_track_width,
            "via_diameter": args.min_via_diameter,
            "via_drill": args.min_via_drill,
            "edge_clearance": args.copper_edge,
            "hole_clearance": args.hole_clearance,
            "hole_to_hole": args.hole_to_hole,
            "pth_drill": args.min_drill,
            "text_height": args.min_silk_text,
        }.items() if value is not None
    }
    result = drc_mod.check(
        args.input,
        board_path=args.board,
        manufacturer_name=args.manufacturer,
        profile_id=args.profile,
        stackup_id=args.stackup,
        dataset_path=args.dataset,
        overrides=overrides,
        refill_zones=args.refill_zones,
        require_current_zones=args.require_current_zones,
    )
    text = json.dumps(result, indent=1) if args.format == "json" else drc_mod.report_text(result)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return drc_mod.exit_code(result, args.strict)


def cmd_export_native(args) -> int:
    from . import constraints, zone_fill

    if args.native_source:
        from .routing.native_writeback import writeback

        if (args.fill or args.project or args.schematic or args.native_netlist or args.place_references
                or args.rules_file or args.copper_finish or args.allow_placeholder_footprints
                or args.title != "kicad-scene export"):
            raise ValueError("native source writeback cannot regenerate project assets or fills")
        planes = None
        if args.plane_intent:
            from .routing.plane_intent import read_intent
            planes = read_intent(args.plane_intent)
        result = writeback(
            args.input, args.native_source, args.output, required_planes=planes, manufacturer_name=args.manufacturer,
            profile_id=args.profile, stackup_id=args.stackup, dataset_path=args.dataset,
            preserve_fill=args.preserve_native_fill, native_bare_testpads=args.native_bare_testpad,
        )
        print(json.dumps(result, indent=1) if args.format == "json" else
              f"wrote add-only native candidate to {result['output']}; run native refill, DRC and parity")
        return 0
    if args.preserve_native_fill or args.native_bare_testpad or args.plane_intent:
        raise ValueError("native projection options require --native-source")

    board = pcb_model.load(args.input)
    catalog, profile, stackup, _selection = drc_mod._manufacturer(
        Path(args.input), None, args.manufacturer, args.profile, args.stackup, args.dataset,
        project_context=board.project_context,
    )
    resolver = constraints.ConstraintResolver(
        args.input, catalog=catalog, profile=profile, stackup=stackup,
        board_rules=board.rules, project_context=board.project_context, board=board,
    )
    if args.fill:
        report = zone_fill.fill(board, resolver)
        zone_fill.apply(board, report)
    project_rules = pcb_export.project_rules(resolver)
    result = pcb_export.write_native(
        args.input, board, args.output, schematic=args.schematic,
        project=args.project, title=args.title, project_rules=project_rules,
        allow_missing_footprints=args.allow_placeholder_footprints,
        stackup=stackup, copper_finish=args.copper_finish, rules_file=args.rules_file,
        native_netlist=args.native_netlist,
        place_references=args.place_references,
    )
    verification = drc_mod.check(
        args.output, board_path=args.output,
        manufacturer_name=args.manufacturer, profile_id=args.profile,
        stackup_id=args.stackup, dataset_path=args.dataset,
    )
    result["verification"] = verification
    text = json.dumps(result, indent=1) if args.format == "json" else (
        f"exported {result['footprints']} footprints, {result['pads']} pads, "
        f"{result['tracks']} tracks and {result['vias']} vias to {result['output']}\n"
        f"verification {verification['status']}: {verification['summary']['findings']} findings, "
        f"{verification['summary']['open_nets']} open nets, {verification['summary']['shorts']} shorts"
    )
    print(text)
    return drc_mod.exit_code(verification, strict=True)


def cmd_constraints(args) -> int:
    board, bundle = constraint_bundle.load_context(
        args.input,
        manufacturer_name=args.manufacturer,
        profile_id=args.profile,
        stackup_id=args.stackup,
        dataset_path=args.dataset,
        board_path=args.board,
    )
    if args.check:
        saved = json.loads(Path(args.check).read_text(encoding="utf-8"))
        _board, resolver = constraint_bundle.resolver_context(
            args.input,
            manufacturer_name=args.manufacturer,
            profile_id=args.profile,
            stackup_id=args.stackup,
            dataset_path=args.dataset,
            board_path=args.board,
        )
        result = constraint_bundle.freshness(saved, board, resolver)
        text = json.dumps(result, indent=1, sort_keys=True)
        if args.output:
            Path(args.output).write_text(text + "\n", encoding="utf-8")
        else:
            print(text)
        return 0 if result["status"] == "fresh" else 3
    text = json.dumps(bundle, indent=1, sort_keys=True)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


def _compact_route_report(report: dict) -> dict:
    audit = report.get("audit") or {}
    return {
        "schema": report.get("schema"),
        "status": report.get("status"),
        "reason": report.get("reason"),
        "net": report.get("net"),
        "terminals": report.get("terminals"),
        "baseline_digest": report.get("baseline_digest"),
        "candidate_digest": report.get("candidate_digest"),
        "constraints_fingerprint": report.get("constraints_fingerprint"),
        "required_links": audit.get("required_links"),
        "completed_links": audit.get("joined_links"),
        "open_nets": report.get("open_nets"),
        "findings": len(audit.get("findings", [])),
        "tracks": report.get("tracks"),
        "vias": report.get("vias"),
        "path_length_mm": report.get("path_length_mm"),
        "cost": report.get("cost"),
        "feasible_candidates": report.get("feasible_candidates"),
        "passes": report.get("passes"),
        "attempts": report.get("attempts"),
        "provisional_planes": report.get("provisional_planes"),
        **({"native_plane_intent": report["native_plane_intent"]} if "native_plane_intent" in report else {}),
        "repairs": report.get("repairs"),
        "branches": report.get("branches"),
        "allowed_nets": report.get("allowed_nets"),
        "changed_zones": report.get("changed_zones"),
        "electrical_requalification_required": report.get("electrical_requalification_required"),
        "groups": report.get("groups"),
        "fanout": report.get("fanout"),
        "fanout_report": report.get("fanout_report"),
        "workflow_guard_verified": report.get("workflow_guard_verified", False),
        "fill": report.get("fill"),
        "verification": report.get("verification"),
        "checkpoint": report.get("checkpoint"),
        "review_svg": report.get("review_svg"),
        "kernel": report.get("kernel"),
        "backend": report.get("backend"),
        "output": report.get("output"),
        "unsupported": report.get("unsupported", []),
    }


def cmd_route(args) -> int:
    from . import constraint_bundle, fill_io, pcb_model, zone_fill
    try:
        from .routing import (
            RoutingUnavailable, apply, digest, evaluate, kernel_info,
            load_kernel, normalize_board_intent, normalize_branch_intent,
            route_board, verify_candidate,
        )
    except ImportError as error:
        print(f"route: routing capability unavailable: {error}", file=sys.stderr)
        return 2

    source = Path(args.input)
    intent_path = Path(args.intent) if args.intent else None
    if bool(args.milestone_ledger) != bool(args.routing_phase) or (args.milestone_ledger and not args.checkpoint):
        print("route: milestone ledger and routing phase must be used together with --checkpoint", file=sys.stderr)
        return 2
    output = Path(args.output)
    plane_path = Path(args.plane_intent) if args.plane_intent else None
    if plane_path and (args.audit or (not args.prepare and args.backend != "freerouting")):
        print("--plane-intent supports native preparation and Freerouting batch only", file=sys.stderr)
        return 2
    if plane_path and plane_path.resolve() in {p.resolve() for p in
            (output, Path(args.report) if args.report else output)}:
        print("plane intent cannot be overwritten by routing output", file=sys.stderr)
        return 2
    review_svg = output.with_suffix(".review.svg") if args.checkpoint or args.audit_review else None
    if args.backend == "freerouting" and not (args.prepare or args.audit) and (args.checkpoint or args.no_verify or args.fill or args.kernel or args.kernel_backend != "auto"):
        print("Freerouting requires verified batch routing; checkpoint, no-verify, fill and kernel options require explicit --backend bounded (experimental); use the separate fill command for Freerouting", file=sys.stderr)
        return 2
    if args.backend == "freerouting" and not (args.prepare or args.audit) and (output.exists() or (args.report and Path(args.report).exists())):
        print("Freerouting requires new output and report paths", file=sys.stderr)
        return 2
    if args.audit_review and (not args.audit or args.checkpoint):
        print("route --audit-review requires --audit, not --checkpoint", file=sys.stderr)
        return 2
    if args.checkpoint:
        if args.audit or args.no_verify or args.allow_partial or args.fill or not args.report or output.suffix.lower() != ".json":
            print("route checkpoint requires a JSON output and report; incompatible with audit, no-verify, allow-partial and fill", file=sys.stderr)
            return 2
        targets = [output, Path(args.report), review_svg]
        if args.fanout_plan:
            targets.extend([output.with_suffix(".fanout.json"), output.with_suffix(".fanout.svg")])
        if len({p.resolve() for p in targets}) != len(targets) or any(p.exists() for p in targets):
            print("route checkpoint requires distinct, new output/report/review paths", file=sys.stderr)
            return 2
    if args.native_bare_testpad and not args.prepare:
        print("route --native-bare-testpad requires --prepare", file=sys.stderr)
        return 2
    if args.preserve_fill and not args.prepare:
        print("route --preserve-fill requires --prepare", file=sys.stderr)
        return 2
    if args.prepare:
        if (args.intent or args.audit or args.checkpoint or args.audit_review or args.fill
                or args.no_verify or args.allow_partial or args.report
                or output.suffix.lower() != ".json" or output.exists()):
            print("route --prepare requires a native input and a new JSON output; no routing or audit flags", file=sys.stderr)
            return 2
        try:
            from .routing.native_input import prepare_native
            raw = prepare_native(source, manufacturer_name=args.manufacturer, profile_id=args.profile,
                                 stackup_id=args.stackup, dataset_path=args.dataset,
                                 preserve_fill=args.preserve_fill,
                                 native_bare_testpads=args.native_bare_testpad)
            plane_status = {}
            if plane_path:
                from .routing.plane_intent import SCHEMA, read_intent, require_projection
                planes = read_intent(plane_path)
                plane_status["native_plane_intent"] = require_projection(raw, planes)
                raw["native_plane_intent"] = {"schema": SCHEMA, "planes": planes}
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(raw, indent=2, allow_nan=False) + "\n")
        except (ValueError, OSError, json.JSONDecodeError) as error:
            print(f"route --prepare: {error}", file=sys.stderr)
            return 2
        print(json.dumps({"status": "prepared", "output": str(output), "digest": digest(raw),
                          "constraints_fingerprint": raw["constraints_fingerprint"],
                          "parts": len(raw["parts"]), "pads": len(raw["pads"]),
                          "limitations": raw["native_source"]["limitations"], **plane_status}, indent=1))
        return 0
    if source.suffix.lower() != ".json":
        print("route requires pcb-geometry/1 JSON; use route --prepare for native PCB/project input", file=sys.stderr)
        return 2
    if args.audit:
        from .routing import audit
        if output.resolve() == source.resolve():
            print("route audit output must not overwrite the input", file=sys.stderr)
            return 2
        try:
            raw = json.loads(source.read_text(encoding="utf-8"))
            result = audit(raw)
            if args.audit_review:
                from .routing.checkpoint import checkpoint_state, render_review
                if output.exists() or review_svg.exists() or output.resolve() == review_svg.resolve():
                    raise ValueError("audit review requires new, distinct JSON and SVG paths")
                result["routing_state"] = checkpoint_state(raw, raw, result, result)
                review_svg.parent.mkdir(parents=True, exist_ok=True)
                review_svg.write_text(render_review(raw, result["routing_state"]), encoding="utf-8")
                result["review_svg"] = str(review_svg)
        except (ValueError, OSError, json.JSONDecodeError) as error:
            print(f"route: {error}", file=sys.stderr)
            return 2
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                          encoding="utf-8")
        print(json.dumps({
            "status": "clean" if not result["findings"] else "violations",
            "joined_links": result["joined_links"],
            "required_links": result["required_links"],
            "findings": len(result["findings"]),
            "output": str(output),
        }, indent=1))
        return 0 if not result["findings"] else 1
    if intent_path is None:
        print("route requires --intent unless --audit is used", file=sys.stderr)
        return 2
    protected = {source.resolve(), output.resolve()}
    if intent_path is not None:
        protected.add(intent_path.resolve())
    if output.resolve() in (source.resolve(), intent_path.resolve() if intent_path else None):
        print("route output must not overwrite the input or intent", file=sys.stderr)
        return 2
    if args.report and Path(args.report).resolve() in protected:
        print("route report must not overwrite another artifact", file=sys.stderr)
        return 2
    gate = None
    workflow_gate = None
    fanout_plan = None
    if bool(args.fanout_plan) != bool(args.fanout_report) or (args.fanout_plan and not args.checkpoint):
        print("route: --fanout-plan and --fanout-report must be used together with --checkpoint", file=sys.stderr)
        return 2
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
        intent = json.loads(intent_path.read_text(encoding="utf-8"))
        required_planes = None
        if plane_path or "native_plane_intent" in raw:
            from .routing.plane_intent import check_route_preservation, read_intent, require_projection, resolve_intent
            if args.backend != "freerouting":
                raise ValueError("carried native plane intent is supported by Freerouting batch only")
            required_planes = resolve_intent(raw, read_intent(plane_path) if plane_path else None)
            require_projection(raw, required_planes)
        _board, resolver = constraint_bundle.resolver_context(
            source,
            manufacturer_name=args.manufacturer,
            profile_id=args.profile,
            stackup_id=args.stackup,
            dataset_path=args.dataset,
        )
        context = constraint_bundle.snapshot_context(source, resolver, args.dataset)
        bundle = constraint_bundle.build(_board, resolver)
        if args.checkpoint or args.backend == "freerouting":
            from .routing.constraints import validate as validate_routing_constraints
            validate_routing_constraints(raw, bundle)
        if args.checkpoint:
            if intent.get("schema") not in ("pcb-route-branch/1", "pcb-route-intent/1", "pcb-route-group/1", "pcb-route-repair/1", "pcb-route-bundle/1", "pcb-route-timing/1"):
                raise ValueError("checkpoint requires one explicit branch, two-terminal rebuild or coordinated group; whole-board intent is not allowed")
            if intent.get("baseline_digest") != digest(raw):
                raise ValueError("checkpoint requires the exact current input baseline_digest")
        constrained = apply(raw, bundle)
        constrained["project_context"] = context
        if required_planes:
            from .routing.plane_intent import SCHEMA
            constrained["native_plane_intent"] = {"schema": SCHEMA, "planes": required_planes}
        if args.fanout_plan:
            from .routing.fanout_audit import check_report
            fanout_plan, _ = check_report(constrained, args.fanout_plan, args.fanout_report)
        from . import workflow_memory
        managed = workflow_memory.managed_root(source)
        destination = workflow_memory.managed_root(output)
        if destination is not None and destination != managed:
            raise ValueError("cannot publish routing into a different managed workspace")
        if managed is not None:
            if output.exists() or (args.report and Path(args.report).exists()):
                raise ValueError("managed routing requires new output and report paths")
            if args.no_verify or args.allow_partial:
                raise ValueError("managed production routing cannot skip verification or accept partial output")
            fanout_plan, workflow_gate = workflow_memory.routing_guard(
                managed, constrained, checkpoint=args.checkpoint, fanout_plan=fanout_plan)
            if args.checkpoint and fanout_plan is not None:
                extra = [output.with_suffix(".fanout.json"), output.with_suffix(".fanout.svg")]
                if any(p.exists() for p in extra) or len({p.resolve() for p in [output, Path(args.report), review_svg, *extra]}) != 5:
                    raise ValueError("fanout checkpoint requires distinct new evidence paths")
        if args.milestone_ledger:
            from .milestones import routing_guard
            gate = routing_guard(args.milestone_ledger, args.routing_phase, constrained, intent,
                                 fanout_plan=fanout_plan)
        # The dataset path was resolved relative to the original project.
        args.dataset = context["manufacturer"].get("dataset")
        if intent.get("baseline_digest") in (None, digest(raw)):
            intent["baseline_digest"] = digest(constrained)
        if args.backend == "freerouting" and intent.get("schema") != "pcb-route-board/1":
            raise ValueError("Freerouting requires explicit pcb-route-board/1 batch intent; for branch/group/repair routing select --backend bounded (experimental)")
        kernel = None if args.backend == "freerouting" else load_kernel(args.kernel, prefer=args.kernel_backend)
        if intent.get("schema") == "pcb-route-board/1" or "rfNets" in intent:
            policy = normalize_board_intent(constrained, intent, bundle, constrained["constraints"])
            if args.backend == "freerouting":
                if required_planes and not {z["net"] for z in required_planes} <= set(policy["protected_nets"]):
                    raise ValueError("all declared plane nets must be explicitly protected by routing intent")
                if fanout_plan is not None:
                    from .routing.fanout_audit import critical_scope
                    nets, layers = critical_scope(constrained, fanout_plan)
                    if not nets <= set(policy["protected_nets"]) or not layers <= set(policy["protected_layers"]):
                        raise ValueError("Freerouting intent must protect approved critical nets and layers")
                # Bounded normalization represents omitted active layers as an
                # empty list. For this backend omission means all unprotected layers.
                for net, settings in policy["nets"].items():
                    if not settings["active_layers"] and "active_layers" not in intent.get("defaults", {}) and "active_layers" not in intent.get("nets", {}).get(net, {}):
                        settings["active_layers"] = [l for l in constrained["layers"] if l not in policy["protected_layers"]]
                from .routing.freerouting import route as freeroute
                candidate, report = freeroute(constrained, policy, args.freerouting, args.freerouting_timeout, fanout_plan=fanout_plan)
                if required_planes and report.get("status") == "accepted":
                    report["native_plane_intent"] = check_route_preservation(constrained, candidate, required_planes)
            else:
                if policy.get("reserve_power_regions"):
                    raise ValueError("reserve_power_regions is only implemented for Freerouting")
                candidate, report = route_board(constrained, policy, kernel)
        elif args.checkpoint and intent.get("schema") == "pcb-route-repair/1":
            from .routing.repair import repair
            candidate, report = repair(constrained, intent, kernel, bundle=bundle)
            allowed_nets = set(intent["allowed_nets"])
        elif args.checkpoint and intent.get("schema") == "pcb-route-timing/1":
            from .routing.timing import route_timing, timing_nets
            candidate, report = route_timing(constrained, intent, kernel)
            allowed_nets = timing_nets(intent["timing"])
            if report["status"] == "incomplete":
                report["group_reference_pending"] = True
                report["status"] = "accepted"  # intermediate copper only
        elif args.checkpoint and intent.get("schema") == "pcb-route-bundle/1":
            from .routing.bundle import bundle_nets, route_bundle
            candidate, report = route_bundle(constrained, intent, kernel)
            allowed_nets = bundle_nets(intent["bundle"])
        elif args.checkpoint and intent.get("schema") == "pcb-route-group/1":
            from .routing.group import audit_group, group_nets, route_group
            group = intent["group"]
            if intent.get("constraints_fingerprint") not in (None, bundle["fingerprint"]):
                raise ValueError("stale group constraint fingerprint")
            pn, pl = intent.get("protected_nets", []), intent.get("protected_layers", [])
            if not set(pn) <= set(constrained["nets"]) or not set(pl) <= set(constrained["layers"]):
                raise ValueError("unknown group protected net or layer")
            ref = (group.get("reference") or {}).get("net")
            if ref in pn and group.get("transitions"):
                raise ValueError("group would add vias to a protected reference net")
            candidate, result = route_group(constrained, group, kernel, pn, pl)
            if result["status"] == "accepted":
                result = audit_group(candidate, group, result)
            group_ok = result["status"] == "accepted" or (result["status"] == "incomplete" and not result.get("group_audit_issues") and "reference" in result)
            report = {"schema": "pcb-route-report/1", "status": "accepted" if group_ok else "blocked",
                      "baseline_digest": digest(constrained), "candidate_digest": digest(candidate),
                      "constraints_fingerprint": bundle["fingerprint"], "groups": [result],
                      "reason": result.get("reason"), "group_reference_pending": bool(group.get("reference") and result["status"] != "accepted")}
            allowed_nets = group_nets(group) | ({ref} if ref and group.get("transitions") else set())
        else:
            branch = normalize_branch_intent(constrained, intent, bundle, constrained["constraints"])
            candidate, report = evaluate(constrained, branch, kernel)
            allowed_nets = {branch["net"]}
            report["terminals"] = branch["terminals"]
        if gate is not None and report.get("status") == "accepted":
            gate(candidate)
            report["milestone_record_verified"] = True
        if args.backend != "freerouting":
            report["kernel"] = kernel_info(kernel)
            report["backend"] = "bounded"
    except (ValueError, RoutingUnavailable, OSError, json.JSONDecodeError, KeyError, TypeError) as error:
        print(f"route: {error}", file=sys.stderr)
        return 2
    if args.fill:
        try:
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                pre = root / "pre.json"
                pre.write_text(json.dumps(candidate), encoding="utf-8")
                fill_board = pcb_model.load(pre)
                _fill_source, resolver = constraint_bundle.resolver_context(
                    source,
                    manufacturer_name=args.manufacturer,
                    profile_id=args.profile,
                    stackup_id=args.stackup,
                    dataset_path=args.dataset,
                )
                fill_report = zone_fill.fill(fill_board, resolver)
                filled = root / "filled.json"
                serialization = fill_io.serialize_internal(
                    pre, fill_board, fill_report, filled, force=True,
                )
                candidate = json.loads(filled.read_text(encoding="utf-8"))
                report["candidate_digest"] = digest(candidate)
                report["fill"] = {
                    "status": fill_report.status,
                    "findings": [finding.to_dict() for finding in fill_report.findings],
                    "serialization": serialization,
                }
                if intent.get("groups"):
                    from .routing.group import audit_group
                    report["groups"] = [audit_group(candidate, spec, result, require_final=True)
                                        for spec,result in zip(intent["groups"],report.get("groups",[]))]
                    if any(g["status"]!="accepted" for g in report["groups"]):
                        report["status"] = "incomplete"
                        report["reason"] = "group reference check failed after final fill"
                if intent.get("schema") == "pcb-route-timing/1" and report.get("pairs"):
                    from .routing.timing import audit_timing
                    checked = audit_timing(candidate, {**intent["timing"], "target_length_mm": report["target_length_mm"]},
                                           report["pairs"], require_final=True)
                    report.update(checked)
                    report["group_reference_pending"] = checked["status"] == "incomplete"
                    if checked["status"] != "accepted":
                        report["reason"] = "timing group verification failed after final fill"
                if fill_report.findings and report.get("status") == "accepted":
                    report["status"] = "incomplete"
                    report["reason"] = "zone fill reported unresolved findings"
        except Exception as error:
            report["status"] = "incomplete"
            report["reason"] = f"zone filling failed: {error}"
    if workflow_gate is not None and report.get("status") == "accepted":
        try:
            workflow_gate(candidate)
            report["workflow_guard_verified"] = True
        except (ValueError, OSError, KeyError, TypeError) as error:
            report["status"] = "blocked"
            report["reason"] = "workflow routing guard: " + str(error)
    verification = None
    if args.checkpoint:
        from .routing.checkpoint import checkpoint_state, verify_checkpoint
        try:
            if report.get("status") == "accepted":
                verification = verify_checkpoint(candidate, constrained, allowed_nets=allowed_nets,
                    allow_rebuild=intent.get("schema") in ("pcb-route-intent/1", "pcb-route-repair/1"),
                    allowed_region_ids=([z["id"] for z in intent.get("zone_edits",[])] if intent.get("schema")=="pcb-route-repair/1" else []),
                    manufacturer=args.manufacturer, profile=args.profile,
                    stackup=args.stackup, dataset=args.dataset, fanout_plan=fanout_plan)
                report["checkpoint"] = verification.pop("checkpoint")
            else:
                report["checkpoint"] = checkpoint_state(constrained, constrained)
                verification = {"status": "rejected", "reason": "routing transaction blocked", "final_acceptance": False}
            report["checkpoint"]["input_digest"] = digest(raw)
            report["checkpoint"]["group_reference_pending"] = report.get("group_reference_pending", False)
            from .routing import audit
            state = audit(candidate if report.get("status") == "accepted" else constrained)
            report["audit"] = state
            report["open_nets"] = {n: row["groups"] for n,row in state["nets"].items() if row["components"] > 1}
            report["tracks"] = len(candidate["tracks"])
            report["vias"] = len(candidate["vias"])
            report["path_length_mm"] = report["checkpoint"]["track_length_mm"]["after"]
        except Exception as error:
            verification = {"status": "failed", "reason": f"checkpoint verification failed: {error}", "final_acceptance": False}
        report["verification"] = verification
    elif not args.no_verify:
        try:
            verification = verify_candidate(
                candidate, constrained,
                manufacturer=args.manufacturer, profile=args.profile,
                stackup=args.stackup, dataset=args.dataset,
            )
        except Exception as error:  # execution failure must not look accepted
            verification = {
                "status": "failed",
                "reason": f"authoritative verification failed: {error}",
            }
        report["verification"] = verification
    accepted = (
        report.get("status") == "accepted"
        and verification is not None
        and verification.get("status") == "accepted"
    )
    if args.checkpoint:
        accepted = report.get("status") == "accepted" and verification.get("status") == "checkpoint-accepted"
        if accepted:
            from .routing.checkpoint import render_review
            try:
                svg = render_review(candidate, report["checkpoint"])
                review_svg.parent.mkdir(parents=True, exist_ok=True)
                review_svg.write_text(svg, encoding="utf-8")
                report["review_svg"] = str(review_svg)
                if fanout_plan is not None:
                    from .routing.fanout_audit import verify as verify_fanout
                    fanout, fanout_svg = verify_fanout(candidate, fanout_plan)
                    if fanout["status"] != "pass":
                        raise ValueError("candidate fanout audit failed")
                    fanout_path = output.with_suffix(".fanout.json")
                    fanout_path.write_text(json.dumps(fanout, indent=2) + "\n", encoding="utf-8")
                    fanout_path.with_suffix(".svg").write_bytes(fanout_svg.encode())
                    report["fanout_report"] = str(fanout_path)
                report["status"] = "checkpoint-accepted"
            except Exception as error:
                accepted = False
                report["status"] = "rejected"
                report["reason"] = f"checkpoint preview failed: {error}"
                verification["status"] = "failed"
        elif report.get("status") == "accepted":
            report["status"] = "rejected"
            report["reason"] = verification.get("reason")
    if args.backend == "freerouting" and report.get("status") == "accepted" and not accepted:
        report["status"] = "rejected"
        report["reason"] = verification.get("reason") if verification else "verification unavailable"
    if report.get("status") == "accepted" and verification is None:
        accepted = True
    if report.get("status") == "blocked":
        report["status"] = "incomplete"
    write_output = accepted or args.allow_partial
    if write_output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(candidate, separators=(",", ":")) + "\n", encoding="utf-8")
        report["output"] = str(output)
    compact = _compact_route_report(report)
    text = json.dumps(compact, indent=1, sort_keys=True) if args.format == "json" else (
        f"routing {report.get('status')}: {compact.get('completed_links') or 0} of "
        f"{compact.get('required_links') or 0} links, "
        f"{len(compact.get('open_nets') or {})} open nets, "
        f"{compact.get('tracks') or 0} tracks, {compact.get('vias') or 0} vias"
    )
    if args.report:
        if args.checkpoint:
            Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(json.dumps(compact, indent=1, sort_keys=True) + "\n",
                                     encoding="utf-8")
    print(text)
    if accepted:
        return 0
    if verification is not None and verification.get("status") in ("rejected", "failed"):
        return 1
    return 3


def cmd_fill(args) -> int:
    from . import constraints, pcb_model, zone_fill

    source = Path(args.input)
    if source.suffix.lower() == ".json":
        board_file = source
        project_path = None
        candidate = source.with_suffix(".kicad_pro")
        if candidate.is_file():
            project_path = candidate
    else:
        board_file, project_path = drc_mod._resolve(source, None)
    if args.output:
        output = Path(args.output)
    else:
        output = board_file.with_name(board_file.stem + "-filled" + board_file.suffix)
    from . import workflow_memory
    managed = workflow_memory.managed_root(source)
    destination = workflow_memory.managed_root(output)
    if destination is not None and destination != managed:
        raise ValueError("cannot publish fill into a different managed workspace")
    if managed is not None:
        try:
            return _managed_fill(args, managed, source, board_file, project_path, output)
        except (OSError, KeyError, TypeError, ValueError) as error:
            print(f"managed fill: {error}", file=sys.stderr)
            return 2
    board = pcb_model.load(board_file)
    catalog, profile, stackup, selection = drc_mod._manufacturer(
        source, project_path, args.manufacturer, args.profile, args.stackup, args.dataset,
        project_context=board.project_context,
    )
    resolver = constraints.ConstraintResolver(
        project_path or source, catalog=catalog, profile=profile, stackup=stackup,
        overrides={}, board_rules=board.rules, project_context=board.project_context, board=board,
    )
    report = zone_fill.fill(board, resolver)
    zone_fill.compare(board, report)
    if board_file.suffix.lower() == ".json":
        serialization = fill_io.serialize_internal(
            board_file, board, report, output, force=args.force
        )
    else:
        serialization = fill_io.serialize_native(
            board_file, board, report, output, force=args.force
        )
    if project_path is not None and project_path.is_file():
        project_output = output.with_suffix(".kicad_pro")
        if project_output.resolve() != project_path.resolve():
            shutil.copyfile(project_path, project_output)
            serialization["project"] = str(project_output)
    check_input = project_path or board_file
    verification = drc_mod.check(
        check_input,
        board_path=output,
        manufacturer_name=args.manufacturer,
        profile_id=args.profile,
        stackup_id=args.stackup,
        dataset_path=args.dataset,
        require_current_zones=True,
    )
    payload = {
        "schema": "kicad-scene-fill-result/1",
        "source": str(board_file),
        "output": str(output),
        "serialization": serialization,
        "fill": report.to_dict(),
        "verification": verification,
    }
    if args.format == "json":
        text = json.dumps(payload, indent=1)
    else:
        text = (
            f"filled {serialization.get('zones', 0)} zone(s) into {output}\n"
            f"fill {report.status}: {len(report.connections)} connections, "
            f"{len(report.findings)} findings\n"
            f"verification {verification['status']}: "
            f"{verification['summary']['findings']} findings, "
            f"{verification['summary']['open_nets']} open nets, "
            f"{verification['summary']['shorts']} shorts"
        )
    if args.report:
        Path(args.report).write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    print(text)
    return drc_mod.exit_code(verification, strict=True)


def _managed_fill(args, managed, source, board_file, project_path, output):
    """Stage fill and evidence; publish only after exact-context verification."""
    from . import constraints, workflow_memory, zone_fill
    from .routing.fanout_audit import load_board, verify as verify_fanout
    from .routing.native_input import prepare_native
    if args.force or output.suffix.lower() != board_file.suffix.lower():
        raise ValueError("managed fill requires a new output of the same format, without --force")
    evidence = fill_io.evidence_path(output)
    report_path = Path(args.report) if args.report else output.with_suffix(".fill-report.json")
    fanout_path = output.with_suffix(".fanout.json")
    targets = [output, evidence, report_path, fanout_path, fanout_path.with_suffix(".svg")]
    if len({p.resolve() for p in targets}) != len(targets) or any(p.exists() for p in targets):
        raise ValueError("managed fill requires distinct new output and evidence paths")
    native = board_file.suffix.lower() != ".json"
    if native and project_path is not None and not output.with_suffix(".kicad_pro").is_file():
        raise ValueError("prepare the destination native project context before managed fill")
    # The accepted plan binds the implicit project configuration. Do not let
    # explicit overrides qualify a board which later reloads with weaker rules.
    if any((args.manufacturer, args.profile, args.stackup, args.dataset)):
        raise ValueError("managed fill requires manufacturer selection in the project context")
    before = load_board(source)
    board = pcb_model.load(board_file)
    catalog, profile, stackup, _ = drc_mod._manufacturer(source, project_path, None, None, None, None,
                                                        project_context=board.project_context)
    resolver = constraints.ConstraintResolver(project_path or source, catalog=catalog, profile=profile,
        stackup=stackup, overrides={}, board_rules=board.rules, project_context=board.project_context, board=board)
    fill = zone_fill.fill(board, resolver)
    zone_fill.compare(board, fill)
    if fill.status != "complete" or fill.findings or fill.unsupported:
        raise ValueError("managed fill has incomplete or unresolved zone findings")
    with tempfile.TemporaryDirectory(prefix="kicad-scene-managed-fill-") as directory:
        staged = Path(directory) / output.name
        serializer = fill_io.serialize_native if native else fill_io.serialize_internal
        serialization = serializer(board_file, board, fill, staged)
        if serialization["unsupported"]:
            raise ValueError("managed fill serialization has unsupported geometry")
        after = prepare_native(output, board_path=staged, preserve_fill=True) if native else load_board(staged)
        plan = workflow_memory.fill_guard(managed, before, after)
        verification = drc_mod.check(output, board_path=staged, require_current_zones=True)
        if (verification["status"] not in ("clean", "violations") or verification["coverage"]["unsupported"]
                or verification["summary"]["shorts"] or any(f["rule"] != "DRC-OPEN" for f in verification["findings"])):
            raise ValueError("managed fill failed independent non-open DRC")
        fanout, svg = verify_fanout(after, plan)
        if fanout["status"] != "pass":
            raise ValueError("managed fill failed fanout verification")
        serialization.update(output=str(output), evidence=str(evidence))
        payload = {"schema": "kicad-scene-fill-result/1", "source": str(board_file), "output": str(output),
                   "serialization": serialization, "fill": fill.to_dict(), "verification": verification,
                   "workflow_guard_verified": True, "fanout_report": str(fanout_path)}
        content = [staged.read_bytes(), fill_io.evidence_path(staged).read_bytes(),
                   (json.dumps(payload, indent=1)+"\n").encode(), (json.dumps(fanout, indent=2)+"\n").encode(), svg.encode()]
        # Exclusive publication, rollback only our newly created files on failure.
        published = []
        try:
            for target, data in zip(targets, content):
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    published.append(target)
                    stream.write(data)
        except OSError as error:
            for target in published:
                target.unlink()
            raise ValueError("managed fill publication failed: " + str(error)) from error
    print(json.dumps(payload, indent=1) if args.format == "json" else f"managed fill accepted: {output}; final release DRC still required")
    return 0


def cmd_manufacturer(args) -> int:
    catalog = manufacturer_mod.load_catalog("jlcpcb", args.dataset)
    profile = None
    if args.profile:
        profile, _stackup = manufacturer_mod.select_profile(
            catalog, args.profile, stackup_id=args.stackup
        )
    validation = manufacturer_mod.validate_catalog(catalog)
    catalog["validation"] = validation
    coverage = manufacturer_mod.coverage_inventory(catalog) if args.coverage else None
    if coverage is not None:
        catalog["coverage"] = coverage
    if args.output:
        if args.coverage_only and coverage is not None:
            Path(args.output).parent.mkdir(parents=True, exist_ok=True)
            Path(args.output).write_text(
                json.dumps(coverage, indent=1, sort_keys=True) + "\n", encoding="utf-8"
            )
        else:
            manufacturer_mod.write_catalog(catalog, Path(args.output))
    if args.format == "json":
        print(json.dumps(coverage if args.coverage_only and coverage is not None else catalog,
                         indent=1, sort_keys=True))
    elif coverage is not None and args.coverage_only:
        print(
            f"coverage: {coverage['totals']['rule_records']} rule records, "
            f"{coverage['totals']['supported_records']} supported, "
            f"{coverage['totals']['unsupported_records']} unsupported, "
            f"{coverage['totals']['unsupported_conditions']} unsupported conditions"
        )
        for row in coverage["families"]:
            print(f"{row['family']}: rules={row['rules']} supported={row['supported']} "
                  f"unsupported={row['unsupported']} profiles={len(row['profiles'])}")
    elif profile is not None:
        print(f"{profile['id']}: {profile.get('layers')} layers")
        print(f"dataset {catalog.get('dataset_version')}  validation {validation['status']}")
        for rule in profile.get("rules", []):
            print(f"{rule.get('kind')} min={rule.get('min')} layer={rule.get('layer')} condition={rule.get('condition')}")
    else:
        print(
            f"{catalog.get('manufacturer')} {catalog.get('dataset_version')}: "
            f"{len(catalog.get('profiles', {}))} profiles, "
            f"{len(catalog.get('stackups', {}))} stackups, "
            f"validation {validation['status']}"
        )
        for pid in sorted(catalog.get("profiles", {})):
            print(pid)
    return 0 if validation["status"] == "pass" else 1


def cmd_verify(args) -> int:
    scene = load_any(args.input)
    lint_with_options(scene, options_from(args, args.input))
    if getattr(args, "strict", False):
        code = strict_check(scene, "verify")
        if code:
            return code
    analysis = scene.analysis()
    config = scene.meta.get("rule_config")
    boards = [
        {
            "name": doc.name,
            "footprints": sum(1 for item in doc.items if item.kind == "footprint"),
            "pads": sum(1 for item in doc.items if item.kind == "pad"),
        }
        for doc in scene.docs
        if doc.kind == "board"
    ]
    payload = {
        "project": scene.project,
        "documents": len(scene.docs),
        "items": sum(len(doc.items) for doc in scene.docs),
        "findings": len(scene.findings),
        "errors": len(scene.errors),
        "rules": config,
        "pin_endpoints": scene.meta.get("pin_endpoints"),
        "pin_match_ratio": scene.meta.get("pin_match_ratio"),
        "boards": boards,
        "parse_errors": scene.errors[:10],
        "analysis": analysis,
    }
    native_report = None
    if args.native:
        native_report = native.verify(
            scene,
            args.kicad_cli,
            parity=args.parity,
            timeout=args.native_timeout,
        )
        payload["native"] = native_report.to_dict()
    standalone_erc = None
    if getattr(args, "erc", False):
        standalone_erc = erc.check(args.input)
        payload["standalone_erc"] = standalone_erc
    standalone_drc = None
    if getattr(args, "drc", False):
        overrides = {"clearance": args.clearance} if getattr(args, "clearance", None) is not None else {}
        standalone_drc = drc_mod.check(
            args.input,
            manufacturer_name=getattr(args, "manufacturer", None),
            profile_id=getattr(args, "drc_profile", None),
            stackup_id=getattr(args, "stackup", None),
            dataset_path=getattr(args, "dataset", None),
            overrides=overrides,
            refill_zones=getattr(args, "refill_zones", False),
            require_current_zones=getattr(args, "require_current_zones", False),
        )
        payload["standalone_drc"] = standalone_drc
    if args.format == "json":
        print(json.dumps(payload, indent=1))
    else:
        print(f"project {scene.project}")
        print(f"documents {payload['documents']}  items {payload['items']}  findings {payload['findings']}  errors {payload['errors']}")
        if config:
            print("rules " + "  ".join(f"{key}={value:g}({config['sources'].get(key, 'default')})" for key, value in config["values"].items()))
        if "pin_endpoints" in scene.meta:
            print(f"visible pins {scene.meta['pin_endpoints']['visible']}  matched {scene.meta['pin_endpoints']['matched']}  ratio {scene.meta.get('pin_match_ratio')}")
        for board in boards:
            print(f"board {board['name']}  footprints {board['footprints']}  pads {board['pads']}")
        for error in scene.errors[:10]:
            print(f"parse error: {error}")
        print(f"analysis {analysis['status']}  parse_errors {analysis['parse_errors']}  approximations {len(analysis['approximations'])}  unsupported {len(analysis['unsupported'])}")
        if native_report is not None:
            print()
            print(native.report_text(native_report))
        if standalone_erc is not None:
            print()
            print("standalone " + erc.report_text(standalone_erc))
        if standalone_drc is not None:
            print()
            print("standalone " + drc_mod.report_text(standalone_drc))
    if native_report is not None:
        if not native_report.available:
            return 2
        if any(check.status in ("failed", "unsupported") for check in native_report.checks.values()):
            return 2
        if args.strict and native_report.findings:
            return 1
    if standalone_erc is not None:
        code = erc.exit_code(standalone_erc, args.strict)
        if code:
            return code
    if standalone_drc is not None:
        code = drc_mod.exit_code(standalone_drc, args.strict)
        if code:
            return code
    if args.strict and any(finding.severity == "error" for finding in scene.findings):
        return 1
    return 0


def _paper_dimensions(value: str) -> tuple[float, float]:
    name = value.strip().upper()
    if name in pagelayout.DEFAULT_LAYOUTS:
        page = pagelayout.DEFAULT_LAYOUTS[name]["page"]
        return float(page[0]), float(page[1])
    parts = name.split("X", 1)
    if len(parts) == 2:
        try:
            width, height = float(parts[0]), float(parts[1])
        except ValueError:
            pass
        else:
            if width > 0 and height > 0:
                return width, height
    raise SystemExit(f"unsupported paper {value!r}; use A4, A3, A2 or WIDTHxHEIGHT")


def cmd_layout(args) -> int:
    if args.input:
        page = _paper_dimensions(args.paper)
        layout = pagelayout.parse_wks(args.input, page, paper=args.paper)
    else:
        layout = pagelayout.default_layout(args.paper)
    text = json.dumps(layout, ensure_ascii=False, indent=1) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8", newline="\n")
    else:
        print(text, end="")
    return 0


def cmd_escape_fit(args) -> int:
    """Report local clearance for declared escape geometries without editing the board."""
    from .routing.escape_fit import diagnose

    try:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
        report = diagnose(Path(args.input), spec)
        status = {"local-fit": 0, "tight-fit": 1, "does-not-fit": 1, "unsupported": 2}[report["status"]]
        payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            # A diagnostic must never overwrite a native board, its spec or
            # an earlier evidence report, including through symlinks.
            with Path(args.output).open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
        else:
            print(payload, end="")
        return status
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"escape-fit: {error}", file=sys.stderr)
        return 2


def cmd_escape_launch(args) -> int:
    """Propose one native BGA launch bank, optionally materializing a scratch PCB."""
    from .routing.escape_launch import _write_candidate, propose

    try:
        source = Path(args.input)
        spec_path = Path(args.spec)
        candidate = Path(args.candidate) if args.candidate else None
        output = Path(args.output) if args.output else None
        if output and (output.suffix.lower() != ".json" or output.exists() or output.is_symlink()):
            raise ValueError("use a new .json report file")
        if output and candidate and output.resolve() == candidate.resolve():
            raise ValueError("report and candidate must be distinct files")
        if candidate and (
            candidate.name != source.name or candidate.resolve() == source.resolve()
            or candidate.exists() or candidate.is_symlink()
        ):
            raise ValueError("use a new scratch board file with the same basename as the source")
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        report = propose(source, spec)
        fits = report["status"] == "proposed-local-launch"
        if fits and candidate:
            report = _write_candidate(source, candidate, report)
        payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if output:
            with output.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
        else:
            print(payload, end="")
        return 0 if fits else 1
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as error:
        print(f"escape-launch: {error}", file=sys.stderr)
        return 2


def cmd_escape_handoff(args) -> int:
    """Propose a bounded directed rejoin, optionally writing a fresh scratch board."""
    from .routing.escape_handoff import materialize_candidate, propose, write_report

    try:
        source = Path(args.input)
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
        out = Path(args.output) if args.output else None
        if args.candidate:
            report = materialize_candidate(source, Path(args.candidate), spec, report_path=out)
        else:
            report = propose(source, spec)
            if out is not None:
                write_report(out, report)
        if out is None:
            print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if report["status"] in ("proposed-local-handoff", "already-coherent") else 1
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as error:
        print(f"escape-handoff: {error}", file=sys.stderr)
        return 2


def cmd_route_timing_check(args) -> int:
    """Check the native path against explicit route-length limits."""
    from .routing.timing_acceptance import inspect

    try:
        intent = json.loads(Path(args.intent).read_text(encoding="utf-8"))
        report = inspect(Path(args.input), intent)
        payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.output:
            out = Path(args.output)
            if out.suffix.lower() != ".json":
                raise ValueError("use a new .json report file")
            with out.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
        else:
            print(payload, end="")
        return 0 if report["status"] == "within_limits" else 1
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as error:
        print(f"route-timing-check: {error}", file=sys.stderr)
        return 2


def build_parser() -> argparse.ArgumentParser:
    from .version import TOOL_VERSION
    parser = argparse.ArgumentParser(prog="kicad-scene", description="Agent-native PCB engineering for KiCad.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {TOOL_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)
    from .return_path_review import command as return_path_command
    return_path = sub.add_parser("return-path-review", help="Measure declared native signal centerline gaps over stored reference fill")
    return_path.add_argument("input", help="Exact refilled native KiCad PCB")
    return_path.add_argument("--intent", required=True, help="pcb-return-path-witness/1 JSON")
    return_path.add_argument("-o", "--output", help="New JSON report file; default stdout")
    return_path.set_defaults(func=return_path_command)

    from .routing.plane_intent import command as plane_intent_command
    plane = sub.add_parser("plane-intent-check", help="Require explicitly declared native plane outlines and stored fill")
    plane.add_argument("input", help="Prepared routing snapshot or exact refilled native PCB")
    plane.add_argument("--intent", required=True, help="pcb-native-plane-intent/1 JSON")
    plane.add_argument("-o", "--output", help="New report file, default stdout")
    plane.set_defaults(func=plane_intent_command)

    escape_fit = sub.add_parser(
        "escape-fit",
        help="Check declared trace widths and via types against the actual native pad field",
        description=("Read-only local fit check. Reports limiting pads, available dimensions "
                     "and clearance shortfall. Does not route, change a rule or revise dimensions."),
    )
    escape_fit.add_argument("input", help="Native .kicad_pcb with its project and custom rules")
    escape_fit.add_argument("--spec", required=True, help="pcb-escape-fit/1 scenario JSON")
    escape_fit.add_argument("-o", "--output", help="Create a new JSON report; default stdout")
    escape_fit.set_defaults(func=cmd_escape_fit)

    escape_launch = sub.add_parser(
        "escape-launch",
        help="Propose an opt-in atomic native BGA launch bank",
        description=("Bounded local screening for a declared pad row and one adjacent-layer "
                     "microvia type. A proposal is not native DRC or destination closure."),
    )
    escape_launch.add_argument("input", help="Native placed .kicad_pcb with its project and custom rules")
    escape_launch.add_argument("--spec", required=True, help="pcb-escape-launch/1 scenario JSON")
    escape_launch.add_argument("--candidate", help="Optional new scratch .kicad_pcb with the input basename")
    escape_launch.add_argument("-o", "--output", help="New JSON report file; default stdout")
    escape_launch.set_defaults(func=cmd_escape_launch)

    escape_handoff = sub.add_parser(
        "escape-handoff", help="Propose a bounded atomic direction-aware native escape rejoin",
        description=("Rejoin explicit mutable native stubs to fixed continuations without "
                     "moving vias. Native topology and DRC verification remain required."))
    escape_handoff.add_argument("input", help="Native routed .kicad_pcb with unchanged project rules")
    escape_handoff.add_argument("--spec", required=True, help="pcb-escape-handoff/1 scenario JSON")
    escape_handoff.add_argument("--candidate", help="Optional new scratch .kicad_pcb with the input basename")
    escape_handoff.add_argument("-o", "--output", help="New JSON report file; default stdout")
    escape_handoff.set_defaults(func=cmd_escape_handoff)

    timing_check = sub.add_parser(
        "route-timing-check", help="Check exact pad-to-pad route lengths against explicit physical bounds")
    timing_check.add_argument("input", help="Native routed .kicad_pcb")
    timing_check.add_argument("--intent", required=True, help="pcb-route-timing-acceptance/1 JSON")
    timing_check.add_argument("-o", "--output", help="Create a new JSON report, default stdout")
    timing_check.set_defaults(func=cmd_route_timing_check)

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
        command.add_argument("--strict", action="store_true", help="fail on incomplete analysis")

    build = sub.add_parser("build", help="write the scene, findings and report")
    common(build)
    build.add_argument("--page-layout", dest="page_layout", help="custom .kicad_wks drawing sheet")
    build.add_argument("-o", "--output")
    build.set_defaults(func=cmd_build)

    lint = sub.add_parser("lint", help="print findings")
    common(lint)
    lint.add_argument("--page-layout", dest="page_layout", help="custom .kicad_wks drawing sheet")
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

    package_check = sub.add_parser("package-check", help="audit supplier package against native PCB")
    package_check.add_argument("input", help=".kicad_pcb or pcb-geometry/1 JSON")
    package_check.add_argument("--procurement", required=True, help="per-reference supplier CSV")
    package_check.add_argument("-o", "--output")
    package_check.set_defaults(func=cmd_package_check)

    pair_audit = sub.add_parser("pair-audit", help="measure explicit planar differential paths")
    pair_audit.add_argument("input", help="pcb-geometry/1 JSON")
    pair_audit.add_argument("--intent", required=True, help="pcb-pair-audit/1 JSON")
    pair_audit.add_argument("-o", "--output")
    pair_audit.set_defaults(func=cmd_pair_audit)

    group_audit = sub.add_parser("group-audit", help="recheck generated group paths and transitions")
    group_audit.add_argument("input", help="pcb-geometry/1 JSON")
    group_audit.add_argument("--intent", required=True)
    group_audit.add_argument("--route-report", required=True)
    group_audit.add_argument("-o", "--output")
    group_audit.set_defaults(func=cmd_group_audit)

    placement_optimize = sub.add_parser("placement-optimize", help="compare permitted component poses using actual route transactions")
    placement_optimize.add_argument("input", help="pre-fill pcb-geometry/1 JSON")
    placement_optimize.add_argument("--intent", required=True, help="pcb-placement-route/1 JSON")
    placement_optimize.add_argument("-o", "--output", required=True)
    placement_optimize.add_argument("--report", required=True)
    placement_optimize.set_defaults(func=cmd_placement_optimize)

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

    nearest = sub.add_parser("nearest", help="nearest objects to a reference")
    common(nearest)
    nearest.add_argument("--ref", required=True, help="reference, ref.pin or UID prefix")
    nearest.add_argument("--layer", action="append", default=[])
    nearest.add_argument("--kind", action="append", default=[])
    nearest.add_argument("--net", action="append", default=[])
    nearest.add_argument("--doc")
    nearest.add_argument("--limit", type=int, default=5)
    nearest.add_argument("--include-descendants", action="store_true", help="include the target's own children")
    nearest.set_defaults(func=cmd_nearest)

    distance = sub.add_parser("distance", help="shape-aware distance between two objects")
    common(distance)
    distance.add_argument("--from", dest="from_ref", required=True)
    distance.add_argument("--to", dest="to_ref", required=True)
    distance.set_defaults(func=cmd_distance)

    space = sub.add_parser("space", help="candidate placement regions near a reference")
    common(space)
    space.add_argument("--near", required=True)
    space.add_argument("--radius", type=float, default=10.0)
    space.add_argument("--width", type=float, default=3.0)
    space.add_argument("--height", type=float, default=2.0)
    space.add_argument("--layer", default="F.SilkS")
    space.add_argument("--doc")
    space.add_argument("--limit", type=int, default=5)
    space.add_argument("--step", type=float, default=0.5)
    space.add_argument("--edge-clearance", dest="edge_clearance", type=float, default=0.2)
    space.add_argument("--exclude-uid", action="append", default=[], help="object being relocated; omit it from obstacles")
    space.set_defaults(func=cmd_space)

    probe = sub.add_parser("probe", help="evaluate a hypothetical placement without editing files")
    common(probe)
    probe.add_argument("--ref", required=True)
    probe.add_argument("--at", help="new position as x,y")
    probe.add_argument("--rotation", type=float)
    probe.add_argument("--doc")
    probe.set_defaults(func=cmd_probe)

    suggest = sub.add_parser("suggest", help="verified text-correction candidates for a finding")
    common(suggest)
    suggest.add_argument("--finding", required=True)
    suggest.add_argument("--limit", type=int, default=3)
    suggest.add_argument("--radius", type=float, default=5.0)
    suggest.add_argument("--step", type=float, default=1.0)
    suggest.add_argument("--max-checks", dest="max_checks", type=int, default=2000)
    suggest.set_defaults(func=cmd_suggest)

    diff = sub.add_parser("diff", help="compare two scene JSON files")
    diff.add_argument("before")
    diff.add_argument("after")
    diff.add_argument("--limit", type=int, default=40)
    diff.set_defaults(func=cmd_diff)

    review = sub.add_parser("review", help="classify changed findings between two scene JSON files")
    review.add_argument("before")
    review.add_argument("after")
    review.add_argument("--sheet", action="append", default=[], help="limit to a sheet/doc name")
    review.add_argument("--layer", action="append", default=[], help="limit to a copper or silk layer")
    review.add_argument("--ref", action="append", default=[], help="limit to a reference and its old/new area")
    review.add_argument("--changed", action="store_true", help="scope to references whose items moved or changed")
    review.add_argument("--known-overhang", action="append", default=[], help="reference with an accepted mechanical overhang")
    review.add_argument("--margin", type=float, default=0.5, help="area margin around scoped references, mm")
    review.add_argument("--tolerance", type=float, default=0.005, help="linear measurement tolerance, mm")
    review.add_argument("--area-tolerance", type=float, default=0.01, help="area measurement tolerance, mm²")
    review.add_argument("--limit", type=int, default=20)
    review.add_argument("--expand", action="store_true", help="also list improved, resolved and unchanged findings")
    review.add_argument("--geometry", action="store_true", help="show item boxes for listed findings")
    review.add_argument("--tokens", action="store_true", help="compare focused output with the full lint report")
    review.add_argument("--strict", action="store_true", help="fail on regressions or incomplete snapshots")
    review.add_argument("--format", choices=("text", "json", "md"), default="text")
    review.set_defaults(func=cmd_review)

    erc = sub.add_parser("erc", help="standalone scalar schematic electrical rule checks")
    erc.add_argument("input", help=".kicad_sch or .kicad_pro")
    erc.add_argument("--format", choices=("text", "json"), default="text")
    erc.add_argument("--strict", action="store_true", help="fail on incomplete electrical coverage")
    erc.set_defaults(func=cmd_erc)

    drc = sub.add_parser("drc", help="run standalone PCB design rule checks")
    common(drc)
    drc.add_argument("--board", help="explicit PCB path or pcb-geometry/1 JSON")
    drc.add_argument("--manufacturer", help="manufacturer catalog, for example jlcpcb")
    drc.add_argument("--profile", help="manufacturer fabrication profile id")
    drc.add_argument("--stackup", help="manufacturer physical stackup id")
    drc.add_argument("--dataset", help="local manufacturer dataset directory or zip")
    drc.add_argument("-o", "--output")
    drc.add_argument("--min-track-width", dest="min_track_width", type=float)
    drc.add_argument("--min-via-diameter", dest="min_via_diameter", type=float)
    drc.add_argument("--min-via-drill", dest="min_via_drill", type=float)
    drc.add_argument("--refill-zones", dest="refill_zones", action="store_true",
                     help="fill zone outlines in memory before DRC")
    drc.add_argument("--require-current-zones", dest="require_current_zones",
                     action="store_true",
                     help="treat missing or stale zone-fill evidence as incomplete")
    drc.set_defaults(func=cmd_drc)

    export_native = sub.add_parser("export-native", help="write a native KiCad board from pcb-geometry/1")
    export_native.add_argument("input", help="pcb-geometry/1 JSON")
    export_native.add_argument("-o", "--output", required=True, help="output .kicad_pcb")
    export_native.add_argument("--native-source", help="write back copper onto this exact prepared .kicad_pcb")
    export_native.add_argument("--plane-intent", help="check required native planes again before add-only source writeback")
    export_native.add_argument("--preserve-native-fill", action="store_true",
                               help="repeat the preserved-fill option used by route --prepare")
    export_native.add_argument("--native-bare-testpad", action="append", default=[],
                               help="repeat a reviewed bare testpad reference used by route --prepare")
    export_native.add_argument("--schematic", help="copy this schematic beside the board")
    export_native.add_argument("--native-netlist", help="use net names from a KiCad schematic netlist")
    export_native.add_argument("--place-references", action="store_true",
                               help="position silkscreen references clear of pads and artwork")
    export_native.add_argument("--project", help="write a matching .kicad_pro")
    export_native.add_argument("--title", default="kicad-scene export")
    export_native.add_argument("--rules-file", help="copy an explicit .kicad_dru beside the exported PCB")
    export_native.add_argument("--copper-finish", help="explicit finish label for selected physical stackup")
    export_native.add_argument("--fill", action="store_true", help="fill zones before export")
    export_native.add_argument(
        "--allow-placeholder-footprints", action="store_true",
        help="diagnostic fallback: write pad-only footprints when native "
             "definitions are missing",
    )
    export_native.add_argument("--format", choices=("text", "json"), default="text")
    export_native.add_argument("--manufacturer", help="manufacturer catalog")
    export_native.add_argument("--profile", help="manufacturer fabrication profile id")
    export_native.add_argument("--stackup", help="manufacturer physical stackup id")
    export_native.add_argument("--dataset", help="local manufacturer dataset directory or zip")
    export_native.set_defaults(func=cmd_export_native)

    constraints = sub.add_parser("constraints", help="export effective constraints for authoring")
    constraints.add_argument("input", help=".kicad_pcb, .kicad_pro or pcb-geometry/1 JSON")
    constraints.add_argument("--board", help="explicit board path")
    constraints.add_argument("--manufacturer", help="manufacturer catalog")
    constraints.add_argument("--profile", help="manufacturer fabrication profile id")
    constraints.add_argument("--stackup", help="manufacturer physical stackup id")
    constraints.add_argument("--dataset", help="local manufacturer dataset directory or zip")
    constraints.add_argument("-o", "--output")
    constraints.add_argument("--check", metavar="BUNDLE",
                             help="verify a saved bundle against current rules")
    constraints.set_defaults(func=cmd_constraints)

    route = sub.add_parser("route", help="route a board with Freerouting (default) or the experimental bounded router")
    route.add_argument("input", help="pcb-geometry/1 JSON board, or native PCB/project with --prepare")
    route.add_argument("--prepare", action="store_true",
                       help="prepare a read-only, constraint-bound routing snapshot from native KiCad")
    route.add_argument("--intent", help="routing intent JSON; not used with --audit")
    route.add_argument("--plane-intent", help="optional required native planes; checks before --prepare export or routing")
    route.add_argument("--native-bare-testpad", action="append", default=[], metavar="REF",
                       help="with --prepare, opt in a reviewed fixed bare testpad (repeatable)")
    route.add_argument("--preserve-fill", action="store_true",
                       help="with --prepare, retain independently refilled native copper")
    route.add_argument("--audit", action="store_true",
                       help="write the independent routing geometry audit")
    route.add_argument("-o", "--output", required=True, help="routed board JSON")
    route.add_argument("--report", help="compact routing report JSON")
    route.add_argument("--manufacturer", help="manufacturer catalog")
    route.add_argument("--profile", help="manufacturer fabrication profile id")
    route.add_argument("--stackup", help="manufacturer physical stackup id")
    route.add_argument("--dataset", help="local manufacturer dataset directory or zip")
    route.add_argument("--audit-review", action="store_true",
                       help="with --audit, emit current ratsnest state and layer-separated review SVG")
    route.add_argument("--checkpoint", action="store_true",
                       help="with --backend bounded, route one explicit branch/rebuild/group; verify intermediate progress and write a review SVG")
    route.add_argument("--fanout-plan", help="verified fanout reservations for a critical checkpoint")
    route.add_argument("--fanout-report", help="fresh baseline fanout audit JSON and sibling SVG")
    route.add_argument("--milestone-ledger", help="verify a frozen human approval record for a production checkpoint")
    route.add_argument("--routing-phase", choices=("critical", "general"),
                       help="required phase when using --milestone-ledger")
    route.add_argument("--fill", action="store_true",
                       help="fill provisional planes with the production zone filler")
    route.add_argument("--allow-partial", action="store_true",
                       help="write an incomplete candidate for inspection")
    route.add_argument("--no-verify", action="store_true",
                       help="skip authoritative DRC candidate acceptance")
    route.add_argument("--backend", choices=("freerouting", "bounded"), default="freerouting",
                       help="routing backend (default: freerouting; bounded is experimental)")
    route.add_argument("--freerouting", help="Freerouting executable or AppImage path")
    route.add_argument("--freerouting-timeout", type=float, default=300, help="external routing timeout in seconds")
    route.add_argument("--kernel", help="explicit routing kernel shared library")
    route.add_argument("--kernel-backend", choices=("auto", "native", "python"),
                       default="auto")
    route.add_argument("--format", choices=("text", "json"), default="text")
    route.set_defaults(func=cmd_route)

    fill = sub.add_parser("fill", help="fill and serialize PCB copper zones")
    fill.add_argument("input", help=".kicad_pcb, .kicad_pro or pcb-geometry/1 JSON")
    fill.add_argument("-o", "--output", help="output board; defaults to <name>-filled.<ext>")
    fill.add_argument("--force", action="store_true", help="overwrite an existing output")
    fill.add_argument("--format", choices=("text", "json"), default="text")
    fill.add_argument("--report", help="write the full JSON report")
    fill.add_argument("--manufacturer", help="manufacturer catalog")
    fill.add_argument("--profile", help="manufacturer fabrication profile id")
    fill.add_argument("--stackup", help="manufacturer physical stackup id")
    fill.add_argument("--dataset", help="local manufacturer dataset directory or zip")
    fill.set_defaults(func=cmd_fill)

    profiles = sub.add_parser("manufacturer", help="list, validate or import a manufacturer catalog")
    profiles.add_argument("--dataset", help="local manufacturer dataset directory or zip")
    profiles.add_argument("--profile", help="show one fabrication profile")
    profiles.add_argument("--stackup", help="validate a stackup against the selected profile")
    profiles.add_argument("--format", choices=("text", "json"), default="text")
    profiles.add_argument("--coverage", action="store_true",
                          help="include the imported rule coverage inventory")
    profiles.add_argument("--coverage-only", action="store_true",
                          help="print or write only the coverage inventory")
    profiles.add_argument("-o", "--output", help="write the normalized catalog JSON")
    profiles.set_defaults(func=cmd_manufacturer)

    parity = sub.add_parser("parity", help="compare schematic connectivity with PCB pad assignments")
    parity.add_argument("input", help=".kicad_sch or .kicad_pro")
    parity.add_argument("--board", help="explicit PCB path or pcb-geometry/1 JSON")
    parity.add_argument("--format", choices=("text", "json"), default="text")
    parity.add_argument("-o", "--output")
    parity.add_argument("--strict", action="store_true")
    parity.set_defaults(func=cmd_parity)

    netlist = sub.add_parser("netlist", help="export the standalone schematic netlist")
    netlist.add_argument("input", help=".kicad_sch or .kicad_pro")
    netlist.add_argument("--format", choices=("json", "text"), default="json")
    netlist.add_argument("-o", "--output")
    netlist.add_argument("--strict", action="store_true")
    netlist.set_defaults(func=cmd_netlist)

    verify = sub.add_parser("verify", help="print parser self-checks")
    common(verify)
    verify.add_argument("--erc", action="store_true", help="also run the standalone schematic ERC")
    verify.add_argument("--drc", action="store_true", help="also run the standalone PCB DRC")
    verify.add_argument("--refill-zones", dest="refill_zones", action="store_true",
                        help="fill zone outlines before standalone DRC")
    verify.add_argument("--require-current-zones", dest="require_current_zones",
                        action="store_true",
                        help="treat missing or stale zone-fill evidence as incomplete")
    verify.add_argument("--manufacturer", help="manufacturer catalog for --drc")
    verify.add_argument("--drc-profile", dest="drc_profile", help="manufacturer profile for --drc")
    verify.add_argument("--stackup", help="manufacturer stackup for --drc")
    verify.add_argument("--dataset", help="local manufacturer dataset directory or zip")
    verify.add_argument("--native", action="store_true", help="also run kicad-cli ERC/DRC")
    verify.add_argument("--parity", action="store_true", help="request native schematic parity during DRC")
    verify.add_argument("--kicad-cli", dest="kicad_cli")
    verify.add_argument("--native-timeout", dest="native_timeout", type=float, default=120.0)
    verify.set_defaults(func=cmd_verify)

    layout = sub.add_parser("layout", help="inspect a stored page layout or convert a .kicad_wks sheet")
    layout.add_argument("input", nargs="?", help=".kicad_wks file; omit to print a stored default")
    layout.add_argument("--paper", default="A4", help="A4, A3, A2 or WIDTHxHEIGHT")
    layout.add_argument("-o", "--output", help="write JSON to this file")
    layout.set_defaults(func=cmd_layout)

    from . import viewer
    viewer.add_parser(sub)
    from .pdn import cli as pdn_cli
    pdn_cli.add_parser(sub)

    library_mod.add_parser(sub)
    from . import scene_project
    scene_project.add_parsers(sub)
    from . import setup_cli
    setup_cli.add_parsers(sub)
    from . import onboarding
    onboarding.add_parsers(sub)
    from . import catalog_cli
    catalog_cli.add_parsers(sub)
    from . import workflow_memory
    workflow_memory.add_parsers(sub)
    from .routing.fanout_audit import add_parser as add_fanout_parser
    add_fanout_parser(sub)
    from .routing.fanout_construct import add_parser as add_fanout_construct_parser
    add_fanout_construct_parser(sub)
    from .routing.fanout_stubs import add_parser as add_fanout_stub_parser
    add_fanout_stub_parser(sub)
    from .pcb_corrections import add_parser as add_pcb_corrections_parser
    add_pcb_corrections_parser(sub)
    from . import schematic_audit
    schematic_audit.add_parsers(sub)
    from . import schematic_review
    schematic_review.add_parsers(sub)
    from . import electrical_assertions, pcb_diagnostics
    electrical_assertions.add_parsers(sub)
    pcb_diagnostics.add_parsers(sub)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "build" and not getattr(args, "output", None):
        path = Path(args.input)
        args.output = str(Path("outputs") / path.stem)
    try:
        return args.func(args)
    except (project.ProjectError, SnapshotError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
