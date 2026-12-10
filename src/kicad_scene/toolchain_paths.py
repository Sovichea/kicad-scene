"""Standard-library discovery for project-local Freerouting installations."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil


def default_toolchain_root() -> Path:
    """Writable user-level installation, shared by CLI and managed tools."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "kicad-scene" / "toolchain"


def managed_freerouting(root: Path) -> str | None:
    """Only discover executable paths recorded by the project-local installer."""
    for marker in sorted((root / 'freerouting').glob('*/.em-owned.json'), reverse=True):
        try:
            data = json.loads(marker.read_text(encoding='utf-8'))
            if data.get('tool') != 'freerouting':
                continue
            base = marker.parent.resolve()
            exe = (base / data['executable']).resolve()
            if exe.is_relative_to(base) and exe.is_file() and os.access(exe, os.X_OK):
                return str(exe)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def discover_freerouting(executable=None, root: Path | None = None) -> str | None:
    value = executable or os.environ.get('KICAD_SCENE_FREEROUTING')
    if value:
        return shutil.which(os.path.expanduser(value))
    if root is not None:
        roots = [Path(root)]
    elif os.environ.get('KICAD_SCENE_TOOLCHAIN_ROOT'):
        roots = [Path(os.environ['KICAD_SCENE_TOOLCHAIN_ROOT']).expanduser()]
    else:
        roots = [default_toolchain_root()]
        for start in (Path(__file__).resolve().parent, Path.cwd()):
            for parent in (start, *start.parents):
                if (parent / 'tools' / 'em_toolchain.lock.json').is_file():
                    roots.append(parent / 'outputs' / 'toolchain')
                    break
    for candidate in roots:
        found = managed_freerouting(candidate)
        if found:
            return found
    for name in ('freerouting', 'freerouting.exe', 'freerouting.AppImage'):
        found = shutil.which(name)
        if found:
            return found
    if os.name == 'nt':
        for env in ('LOCALAPPDATA', 'ProgramFiles'):
            if os.environ.get(env):
                path = Path(os.environ[env]) / 'freerouting' / 'freerouting.exe'
                if path.is_file():
                    return str(path)
    return None
