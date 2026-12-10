"""Exercise a non-editable installation from a new directory, without network.

Run with the distribution's Python. Requires Git and Node 22. The external
executables used to test setup/launch plumbing are explicitly test doubles;
no simulation, Freerouting or native rendering success is inferred from them.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from kicad_scene import __version__
from kicad_scene.runtime import runtime_root


def main():
    runtime = runtime_root()
    import kicad_scene
    assert runtime == Path(kicad_scene.__file__).resolve().parent / "runtime", runtime
    assert not (runtime / ".git").exists()
    assert shutil.which("git") and shutil.which("node"), "Git and Node are required"
    with tempfile.TemporaryDirectory(prefix="kicad-scene-installed-") as tmp:
        work = Path(tmp)
        env = {k: v for k, v in os.environ.items() if k not in {
            "PYTHONPATH", "KICAD_SCENE_REPO", "KICAD_SCENE_LIBRARY_CATALOG",
            "KICAD_SCENE_REFERENCE_CATALOG", "KICAD_SCENE_CATALOG_CACHE",
            "KICAD_SCENE_TOOLCHAIN_ROOT", "KICAD_SCENE_MEMORY_HOME", "NGSPICE",
            "KICAD_SCENE_FREEROUTING", "OPENVIKING_AUTO_CAPTURE", "OPENVIKING_AUTO_RECALL",
        }}
        env.update(KICAD_SCENE_TOOLCHAIN_ROOT=str(work / "toolchain"),
                   KICAD_SCENE_MEMORY_HOME=str(work / "memory"))

        def run(*args, cwd=work, command=None):
            cmd = list(command or [sys.executable, "-m", "kicad_scene"]) + list(map(str, args))
            result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
            if result.returncode:
                raise RuntimeError(f"{cmd}: {result.returncode}\n{result.stdout}\n{result.stderr}")
            return result.stdout

        assert run("--version").strip() == f"kicad-scene {__version__}"
        assert "discoverable" == json.loads(run("capabilities", "--format", "json"))["authoring"]["status"]
        # Exercise packaged toolchain installer with explicitly simulated existing tools.
        if os.name != "nt":
            bin_dir = work / "bin"
            bin_dir.mkdir()
            for name, body in {"ngspice": "printf 'ngspice-47\\n'", "freerouting": "exit 0",
                               "opencode": 'test -f .kicad-scene/context.json && test "$OPENVIKING_AUTO_CAPTURE" = false && printf launched > outputs/launch-test'}.items():
                file = bin_dir / name
                file.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
                file.chmod(0o755)
            env.update(PATH=str(bin_dir) + os.pathsep + env.get("PATH", ""),
                       NGSPICE=str(bin_dir / "ngspice"), KICAD_SCENE_FREEROUTING=str(bin_dir / "freerouting"))
            assert "Selected tools ready" in run("setup", "--yes", "--offline")
        run("new", "board")
        project = work / "board"
        meta = project / ".kicad-scene.json"
        config = json.loads(meta.read_text())
        assert "repo" not in config
        assert run("symbolic-ref", "--short", "HEAD", cwd=project, command=["git"]).strip() == "main"
        assert "G0" in run("workflow", "instructions", cwd=project)
        run("workflow", "checkpoint", "--summary", "smoke test", "--next", "resume research", cwd=project)
        run("memory", "add", "--kind", "correction", "--stage", "M3", "--authority", "user",
            "--text", "Place U.FL at top edge", "--reason", "Cable clearance", "--source",
            "Place U.FL at top edge", "--entity", "U.FL", cwd=project)
        assert "Place U.FL at top edge" in run("memory", "decisions", cwd=project)
        assert "resume research" in run("workflow", "instructions", cwd=project)
        # Refresh a legacy workspace even when its recorded source no longer exists.
        config["repo"] = str(work / "missing-checkout")
        meta.write_text(json.dumps(config), encoding="utf-8")
        run("context", "--refresh", cwd=project)
        assert "repo" not in json.loads(meta.read_text())
        assert "Place U.FL at top edge" in run("memory", "decisions", cwd=project)
        if os.name != "nt":
            run("start", "--agent", "opencode", cwd=project)
            assert (project / "outputs/launch-test").read_text() == "launched"
        # Compile the bundled, small native catalog offline and run actual authoring.
        inputs = runtime / "demo/uno-compatible/source/input"
        catalog = work / "catalog"
        run("library", "build", "--symbols", inputs / "symbols", "--footprints", inputs / "footprints",
            "--output", catalog, "--source-version", "installed-smoke")
        run("library", "verify", catalog)
        env["KICAD_SCENE_LIBRARY_CATALOG"] = str(catalog / "api/v1")
        # Exercise lookup outside a workspace as well as inside its provisioned kit.
        for cwd in (work, project):
            symbol = json.loads(run("catalog", "library", "symbol", "Device:R", cwd=cwd))["result"]
            assert {p["number"] for p in symbol["pins"]} == {"1", "2"}
        output = project / "outputs/hierarchy"
        run(project / ".kicad-scene/examples/schematic-composition/multi-sheet.mjs", output,
            cwd=project, command=["node"])
        native = output / "multi-sheet.kicad_pro"
        assert native.is_file()
        run("erc", native, "--strict", cwd=project)
        assert not json.loads(run("lint", native, "--strict", "--format", "json", cwd=project))
        assert (project / '.kicad-scene/docs/SCHEMATIC-REFERENCES.md').is_file()
        run('schematic-audit', native, '--references', output/'schematic-references.json', '-o', output/'schematic-audit.json', cwd=project)
        assert json.loads((output/'schematic-audit.json').read_text())['status']=='pass'
        run('schematic-reference', native, '--sheet', 'input.kicad_sch', '--ref', 'R1', '-o', output/'native-reference.json', cwd=project)
        # Viewer needs a PCB; the hierarchy fixture is schematic-only. Use the
        # packaged complete native OBD2 demo, without changing bundled assets.
        demo = runtime / "demo/custom-obd2-dongle/source/custom-obd2-dongle.kicad_pro"
        html = output / "native-demo.review.html"
        run("viewer", demo, "--export", "--no-open", "--output", html, cwd=project)
        assert html.is_file() and html.stat().st_size > 10000, "review HTML missing"
        print(f"kicad-scene {__version__}: standalone installed smoke passed (setup/agent doubles; real catalog, hierarchy, ERC, lint, schematic audit and review)")


if __name__ == "__main__":
    main()
