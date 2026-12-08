"""Stable, KiCad-independent schematic netlist export.

The netlist is a projection of :mod:`kicad_scene.connectivity`; it does not
introduce another connectivity engine.  Coordinates are millimetres rounded to
one nanometre, identities are instance-scoped, and ordering is deterministic.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

from . import connectivity, project

SCHEMA = "kicad-scene-netlist/1"


def _variables(project_path: Path) -> dict[str, str]:
    if not project_path.is_file():
        return {}
    try:
        data = json.loads(project_path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    values = data.get("text_variables", {}) if isinstance(data, dict) else {}
    if not isinstance(values, dict):
        return {}
    return {str(key): str(value) for key, value in values.items() if isinstance(value, str)}


def _source(path: Path) -> tuple[Path, Path | None, str]:
    if path.suffix.lower() == ".kicad_pro":
        resolution = project.resolve(path)
        if resolution.schematic is None:
            raise ValueError("project has no schematic")
        return resolution.schematic, resolution.project, path.stem
    if path.suffix.lower() != ".kicad_sch":
        raise ValueError("netlist requires a .kicad_sch or .kicad_pro")
    project_path = path.with_suffix(".kicad_pro")
    return path, project_path if project_path.is_file() else None, path.stem


def _pin_no_connect(pin, markers) -> bool:
    if pin.type == "no_connect":
        return True
    return any(marker.sheet == pin.sheet and marker.at == pin.at for marker in markers)


def _component_id(symbol) -> str:
    return f"{symbol.sheet}:{symbol.uuid}"


def build(path) -> dict:
    """Resolve a schematic and return a deterministic netlist dictionary."""
    path = Path(path)
    schematic, project_path, project_name = _source(path)
    variables = _variables(project_path) if project_path is not None else {}
    conn = connectivity.resolve(schematic, project_name, variables)
    pin_to_component = {}
    components = []
    for symbol in sorted(conn.symbols, key=lambda item: (item.sheet, item.uuid)):
        component_id = _component_id(symbol)
        pins = []
        for pin in sorted(symbol.pins, key=lambda item: (item.number, item.uuid)):
            pin_to_component[pin.key] = component_id
            pins.append({
                "number": pin.number,
                "name": pin.name,
                "type": pin.type,
                "uuid": pin.uuid,
                "at_mm": [round(pin.at[0] / 1_000_000, 6), round(pin.at[1] / 1_000_000, 6)],
                "no_connect": _pin_no_connect(pin, conn.no_connects),
            })
        properties = dict(sorted(symbol.properties.items()))
        components.append({
            "id": component_id,
            "reference": symbol.reference,
            "uuid": symbol.uuid,
            "sheet": symbol.sheet,
            "unit": symbol.unit,
            "lib_id": symbol.lib_id,
            "value": symbol.value,
            "footprint": symbol.footprint,
            "properties": properties,
            "virtual": symbol.reference.startswith("#") or symbol.power_mode is not None,
            "on_board": symbol.on_board,
            "dnp": symbol.dnp,
            "in_bom": symbol.in_bom,
            "pins": pins,
        })

    nets = []
    for net in sorted(conn.nets, key=lambda item: (item.name.casefold(), item.name, item.root)):
        entries = []
        for pin in net.pins:
            entries.append({
                "component": pin_to_component.get(pin.key, f"{pin.sheet}:{pin.symbol}"),
                "reference": pin.reference,
                "pin": pin.number,
                "name": pin.name,
                "type": pin.type,
                "sheet": pin.sheet,
                "virtual": pin.reference.startswith("#"),
                "on_board": pin.on_board,
            })
        entries.sort(key=lambda item: (item["reference"], item["pin"], item["sheet"], item["component"]))
        aliases = []
        seen = set()
        for alias in sorted(net.aliases, key=lambda item: (item.name, item.sheet, item.kind)):
            key = (alias.name, alias.sheet, alias.kind)
            if key in seen:
                continue
            seen.add(key)
            aliases.append({
                "name": alias.name,
                "sheet": alias.sheet,
                "kind": alias.kind,
                "global": alias.kind in ("global", "power"),
            })
        identity = sha256(
            repr(sorted((item["component"], item["pin"]) for item in entries)).encode()
        ).hexdigest()[:20]
        nets.append({
            "id": identity,
            "name": net.name,
            "unnamed": net.unnamed,
            "netclasses": list(net.netclasses),
            "aliases": aliases,
            "pins": entries,
            "physical_pins": sum(1 for item in entries if item["on_board"] and not item["virtual"]),
        })

    markers = []
    for marker in sorted(conn.no_connects, key=lambda item: (item.sheet, item.at, item.uuid)):
        pins = [
            {"reference": pin.reference, "pin": pin.number, "uuid": pin.uuid}
            for pin in conn.pins
            if pin.sheet == marker.sheet and pin.at == marker.at
        ]
        markers.append({
            "uuid": marker.uuid,
            "sheet": marker.sheet,
            "at_mm": [round(marker.at[0] / 1_000_000, 6), round(marker.at[1] / 1_000_000, 6)],
            "pins": pins,
        })

    return {
        "schema": SCHEMA,
        "project": project_name,
        "source": str(schematic),
        "sheets": conn.sheets,
        "components": components,
        "nets": nets,
        "no_connects": markers,
        "unsupported": list(conn.unsupported),
        "generator": "kicad-scene",
    }


def build_json(path) -> str:
    return json.dumps(build(path), indent=1, sort_keys=False) + "\n"


def write(path, output) -> None:
    Path(output).write_text(build_json(path), encoding="utf-8")
