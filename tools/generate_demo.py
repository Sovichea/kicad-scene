#!/usr/bin/env python3
"""Compatibility entry point; use kicad-scene generate instead."""
import sys
from kicad_scene.cli import main


def generate(demo, argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    stage = args.pop(0) if args and args[0] in ("all", "project", "render", "pdn", "preview") else "all"
    return main(["generate", stage, str(demo), *args])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python tools/generate_demo.py demo/<name> [stage]")
    raise SystemExit(generate(sys.argv[1], sys.argv[2:]))
