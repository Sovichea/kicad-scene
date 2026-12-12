"""Project loading that handles schematic-only, board-only and mixed projects.

Resolution is deliberately boring and deterministic:

1. an explicit ``schematic.top_level_sheets`` entry wins;
2. otherwise the file matching the project stem wins;
3. otherwise a single candidate is accepted;
4. multiple unrelated candidates are an error, never a silent choice.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import pcb, sch
from .scene import Scene


class ProjectError(ValueError):
    """A project cannot be resolved without guessing."""


class AmbiguousProjectError(ProjectError):
    """More than one plausible design file was found."""


@dataclass(frozen=True, slots=True)
class Resolution:
    project: Path
    schematic: Path | None = None
    board: Path | None = None
    warnings: tuple[str, ...] = ()


def load(path) -> Scene:
    path = Path(path)
    if path.suffix.lower() == ".kicad_pro":
        return _project(path)
    if path.suffix.lower() == ".kicad_sch":
        return sch.load(path)
    if path.suffix.lower() == ".kicad_pcb":
        return pcb.load(path)
    raise ValueError(f"not a project or board: {path}")


def _candidates(directory: Path, suffix: str) -> list[Path]:
    return sorted(path for path in directory.glob(f"*{suffix}") if path.is_file())


def _pick(directory: Path, stem: str, suffix: str, kind: str) -> Path | None:
    preferred = directory / f"{stem}{suffix}"
    candidates = _candidates(directory, suffix)
    if preferred.is_file():
        return preferred
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    names = ", ".join(path.name for path in candidates)
    raise AmbiguousProjectError(
        f"multiple {kind} files beside the project and none matches {preferred.name}: {names}"
    )


def resolve(path, *, board_path=None) -> Resolution:
    """Resolve a ``.kicad_pro`` path without loading any design geometry."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"project not found: {path}")
    if path.suffix.lower() != ".kicad_pro":
        raise ValueError(f"not a project: {path}")

    warnings: list[str] = []
    try:
        project = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        project = {}
        warnings.append(f"project JSON could not be read: {exc}")
    if not isinstance(project, dict):
        project = {}
        warnings.append("project JSON root is not an object")

    explicit: list[Path] = []
    missing: list[Path] = []
    schematic_section = project.get("schematic", {})
    if not isinstance(schematic_section, dict):
        warnings.append("project schematic section is not an object")
        schematic_section = {}
    sheets = schematic_section.get("top_level_sheets", [])
    if not isinstance(sheets, list):
        warnings.append("project top_level_sheets is not a list")
        sheets = []
    for entry in sheets:
        if not isinstance(entry, dict):
            continue
        filename = entry.get("filename")
        if not isinstance(filename, str) or not filename.strip():
            continue
        candidate = (path.parent / filename).resolve()
        (explicit if candidate.is_file() else missing).append(candidate)

    if explicit:
        unique = sorted(set(explicit))
        if len(unique) > 1:
            raise AmbiguousProjectError(
                "project lists multiple top-level schematic sheets: "
                + ", ".join(str(candidate) for candidate in unique)
            )
        if missing:
            raise ProjectError(
                "project references missing schematic sheet(s): "
                + ", ".join(str(candidate) for candidate in sorted(set(missing)))
            )
        schematic = unique[0]
    elif missing:
        raise ProjectError(
            "project references missing schematic sheet(s): "
            + ", ".join(str(candidate) for candidate in sorted(set(missing)))
        )
    else:
        schematic = _pick(path.parent, path.stem, ".kicad_sch", "schematic")
        if schematic is not None:
            schematic = schematic.resolve()

    # An explicitly staged board supplies geometry, while schematic selection
    # remains rooted in the real project. Never fall back to a different PCB.
    board = Path(board_path) if board_path is not None else _pick(path.parent, path.stem, ".kicad_pcb", "board")
    if board is not None:
        if not board.is_file():
            raise ProjectError(f"board not found: {board}")
        board = board.resolve()

    if schematic is None and board is None:
        raise ProjectError(
            f"no schematic or board beside {path}; expected {path.stem}.kicad_sch, "
            f"{path.stem}.kicad_pcb, or a single design file"
        )
    return Resolution(project=path.resolve(), schematic=schematic, board=board, warnings=tuple(warnings))


def design_rules(path) -> tuple[dict[str, float], dict[str, str], list[str], list[str]]:
    """Read supported constraints from a project file.

    Returns ``(values, sources, warnings, unsupported)``.  Only the default
    netclass and board-level constraints that the linter actually implements
    are mapped.  Custom netclasses and ``.kicad_dru`` rules are reported as
    unsupported instead of being silently approximated.
    """
    path = Path(path)
    if path.suffix.lower() in (".kicad_pcb", ".kicad_sch"):
        path = path.with_suffix(".kicad_pro")
    if path.suffix.lower() != ".kicad_pro" or not path.is_file():
        return {}, {}, [], []
    warnings: list[str] = []
    unsupported: list[str] = []
    try:
        project = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {}, {}, [f"project rules could not be read: {exc}"], []
    if not isinstance(project, dict):
        return {}, {}, ["project rules root is not an object"], []

    board = project.get("board", {})
    settings = board.get("design_settings", {}) if isinstance(board, dict) else {}
    rules = settings.get("rules", {}) if isinstance(settings, dict) else {}
    if not isinstance(rules, dict):
        warnings.append("project design rules are not an object")
        rules = {}

    net_settings = project.get("net_settings", {})
    classes = net_settings.get("classes", []) if isinstance(net_settings, dict) else []
    if not isinstance(classes, list):
        classes = []
    default = None
    for entry in classes:
        if isinstance(entry, dict) and entry.get("name") == "Default":
            default = entry
            break
    if default is None and classes and isinstance(classes[0], dict):
        default = classes[0]

    values: dict[str, float] = {}
    sources: dict[str, str] = {}
    source = f"{path.name}"

    def put(key: str, value, origin: str) -> None:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            values[key] = float(value)
            sources[key] = origin

    if default is not None:
        put("clearance", default.get("clearance"), f"{source}:netclass Default")
    if "clearance" not in values:
        put("clearance", rules.get("min_clearance"), f"{source}:board rules")
    put("copper_edge", rules.get("min_copper_edge_clearance"), f"{source}:board rules")
    put("hole_clearance", rules.get("min_hole_clearance"), f"{source}:board rules")
    put("hole_to_hole", rules.get("min_hole_to_hole"), f"{source}:board rules")
    put("min_drill", rules.get("min_through_hole_diameter"), f"{source}:board rules")
    put("min_silk_text", rules.get("min_text_height"), f"{source}:board rules")
    put("min_silk_thickness", rules.get("min_text_thickness"), f"{source}:board rules")

    for entry in classes:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", ""))
        if name and name != "Default":
            unsupported.append(f"netclass:{name} (only Default is supported)")
    for key in (
        "min_track_width",
        "min_via_diameter",
        "min_via_drill",
        "min_via_annular_width",
        "min_microvia_diameter",
        "min_microvia_drill",
        "min_silk_clearance",
        "solder_mask_to_copper_clearance",
    ):
        if key in rules:
            unsupported.append(f"rule:{key}")
    if path.with_suffix(".kicad_dru").is_file():
        warnings.append(f"custom rules file is not parsed: {path.with_suffix('.kicad_dru').name}")
        unsupported.append("custom:.kicad_dru")
    return values, sources, warnings, unsupported


def _project(path: Path) -> Scene:
    resolution = resolve(path)
    if resolution.schematic is not None:
        scene = sch.load(resolution.schematic)
    else:
        scene = Scene(project=path.stem, root=str(path))
    scene.project = path.stem
    scene.root = str(path)
    if resolution.warnings:
        scene.errors.extend(resolution.warnings)
    if resolution.board is not None:
        board_scene = pcb.load(resolution.board)
        scene.docs.extend(board_scene.docs)
        scene.errors.extend(board_scene.errors)
        for key, value in board_scene.meta.items():
            scene.meta.setdefault(f"board_{key}", value)
    scene.meta["resolution"] = {
        "project": str(resolution.project),
        "schematic": str(resolution.schematic) if resolution.schematic else None,
        "board": str(resolution.board) if resolution.board else None,
    }
    return scene
