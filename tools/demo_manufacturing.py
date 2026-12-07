"""Compatibility import for native manufacturing exports."""
import sys
from kicad_scene import native_artifacts as _engine
sys.modules[__name__] = _engine
