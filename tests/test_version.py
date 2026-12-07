"""Package, tool and compiler versions stay in sync for releases."""
import re
from pathlib import Path

from kicad_scene import __version__
from kicad_scene.library import COMPILER
from kicad_scene.version import TOOL_VERSION


def test_package_versions_match_pyproject():
    root = Path(__file__).resolve().parents[1]
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    assert match is not None
    assert match.group(1) == TOOL_VERSION == __version__ == COMPILER
