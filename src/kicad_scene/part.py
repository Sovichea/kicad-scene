"""Symbol to footprint parity checks."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .scene import Scene


@dataclass
class Parity:
    symbol: str
    footprint: str
    symbol_pins: list[str] = field(default_factory=list)
    footprint_pads: list[str] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "footprint": self.footprint,
            "symbol_pins": self.symbol_pins,
            "footprint_pads": self.footprint_pads,
            "ok": self.ok,
            "issues": self.issues,
        }


def find_symbol(scene: Scene, name: str):
    for item in scene.by_kind("symbol"):
        if item.meta.get("symbol") == name or item.ref == name:
            return item
    return None


def find_footprint(scene: Scene, name: str):
    for item in scene.by_kind("footprint"):
        if item.meta.get("library") == name or item.meta.get("file", "").startswith(name):
            return item
    return None


def check(symbol_scene: Scene, symbol_name: str, footprint_scene: Scene, footprint_name: str, spec: dict | None = None) -> Parity:
    symbol = find_symbol(symbol_scene, symbol_name)
    footprint = None
    if symbol is None:
        result = Parity(symbol=symbol_name, footprint=footprint_name)
        result.issues.append({"severity": "error", "message": f"symbol {symbol_name} not found"})
        return result
    footprint = find_footprint(footprint_scene, footprint_name)
    result = Parity(symbol=symbol_name, footprint=footprint_name)
    pins = [item for item in symbol_scene.items if item.kind == "pin" and item.parent == symbol_name]
    result.symbol_pins = sorted({item.pin for item in pins if item.pin})
    if footprint is None:
        result.issues.append({"severity": "error", "message": f"footprint {footprint_name} not found"})
        return result
    pads = [item for item in footprint_scene.items if item.kind == "pad" and item.parent == footprint.uid]
    result.footprint_pads = sorted({item.pin for item in pads if item.pin})
    pin_set = set(result.symbol_pins)
    pad_set = set(result.footprint_pads)
    for number in sorted(pin_set - pad_set, key=_sort_key):
        result.issues.append({"severity": "error", "message": f"pin {number} has no pad"})
    for number in sorted(pad_set - pin_set, key=_sort_key):
        result.issues.append({"severity": "warn", "message": f"pad {number} has no symbol pin"})
    counts = {}
    for pad in pads:
        if pad.pin:
            counts[pad.pin] = counts.get(pad.pin, 0) + 1
    for number, count in sorted(counts.items(), key=lambda kv: _sort_key(kv[0])):
        if count > 1 and number in pin_set:
            result.issues.append({"severity": "info", "message": f"pad {number} is repeated {count} times"})

    if spec:
        _check_spec(result, pins, pads, spec)
    return result


def _check_spec(result: Parity, pins, pads, spec: dict) -> None:
    expected = spec.get("pins", [])
    expected_numbers = {str(entry.get("number")) for entry in expected if entry.get("number") is not None}
    actual_numbers = set(result.symbol_pins)
    for entry in expected:
        number = str(entry.get("number"))
        pin = [item for item in pins if item.pin == number]
        pad = [item for item in pads if item.pin == str(entry.get("pad", number))]
        if not pin:
            result.issues.append({"severity": "error", "message": f"spec pin {number} is missing from the symbol"})
        elif entry.get("name") and pin[0].meta.get("name") != entry["name"]:
            result.issues.append({"severity": "warn", "message": f"pin {number} name {pin[0].meta.get('name')!r} differs from spec {entry['name']!r}"})
        if not pad:
            result.issues.append({"severity": "error", "message": f"spec pad {entry.get('pad', number)} is missing from the footprint"})
    for number in sorted(actual_numbers - expected_numbers, key=_sort_key):
        result.issues.append({"severity": "warn", "message": f"symbol pin {number} is not in the spec"})


def _sort_key(value: str):
    try:
        return (0, float(value), "")
    except ValueError:
        return (1, 0.0, str(value))


def load_spec(path) -> dict | None:
    if not path:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))
