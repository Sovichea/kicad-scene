"""Scene model shared by schematics, boards and libraries."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Iterable

from .geom import Box, Poly, Seg

SEVERITY_ORDER = {"error": 0, "warn": 1, "info": 2}


def _round(value: float, digits: int = 3) -> float:
    return round(value + 0.0, digits)


@dataclass(slots=True)
class Item:
    uid: str
    kind: str
    doc: str
    box: Box
    layer: str = ""
    text: str | None = None
    size: float = 0.0
    angle: float = 0.0
    ref: str | None = None
    pin: str | None = None
    net: str | None = None
    parent: str | None = None
    hidden: bool = False
    prims: list[Seg | Poly] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    @property
    def short(self) -> str:
        return self.uid[:8]

    def label(self) -> str:
        if self.ref and self.pin:
            return f"{self.ref}.{self.pin}"
        if self.ref:
            return self.ref
        if self.text:
            text = self.text.replace("\n", "\\n")
            return text if len(text) <= 24 else text[:23] + "…"
        return self.kind

    def to_dict(self, full: bool = True) -> dict:
        payload = {
            "uid": self.uid,
            "kind": self.kind,
            "doc": self.doc,
            "box": [_round(v) for v in (self.box.x0, self.box.y0, self.box.x1, self.box.y1)],
        }
        if self.layer:
            payload["layer"] = self.layer
        if self.text is not None:
            payload["text"] = self.text
        if self.size:
            payload["size"] = _round(self.size)
        if self.angle:
            payload["angle"] = _round(self.angle)
        if self.ref:
            payload["ref"] = self.ref
        if self.pin:
            payload["pin"] = self.pin
        if self.net:
            payload["net"] = self.net
        if self.parent:
            payload["parent"] = self.parent
        if self.hidden:
            payload["hidden"] = True
        if self.meta:
            payload["meta"] = {
                key: value
                for key, value in self.meta.items()
                if key not in ("corners",) and not isinstance(value, (Seg, Poly))
            }
        if full and self.prims:
            payload["prims"] = [_prim_to_dict(prim) for prim in self.prims]
        return payload

    @classmethod
    def from_dict(cls, payload: dict) -> "Item":
        box = payload["box"]
        return cls(
            uid=payload["uid"],
            kind=payload["kind"],
            doc=payload["doc"],
            box=Box(*box),
            layer=payload.get("layer", ""),
            text=payload.get("text"),
            size=payload.get("size", 0.0),
            angle=payload.get("angle", 0.0),
            ref=payload.get("ref"),
            pin=payload.get("pin"),
            net=payload.get("net"),
            parent=payload.get("parent"),
            hidden=payload.get("hidden", False),
            prims=[_prim_from_dict(entry) for entry in payload.get("prims", [])],
            meta=payload.get("meta", {}),
        )


def _prim_to_dict(prim: Seg | Poly) -> dict:
    if isinstance(prim, Seg):
        return {"t": "s", "a": [_round(prim.a[0]), _round(prim.a[1])], "b": [_round(prim.b[0]), _round(prim.b[1])], "w": _round(prim.width)}
    return {
        "t": "p",
        "pts": [[_round(x), _round(y)] for x, y in prim.points],
        "c": prim.closed,
        "w": _round(prim.width),
    }


def _prim_from_dict(payload: dict) -> Seg | Poly:
    if payload["t"] == "s":
        return Seg(tuple(payload["a"]), tuple(payload["b"]), payload.get("w", 0.0))
    return Poly(
        tuple(tuple(point) for point in payload["pts"]),
        closed=payload.get("c", True),
        width=payload.get("w", 0.0),
    )


@dataclass(slots=True)
class Document:
    name: str
    kind: str
    path: str = ""
    paper: tuple[float, float] = (0.0, 0.0)
    items: list[Item] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    def bbox(self) -> Box:
        if not self.items:
            return Box(0, 0, 0, 0)
        box = self.items[0].box
        for item in self.items[1:]:
            box = box.union(item.box)
        return box

    def to_dict(self, full: bool = True) -> dict:
        return {
            "name": self.name,
            "kind": self.kind,
            "path": self.path,
            "paper": [_round(self.paper[0]), _round(self.paper[1])],
            "meta": self.meta,
            "items": [item.to_dict(full=full) for item in self.items],
        }


@dataclass(slots=True)
class Finding:
    rule: str
    severity: str
    doc: str
    message: str
    uids: list[str]
    box: Box
    measured: dict = field(default_factory=dict)
    hint: str = ""
    variant: str = ""

    @property
    def id(self) -> str:
        """Stable across measurement changes and item movement.

        The message is deliberately excluded: a clearance that gets worse is
        the same finding with a different value, not a new finding.  Findings
        without item UUIDs fall back to their box so separate endpoints of one
        wire remain separate findings.
        """
        if self.uids:
            identity = "|".join([self.doc, self.rule, self.variant, *sorted(self.uids)])
        else:
            identity = "|".join([self.doc, self.rule, self.variant, *(f"{value:.3f}" for value in self.box.rounded(3))])
        digest = hashlib.sha1(identity.encode("utf-8")).hexdigest()
        return digest[:12]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "rule": self.rule,
            "severity": self.severity,
            "doc": self.doc,
            "message": self.message,
            "uids": self.uids,
            "box": [_round(v) for v in (self.box.x0, self.box.y0, self.box.x1, self.box.y1)],
            "measured": {key: (_round(value) if isinstance(value, float) else value) for key, value in self.measured.items()},
            **({"hint": self.hint} if self.hint else {}),
            **({"variant": self.variant} if self.variant else {}),
        }


@dataclass(slots=True)
class Scene:
    project: str
    root: str = ""
    docs: list[Document] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    @property
    def items(self) -> list[Item]:
        return [item for doc in self.docs for item in doc.items]

    def by_kind(self, *kinds: str) -> list[Item]:
        wanted = set(kinds)
        return [item for item in self.items if item.kind in wanted]

    def doc(self, name: str) -> Document | None:
        for entry in self.docs:
            if entry.name == name:
                return entry
        return None

    def item(self, uid: str) -> Item | None:
        for entry in self.items:
            if entry.uid == uid:
                return entry
        return None

    def add_finding(self, finding: Finding) -> None:
        self.findings.append(finding)

    def sorted_findings(self) -> list[Finding]:
        return sorted(self.findings, key=lambda f: (f.doc, SEVERITY_ORDER.get(f.severity, 9), f.rule, f.box.y0, f.box.x0))

    def counts(self) -> dict:
        counts: dict[str, dict] = {}
        for doc in self.docs:
            entry = counts.setdefault(doc.name, {})
            for item in doc.items:
                entry[item.kind] = entry.get(item.kind, 0) + 1
        return counts

    def index(self) -> dict:
        return {
            "project": self.project,
            "root": self.root,
            "docs": [
                {
                    "name": doc.name,
                    "kind": doc.kind,
                    "paper": [_round(doc.paper[0]), _round(doc.paper[1])],
                    "bbox": doc.bbox().rounded(),
                    "counts": _count_items(doc.items),
                }
                for doc in self.docs
            ],
            "findings": _count_findings(self.findings),
            "errors": self.errors,
        }

    def to_dict(self, full: bool = True) -> dict:
        return {
            "schema": "kicad-scene/1",
            "project": self.project,
            "root": self.root,
            "meta": self.meta,
            "docs": [doc.to_dict(full=full) for doc in self.docs],
            "findings": [finding.to_dict() for finding in self.sorted_findings()],
            "errors": self.errors,
        }

    def write_json(self, path, full: bool = True) -> None:
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(self.to_dict(full=full), handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")

    def dsl(self, kinds: Iterable[str] | None = None) -> str:
        wanted = set(kinds) if kinds else None
        lines = [f"# kicad-scene 0.1 project={self.project} docs={len(self.docs)} findings={len(self.findings)}"]
        for doc in self.docs:
            lines.append(f"## {doc.name} {doc.kind} paper={_round(doc.paper[0])}x{_round(doc.paper[1])}")
            for item in doc.items:
                if wanted and item.kind not in wanted:
                    continue
                lines.append(_dsl_item(item))
        return "\n".join(lines) + "\n"


def _count_items(items: list[Item]) -> dict:
    counts: dict[str, int] = {}
    for item in items:
        counts[item.kind] = counts.get(item.kind, 0) + 1
    return counts


def _count_findings(findings: list[Finding]) -> dict:
    counts: dict[str, int] = {}
    for finding in findings:
        key = f"{finding.rule}/{finding.severity}"
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def _fmt(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".")


def _dsl_item(item: Item) -> str:
    head = f"{item.kind[0].upper()} {item.short} {item.label()}"
    if item.text is not None and item.kind in ("text", "label", "textbox"):
        head += f" {json.dumps(item.text, ensure_ascii=False)}"
    if item.kind in ("symbol", "footprint"):
        head += f" {item.meta.get('lib_id', item.meta.get('library', ''))}"
    head += f" @{_fmt(item.box.x0)},{_fmt(item.box.y0)}..{_fmt(item.box.x1)},{_fmt(item.box.y1)}"
    if item.angle:
        head += f" r{_fmt(item.angle)}"
    if item.size:
        head += f" s{_fmt(item.size)}"
    if item.layer:
        head += f" {item.layer}"
    if item.hidden:
        head += " hidden"
    return head


def load_scene_json(path) -> Scene:
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    scene = Scene(project=payload.get("project", ""), root=payload.get("root", ""), errors=payload.get("errors", []), meta=payload.get("meta", {}))
    for entry in payload.get("docs", []):
        doc = Document(
            name=entry["name"],
            kind=entry["kind"],
            path=entry.get("path", ""),
            paper=tuple(entry.get("paper", (0, 0))),
            meta=entry.get("meta", {}),
        )
        doc.items = [Item.from_dict(item) for item in entry.get("items", [])]
        scene.docs.append(doc)
    for entry in payload.get("findings", []):
        scene.findings.append(
            Finding(
                rule=entry["rule"],
                severity=entry["severity"],
                doc=entry["doc"],
                message=entry["message"],
                uids=entry["uids"],
                box=Box(*entry["box"]),
                measured=entry.get("measured", {}),
                hint=entry.get("hint", ""),
                variant=entry.get("variant", ""),
            )
        )
    return scene
