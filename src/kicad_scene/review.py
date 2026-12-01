"""Changed-area review of findings between two scene snapshots.

The low-level ``diff`` command compares item boxes.  This module answers the
reviewer's question instead: which findings appeared or got worse, where, and
what changed in the measured value?  Finding identity is stable across a
measurement change (see :attr:`kicad_scene.scene.Finding.id`), so a clearance
that drops from 0.12 mm to 0.08 mm is ``worsened`` rather than one new and one
resolved finding.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .geom import Box
from .scene import SEVERITY_ORDER, Finding, Scene, SnapshotError

STATUS_ORDER = {"new": 0, "worsened": 1, "improved": 2, "resolved": 3, "unchanged": 4}

# (measurement key, unit, lower value is worse)
_METRIC_FIELDS = (
    ("clearance", "mm", True),
    ("gap", "mm", True),
    ("spacing", "mm", True),
    ("distance", "mm", True),
    ("drill", "mm", True),
    ("size", "mm", True),
    ("min_ring", "mm", True),
    ("pad_minus_drill", "mm", True),
    ("area", "mm²", False),
    ("overlap", "mm", False),
    ("count", "", False),
)


@dataclass(slots=True)
class Scope:
    sheets: frozenset[str] = frozenset()
    layers: frozenset[str] = frozenset()
    refs: frozenset[str] = frozenset()
    changed_only: bool = False
    margin: float = 0.5
    changed_refs: frozenset[str] = frozenset()
    boxes: dict[str, Box] = field(default_factory=dict)

    @property
    def active(self) -> bool:
        return bool(self.sheets or self.layers or self.refs or self.changed_only)

    def describe(self) -> str:
        parts = []
        if self.sheets:
            parts.append("sheet=" + ",".join(sorted(self.sheets)))
        if self.layers:
            parts.append("layer=" + ",".join(sorted(self.layers)))
        if self.refs:
            labels = sorted(self.refs)
            parts.append("ref=" + _short_list(labels))
        if self.changed_only:
            labels = sorted(self.changed_refs)
            parts.append("changed refs=" + (_short_list(labels) if labels else "none"))
        return " ".join(parts) if parts else "all"


def _short_list(values: list[str], limit: int = 8) -> str:
    if len(values) <= limit:
        return ",".join(values)
    return ",".join(values[:limit]) + f",+{len(values) - limit}"


@dataclass(slots=True)
class Change:
    status: str
    before: Finding | None
    after: Finding | None
    metric: str | None = None
    before_value: float | None = None
    after_value: float | None = None
    unit: str = ""
    required: float | None = None
    required_before: float | None = None
    required_after: float | None = None
    known: bool = False
    in_scope: bool = True
    refs: tuple[str, ...] = ()
    layers: tuple[str, ...] = ()

    @property
    def finding(self) -> Finding:
        value = self.after or self.before
        assert value is not None
        return value

    @property
    def rule(self) -> str:
        return self.finding.rule

    @property
    def severity(self) -> str:
        return self.finding.severity

    def value_text(self) -> str:
        if self.metric is None:
            return self.severity
        if self.status in ("worsened", "improved") and self.before_value is not None and self.after_value is not None:
            text = f"{_number(self.before_value, self.unit)} -> {_number(self.after_value, self.unit)} {self.unit}"
        else:
            value = self.after_value if self.after_value is not None else self.before_value
            text = f"{_number(value, self.unit)} {self.unit}" if value is not None else self.metric
        if self.required is not None:
            if self.required_before is not None and self.required_after is not None and abs(self.required_before - self.required_after) > 1e-9:
                text += (
                    f" (required {_number(self.required_before, self.unit)} -> "
                    f"{_number(self.required_after, self.unit)} {self.unit})"
                )
            else:
                text += f" (required {_number(self.required, self.unit)} {self.unit})"
        return text.strip()


@dataclass(slots=True)
class Review:
    before: Scene
    after: Scene
    changes: list[Change]
    scope: Scope
    warnings: list[str] = field(default_factory=list)

    @property
    def in_scope(self) -> list[Change]:
        return [change for change in self.changes if change.in_scope]

    @property
    def outside(self) -> list[Change]:
        return [change for change in self.changes if not change.in_scope]

    @property
    def known_overhangs(self) -> list[Change]:
        return [change for change in self.changes if change.known]

    @property
    def regressions(self) -> list[Change]:
        """New or worsened error/warning findings, excluding known overhangs."""
        return [
            change
            for change in self.in_scope
            if change.status in ("new", "worsened") and change.severity != "info" and not change.known
        ]

    def counts(self, changes: Iterable[Change] | None = None) -> dict[str, int]:
        result = {status: 0 for status in STATUS_ORDER}
        for change in self.changes if changes is None else changes:
            result[change.status] = result.get(change.status, 0) + 1
        return result


class _Index:
    """Item lookup plus a parent-chain reference resolver."""

    def __init__(self, scene: Scene):
        self.items = {item.uid: item for item in scene.items}
        self._refs: dict[str, str | None] = {}

    def ref(self, uid: str) -> str | None:
        if uid in self._refs:
            return self._refs[uid]
        seen: set[str] = set()
        item = self.items.get(uid)
        while item is not None:
            if item.ref:
                self._refs[uid] = item.ref
                return item.ref
            if item.uid in seen or not item.parent:
                break
            seen.add(item.uid)
            item = self.items.get(item.parent)
        self._refs[uid] = None
        return None

    def layer_set(self, uid: str) -> set[str]:
        item = self.items.get(uid)
        if item is None or not item.layer:
            return set()
        return {part.strip().lower() for part in item.layer.split(",") if part.strip()}

    def group_boxes(self) -> dict[str, Box]:
        boxes: dict[str, Box] = {}
        for uid, item in self.items.items():
            ref = self.ref(uid)
            if ref is None:
                continue
            if ref in boxes:
                boxes[ref] = boxes[ref].union(item.box)
            else:
                boxes[ref] = item.box
        return boxes


def _metric(finding: Finding) -> tuple[str, float, str, bool] | None:
    measured = finding.measured
    if finding.rule == "FP-DRILL" and "drill" in measured and "pad" in measured:
        try:
            return "pad_minus_drill", float(measured["pad"]) - float(measured["drill"]), "mm", True
        except (TypeError, ValueError):
            return None
    for key, unit, lower_is_worse in _METRIC_FIELDS:
        value = measured.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return key, float(value), unit, lower_is_worse
    return None


def _tolerance(unit: str, linear_tolerance: float, area_tolerance: float) -> float:
    if unit == "mm²":
        return area_tolerance
    if unit == "":
        return 0.0
    return linear_tolerance


def _number(value: float, unit: str) -> str:
    if unit == "":
        return str(int(round(value)))
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text if text != "-0" else "0"


def _required_value(finding: Finding | None) -> float | None:
    if finding is None:
        return None
    value = finding.measured.get("required")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _required(before: Finding | None, after: Finding | None) -> float | None:
    return _required_value(after) if _required_value(after) is not None else _required_value(before)


def _new_change(status: str, before: Finding | None, after: Finding | None) -> Change:
    metric = _metric(after or before)  # type: ignore[arg-type]
    return Change(
        status=status,
        before=before,
        after=after,
        metric=metric[0] if metric else None,
        before_value=metric[1] if metric and before is not None else None,
        after_value=metric[1] if metric and after is not None else None,
        unit=metric[2] if metric else "",
        required=_required(before, after),
        required_before=_required_value(before),
        required_after=_required_value(after),
    )


def _compare(before: Finding, after: Finding, linear_tolerance: float, area_tolerance: float) -> Change:
    before_metric = _metric(before)
    after_metric = _metric(after)
    required_before = _required_value(before)
    required_after = _required_value(after)
    if before_metric and after_metric and before_metric[0] == after_metric[0]:
        name, before_value, unit, lower_is_worse = before_metric
        after_value = after_metric[1]
        tolerance = _tolerance(unit, linear_tolerance, area_tolerance)
        if lower_is_worse:
            if after_value < before_value - tolerance:
                status = "worsened"
            elif after_value > before_value + tolerance:
                status = "improved"
            else:
                status = "unchanged"
        else:
            if after_value > before_value + tolerance:
                status = "worsened"
            elif after_value < before_value - tolerance:
                status = "improved"
            else:
                status = "unchanged"
        if status == "unchanged" and required_before is not None and required_after is not None:
            if abs(required_before - required_after) > tolerance:
                before_margin = before_value - required_before
                after_margin = after_value - required_after
                if lower_is_worse:
                    if after_margin < before_margin - tolerance:
                        status = "worsened"
                    elif after_margin > before_margin + tolerance:
                        status = "improved"
                else:
                    if after_margin > before_margin + tolerance:
                        status = "worsened"
                    elif after_margin < before_margin - tolerance:
                        status = "improved"
        return Change(
            status=status,
            before=before,
            after=after,
            metric=name,
            before_value=before_value,
            after_value=after_value,
            unit=unit,
            required=_required(before, after),
            required_before=required_before,
            required_after=required_after,
        )

    before_rank = SEVERITY_ORDER.get(before.severity, 9)
    after_rank = SEVERITY_ORDER.get(after.severity, 9)
    if after_rank < before_rank:
        status = "worsened"
    elif after_rank > before_rank:
        status = "improved"
    else:
        status = "unchanged"
    return Change(
        status=status,
        before=before,
        after=after,
        required=_required(before, after),
        required_before=required_before,
        required_after=required_after,
    )


def classify(
    before: Scene,
    after: Scene,
    linear_tolerance: float = 0.005,
    area_tolerance: float = 0.01,
) -> list[Change]:
    before_map = {finding.id: finding for finding in before.findings}
    after_map = {finding.id: finding for finding in after.findings}
    changes: list[Change] = []
    for finding_id, finding in after_map.items():
        old = before_map.get(finding_id)
        if old is None:
            changes.append(_new_change("new", None, finding))
        else:
            changes.append(_compare(old, finding, linear_tolerance, area_tolerance))
    for finding_id, finding in before_map.items():
        if finding_id not in after_map:
            changes.append(_new_change("resolved", finding, None))
    changes.sort(
        key=lambda change: (
            0 if change.in_scope else 1,
            STATUS_ORDER.get(change.status, 9),
            SEVERITY_ORDER.get(change.severity, 9),
            change.finding.doc,
            change.rule,
            change.finding.box.y0,
            change.finding.box.x0,
        )
    )
    return changes


def _groups(index: _Index) -> dict[str, dict[str, str]]:
    groups: dict[str, dict[str, str]] = {}
    for uid, item in index.items.items():
        ref = index.ref(uid)
        if ref is None:
            continue
        groups.setdefault(ref, {})[uid] = item.semantic_fingerprint()
    return groups


def _changed_refs(before: _Index, after: _Index) -> set[str]:
    before_groups = _groups(before)
    after_groups = _groups(after)
    refs = set(before_groups) | set(after_groups)
    return {
        ref
        for ref in refs
        if before_groups.get(ref) != after_groups.get(ref)
    }


def _ref_boxes(before: _Index, after: _Index, refs: set[str]) -> dict[str, Box]:
    boxes: dict[str, Box] = {}
    for index in (before, after):
        for ref, box in index.group_boxes().items():
            if ref not in refs:
                continue
            boxes[ref] = boxes[ref].union(box) if ref in boxes else box
    return boxes


def _change_refs(change: Change, before: _Index, after: _Index) -> tuple[str, ...]:
    finding = change.finding
    refs: set[str] = set()
    for index in (before, after):
        for uid in finding.uids:
            ref = index.ref(uid)
            if ref:
                refs.add(ref)
    return tuple(sorted(refs))


def _change_layers(change: Change, before: _Index, after: _Index) -> tuple[str, ...]:
    layers: set[str] = set()
    for index in (before, after):
        for uid in change.finding.uids:
            layers |= index.layer_set(uid)
    return tuple(sorted(layers))


def _in_scope(change: Change, scope: Scope) -> bool:
    finding = change.finding
    if scope.sheets and finding.doc not in scope.sheets:
        return False
    if scope.layers and not (scope.layers & set(change.layers)):
        return False
    if scope.refs or scope.changed_only:
        wanted = set(scope.refs)
        if scope.changed_only:
            wanted |= set(scope.changed_refs)
        if set(change.refs) & wanted:
            return True
        for box in scope.boxes.values():
            if box.expand(scope.margin).intersects(finding.box):
                return True
        return False
    return True


def snapshot_warnings(before: Scene, after: Scene) -> list[str]:
    """Return non-fatal differences; raise when comparison is unsafe."""
    warnings: list[str] = []
    if before.project and after.project and before.project != after.project:
        warnings.append(f"project names differ: {before.project!r} vs {after.project!r}; verify they are the same design")
    before_coords = before.snapshot.get("coordinates", {}) if before.snapshot else {}
    after_coords = after.snapshot.get("coordinates", {}) if after.snapshot else {}
    before_units = before_coords.get("units")
    after_units = after_coords.get("units")
    if before_units and after_units and before_units != after_units:
        raise SnapshotError(f"snapshot units differ: {before_units!r} vs {after_units!r}")

    if before.snapshot.get("legacy") or after.snapshot.get("legacy"):
        warnings.append("legacy scene snapshot: version metadata is inferred")
    before_version = before.snapshot.get("tool_version")
    after_version = after.snapshot.get("tool_version")
    if before_version and after_version and before_version != after_version:
        warnings.append(f"tool versions differ: {before_version} -> {after_version}")

    before_rules = before.snapshot.get("rules", {}).get("values", {}) if before.snapshot else {}
    after_rules = after.snapshot.get("rules", {}).get("values", {}) if after.snapshot else {}
    for key in sorted(set(before_rules) | set(after_rules)):
        old = before_rules.get(key)
        new = after_rules.get(key)
        if old is not None and new is not None and abs(float(old) - float(new)) > 1e-9:
            warnings.append(f"rule {key} differs: {old:g} -> {new:g}")
    return warnings


def review(
    before: Scene,
    after: Scene,
    *,
    sheets: Iterable[str] = (),
    layers: Iterable[str] = (),
    refs: Iterable[str] = (),
    changed_only: bool = False,
    known_overhangs: Iterable[str] = (),
    margin: float = 0.5,
    linear_tolerance: float = 0.005,
    area_tolerance: float = 0.01,
) -> Review:
    changes = classify(before, after, linear_tolerance=linear_tolerance, area_tolerance=area_tolerance)
    warnings = snapshot_warnings(before, after)
    before_index = _Index(before)
    after_index = _Index(after)
    changed_refs = _changed_refs(before_index, after_index)
    wanted_refs = set(refs) | (changed_refs if changed_only else set())
    scope = Scope(
        sheets=frozenset(sheets),
        layers=frozenset(layer.strip().lower() for layer in layers if layer.strip()),
        refs=frozenset(refs),
        changed_only=changed_only,
        margin=margin,
        changed_refs=frozenset(changed_refs),
        boxes=_ref_boxes(before_index, after_index, wanted_refs),
    )
    known = set(known_overhangs)
    for change in changes:
        change.refs = _change_refs(change, before_index, after_index)
        change.layers = _change_layers(change, before_index, after_index)
        change.known = change.rule == "PCB-FOOTPRINT-OUTSIDE" and bool(set(change.refs) & known)
        change.in_scope = _in_scope(change, scope)
    changes.sort(
        key=lambda change: (
            0 if change.in_scope else 1,
            STATUS_ORDER.get(change.status, 9),
            SEVERITY_ORDER.get(change.severity, 9),
            change.finding.doc,
            change.rule,
            change.finding.box.y0,
            change.finding.box.x0,
        )
    )
    return Review(before=before, after=after, changes=changes, scope=scope, warnings=warnings)


def _actors(change: Change, review: Review) -> str:
    finding = change.finding
    scene = review.after if change.after is not None else review.before
    labels: list[str] = []
    for uid in finding.uids:
        item = scene.item(uid)
        if item is not None:
            labels.append(item.label())
    if not labels:
        return "-"
    if len(labels) > 3:
        return " / ".join(labels[:3]) + f" +{len(labels) - 3}"
    return " / ".join(labels)


def _detail(change: Change, review: Review, geometry: bool) -> str:
    finding = change.finding
    line = f"{change.status:<9} {finding.rule:<22} {finding.doc:<14} {_actors(change, review):<28} {change.value_text()}"
    if geometry:
        scene = review.after if change.after is not None else review.before
        for uid in finding.uids[:4]:
            item = scene.item(uid)
            if item is not None:
                line += f"\n      {item.kind:<10} {item.label():<24} box {_box(item.box)}"
    return line


def _box(box: Box) -> str:
    return f"{box.x0:.2f},{box.y0:.2f} {box.width:.2f}x{box.height:.2f}"


def _summary_counts(counts: dict[str, int]) -> str:
    return (
        f"new {counts.get('new', 0)}  worsened {counts.get('worsened', 0)}  "
        f"improved {counts.get('improved', 0)}  resolved {counts.get('resolved', 0)}  "
        f"unchanged {counts.get('unchanged', 0)}"
    )


def _outside_rules(changes: list[Change]) -> str:
    counts: dict[str, int] = {}
    for change in changes:
        if change.status in ("new", "worsened") and change.severity != "info":
            counts[change.rule] = counts.get(change.rule, 0) + 1
    return ", ".join(f"{rule} {count}" for rule, count in sorted(counts.items()))


def review_text(review: Review, expand: bool = False, geometry: bool = False, limit: int = 20) -> str:
    active = [change for change in review.in_scope if not change.known]
    counts = review.counts(active)
    known_in_scope = [change for change in review.known_overhangs if change.in_scope]
    summary = _summary_counts(counts)
    if known_in_scope:
        summary += f"  |  known overhang {len(known_in_scope)}"
    lines = [
        f"project {review.after.project}  findings {len(review.before.findings)} -> {len(review.after.findings)}",
        f"scope: {review.scope.describe() if review.scope.active else 'all'}",
        summary,
    ]
    for warning in review.warnings:
        lines.append(f"warning: {warning}")

    shown = 0
    for status in ("new", "worsened"):
        group = [change for change in review.in_scope if change.status == status and not change.known]
        visible = group[: max(0, limit - shown)]
        for change in visible:
            lines.append(_detail(change, review, geometry))
        shown += len(visible)
        if len(group) > len(visible):
            lines.append(f"... {len(group) - len(visible)} more {status}")

    for change in review.known_overhangs:
        suffix = "" if change.in_scope else " [outside scope]"
        lines.append(f"known overhang {', '.join(change.refs) or '-'} ({change.rule}, {change.severity}){suffix}")

    overhangs = [
        change
        for change in review.in_scope
        if change.rule == "PCB-FOOTPRINT-OUTSIDE" and not change.known
    ]
    for change in overhangs:
        lines.append(f"overhang {', '.join(change.refs) or '-'} ({change.rule}, {change.severity})")

    if expand:
        for status in ("improved", "resolved", "unchanged"):
            group = [change for change in review.in_scope if change.status == status and not change.known]
            for change in group[:limit]:
                lines.append(_detail(change, review, geometry))
            if len(group) > limit:
                lines.append(f"... {len(group) - limit} more {status}")

    outside = review.outside
    if outside:
        outside_counts = review.counts(outside)
        line = f"outside scope: {_summary_counts(outside_counts)}"
        rules = _outside_rules(outside)
        if rules:
            line += f" ({rules})"
        lines.append(line)
    return "\n".join(lines)


def _change_dict(change: Change) -> dict:
    finding = change.finding
    return {
        "status": change.status,
        "id": finding.id,
        "rule": finding.rule,
        "severity": finding.severity,
        "doc": finding.doc,
        "message": finding.message,
        "uids": finding.uids,
        "refs": list(change.refs),
        "layers": list(change.layers),
        "metric": change.metric,
        "unit": change.unit,
        "before_value": change.before_value,
        "after_value": change.after_value,
        "required": change.required,
        "required_before": change.required_before,
        "required_after": change.required_after,
        "known": change.known,
        "in_scope": change.in_scope,
        "box": list(finding.box.rounded(3)),
        "before_message": change.before.message if change.before else None,
        "after_message": change.after.message if change.after else None,
    }


def review_dict(review: Review) -> dict:
    return {
        "project": review.after.project,
        "scope": {
            "sheets": sorted(review.scope.sheets),
            "layers": sorted(review.scope.layers),
            "refs": sorted(review.scope.refs),
            "changed_only": review.scope.changed_only,
            "changed_refs": sorted(review.scope.changed_refs),
        },
        "counts": review.counts(review.in_scope),
        "counts_outside": review.counts(review.outside),
        "warnings": list(review.warnings),
        "changes": [_change_dict(change) for change in review.changes],
    }


def review_md(review: Review, limit: int = 20) -> str:
    active = [change for change in review.in_scope if not change.known]
    counts = review.counts(active)
    known_in_scope = [change for change in review.known_overhangs if change.in_scope]
    summary = _summary_counts(counts)
    if known_in_scope:
        summary += f"  |  known overhang {len(known_in_scope)}"
    lines = [
        "# Changed-area review",
        "",
        f"- project: `{review.after.project}`",
        f"- scope: {review.scope.describe() if review.scope.active else 'all'}",
        f"- findings: {len(review.before.findings)} -> {len(review.after.findings)}",
        f"- {summary}",
    ]
    for warning in review.warnings:
        lines.append(f"- warning: {warning}")
    lines.extend(
        [
            "",
            "| status | rule | doc | refs | change |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    visible = [change for change in review.in_scope if change.status in ("new", "worsened") or change.known]
    for change in visible[:limit]:
        refs = ", ".join(change.refs) or "-"
        lines.append(
            f"| {change.status} | `{change.rule}` | {change.finding.doc} | {refs} | {change.value_text()} |"
        )
    if len(visible) > limit:
        lines.append(f"| ... | | | | {len(visible) - limit} more |")
    outside = review.outside
    if outside:
        outside_counts = review.counts(outside)
        lines.append("")
        lines.append(f"Outside scope: {_summary_counts(outside_counts)}")
        rules = _outside_rules(outside)
        if rules:
            lines.append(f"Outside rules: {rules}")
    return "\n".join(lines)
