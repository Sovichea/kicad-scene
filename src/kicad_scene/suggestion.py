"""Deterministic correction suggestions for text and field findings.

Candidates are generated as small translations around the current text anchor
and validated through the read-only probe.  Only candidates that remove the
target finding and introduce no new or worsened error/warning findings are
returned.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from . import probe, rules
from .scene import Finding, Item, Scene

SUPPORTED_RULES = {
    "SCH-TEXT-TEXT",
    "SCH-TEXT-WIRE",
    "SCH-TEXT-GRAPHIC",
    "SCH-TEXT-PIN",
    "SCH-TEXT-SHEET",
    "SCH-TEXT-OUTSIDE",
    "PCB-TEXT-TEXT",
    "PCB-TEXT-PAD",
    "PCB-TEXT-SILK",
    "PCB-TEXT-SIZE",
    "PCB-SILK-PAD",
    "FP-TEXT-TEXT",
    "FP-TEXT-PAD",
}


class SuggestError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Suggestion:
    finding: Finding
    target: Item
    at: tuple[float, float]
    movement: float
    diagonal: bool
    checks: int

    def to_dict(self) -> dict:
        return {
            "finding": self.finding.id,
            "rule": self.finding.rule,
            "target": self.target.label(),
            "uid": self.target.uid,
            "at": [self.at[0], self.at[1]],
            "movement": round(self.movement, 4),
            "diagonal": self.diagonal,
            "checks": self.checks,
        }


def _anchor(item: Item) -> tuple[float, float]:
    anchor = item.meta.get("anchor")
    if isinstance(anchor, (list, tuple)) and len(anchor) >= 2:
        return (float(anchor[0]), float(anchor[1]))
    return item.box.center


def _offsets(radius: float, step: float) -> list[tuple[float, float]]:
    values = []
    for ix in range(-int(radius / step), int(radius / step) + 1):
        for iy in range(-int(radius / step), int(radius / step) + 1):
            if ix == 0 and iy == 0:
                continue
            dx, dy = ix * step, iy * step
            values.append((dx, dy))
    values.sort(key=lambda entry: (math.hypot(*entry), 0 if (entry[0] == 0 or entry[1] == 0) else 1, entry[1], entry[0]))
    return values


def candidate_count(radius: float, step: float) -> int:
    return len(_offsets(radius, step))


def suggest(
    scene: Scene,
    finding: Finding,
    options: rules.Options,
    *,
    limit: int = 3,
    radius: float = 5.0,
    step: float = 1.0,
) -> list[Suggestion]:
    if finding.rule not in SUPPORTED_RULES:
        raise SuggestError(f"suggest does not support {finding.rule}")
    targets = [scene.item(uid) for uid in finding.uids]
    targets = [item for item in targets if item is not None and item.kind in ("text", "field", "sheetfield")]
    if not targets:
        raise SuggestError("finding has no text or field object to move")
    target = targets[0]
    current = _anchor(target)
    result = []
    checks = 0
    for dx, dy in _offsets(radius, step):
        at = (current[0] + dx, current[1] + dy)
        checks += 1
        try:
            probe_result = probe.probe(scene, target, at=at, options=options)
        except probe.ProbeError:
            continue
        modified_ids = {entry.id for entry in probe_result.modified.findings}
        if finding.id in modified_ids:
            continue
        if probe_result.review.regressions:
            continue
        result.append(
            Suggestion(
                finding=finding,
                target=target,
                at=at,
                movement=math.hypot(dx, dy),
                diagonal=dx != 0 and dy != 0,
                checks=checks,
            )
        )
        if len(result) >= limit:
            break
    return result


def suggest_text(finding: Finding, suggestions: list[Suggestion], checks: int) -> str:
    lines = [f"suggest {finding.id} {finding.rule} ({finding.severity})", f"valid {len(suggestions)} of {checks} candidates"]
    for suggestion in suggestions:
        lines.append(
            f"{suggestion.at[0]:.2f},{suggestion.at[1]:.2f}  move {suggestion.movement:.2f} mm"
            f"  {'diagonal' if suggestion.diagonal else 'axis-aligned'}  resolves target"
        )
    if not suggestions:
        lines.append("no valid correction found")
    return "\n".join(lines)
