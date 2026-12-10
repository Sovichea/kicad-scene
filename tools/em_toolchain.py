#!/usr/bin/env python3
"""Discover, plan, install and remove optional electromechanical tools.

This helper manages KiCad, FreeCAD, ngspice, openEMS, Gmsh, CalculiX,
Freerouting and a slicer. It is standard-library only, idempotent and keeps
user-local installations under the platform data directory unless ``--root`` is
given.

Examples::

    python tools/em_toolchain.py doctor --json
    python tools/em_toolchain.py doctor --profile em
    python tools/em_toolchain.py plan --profile print
    python tools/em_toolchain.py install --profile circuit --yes
    python tools/em_toolchain.py skills install --client opencode --project
    python tools/em_toolchain.py skills check --client opencode
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import tarfile
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "tools" / "em_toolchain.lock.json"
SKILLS_SOURCE = ROOT / "skills"
SCHEMA = "em-toolchain/1"
SKILL_SCHEMA = "em-skills/1"
# Load the same standard-library discovery code as the runtime without requiring
# the package to be installed (or changing Python import discovery for doctor).
_paths = runpy.run_path(str(ROOT / "src/kicad_scene/toolchain_paths.py"))
_discover_freerouting = _paths["discover_freerouting"]
DEFAULT_ROOT = _paths["default_toolchain_root"]()

PROFILES = {
    "review": ("python", "kicad-scene"),
    "electronics": ("kicad-cli", "kicad-python", "kicad-libraries", "freerouting"),
    "routing": ("freerouting",),
    "mechanical": ("freecad", "gmsh"),
    "print": ("slicer",),
    "circuit": ("ngspice",),
    "em": ("openems",),
    "structural": ("gmsh", "ccx"),
    "cfd": ("openfoam",),
}
PROFILE_ALIASES = {"all": tuple(PROFILES), "pcb": ("review", "electronics")}

# Candidate discovery paths.  Glob patterns are expanded; ``{root}`` is the
# project-local installation root.
WIN_CANDIDATES = {
    "kicad-cli": [
        r"C:\Program Files\KiCad\*\bin\kicad-cli.exe",
        r"C:\Program Files (x86)\KiCad\*\bin\kicad-cli.exe",
    ],
    "kicad-python": [
        r"C:\Program Files\KiCad\*\bin\python.exe",
        r"C:\Program Files (x86)\KiCad\*\bin\python.exe",
    ],
    "freecad": [
        r"C:\Program Files\FreeCAD *\bin\freecadcmd.exe",
        r"C:\Program Files\FreeCAD *\bin\FreeCADCmd.exe",
        r"C:\Program Files\FreeCAD\bin\freecadcmd.exe",
    ],
    "ccx": [
        r"C:\Program Files\FreeCAD *\bin\ccx.exe",
        r"C:\Program Files\FreeCAD\bin\ccx.exe",
        r"C:\Program Files\CalculiX\ccx.exe",
    ],
    "gmsh": [
        r"C:\Program Files\FreeCAD *\bin\gmsh.exe",
        r"C:\Program Files\gmsh\gmsh.exe",
        r"C:\Program Files\Gmsh\gmsh.exe",
    ],
    "sevenzip": [
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
    ],
    "slicer": [
        r"{root}\prusaslicer\**\prusa-slicer-console.exe",
        r"{root}\prusaslicer\**\prusa-slicer.exe",
        r"C:\Program Files\Prusa3D\PrusaSlicer\prusa-slicer-console.exe",
        r"C:\Program Files\Prusa3D\PrusaSlicer\prusa-slicer.exe",
        r"C:\Program Files\OrcaSlicer\orca-slicer.exe",
        r"C:\Program Files\OrcaSlicer\OrcaSlicer.exe",
        r"{root}\orcaslicer\**\orca-slicer.exe",
    ],
    "ngspice": [
        r"{root}\ngspice\**\ngspice_con.exe",
        r"{root}\ngspice\**\Spice64\bin\ngspice.exe",
        r"{root}\ngspice\**\bin\ngspice.exe",
        r"C:\Spice64\bin\ngspice_con.exe",
        r"C:\Spice64\bin\ngspice.exe",
        r"C:\Program Files\ngspice\**\bin\ngspice_con.exe",
    ],
    "openfoam": [],
}
POSIX_CANDIDATES = {
    "kicad-cli": ["/usr/bin/kicad-cli", "/usr/local/bin/kicad-cli", "/opt/kicad/bin/kicad-cli"],
    "kicad-python": ["/usr/bin/python3", "/usr/local/bin/python3"],
    "freecad": ["/usr/bin/freecadcmd", "/usr/local/bin/freecadcmd", "/opt/freecad/bin/freecadcmd"],
    "ccx": ["/usr/bin/ccx", "/usr/local/bin/ccx", "/usr/bin/ccx_2.22"],
    "gmsh": ["/usr/bin/gmsh", "/usr/local/bin/gmsh"],
    "sevenzip": ["/usr/bin/7z", "/usr/bin/7za"],
    "slicer": [
        "/usr/bin/prusa-slicer",
        "/usr/bin/prusa-slicer-console",
        "/usr/bin/orca-slicer",
        "/usr/local/bin/prusa-slicer-console",
    ],
    "ngspice": ["{root}/ngspice/*/bin/ngspice", "/usr/bin/ngspice", "/usr/local/bin/ngspice"],
    "openfoam": ["/usr/bin/simpleFoam", "/opt/openfoam/bin/simpleFoam"],
}
ENV_CANDIDATES = {
    "kicad-cli": ("KICAD_CLI",),
    "kicad-python": ("KICAD_PYTHON",),
    "freecad": ("FREECAD_CMD", "FREECAD"),
    "ccx": ("CCX", "CALCULIX_CCX"),
    "gmsh": ("GMSH",),
    "sevenzip": ("SEVENZIP",),
    "slicer": ("PRUSA_SLICER", "ORCA_SLICER", "SLICER"),
    "ngspice": ("NGSPICE",),
    "openfoam": ("OPENFOAM_BASHRC",),
}


def _is_windows() -> bool:
    return os.name == "nt"


def _run(command: list[str], timeout: int = 30, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(command, 127, "", str(exc))


def _first_line(text: str) -> str:
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def _expand(pattern: str, root: Path) -> Iterable[Path]:
    import glob

    pattern = pattern.replace("{root}", str(root))
    return (Path(p) for p in sorted(glob.glob(pattern, recursive=True)) if Path(p).exists())


def discover_executable(tool: str, root: Path = DEFAULT_ROOT) -> Path | None:
    if tool == "freerouting":
        found = _discover_freerouting(root=root)
        return Path(found) if found else None
    for env_name in ENV_CANDIDATES.get(tool, ()):
        value = os.environ.get(env_name)
        if value:
            candidate = Path(value)
            if candidate.is_file():
                return candidate
            if candidate.is_dir():
                for name in ("kicad-cli", "freecadcmd", "ccx", "gmsh", "ngspice", "prusa-slicer-console", "prusa-slicer"):
                    if (candidate / name).is_file():
                        return candidate / name
    for name in {
        "kicad-cli": ("kicad-cli", "kicad-cli.exe"),
        "freecad": ("freecadcmd", "freecadcmd.exe", "FreeCADCmd", "FreeCADCmd.exe"),
        "ccx": ("ccx", "ccx.exe"),
        "gmsh": ("gmsh", "gmsh.exe"),
        "sevenzip": ("7z", "7z.exe"),
        "slicer": ("prusa-slicer-console", "prusa-slicer-console.exe", "prusa-slicer", "prusa-slicer.exe", "orca-slicer", "orca-slicer.exe"),
        "ngspice": ("ngspice_con", "ngspice_con.exe", "ngspice", "ngspice.exe"),
        "openfoam": ("simpleFoam",),
    }.get(tool, ()):
        found = shutil.which(name)
        if found:
            return Path(found)
    patterns = (WIN_CANDIDATES if _is_windows() else POSIX_CANDIDATES).get(tool, [])
    for pattern in patterns:
        for candidate in _expand(pattern, root):
            return candidate
    return None


def _version_of(command: list[str]) -> tuple[str, str]:
    result = _run(command)
    text = (result.stdout or "") + ("\n" + result.stderr if result.stderr else "")
    return _first_line(text), text.strip()


def _python_version(python: Path) -> str:
    result = _run([str(python), "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"])
    return _first_line(result.stdout) if result.returncode == 0 else ""


def _tool_record(tool: str, root: Path) -> dict:
    record: dict = {"id": tool, "status": "missing", "path": None, "version": None, "details": ""}
    if tool == "python":
        record.update(status="ready", path=sys.executable, version=platform.python_version())
        return record
    if tool == "kicad-scene":
        try:
            import kicad_scene  # type: ignore

            record.update(status="ready", path=str(Path(kicad_scene.__file__).parent), version=kicad_scene.__version__)
        except Exception as exc:  # pragma: no cover - environment dependent
            record["details"] = f"import failed: {exc}"
        return record
    if tool == "kicad-libraries":
        candidates = [
            Path(r"C:\Program Files\KiCad\10.0\share\kicad\footprints"),
            Path("/usr/share/kicad/footprints"),
            root / "kicad" / "share" / "kicad" / "footprints",
        ]
        for candidate in candidates:
            if candidate.is_dir():
                record.update(status="ready", path=str(candidate), version="system")
                return record
        return record
    if tool == "openems":
        python = root / "openems" / "venv" / ("Scripts/python.exe" if _is_windows() else "bin/python")
        if not python.is_file():
            return record
        env = dict(os.environ)
        install_dir = _openems_install_dir(root)
        if install_dir:
            env["CSXCAD_INSTALL_PATH"] = str(install_dir)
        result = _run(
            [str(python), "-c", "import openEMS, CSXCAD; print(openEMS.__version__ if hasattr(openEMS,'__version__') else 'installed')"],
            env=env,
        )
        if result.returncode == 0:
            record.update(status="ready", path=str(python), version=_first_line(result.stdout), details=str(install_dir or ""))
        else:
            record["details"] = _first_line(result.stderr)
        return record
    if tool == "openfoam":
        path = discover_executable("openfoam", root)
        if path:
            record.update(status="ready", path=str(path), version="system")
        return record
    path = discover_executable(tool, root)
    if path is None:
        return record
    record.update(path=str(path))
    if tool == "freerouting":
        # Discovery is intentionally non-executing: 2.6.0's AppImage does not
        # reliably implement a side-effect-free --version invocation.
        version = "unknown"
        for parent in path.resolve().parents:
            marker = parent / ".em-owned.json"
            if marker.is_file():
                try:
                    data = json.loads(marker.read_text(encoding="utf-8"))
                    if data.get("tool") == tool and (parent / data["executable"]).resolve() == path.resolve():
                        version = data["version"]
                        break
                except (OSError, ValueError, KeyError, TypeError):
                    pass
        record["details"] = "executable discovered; routing verifies actual operation"
    elif tool == "kicad-cli":
        version, _ = _version_of([str(path), "version"])
    elif tool in ("freecad", "ccx", "gmsh", "slicer", "ngspice"):
        if tool == "slicer":
            version, text = _version_of([str(path), "--help"])
            match = re.search(r"PrusaSlicer-([0-9][^\s]*)", text) or re.search(r"OrcaSlicer-([0-9][^\s]*)", text)
            version = match.group(1) if match else version
        elif tool == "ngspice":
            probe = _run([str(path), "-v"])
            if probe.returncode != 0:
                record.update(status="incompatible", details=_first_line(probe.stderr))
                return record
            text = probe.stdout + "\n" + probe.stderr
            version = _first_line(text)
            match = re.search(r"ngspice-([0-9][^\s:]*)", text)
            version = match.group(1) if match else version
        else:
            version, _ = _version_of([str(path), "--version"])
        if tool == "freecad" and not version:
            version, _ = _version_of([str(path), "-v"])
        if tool == "ccx":
            version, _ = _version_of([str(path), "-v"])
    elif tool == "kicad-python":
        version = _python_version(path)
        result = _run([str(path), "-c", "import pcbnew; print(pcbnew.Version())"])
        if result.returncode != 0:
            record.update(status="incompatible", version=version, details="pcbnew unavailable")
            return record
        record["details"] = f"pcbnew {_first_line(result.stdout)}"
    elif tool == "sevenzip":
        version, _ = _version_of([str(path)])
    else:
        version = ""
    record["version"] = version or "unknown"
    record["status"] = "ready"
    return record


def doctor(root: Path = DEFAULT_ROOT, profiles: Iterable[str] | None = None) -> dict:
    selected = list(profiles or PROFILES)
    expanded: list[str] = []
    for profile in selected:
        expanded.extend(PROFILE_ALIASES.get(profile, (profile,)))
    tool_ids: list[str] = []
    for profile in expanded:
        for tool in PROFILES.get(profile, ()):
            if tool not in tool_ids:
                tool_ids.append(tool)
    tools = {tool: _tool_record(tool, root) for tool in tool_ids}
    reports = {}
    for profile in selected:
        names = tuple(dict.fromkeys(tool for p in PROFILE_ALIASES.get(profile, (profile,)) for tool in PROFILES.get(p, ())))
        if not names:
            reports[profile] = {"ready": False, "tools": [], "error": f"unknown profile {profile}"}
            continue
        reports[profile] = {
            "ready": all(tools.get(tool, {}).get("status") == "ready" for tool in names),
            "tools": [
                {"id": tool, "status": tools.get(tool, {}).get("status", "missing")} for tool in names
            ],
        }
    return {
        "schema": SCHEMA,
        "root": str(root),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "profiles": reports,
        "tools": tools,
        "actions": plan_actions(reports, tools),
    }


def plan_actions(reports: dict, tools: dict) -> list[dict]:
    actions: list[dict] = []
    for profile, report in reports.items():
        if report.get("ready"):
            continue
        for tool_record in report["tools"]:
            tool = tool_record["id"]
            if tools.get(tool, {}).get("status") == "ready":
                continue
            actions.append(
                {
                    "action": "install",
                    "tool": tool,
                    "profile": profile,
                    "reason": f"{tool} is required by the {profile} profile",
                }
            )
    seen = set()
    unique = []
    for action in actions:
        key = action["tool"]
        if key not in seen:
            seen.add(key)
            unique.append(action)
    return unique


def _load_lock() -> dict:
    if not LOCK_PATH.is_file():
        return {"schema": "em-toolchain-lock/1", "tools": {}}
    return json.loads(LOCK_PATH.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download(url: str, target: Path, expected: str | None) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        if expected and _sha256(target) == expected:
            return target
        if not expected:
            return target
        target.unlink()
    part = target.with_suffix(target.suffix + ".part")
    print(f"  downloading {url}", flush=True)
    with urllib.request.urlopen(url, timeout=120) as response, part.open("wb") as out:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    actual = _sha256(part)
    if expected and actual != expected:
        part.unlink()
        raise RuntimeError(f"sha256 mismatch for {target.name}: {actual} != {expected}")
    part.replace(target)
    print(f"  cached {target.name} sha256={actual}", flush=True)
    return target


def _seven_zip() -> Path | None:
    return discover_executable("sevenzip")


def _extract(archive: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    if archive.suffix.lower() == ".zip":
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(target)
        return
    seven = _seven_zip()
    if seven is None:
        raise RuntimeError("7-Zip is required to extract .7z archives")
    result = _run([str(seven), "x", str(archive), f"-o{target}", "-y"], timeout=300)
    if result.returncode != 0:
        raise RuntimeError(f"7-Zip failed: {result.stderr[-500:]}")


def _find(root: Path, names: Iterable[str]) -> Path | None:
    for name in names:
        found = list(root.rglob(name))
        if found:
            return sorted(found)[0]
    return None


def _owned_marker(target: Path, tool: str, version: str) -> None:
    target.mkdir(parents=True, exist_ok=True)
    (target / ".em-owned.json").write_text(
        json.dumps({"schema": SCHEMA, "tool": tool, "version": version}, indent=1) + "\n",
        encoding="utf-8",
    )


def _openems_install_dir(root: Path) -> Path | None:
    base = root / "openems"
    if not base.is_dir():
        return None
    matches = sorted(base.rglob("CSXCAD.dll"))
    return matches[0].parent if matches else None


def _install_freerouting(root: Path, lock: dict, offline: bool = False) -> dict:
    entry = lock["tools"]["freerouting"]
    machine = platform.machine().lower()
    key = f"{sys.platform}-x64" if machine in ("x86_64", "amd64") else "unsupported"
    asset = entry["assets"].get(key)
    if asset is None:
        return {"tool": "freerouting", "status": "unsupported",
                "detail": "automatic install supports Linux x86-64 and Windows x64; install a trusted launcher and set KICAD_SCENE_FREEROUTING"}
    target = root / "freerouting" / entry["version"]
    marker = target / ".em-owned.json"
    if target.exists():
        try:
            owned = json.loads(marker.read_text(encoding="utf-8"))
            if owned.get("tool") != "freerouting" or owned.get("version") != entry["version"]:
                raise ValueError("wrong owner")
        except (OSError, ValueError, AttributeError) as exc:
            raise RuntimeError(f"refusing to overwrite unowned directory: {target}") from exc
    archive = root / "cache" / asset["archive"]
    if offline:
        if not archive.is_file() or _sha256(archive) != asset["sha256"]:
            raise RuntimeError(f"offline Freerouting install needs checksum-verified archive: {archive}")
    else:
        archive = _download(asset["url"], archive, asset["sha256"])
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".install-", dir=target.parent) as tmp:
        stage = Path(tmp) / "payload"
        stage.mkdir()
        if asset["format"] == "appimage":
            exe = stage / asset["archive"]
            shutil.copyfile(archive, exe)
            exe.chmod(0o755)
        else:
            # Administrative extraction is project-local, not a system install.
            result = _run(["msiexec.exe", "/a", str(archive.resolve()), "/qn", "/norestart",
                           f"TARGETDIR={stage.resolve()}"], timeout=300)
            if result.returncode != 0:
                raise RuntimeError(f"Freerouting MSI extraction failed: {result.stderr[-500:]}")
            exe = _find(stage, ["freerouting.exe", "Freerouting.exe"])
            if exe is None:
                raise RuntimeError("Freerouting executable not found after MSI extraction")
        relative = exe.relative_to(stage)
        (stage / ".em-owned.json").write_text(json.dumps({"schema": SCHEMA, "tool": "freerouting",
            "version": entry["version"], "executable": relative.as_posix()}, indent=1) + "\n", encoding="utf-8")
        if target.exists():
            shutil.rmtree(target)
        stage.replace(target)
    return {"tool": "freerouting", "status": "installed", "path": str(target / relative)}


def _cached_archive(root: Path, entry: dict, offline: bool) -> Path:
    archive = root / "cache" / entry["archive"]
    if offline:
        if not archive.is_file() or _sha256(archive) != entry["sha256"]:
            raise RuntimeError(f"offline install needs checksum-verified archive: {archive}")
        return archive
    return _download(entry["url"], archive, entry["sha256"])


def _ngspice_build(archive: Path, target: Path) -> None:
    """Build the pinned source without global writes; publish only after success."""
    with tempfile.TemporaryDirectory(prefix=".build-", dir=target.parent) as tmp:
        work = Path(tmp)
        with tarfile.open(archive, "r:gz") as source:
            members = source.getmembers()
            for item in members:
                if (not (item.isfile() or item.isdir()) or
                        not (work / item.name).resolve().is_relative_to(work)):
                    raise RuntimeError(f"unsafe ngspice source archive member: {item.name}")
            source.extractall(work, members=members)
        src = work / "ngspice-47"
        build = work / "build"
        build.mkdir()
        dest = work / "dest"
        log = work / "build.log"
        commands = [
            [str(src / "configure"), f"--prefix={target}", "--without-x", "--with-readline=no", "--disable-debug"],
            ["make", f"-j{min(os.cpu_count() or 1, 8)}"],
            ["make", "install", f"DESTDIR={dest}"],
        ]
        for command in commands:
            print(f"  ngspice: {Path(command[0]).name} {' '.join(command[1:])}", flush=True)
            with log.open("ab") as output:
                result = subprocess.run(command, cwd=build, stdout=output, stderr=subprocess.STDOUT, timeout=1800)
            if result.returncode:
                with log.open("rb") as output:
                    output.seek(max(0, log.stat().st_size - 2000))
                    tail = output.read().decode(errors="replace")
                raise RuntimeError(f"ngspice build failed ({command[0]}): {tail}")
        payload = dest / target.relative_to(target.anchor)
        exe = payload / "bin/ngspice"
        if not exe.is_file() or _run([str(exe), "-v"]).returncode != 0:
            raise RuntimeError("built ngspice executable failed its version check")
        _owned_marker(payload, "ngspice", target.name)
        payload.replace(target)


def _install_ngspice(root: Path, lock: dict, offline: bool = False) -> dict:
    entry = lock["tools"]["ngspice"]
    target = (root / "ngspice" / entry["version"]).resolve()
    if target.exists():
        if (target / ".em-owned.json").is_file() and _find(target, ["ngspice_con.exe", "ngspice.exe", "ngspice"]):
            return {"tool": "ngspice", "status": "already-installed", "path": str(target)}
        raise RuntimeError(f"refusing to overwrite existing ngspice directory: {target}")
    if sys.platform == "linux":
        missing = [tool for tool in ("cc", "make", "bison", "flex") if not shutil.which(tool)]
        if missing:
            return {"tool": "ngspice", "status": "manual", "detail":
                    f"missing build tools: {', '.join(missing)}; install these or system ngspice, then rerun setup"}
        archive = _cached_archive(root, entry["source"], offline)
        target.parent.mkdir(parents=True, exist_ok=True)
        _ngspice_build(archive, target)
        exe = target / "bin/ngspice"
    elif _is_windows():
        archive = _cached_archive(root, entry, offline)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".install-", dir=target.parent) as tmp:
            stage = Path(tmp) / "payload"
            _extract(archive, stage)
            exe = _find(stage, ["ngspice_con.exe", "ngspice.exe", "ngspice"])
            if exe is None:
                raise RuntimeError("ngspice executable not found after extraction")
            relative = exe.relative_to(stage)
            _owned_marker(stage, "ngspice", entry["version"])
            stage.replace(target)
        exe = target / relative
    else:
        return {"tool": "ngspice", "status": "manual", "detail": "install ngspice for your platform and rerun setup"}
    return {"tool": "ngspice", "status": "installed", "path": str(exe)}


def _install_slicer(root: Path, lock: dict, offline: bool = False) -> dict:
    entry = lock["tools"]["slicer"]
    archive = _cached_archive(root, entry, offline)
    target = root / "prusaslicer" / entry["version"]
    if (target / ".em-owned.json").is_file() and _find(target, ["prusa-slicer-console.exe", "prusa-slicer.exe", "prusa-slicer-console"]):
        return {"tool": "slicer", "status": "already-installed", "path": str(target)}
    if target.exists():
        shutil.rmtree(target)
    _extract(archive, target)
    exe = _find(target, ["prusa-slicer-console.exe", "prusa-slicer.exe", "prusa-slicer-console", "prusa-slicer"])
    if exe is None:
        raise RuntimeError("slicer executable not found after extraction")
    _owned_marker(target, "slicer", entry["version"])
    return {"tool": "slicer", "status": "installed", "path": str(exe)}


def _python_313() -> Path | None:
    for name in ("python3.13", "python3.13.exe"):
        found = shutil.which(name)
        if found:
            return Path(found)
    candidates = [
        Path(os.path.expanduser(r"~\AppData\Roaming\uv\python\cpython-3.13.18-windows-x86_64-none\python.exe")),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    result = _run(["py", "-3.13", "-c", "import sys; print(sys.executable)"])
    if result.returncode == 0:
        return Path(_first_line(result.stdout))
    result = _run(["uv", "python", "find", "3.13"])
    if result.returncode == 0:
        return Path(_first_line(result.stdout))
    return None


def _install_openems(root: Path, lock: dict, allow_network: bool = True) -> dict:
    entry = lock["tools"]["openems"]
    archive = _cached_archive(root, entry, not allow_network)
    target = root / "openems" / entry["version"]
    if not any(target.rglob("*.whl")):
        if target.exists():
            shutil.rmtree(target)
        _extract(archive, target)
        _owned_marker(target, "openems", entry["version"])
    wheels = sorted(target.rglob("*.whl"))
    if not wheels:
        raise RuntimeError("openEMS wheel directory not found after extraction")
    python_dir = wheels[0].parent
    exe = _find(target, ["openEMS.exe", "openEMS"])
    venv = root / "openems" / "venv"
    venv_python = venv / ("Scripts/python.exe" if _is_windows() else "bin/python")
    if not venv_python.is_file():
        base = _python_313()
        if base is None:
            raise RuntimeError("Python 3.13 is required for the openEMS wheels; no interpreter found")
        result = _run([str(base), "-m", "venv", str(venv)], timeout=300)
        if result.returncode != 0:
            raise RuntimeError(f"venv creation failed: {result.stderr[-500:]}")
    env = dict(os.environ)
    install_dir = _find(target, ["CSXCAD.dll"]) or target
    env["CSXCAD_INSTALL_PATH"] = str(install_dir.parent if install_dir.name == "CSXCAD.dll" else install_dir)
    check = _run([str(venv_python), "-c", "import openEMS, CSXCAD"], env=env)
    if check.returncode != 0:
        if not allow_network:
            raise RuntimeError("openEMS Python environment is not installed and network install is disabled")
        for package in ("numpy", "h5py", "matplotlib"):
            result = _run([str(venv_python), "-m", "pip", "install", "--disable-pip-version-check", package], timeout=600)
            if result.returncode != 0:
                raise RuntimeError(f"pip install {package} failed: {result.stderr[-500:]}")
        result = _run(
            [str(venv_python), "-m", "pip", "install", "--no-index", "--find-links", str(python_dir), "openEMS"],
            timeout=600,
        )
        if result.returncode != 0:
            raise RuntimeError(f"openEMS wheel install failed: {result.stderr[-800:]}")
        check = _run([str(venv_python), "-c", "import openEMS, CSXCAD"], env=env)
        if check.returncode != 0:
            raise RuntimeError(f"openEMS import failed: {check.stderr[-500:]}")
    return {
        "tool": "openems",
        "status": "installed",
        "path": str(venv_python),
        "executable": str(exe) if exe else None,
        "install_dir": env["CSXCAD_INSTALL_PATH"],
    }


def install(profile_names: Iterable[str], root: Path, yes: bool = False, offline: bool = False) -> list[dict]:
    selected = list(profile_names)
    expanded: list[str] = []
    for profile in selected:
        expanded.extend(PROFILE_ALIASES.get(profile, (profile,)))
    missing_profiles = [p for p in expanded if p not in PROFILES]
    if missing_profiles:
        raise SystemExit(f"unknown profile(s): {', '.join(missing_profiles)}")
    report = doctor(root, selected)
    actions = report["actions"]
    if not actions:
        return [{"status": "no-action", "detail": "all requested profiles are ready"}]
    if not yes:
        print("planned actions:")
        for action in actions:
            print(f"  install {action['tool']} for {action['profile']}")
        if sys.stdin.isatty():
            answer = input("continue? [y/N] ").strip().lower()
            if answer not in ("y", "yes"):
                return [{"status": "cancelled"}]
        else:
            raise SystemExit("refusing to install without --yes in a non-interactive session")
    lock = _load_lock()
    return [_install_tool(action["tool"], root, lock, offline) for action in actions]


def _install_tool(tool: str, root: Path, lock: dict, offline: bool = False) -> dict:
    if tool == "freerouting":
        return _install_freerouting(root, lock, offline=offline)
    if tool == "ngspice":
        return _install_ngspice(root, lock, offline=offline)
    if tool in ("slicer", "openems"):
        if sys.platform not in lock["tools"][tool]["platforms"]:
            return {"tool": tool, "status": "manual", "detail": "install the vendor package for this platform and rerun setup"}
        if tool == "slicer":
            return _install_slicer(root, lock, offline=offline)
        return _install_openems(root, lock, allow_network=not offline)
    if tool in ("kicad-cli", "kicad-python", "kicad-libraries", "freecad", "gmsh", "ccx", "openfoam"):
        return {"tool": tool, "status": "manual", "detail":
                "install the vendor package or set the documented environment variable; automatic global installation is intentionally not performed"}
    return {"tool": tool, "status": "unsupported", "detail": "no project-local installer"}


def inspect_selected(tool_ids: Iterable[str], root: Path) -> dict[str, dict]:
    """Read-only dependency inventory using the same probes as installation."""
    records = {}
    for tool in dict.fromkeys(tool_ids):
        try:
            records[tool] = _tool_record(tool, root)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            records[tool] = {"id": tool, "status": "unknown", "details": str(exc)}
    return records


def install_selected(tool_ids: Iterable[str], root: Path, offline: bool = False) -> list[dict]:
    """Install exactly the selected tools, reusing ready tools and isolating failures."""
    lock = _load_lock()
    results = []
    for tool in dict.fromkeys(tool_ids):
        try:
            record = _tool_record(tool, root)
            if record["status"] == "ready":
                result = {"tool": tool, "status": "ready", "path": record["path"]}
            else:
                result = _install_tool(tool, root, lock, offline)
                if result["status"] in ("installed", "already-installed"):
                    if _tool_record(tool, root)["status"] != "ready":
                        result = {"tool": tool, "status": "failed", "detail": "installed but not discoverable or executable"}
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile) as exc:
            result = {"tool": tool, "status": "failed", "detail": str(exc)}
        results.append(result)
    return results


def uninstall(tool: str, root: Path, force: bool = False) -> dict:
    candidates = {
        "freerouting": root / "freerouting",
        "ngspice": root / "ngspice",
        "slicer": root / "prusaslicer",
        "openems": root / "openems",
    }
    if tool not in candidates:
        return {"tool": tool, "status": "refused", "detail": "only project-local owned tools can be removed"}
    target = candidates[tool]
    if not target.exists():
        return {"tool": tool, "status": "absent", "detail": str(target)}
    if tool == "freerouting" and not force:
        # Never delete sibling manual installs just because one version is owned.
        owned_versions = []
        for child in target.iterdir():
            if not child.is_dir() or child.is_symlink():
                continue
            try:
                data = json.loads((child / ".em-owned.json").read_text(encoding="utf-8"))
                if data.get("tool") == tool and data.get("version") == child.name:
                    owned_versions.append(child)
            except (OSError, ValueError, AttributeError):
                pass
        if not owned_versions:
            return {"tool": tool, "status": "refused", "detail": "no owned Freerouting versions"}
        for child in owned_versions:
            shutil.rmtree(child)
        if not any(target.iterdir()):
            target.rmdir()
        return {"tool": tool, "status": "removed", "path": str(target)}
    owned = list(target.rglob(".em-owned.json"))
    if not owned and not force:
        return {"tool": tool, "status": "refused", "detail": "no ownership marker; use --force only for a directory you created"}
    shutil.rmtree(target)
    return {"tool": tool, "status": "removed", "path": str(target)}


# ---------------------------------------------------------------------------
# Skill installation


def _tree_hash(directory: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(directory).as_posix()
        digest.update(rel.encode("utf-8") + b"\0")
        digest.update(_sha256(path).encode("ascii") + b"\0")
    return digest.hexdigest()


def skill_manifest(source: Path = SKILLS_SOURCE) -> dict:
    skills = {}
    for directory in sorted(p for p in source.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()):
        skills[directory.name] = {
            "sha256": _tree_hash(directory),
            "files": sum(1 for p in directory.rglob("*") if p.is_file()),
        }
    return {
        "schema": SKILL_SCHEMA,
        "source": str(source),
        "revision": _repo_revision(),
        "skill_count": len(skills),
        "skills": skills,
    }


def _repo_revision() -> str:
    result = _run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"])
    if result.returncode == 0:
        dirty = _run(["git", "-C", str(ROOT), "status", "--porcelain", "--", "skills"])
        suffix = "+dirty" if (dirty.stdout or "").strip() else ""
        return _first_line(result.stdout) + suffix
    return "unknown"


def client_destination(client: str, project: bool = False, explicit: str | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    home = Path.home()
    project_root = Path.cwd()
    if project:
        return (project_root / ".opencode" / "skills") if client in ("opencode", "project") else (project_root / ".agents" / "skills")
    paths = {
        "opencode": home / ".config" / "opencode" / "skills",
        "claude": home / ".claude" / "skills",
        "agents": home / ".agents" / "skills",
        "codex": home / ".codex" / "skills",
        "cursor": home / ".cursor" / "skills",
        "project": project_root / ".opencode" / "skills",
    }
    if client not in paths:
        raise SystemExit(f"unknown client {client}; use --dest for an explicit skills directory")
    return paths[client]


def skills_check(destination: Path, source: Path = SKILLS_SOURCE) -> dict:
    wanted = skill_manifest(source)
    installed = {}
    manifest_path = destination / ".em-skills.json"
    if manifest_path.is_file():
        installed = json.loads(manifest_path.read_text(encoding="utf-8"))
    conflicts = []
    missing = []
    modified = []
    for name, info in wanted["skills"].items():
        target = destination / name
        if not target.is_dir():
            missing.append(name)
            continue
        actual = _tree_hash(target)
        recorded = installed.get("skills", {}).get(name, {}).get("sha256")
        if recorded and actual != recorded and actual != info["sha256"]:
            modified.append(name)
        elif not recorded and actual != info["sha256"]:
            conflicts.append(name)
    return {
        "schema": SKILL_SCHEMA,
        "destination": str(destination),
        "source_revision": wanted["revision"],
        "installed_revision": installed.get("revision"),
        "source_skill_count": wanted["skill_count"],
        "missing": missing,
        "modified": modified,
        "conflicts": conflicts,
        "managed": manifest_path.is_file(),
        "ready": not missing and not modified and not conflicts and manifest_path.is_file(),
    }


def skills_install(destination: Path, source: Path = SKILLS_SOURCE, force: bool = False) -> dict:
    check = skills_check(destination, source)
    if check["conflicts"] and not force:
        return {"status": "conflict", **check, "detail": "destination contains unmanaged skills with different content"}
    wanted = skill_manifest(source)
    destination.mkdir(parents=True, exist_ok=True)
    copied = []
    for name in wanted["skills"]:
        target = destination / name
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source / name, target)
        copied.append(name)
    (destination / ".em-skills.json").write_text(json.dumps(wanted, indent=1) + "\n", encoding="utf-8")
    return {
        "status": "installed",
        "destination": str(destination),
        "revision": wanted["revision"],
        "skill_count": len(copied),
        "skills": copied,
    }


def skills_uninstall(destination: Path, force: bool = False) -> dict:
    manifest_path = destination / ".em-skills.json"
    if not manifest_path.is_file():
        return {"status": "refused", "detail": "no .em-skills.json manifest; refusing to remove unmanaged files"}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    removed = []
    blocked = []
    for name, info in manifest.get("skills", {}).items():
        target = destination / name
        if not target.is_dir():
            continue
        if not force and _tree_hash(target) != info.get("sha256"):
            blocked.append(name)
            continue
        shutil.rmtree(target)
        removed.append(name)
    if blocked:
        return {"status": "partial", "removed": removed, "modified": blocked, "detail": "modified skills were preserved; use --force to remove"}
    manifest_path.unlink()
    return {"status": "removed", "removed": removed, "destination": str(destination)}


# ---------------------------------------------------------------------------


def _print_human(report: dict) -> None:
    print(f"electromechanical toolchain {report['schema']}  ({report['platform']})")
    for tool, record in report["tools"].items():
        status = record.get("status", "missing")
        version = record.get("version") or ""
        path = record.get("path") or ""
        print(f"  {tool:<17} {status:<12} {version:<12} {path}")
        if record.get("details"):
            print(f"  {'':<17} {record['details']}")
    print("profiles:")
    for profile, state in report["profiles"].items():
        print(f"  {profile:<11} {'ready' if state.get('ready') else 'incomplete'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=os.environ.get("KICAD_SCENE_TOOLCHAIN_ROOT", str(DEFAULT_ROOT)), help="project-local tool root")
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("doctor", "check", "plan"):
        p = sub.add_parser(name)
        p.add_argument("--profile", action="append", choices=list(PROFILES) + list(PROFILE_ALIASES))
        p.add_argument("--json", action="store_true")

    p = sub.add_parser("install")
    p.add_argument("--profile", action="append", choices=list(PROFILES) + list(PROFILE_ALIASES))
    p.add_argument("--yes", action="store_true")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("update")
    p.add_argument("--profile", action="append", choices=list(PROFILES) + list(PROFILE_ALIASES))
    p.add_argument("--yes", action="store_true")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("uninstall")
    p.add_argument("--tool", required=True, choices=["ngspice", "slicer", "openems", "freerouting"])
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("skills")
    p.add_argument("action", choices=["check", "install", "update", "uninstall"])
    p.add_argument("--client", default="opencode", choices=["opencode", "claude", "agents", "codex", "cursor", "project"])
    p.add_argument("--project", action="store_true")
    p.add_argument("--dest", help="explicit skills directory (overrides --client)")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    root = Path(args.root).expanduser().resolve()

    if args.command in ("doctor", "check", "plan"):
        profiles = args.profile or ["review", "electronics", "mechanical", "print", "circuit", "em", "structural"]
        report = doctor(root, profiles)
        if args.command == "plan":
            payload = {"schema": SCHEMA, "root": str(root), "actions": report["actions"], "profiles": report["profiles"]}
            if args.json:
                print(json.dumps(payload, indent=2))
            else:
                print(f"{len(report['actions'])} action(s)")
                for action in report["actions"]:
                    print(f"  {action['action']} {action['tool']} ({action['reason']})")
            return 0
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            _print_human(report)
        return 0 if all(state.get("ready") for state in report["profiles"].values()) else 1

    if args.command in ("install", "update"):
        profiles = args.profile or ["review", "electronics", "mechanical", "print", "circuit", "em", "structural"]
        try:
            results = install(profiles, root, yes=args.yes, offline=args.offline)
        except (RuntimeError, SystemExit) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps({"schema": SCHEMA, "results": results}, indent=2))
        else:
            for result in results:
                print(f"  {result.get('status'):<18} {result.get('tool', ''):<15} {result.get('detail', result.get('path', ''))}")
        return 0 if all(r.get("status") not in ("unsupported",) for r in results) else 1

    if args.command == "uninstall":
        result = uninstall(args.tool, root, force=args.force)
        print(json.dumps(result, indent=2) if args.json else f"{result['status']}: {result.get('path', result.get('detail', ''))}")
        return 0 if result["status"] in ("removed", "absent") else 1

    if args.command == "skills":
        destination = client_destination(args.client, project=args.project, explicit=args.dest)
        if args.action == "check":
            result = skills_check(destination)
        elif args.action in ("install", "update"):
            result = skills_install(destination, force=args.force)
        else:
            result = skills_uninstall(destination, force=args.force)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"{result.get('status', 'checked')}: {destination}")
            for key in ("skill_count", "revision", "missing", "modified", "conflicts", "removed", "detail"):
                if key in result:
                    print(f"  {key}: {result[key]}")
        return 0 if result.get("status") not in ("conflict", "refused", "partial") and not result.get("conflicts") else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
