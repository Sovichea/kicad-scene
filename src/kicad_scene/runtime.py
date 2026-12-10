"""Locate version-matched public assets in a wheel or editable installation."""
from pathlib import Path

REQUIRED = ("tools/em_toolchain.py", "tools/em_toolchain.lock.json",
            "src/kicad_scene/toolchain_paths.py", "packages/authoring/schematic.mjs",
            "packages/authoring/catalog-cli.mjs", "packages/renderer/dist/index.js",
            "docs/agent-context/START-HERE.md", "examples/schematic-composition/multi-sheet.mjs")


def runtime_root(override=None):
    """Never scan the user's working tree for executable framework resources."""
    package = Path(__file__).resolve().parent
    candidates = (Path(override).expanduser(),) if override is not None else (
        package / "runtime", package.parents[1])
    for candidate in candidates:
        if all((candidate / name).is_file() for name in REQUIRED):
            return candidate.resolve()
    raise ValueError("kicad-scene runtime assets are missing; reinstall a complete package or explicitly use --repo PATH")
