"""Compatibility import for the installed native render engine."""
import sys
from kicad_scene import render as _engine
sys.modules[__name__] = _engine
