#!/usr/bin/env python3
"""Generate this KiCad Scene demo project and its artifacts."""
from pathlib import Path
import sys

DEMO = Path(__file__).resolve().parent
sys.path.insert(0, str(DEMO.parents[1] / "tools"))
from generate_demo import generate

if __name__ == "__main__":
    raise SystemExit(generate(DEMO))
