"""Read-only hypothetical placement evaluation.

The probe clones the scene, transforms the target object and its children in
memory, lints the clone, and reports the finding delta.  It never writes a
KiCad file.  Connectivity, zone refill and copper re-routing are outside the
geometric model and are reported as not evaluated.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

from . import review as review_mod, rules
from .geom import Box, Poly, Seg, rotate
from .scene import Item, Scene

SUPPORTED_KINDS = {"footprint", "symbol", "text", "field"}


class ProbeError(ValueError):
    pass


@dataclass(slots=True)
class ProbeResult:
    target_uid: str
    label: str
    at: tuple[float, float]
    rotation: float
    original: Scene
    modified: Scene
    review: review_mod.Review

    @property
    def counts(self) -> dict[str, int]:
        return self.review.counts(self.review.changes)

    @property
    def regressions(self) -> list[review_mod.Change]:
        return self.review.regressions

    @property
    def geometry(self) -> str:
        return "new or worsened supported findings" if self.regressions else "no new or worsened supported findings"

    @property
    def existing_errors(self) -> int:
        return sum(1 for finding in self.original.findings if finding.severity == "error")

    @property
    def analysis(self) -> dict:
        return self.original.analysis_policy("probe")


def _descendants(scene: Scene, target: Item) -> list[Item]:
    items = {item.uid: item for item in scene.items}
    result = [target]
    for item in scene.items:
        parent = item.parent
        seen = set()
        while parent and parent not in seen:
            if parent == target.uid:
                result.append(item)
                break
            seen.add(parent)
            node = items.get(parent)
            parent = node.parent if node else None
    return result


def _transform_point(point, pivot, angle, offset):
    moved = rotate((point[0] - pivot[0], point[1] - pivot[1]), angle)
    return (moved[0] + pivot[0] + offset[0], moved[1] + pivot[1] + offset[1])


def _transform_meta(item: Item, pivot, angle, offset) -> None:
    for key in ("anchor", "at", "center", "origin", "endpoint", "body_end"):
        value = item.meta.get(key)
        if isinstance(value, (list, tuple)) and len(value) >= 2:
            item.meta[key] = list(_transform_point((value[0], value[1]), pivot, angle, offset))
    corners = item.meta.get("corners")
    if isinstance(corners, (list, tuple)):
        item.meta["corners"] = tuple(_transform_point((point[0], point[1]), pivot, angle, offset) for point in corners)


def _transform_item(item: Item, pivot, angle, offset) -> None:
    prims = []
    for prim in item.prims:
        if isinstance(prim, Seg):
            prims.append(Seg(_transform_point(prim.a, pivot, angle, offset), _transform_point(prim.b, pivot, angle, offset), prim.width))
        else:
            prims.append(
                Poly(
                    tuple(_transform_point(point, pivot, angle, offset) for point in prim.points),
                    closed=prim.closed,
                    width=prim.width,
                    filled=prim.filled,
                )
            )
    item.prims = prims
    _transform_meta(item, pivot, angle, offset)
    if prims:
        box = prims[0].box
        for prim in prims[1:]:
            box = box.union(prim.box)
        item.box = box
    elif item.meta.get("corners"):
        item.box = Box.from_points(tuple(tuple(point) for point in item.meta["corners"]))
    else:
        corners = item.box.corners()
        item.box = Box.from_points(_transform_point(point, pivot, angle, offset) for point in corners)
    if item.kind in ("text", "field", "footprint", "symbol"):
        item.angle = (item.angle + angle) % 360.0
    if isinstance(item.meta.get("angle"), (int, float)):
        item.meta["angle"] = (float(item.meta["angle"]) + angle) % 360.0


def _position(item: Item) -> tuple[float, float]:
    if item.kind in ("footprint", "symbol") and item.meta.get("origin"):
        origin = item.meta["origin"]
        return (float(origin[0]), float(origin[1]))
    if item.kind in ("text", "field") and item.meta.get("anchor"):
        anchor = item.meta["anchor"]
        return (float(anchor[0]), float(anchor[1]))
    return item.box.center


def probe(
    scene: Scene,
    target: Item,
    *,
    at: tuple[float, float] | None = None,
    rotation: float | None = None,
    options: rules.Options | None = None,
) -> ProbeResult:
    if target.kind not in SUPPORTED_KINDS:
        raise ProbeError(f"probe does not support {target.kind} objects")
    if at is None and rotation is None:
        raise ProbeError("probe needs --at and/or --rotation")
    if target.kind == "symbol" and rotation is not None and (float(rotation) - target.angle) % 360.0 != 0.0:
        raise ProbeError("symbol rotation is not supported; translate the symbol or rotate its fields")
    options = options or rules.Options()
    clone = copy.deepcopy(scene)
    clone.findings = []
    target_clone = clone.item(target.uid)
    if target_clone is None:
        raise ProbeError(f"target {target.uid} is missing from the clone")
    group = _descendants(clone, target_clone)
    if target_clone.kind in ("footprint", "symbol"):
        pivot = target_clone.meta.get("origin") or list(target_clone.box.center)
    else:
        pivot = target_clone.meta.get("anchor") or list(_position(target_clone))
    pivot = (float(pivot[0]), float(pivot[1]))
    old_rotation = target_clone.angle
    new_rotation = float(rotation) if rotation is not None else old_rotation
    delta = (new_rotation - old_rotation) % 360.0
    for item in group:
        _transform_item(item, pivot, delta, (0.0, 0.0))
    if target_clone.kind == "symbol":
        # Field text is stored with the symbol orientation added at load time;
        # rotating the symbol changes that shared component for every field.
        for item in group:
            symbol_angle = item.meta.get("symbol_angle")
            if isinstance(symbol_angle, (int, float)):
                item.meta["symbol_angle"] = (float(symbol_angle) + delta) % 360.0
    position = _position(target_clone)
    offset = (at[0] - position[0], at[1] - position[1]) if at is not None else (0.0, 0.0)
    if offset != (0.0, 0.0):
        for item in group:
            _transform_item(item, pivot, 0.0, offset)
    if target_clone.kind in ("footprint", "symbol"):
        # Match the parser's aggregate box: text and fields are separate
        # items, while pads, pins and artwork make up the body box.
        boxes = [
            item.box
            for item in group
            if item.uid != target_clone.uid and item.kind not in ("text", "field", "pin_name", "pin_number", "sheetfield", "sheetpin")
        ]
        if boxes:
            box = boxes[0]
            for entry in boxes[1:]:
                box = box.union(entry)
            target_clone.box = box
    rules.lint(clone, options)
    result_review = review_mod.review(scene, clone)
    return ProbeResult(
        target_uid=target.uid,
        label=target.label(),
        at=at if at is not None else _position(target_clone),
        rotation=new_rotation,
        original=scene,
        modified=clone,
        review=result_review,
    )


def probe_text(result: ProbeResult) -> str:
    x, y = result.at
    lines = [
        f"probe {result.label} at ({x:.2f},{y:.2f}), rotation={result.rotation:g}",
        "",
        "  ".join(f"{status} {result.counts.get(status, 0)}" for status in ("new", "worsened", "improved", "resolved", "unchanged")),
    ]
    for change in result.review.in_scope:
        if change.status in ("new", "worsened") and not change.known:
            lines.append(f"{change.status:<9} {change.rule:<22} {', '.join(change.refs) or '-'}  {change.value_text()}")
    lines.extend(
        [
            "",
            f"geometry: {result.geometry}",
            f"existing errors: {result.existing_errors}",
            "connectivity: not evaluated",
            "zone refill: not evaluated",
            f"analysis: {result.analysis['status']} for supported geometry",
            "source files: unchanged",
        ]
    )
    return "\n".join(lines)


def probe_dict(result: ProbeResult) -> dict:
    return {
        "target": result.label,
        "uid": result.target_uid,
        "at": list(result.at),
        "rotation": result.rotation,
        "counts": result.counts,
        "geometry": result.geometry,
        "existing_errors": result.existing_errors,
        "analysis": result.analysis,
        "connectivity": "not evaluated",
        "zone_refill": "not evaluated",
        "source_files": "unchanged",
        "changes": [review_mod._change_dict(change) for change in result.review.changes],
    }
