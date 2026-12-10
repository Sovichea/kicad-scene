"""Bundle the same public runtime used by editable installations in wheels."""
from pathlib import Path
import runpy
import shutil

from setuptools import setup
from setuptools.command.build_py import build_py

ROOT = Path(__file__).resolve().parent


class BuildPublicRuntime(build_py):
    def run(self):
        super().run()
        target = Path(self.build_lib) / "kicad_scene" / "runtime"
        if target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True)
        # Share the exact provisioning allowlist; no Python implementation,
        # .git history, installed external executables or developer experiments.
        copy_public = runpy.run_path(str(ROOT / "src/kicad_scene/workspace_context.py"))["_copy_public"]
        copy_public(ROOT, target)
        for name in ("tools/em_toolchain.py", "tools/em_toolchain.lock.json",
                     "src/kicad_scene/toolchain_paths.py"):
            destination = target / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, destination)


setup(cmdclass={"build_py": BuildPublicRuntime})
