"""Compatibility entry point for the authored sensor checkpoint replay."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] /
                       "demo/sensor-filter/source/replay-route.py"), run_name="__main__")
