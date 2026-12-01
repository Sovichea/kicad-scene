"""Project loading that handles schematic-only, board-only and mixed projects."""

from __future__ import annotations

import json
from pathlib import Path

from . import pcb, sch
from .scene import Scene


def load(path) -> Scene:
    path = Path(path)
    if path.suffix.lower() == ".kicad_pro":
        return _project(path)
    if path.suffix.lower() == ".kicad_sch":
        return sch.load(path)
    if path.suffix.lower() == ".kicad_pcb":
        return pcb.load(path)
    raise ValueError(f"not a project or board: {path}")


def _project(path: Path) -> Scene:
    try:
        project = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        project = {}
    sheets = project.get("schematic", {}).get("top_level_sheets", [])
    schematic = None
    if sheets:
        candidate = path.parent / sheets[0].get("filename", "")
        if candidate.exists():
            schematic = candidate
    if schematic is None:
        candidates = sorted(path.parent.glob("*.kicad_sch"))
        if candidates:
            schematic = candidates[0]
    if schematic is not None:
        scene = sch.load(schematic)
    else:
        scene = Scene(project=path.stem, root=str(path))
    boards = sorted(path.parent.glob("*.kicad_pcb"))
    if boards:
        board_scene = pcb.load(boards[0])
        scene.docs.extend(board_scene.docs)
        scene.errors.extend(board_scene.errors)
        for key, value in board_scene.meta.items():
            scene.meta.setdefault(f"board_{key}", value)
    if not scene.docs:
        raise FileNotFoundError(f"no schematic or board beside {path}")
    return scene
