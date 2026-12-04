"""kicad-scene-owned project configuration.

The file is deliberately separate from KiCad's ``.kicad_pro`` so importing a
manufacturer profile never rewrites or removes native project data.
"""
from __future__ import annotations

import json
from pathlib import Path

SCHEMA = "kicad-scene-project/1"


def path_for(input_path) -> Path:
    path = Path(input_path)
    if path.suffix.lower() == ".kicad_pro":
        return path.parent / "kicad-scene.json"
    if path.suffix.lower() in (".kicad_sch", ".kicad_pcb"):
        return path.with_suffix(".kicad-scene.json") if path.with_suffix(".kicad-scene.json").is_file() else path.parent / "kicad-scene.json"
    return path.parent / "kicad-scene.json"


def load(input_path) -> dict:
    path = path_for(input_path)
    if not path.is_file():
        return {"schema": SCHEMA}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"schema": SCHEMA, "error": f"could not read {path.name}: {exc}"}
    if not isinstance(data, dict):
        return {"schema": SCHEMA, "error": f"{path.name} root is not an object"}
    data.setdefault("schema", SCHEMA)
    return data


def manufacturer_selection(input_path) -> dict:
    data = load(input_path)
    selection = data.get("manufacturer", {})
    return selection if isinstance(selection, dict) else {}


def save(input_path, data: dict) -> Path:
    path = Path(input_path)
    if path.suffix.lower() != ".json":
        path = path_for(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
