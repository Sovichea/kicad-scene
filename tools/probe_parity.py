"""Compare a probe with an independent edit of a temporary KiCad file.

The probe never writes a source file.  This harness proves that prediction by
copying the design to a temporary directory, applying the equivalent change to
the native file, reloading it, and comparing the two scenes.

Run board scenarios with KiCad's bundled Python:

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/probe_parity.py \
        --board tests/fixtures/native/minimal.kicad_pcb --ref R1 --at 12,5 \
        --rotation 90

Run every declared transformation on the demo project:

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/probe_parity.py \
        --project tests/fixtures/native/minimal.kicad_pro --matrix \
        --output outputs/probe-parity.json

PCB footprints and texts are edited with ``pcbnew``.  Schematic symbols and
fields are edited in the temporary s-expression file, then reloaded by the
schematic parser.  Geometry, metadata, findings, severity, measurements and
the review classification must match in both paths.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kicad_scene import pcb, probe, project, review as review_mod, rules, sch, select  # noqa: E402
from kicad_scene.geom import Poly, Seg, rotate  # noqa: E402
from kicad_scene.scene import Item, Scene  # noqa: E402

try:  # KiCad is optional for schematic-only checks.
    import pcbnew  # type: ignore  # noqa: E402
except ImportError:  # pragma: no cover - exercised by the normal runtime
    pcbnew = None

TOLERANCE = 1e-3
COPY_IGNORE = shutil.ignore_patterns(
    "outputs",
    "*.kicad_prl",
    "*.lck",
    ".history",
    "__pycache__",
    "*.pyc",
    ".pytest_cache",
    ".git",
)


class ParityError(RuntimeError):
    pass


@dataclass(slots=True)
class Scenario:
    name: str
    target: Item
    at: tuple[float, float] | None
    rotation: float | None


def load_scene(path: Path) -> Scene:
    suffix = path.suffix.lower()
    if suffix == ".kicad_pro":
        return project.load(path)
    if suffix == ".kicad_pcb":
        return pcb.load(path)
    if suffix == ".kicad_sch":
        return sch.load(path)
    raise ParityError(f"unsupported parity input: {path}")


def options_for(path: Path) -> rules.Options:
    candidate = path
    if path.suffix.lower() == ".kicad_pcb":
        sibling = path.with_suffix(".kicad_pro")
        if sibling.is_file():
            candidate = sibling
    options = rules.Options()
    if candidate.suffix.lower() == ".kicad_pro":
        values, sources, warnings, unsupported = project.design_rules(candidate)
        for key, value in values.items():
            setattr(options, key, value)
        options.sources.update(sources)
        options.warnings.extend(warnings)
        options.unsupported.extend(unsupported)
    return options


def fingerprint(paths: list[Path]) -> dict[str, dict]:
    result = {}
    for path in sorted({Path(entry) for entry in paths}):
        data = path.read_bytes()
        result[str(path)] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    return result


def _number(value: float) -> str:
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


# ---------------------------------------------------------------- scene compare


def _descendants(scene: Scene, target: Item) -> list[Item]:
    items = {item.uid: item for item in scene.items}
    result = [target]
    for item in scene.items:
        parent = item.parent
        seen: set[str] = set()
        while parent and parent not in seen:
            if parent == target.uid:
                result.append(item)
                break
            seen.add(parent)
            node = items.get(parent)
            parent = node.parent if node else None
    return result


def _clean_meta(value):
    if isinstance(value, float):
        return round(value, 3)
    if isinstance(value, (list, tuple)):
        return [_clean_meta(entry) for entry in value]
    if isinstance(value, dict):
        return {str(key): _clean_meta(entry) for key, entry in sorted(value.items()) if key != "corners"}
    return value


def _prim(prim):
    if isinstance(prim, Seg):
        return {
            "kind": "seg",
            "a": [round(prim.a[0], 3), round(prim.a[1], 3)],
            "b": [round(prim.b[0], 3), round(prim.b[1], 3)],
            "width": round(prim.width, 3),
        }
    points = [[round(point[0], 3), round(point[1], 3)] for point in prim.points]
    return {
        "kind": "poly",
        "points": points,
        "closed": prim.closed,
        "width": round(prim.width, 3),
        "filled": prim.filled,
    }


def item_snapshot(item: Item) -> dict:
    angle = item.angle
    if item.kind in ("text", "field"):
        angle %= 180.0
    meta = dict(item.meta)
    meta.pop("corners", None)
    if item.kind in ("text", "field"):
        # 180-degree text is serialized with swapped justification; the
        # resulting box is compared through prims and the box itself.
        meta.pop("hjust", None)
        meta.pop("vjust", None)
    return {
        "kind": item.kind,
        "box": [round(value, 3) for value in (item.box.x0, item.box.y0, item.box.x1, item.box.y1)],
        "layer": item.layer,
        "text": item.text,
        "size": round(item.size, 3),
        "angle": round(angle, 3),
        "ref": item.ref,
        "pin": item.pin,
        "net": item.net,
        "parent": item.parent,
        "hidden": item.hidden,
        "prims": [_prim(prim) for prim in item.prims],
        "meta": _clean_meta(meta),
    }


def _close(first, second) -> bool:
    if isinstance(first, (int, float)) and isinstance(second, (int, float)):
        return abs(float(first) - float(second)) <= TOLERANCE
    if isinstance(first, list) and isinstance(second, list):
        return len(first) == len(second) and all(_close(a, b) for a, b in zip(first, second))
    if isinstance(first, dict) and isinstance(second, dict):
        return first.keys() == second.keys() and all(_close(first[key], second[key]) for key in first)
    return first == second


def compare_items(predicted: Scene, native: Scene, target_uid: str) -> list[dict]:
    predicted_target = predicted.item(target_uid)
    native_target = native.item(target_uid)
    if predicted_target is None or native_target is None:
        return [{"uid": target_uid, "reason": "target missing"}]
    expected = {item.uid: item for item in _descendants(predicted, predicted_target)}
    actual = {item.uid: item for item in _descendants(native, native_target)}
    mismatches = []
    for uid in sorted(set(expected) | set(actual)):
        if uid not in expected:
            mismatches.append({"uid": uid, "reason": "missing from probe prediction"})
            continue
        if uid not in actual:
            mismatches.append({"uid": uid, "reason": "missing from native reload"})
            continue
        before = item_snapshot(expected[uid])
        after = item_snapshot(actual[uid])
        if not _close(before, after):
            differences = []
            for key in before:
                if not _close(before[key], after[key]):
                    differences.append({"field": key, "predicted": before[key], "native": after[key]})
            mismatches.append({"uid": uid, "differences": differences})
    return mismatches


def _finding_key(finding) -> tuple:
    return (finding.doc, finding.rule, finding.variant, tuple(sorted(finding.uids)))


def _measured(finding) -> dict:
    result = {}
    for key, value in finding.measured.items():
        result[key] = round(value, 4) if isinstance(value, float) else value
    return result


def compare_findings(predicted: Scene, native: Scene) -> dict:
    expected = {_finding_key(finding): finding for finding in predicted.findings}
    actual = {_finding_key(finding): finding for finding in native.findings}
    missing = [
        {"key": key, "rule": expected[key].rule, "severity": expected[key].severity}
        for key in sorted(set(expected) - set(actual), key=str)
    ]
    extra = [
        {"key": key, "rule": actual[key].rule, "severity": actual[key].severity}
        for key in sorted(set(actual) - set(expected), key=str)
    ]
    mismatched = []
    for key in sorted(set(expected) & set(actual), key=str):
        left, right = expected[key], actual[key]
        differences = []
        if left.severity != right.severity:
            differences.append({"field": "severity", "predicted": left.severity, "native": right.severity})
        if not _close(_measured(left), _measured(right)):
            differences.append({"field": "measured", "predicted": _measured(left), "native": _measured(right)})
        if set(left.uids) != set(right.uids):
            differences.append({"field": "uids", "predicted": sorted(left.uids), "native": sorted(right.uids)})
        if differences:
            mismatched.append({"key": key, "rule": left.rule, "differences": differences})
    return {"missing": missing, "extra": extra, "mismatched": mismatched}


def _change_signature(change) -> tuple:
    finding = change.finding
    values = []
    for value in (change.before_value, change.after_value):
        values.append(round(value, 4) if isinstance(value, float) else value)
    return (
        change.status,
        finding.rule,
        finding.variant,
        tuple(sorted(finding.uids)),
        finding.severity,
        change.metric,
        *values,
    )


def compare_classification(predicted: Scene, native: Scene) -> dict:
    expected = [change for change in predicted.review.changes]
    native_review = review_mod.review(predicted.original, native)
    actual = [change for change in native_review.changes]
    left = sorted(_change_signature(change) for change in expected)
    right = sorted(_change_signature(change) for change in actual)
    return {
        "predicted_counts": predicted.counts,
        "native_counts": native_review.counts(),
        "missing": [list(entry) for entry in left if entry not in right],
        "extra": [list(entry) for entry in right if entry not in left],
    }


# ------------------------------------------------------------- schematic edits


def _scan_nodes(text: str) -> list[dict]:
    """Position-aware s-expression nodes; strings are skipped as tokens."""
    nodes: list[dict] = []
    stack: list[dict] = []
    index = 0
    size = len(text)
    while index < size:
        char = text[index]
        if char in " \t\r\n":
            index += 1
            continue
        if char == "(":
            node = {
                "start": index,
                "end": None,
                "tag": None,
                "atoms": [],
                "children": [],
                "parent": stack[-1] if stack else None,
            }
            if stack:
                stack[-1]["children"].append(node)
            stack.append(node)
            nodes.append(node)
            index += 1
            continue
        if char == ")":
            if stack:
                stack[-1]["end"] = index + 1
                stack.pop()
            index += 1
            continue
        if char == '"':
            start = index
            index += 1
            value = []
            while index < size:
                if text[index] == "\\" and index + 1 < size:
                    value.append(text[index + 1])
                    index += 2
                    continue
                if text[index] == '"':
                    index += 1
                    break
                value.append(text[index])
                index += 1
            if stack:
                stack[-1]["atoms"].append(("".join(value), start, index))
            continue
        start = index
        while index < size and text[index] not in ' \t\r\n()"':
            index += 1
        if stack:
            stack[-1]["atoms"].append((text[start:index], start, index))
    for node in nodes:
        if node["atoms"]:
            node["tag"] = node["atoms"][0][0]
    return nodes


def _at_values(node: dict) -> tuple[float, float, float]:
    at = next((child for child in node["children"] if child["tag"] == "at"), None)
    if at is None:
        raise ParityError("node has no at child")
    values = [entry[0] for entry in at["atoms"][1:]]
    x = float(values[0])
    y = float(values[1])
    angle = float(values[2]) if len(values) > 2 else 0.0
    return x, y, angle


def _node_for_uuid(nodes: list[dict], uid: str) -> dict:
    for node in nodes:
        if node["tag"] == "uuid" and len(node["atoms"]) >= 2 and node["atoms"][1][0] == uid:
            if node["parent"] is None:
                raise ParityError(f"uuid {uid} has no enclosing node")
            return node["parent"]
    raise ParityError(f"uuid {uid} was not found in the schematic")


def _property_node(nodes: list[dict], uid: str) -> dict:
    """Resolve a synthetic ``symbol:Field`` item id to its property node."""
    symbol_uid, _, field = uid.partition(":")
    if not field:
        raise ParityError(f"{uid} is not a schematic property id")
    symbol = _node_for_uuid(nodes, symbol_uid)
    for prop in symbol["children"]:
        if prop["tag"] == "property" and len(prop["atoms"]) >= 2 and prop["atoms"][1][0] == field:
            return prop
    raise ParityError(f"property {field} was not found on {symbol_uid}")


def _replace_at(node: dict, x: float, y: float, angle: float) -> tuple[int, int, str]:
    at = next((child for child in node["children"] if child["tag"] == "at"), None)
    if at is None:
        raise ParityError("node has no at child")
    return at["start"], at["end"], f"(at {_number(x)} {_number(y)} {_number(angle)})"


def _apply_edits(text: str, edits: list[tuple[int, int, str]]) -> str:
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    return text


def _schematic_edits(text: str, target: Item, at, rotation) -> list[tuple[int, int, str]]:
    nodes = _scan_nodes(text)
    node = _property_node(nodes, target.uid) if target.kind in ("text", "field") and target.parent else _node_for_uuid(nodes, target.uid)
    edits: list[tuple[int, int, str]] = []
    if target.kind == "symbol":
        old_x, old_y, old_angle = _at_values(node)
        new_angle = float(rotation) if rotation is not None else old_angle
        delta = (new_angle - old_angle) % 360.0
        offset = (at[0] - old_x, at[1] - old_y) if at is not None else (0.0, 0.0)
        edits.append(_replace_at(node, old_x + offset[0], old_y + offset[1], new_angle))
        for prop in node["children"]:
            if prop["tag"] != "property":
                continue
            try:
                px, py, prop_angle = _at_values(prop)
            except ParityError:
                continue
            moved = rotate((px - old_x, py - old_y), delta)
            edits.append(
                _replace_at(
                    prop,
                    moved[0] + old_x + offset[0],
                    moved[1] + old_y + offset[1],
                    prop_angle,
                )
            )
    elif target.kind in ("text", "field"):
        old_x, old_y, old_angle = _at_values(node)
        new_angle = (old_angle + (float(rotation) - target.angle)) % 360.0 if rotation is not None else old_angle
        new_x, new_y = (at if at is not None else (old_x, old_y))
        edits.append(_replace_at(node, new_x, new_y, new_angle))
    else:
        raise ParityError(f"schematic parity does not support {target.kind}")
    return edits


# ------------------------------------------------------------------ PCB edits


def _require_pcbnew() -> None:
    if pcbnew is None:
        raise ParityError("pcbnew is required for PCB parity; run with KiCad's bundled Python")


def _board_item_uuid(item) -> str:
    return item.m_Uuid.AsString()


def _apply_pcb(path: Path, target: Item, at, rotation) -> None:
    _require_pcbnew()
    board = pcbnew.LoadBoard(str(path))
    if target.kind == "footprint":
        footprint = next((entry for entry in board.GetFootprints() if _board_item_uuid(entry) == target.uid), None)
        if footprint is None:
            raise ParityError(f"native footprint {target.uid} not found")
        if at is not None:
            footprint.SetPosition(pcbnew.VECTOR2I_MM(at[0], at[1]))
        if rotation is not None:
            footprint.SetOrientationDegrees(rotation)
    elif target.kind in ("text", "field"):
        text = None
        for footprint in board.GetFootprints():
            for field in footprint.GetFields():
                if _board_item_uuid(field) == target.uid:
                    text = field
                    break
            if text is not None:
                break
        if text is None:
            for drawing in board.GetDrawings():
                if isinstance(drawing, pcbnew.PCB_TEXT) and _board_item_uuid(drawing) == target.uid:
                    text = drawing
                    break
        if text is None:
            raise ParityError(f"native text {target.uid} not found")
        if at is not None:
            text.SetPosition(pcbnew.VECTOR2I_MM(at[0], at[1]))
        if rotation is not None:
            text.SetTextAngleDegrees(rotation)
    else:
        raise ParityError(f"board parity does not support {target.kind}")
    pcbnew.SaveBoard(str(path), board)


# -------------------------------------------------------------------- harness


def _copy_tree(source: Path, destination: Path) -> None:
    shutil.copytree(source, destination, ignore=COPY_IGNORE, dirs_exist_ok=True)


def _temp_relative(base: Path, path: Path) -> Path:
    try:
        return path.resolve().relative_to(base.resolve())
    except ValueError as error:
        raise ParityError(f"{path} is outside the project directory {base}") from error


def native_scene(
    scene: Scene,
    input_path: Path,
    options: rules.Options,
    target: Item,
    at: tuple[float, float] | None,
    rotation: float | None,
) -> Scene:
    """Apply the equivalent change to a temporary copy and reload it."""
    doc = scene.doc(target.doc)
    if doc is None or not doc.path:
        raise ParityError(f"target {target.label()} has no source document")
    source_doc = Path(doc.path)
    base = input_path.parent
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / "design"
        _copy_tree(base, root)
        temp_input = root / _temp_relative(base, input_path)
        temp_doc = root / _temp_relative(base, source_doc)
        if doc.kind == "board":
            _apply_pcb(temp_doc, target, at, rotation)
        else:
            text = temp_doc.read_text(encoding="utf-8")
            text = _apply_edits(text, _schematic_edits(text, target, at, rotation))
            temp_doc.write_text(text, encoding="utf-8", newline="\n")
        native = load_scene(temp_input)
        rules.lint(native, options)
    return native


def run_scenario(scene: Scene, input_path: Path, options: rules.Options, scenario: Scenario) -> dict:
    target = scenario.target
    sources = [input_path, *[Path(entry.path) for entry in scene.docs if entry.path]]
    before = fingerprint(sources)
    prediction = probe.probe(scene, target, at=scenario.at, rotation=scenario.rotation, options=options)
    native = native_scene(scene, input_path, options, target, scenario.at, scenario.rotation)
    after = fingerprint(sources)
    doc = scene.doc(target.doc)
    item_mismatches = compare_items(prediction.modified, native, target.uid)
    finding_mismatches = compare_findings(prediction.modified, native)
    classification = compare_classification(prediction, native)
    classification_ok = (
        classification["predicted_counts"] == classification["native_counts"]
        and not classification["missing"]
        and not classification["extra"]
    )
    ok = (
        not item_mismatches
        and not finding_mismatches["missing"]
        and not finding_mismatches["extra"]
        and not finding_mismatches["mismatched"]
        and classification_ok
        and before == after
    )
    return {
        "name": scenario.name,
        "target": target.label(),
        "uid": target.uid,
        "kind": target.kind,
        "doc": doc.name,
        "at": list(scenario.at) if scenario.at is not None else None,
        "rotation": scenario.rotation,
        "ok": ok,
        "predicted_findings": len(prediction.modified.findings),
        "native_findings": len(native.findings),
        "item_mismatches": item_mismatches,
        "finding_mismatches": finding_mismatches,
        "classification": classification,
        "source_files_unchanged": before == after,
    }


def _pick(scene: Scene, predicate) -> Item | None:
    return next((item for item in scene.items if predicate(item)), None)


def matrix_scenarios(scene: Scene) -> list[Scenario]:
    scenarios: list[Scenario] = []
    footprint = _pick(
        scene,
        lambda item: item.kind == "footprint"
        and item.ref
        and isinstance(item.meta.get("origin"), list)
        and not item.meta.get("dnp"),
    )
    if footprint is not None:
        x, y = footprint.meta["origin"]
        scenarios.append(Scenario("footprint translate", footprint, (x + 3.0, y + 2.0), None))
        scenarios.append(Scenario("footprint rotate", footprint, None, (footprint.angle + 90.0) % 360.0))
        field = _pick(
            scene,
            lambda item: item.kind == "text"
            and item.parent == footprint.uid
            and item.meta.get("field") == "Reference"
            and not item.hidden,
        )
        if field is not None:
            ax, ay = field.meta["anchor"]
            scenarios.append(Scenario("footprint text translate", field, (ax + 2.0, ay + 1.0), None))
            scenarios.append(Scenario("footprint text rotate", field, None, (field.angle + 90.0) % 360.0))
    board_text = _pick(
        scene,
        lambda item: item.kind == "text"
        and item.parent is None
        and scene.doc(item.doc) is not None
        and scene.doc(item.doc).kind == "board"
        and isinstance(item.meta.get("anchor"), list),
    )
    if board_text is not None:
        ax, ay = board_text.meta["anchor"]
        scenarios.append(Scenario("board text translate", board_text, (ax + 2.0, ay + 1.0), None))
        scenarios.append(Scenario("board text rotate", board_text, None, (board_text.angle + 90.0) % 360.0))
    schematic_text = _pick(
        scene,
        lambda item: item.kind == "text"
        and item.parent is None
        and scene.doc(item.doc) is not None
        and scene.doc(item.doc).kind != "board"
        and isinstance(item.meta.get("anchor"), list),
    )
    if schematic_text is not None:
        ax, ay = schematic_text.meta["anchor"]
        scenarios.append(Scenario("schematic text translate", schematic_text, (ax + 2.0, ay + 1.0), None))
        scenarios.append(Scenario("schematic text rotate", schematic_text, None, (schematic_text.angle + 90.0) % 360.0))
    symbol = _pick(
        scene,
        lambda item: item.kind == "symbol" and item.ref and isinstance(item.meta.get("origin"), list),
    )
    if symbol is not None:
        x, y = symbol.meta["origin"]
        scenarios.append(Scenario("symbol translate", symbol, (x + 3.0, y + 2.0), None))
        field = _pick(
            scene,
            lambda item: item.kind in ("text", "field")
            and item.parent == symbol.uid
            and isinstance(item.meta.get("anchor"), list)
            and not item.hidden,
        )
        if field is not None:
            ax, ay = field.meta["anchor"]
            scenarios.append(Scenario("symbol field translate", field, (ax + 2.0, ay + 1.0), None))
            scenarios.append(Scenario("symbol field rotate", field, None, (field.angle + 90.0) % 360.0))
    return scenarios


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", "--board", "--project", dest="input", required=True, help="KiCad project, board or schematic")
    parser.add_argument("--ref", help="target reference, for example C12 or U1.Reference")
    parser.add_argument("--uid", help="target item UUID")
    parser.add_argument("--at", help="translations target as x,y")
    parser.add_argument("--rotation", type=float)
    parser.add_argument("--matrix", action="store_true", help="run every declared transformation on representative targets")
    parser.add_argument("--output")
    args = parser.parse_args(argv)

    input_path = Path(args.input).resolve()
    scene = load_scene(input_path)
    options = options_for(input_path)
    rules.lint(scene, options)
    if args.matrix:
        scenarios = matrix_scenarios(scene)
        if not scenarios:
            raise SystemExit("no supported targets were found for the parity matrix")
    else:
        if args.uid:
            target = scene.item(args.uid)
            if target is None:
                raise SystemExit(f"item {args.uid!r} not found")
        elif args.ref:
            target = select.resolve_item(scene, args.ref)
        else:
            raise SystemExit("pass --ref, --uid or --matrix")
        at = tuple(float(value) for value in args.at.split(",")) if args.at else None
        if at is None and args.rotation is None:
            raise SystemExit("pass --at and/or --rotation")
        scenarios = [Scenario("probe", target, at, args.rotation)]

    results = []
    for scenario in scenarios:
        try:
            results.append(run_scenario(scene, input_path, options, scenario))
        except (ParityError, probe.ProbeError) as error:
            results.append({"name": scenario.name, "target": scenario.target.label(), "ok": False, "error": str(error)})
    payload = {
        "input": str(input_path),
        "source": fingerprint([input_path, *[Path(doc.path) for doc in scene.docs if doc.path]]),
        "results": results,
        "ok": all(result.get("ok") for result in results),
    }
    text = json.dumps(payload, indent=1)
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
