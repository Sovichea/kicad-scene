"""Lint rules for symbol and footprint libraries."""

from __future__ import annotations

import math

from .rules import Grid, Options, _add, _distance_item_item, _pad_sides, _text_side, _texts
from .scene import Item, Scene

_VISIBLE_ONLY = ("Datasheet", "Description", "MPN", "LCSC", "ki_keywords", "ki_fp_filters")


def lint(scene: Scene, options: Options | None = None) -> Scene:
    options = options or Options()
    scene.findings = []
    for doc in scene.docs:
        if doc.kind == "symbols":
            _symbols(scene, doc, options)
        elif doc.kind == "footprints":
            _footprints(scene, doc, options)
    return scene


def _symbols(scene: Scene, doc, options: Options) -> None:
    symbols = [item for item in doc.items if item.kind == "symbol"]
    for symbol in symbols:
        name = symbol.meta.get("symbol", "")
        children = [item for item in doc.items if item.parent == name]
        all_fields = {item.meta.get("field"): item for item in children if item.kind == "field"}
        fields = {key: item for key, item in all_fields.items() if not item.hidden}
        pins = [item for item in children if item.kind == "pin"]
        graphics = [item for item in children if item.kind == "graphic"]

        reference = fields.get("Reference")
        value = fields.get("Value")
        if reference and value and math.dist(reference.meta.get("anchor", (0, 0)), value.meta.get("anchor", (0, 0))) < 0.05:
            _add(
                scene,
                "SYM-FIELD-STACK",
                "warn",
                doc.name,
                "Reference and Value sit at the same anchor",
                [reference, value],
                {"distance": 0.0},
                "give the fields separate default positions",
            )

        for field_name in _VISIBLE_ONLY:
            item = fields.get(field_name)
            if item and item.text:
                _add(
                    scene,
                    "SYM-FIELD-VISIBLE",
                    "warn",
                    doc.name,
                    f"{field_name} is visible in the symbol editor",
                    [item],
                    hint="hide administrative fields",
                )

        footprint = all_fields.get("Footprint")
        if footprint is None or not footprint.text:
            _add(scene, "SYM-FOOTPRINT-MISSING", "warn", doc.name, "symbol has no footprint assignment", [symbol], hint="set the Footprint field")

        if not graphics:
            _add(scene, "SYM-BODY-MISSING", "warn", doc.name, "symbol has no body graphics", [symbol], hint="draw the body outline")

        # duplicate pin numbers and stacked endpoints
        by_number = {}
        by_position = {}
        lengths = {}
        for pin in pins:
            number = pin.pin or ""
            by_number.setdefault(number, []).append(pin)
            at = pin.meta.get("at", [0, 0])
            key = (round(at[0] * 100), round(at[1] * 100))
            by_position.setdefault(key, []).append(pin)
            lengths[round(pin.meta.get("length", 0), 3)] = lengths.get(round(pin.meta.get("length", 0), 3), 0) + 1
        for number, group in by_number.items():
            if len(group) <= 1:
                continue
            names = {pin.meta.get("name") for pin in group}
            if len(names) == 1:
                _add(scene, "SYM-PIN-STACKED", "info", doc.name, f"pin number {number} is stacked {len(group)} times", group, {"count": len(group)}, "confirm the stacked-pin intent", variant="number")
            else:
                _add(scene, "SYM-PIN-DUP-NUMBER", "warn", doc.name, f"pin number {number} is used {len(group)} times", group, {"count": len(group)}, "renumber or declare stacked pins")

        for key, group in by_position.items():
            if len(group) > 1:
                _add(scene, "SYM-PIN-STACKED", "info", doc.name, "pins share the same connection point", group, {"count": len(group)}, "confirm the stacked-pin intent", variant="point")

        if len(lengths) > 1:
            _add(scene, "SYM-PIN-LENGTH", "info", doc.name, f"pin lengths vary: {sorted(lengths)}", pins[:1], {"lengths": sorted(lengths)}, "check the drawing")

        for pin in pins:
            at = pin.meta.get("at", [0, 0])
            off_127 = abs(at[0] / 1.27 - round(at[0] / 1.27)) > 0.002 or abs(at[1] / 1.27 - round(at[1] / 1.27)) > 0.002
            off_635 = abs(at[0] / 0.635 - round(at[0] / 0.635)) > 0.002 or abs(at[1] / 0.635 - round(at[1] / 0.635)) > 0.002
            if off_127 and off_635:
                _add(scene, "SYM-PIN-GRID", "warn", doc.name, f"pin {pin.pin} is off the 0.635 mm grid", [pin], {"at": at}, "snap the pin to the symbol grid")
            elif off_127:
                _add(scene, "SYM-PIN-GRID", "info", doc.name, f"pin {pin.pin} is on 0.635 mm but not 1.27 mm", [pin], {"at": at}, "confirm the fine-pitch grid")

        # visible text collisions inside the symbol
        texts = [item for item in children if item.kind in ("field", "pin_name", "pin_number") and not item.hidden and item.text]
        grid = Grid(texts)
        for text in texts:
            for other in grid.query(text.box, 0.0):
                if other.uid <= text.uid:
                    continue
                if (
                    text.meta.get("pin")
                    and other.meta.get("pin")
                    and text.meta.get("pin") == other.meta.get("pin")
                ):
                    continue
                if (
                    text.meta.get("field") in ("Reference", "Value")
                    and other.meta.get("field") in ("Reference", "Value")
                    and reference
                    and value
                    and math.dist(reference.meta.get("anchor", (0, 0)), value.meta.get("anchor", (0, 0))) < 0.05
                ):
                    continue
                dx, dy, area = text.box.overlap(other.box)
                if dx > 0.03 and dy > 0.03 and area > 0.04:
                    _add(
                        scene,
                        "SYM-TEXT-TEXT",
                        "error" if area > 0.4 else "warn",
                        doc.name,
                        f"text boxes overlap by {dx:.2f} x {dy:.2f} mm",
                        [text, other],
                        {"dx": round(dx, 3), "dy": round(dy, 3), "area": round(area, 3)},
                        "move the field or shorten the text",
                    )


def _footprints(scene: Scene, doc, options: Options) -> None:
    footprints = [item for item in doc.items if item.kind == "footprint"]
    for footprint in footprints:
        name = footprint.meta.get("library", "")
        board_only = "board_only" in footprint.meta.get("attr", [])
        children = [item for item in doc.items if item.parent == footprint.uid]
        pads = [item for item in children if item.kind == "pad"]
        silk = [item for item in children if item.kind == "silk"]
        courtyards = [item for item in children if item.kind == "courtyard"]
        texts = [item for item in children if item.kind == "text" and item.layer in ("F.SilkS", "B.SilkS")]

        if courtyards:
            court = courtyards[0].box
            for item in courtyards[1:]:
                court = court.union(item.box)
            content = None
            for item in pads:
                content = item.box if content is None else content.union(item.box)
            if content is not None and not court.expand(0.01).contains(content):
                _add(scene, "FP-COURTYARD-SMALL", "warn", doc.name, "courtyard does not enclose the pads", [footprint, courtyards[0]], {"courtyard": list(court.rounded()), "content": list(content.rounded())}, "extend the courtyard")
        elif not board_only:
            _add(scene, "FP-COURTYARD-MISSING", "warn", doc.name, "footprint has no courtyard", [footprint], hint="add a closed courtyard on F.CrtYd")

        if not footprint.meta.get("model") and not board_only:
            _add(scene, "FP-MODEL-MISSING", "info", doc.name, "footprint has no 3D model", [footprint], hint="link the vendor STEP model")

        if not any(pad.pin == "1" for pad in pads) and not board_only:
            _add(scene, "FP-PAD-ONE", "warn", doc.name, "footprint has no pad numbered 1", [footprint], hint="check the numbering")

        by_number = {}
        for pad in pads:
            if pad.pin:
                by_number.setdefault(pad.pin, []).append(pad)
        for number, group in by_number.items():
            if len(group) > 1:
                _add(scene, "FP-PAD-DUP", "info", doc.name, f"pad number {number} is used {len(group)} times", group, {"count": len(group)}, "confirm a thermal or paste pattern")
        empty = [pad for pad in pads if not pad.pin]
        if empty:
            _add(scene, "FP-PAD-EMPTY", "info", doc.name, f"{len(empty)} pads have no number", empty, {"count": len(empty)}, "confirm mechanical pads")

        rings = []
        for pad in pads:
            drill = pad.meta.get("drill", 0) or 0
            if drill > 0:
                smaller = min(pad.meta["size"])
                if drill >= smaller:
                    _add(scene, "FP-DRILL", "error", doc.name, f"drill {drill:.2f} mm is not smaller than the pad", [pad], {"drill": drill, "pad": smaller}, "check the drill and pad sizes")
                elif (smaller - drill) / 2 < 0.1:
                    rings.append((pad, (smaller - drill) / 2))
        if rings:
            smallest = min(ring for _, ring in rings)
            _add(scene, "FP-ANNULAR", "warn", doc.name, f"{len(rings)} pads have an annular ring below 0.10 mm (min {smallest:.2f} mm)", [rings[0][0]], {"count": len(rings), "min_ring": round(smallest, 3)}, "increase the pad or reduce the drill")

        # silk against pads
        for line in silk:
            for pad in pads:
                if _text_side(line) and not _same_side(line, pad):
                    continue
                if _distance_item_item(line, pad, 0.0) <= 0.0:
                    _add(scene, "FP-SILK-PAD", "warn", doc.name, "silkscreen crosses a pad opening", [line, pad], hint="trim the silk outline")

        for text in texts:
            if text.hidden:
                continue
            for pad in pads:
                if _text_side(text) and not _same_side(text, pad):
                    continue
                if _distance_item_item(text, pad, 0.0) <= 0.0:
                    _add(scene, "FP-TEXT-PAD", "warn", doc.name, "silkscreen text covers a pad", [text, pad], hint="move or hide the reference")
            for other in texts:
                if other.uid <= text.uid:
                    continue
                dx, dy, area = text.box.overlap(other.box)
                if dx > 0.03 and dy > 0.03 and area > 0.04:
                    _add(scene, "FP-TEXT-TEXT", "warn", doc.name, "silkscreen text overlaps", [text, other], {"area": round(area, 3)}, "move one text")

        # pads inside one footprint
        for index, pad in enumerate(pads):
            for other in pads[index + 1 :]:
                if pad.pin and other.pin and pad.pin == other.pin:
                    continue
                if not pad.pin or not other.pin:
                    continue
                if not (_pad_sides(pad) & _pad_sides(other)):
                    continue
                gap = _distance_item_item(pad, other, 0.1)
                if gap < 0.05:
                    _add(scene, "FP-PAD-GAP", "warn", doc.name, f"pads {pad.pin} and {other.pin} are {gap:.2f} mm apart", [pad, other], {"gap": round(gap, 3)}, "check the pad geometry")


def _same_side(first: Item, second: Item) -> bool:
    side = _text_side(first)
    layers = second.layer.split(",")
    if side == "F":
        return any(layer in ("F.Cu", "*.Cu") for layer in layers)
    if side == "B":
        return any(layer in ("B.Cu", "*.Cu") for layer in layers)
    return True
