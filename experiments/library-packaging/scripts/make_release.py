#!/usr/bin/env python3
"""Build a deterministic release ZIP from a staged static catalog site."""
from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

STAMP = (2026, 12, 3, 0, 0, 0)


def build(site: Path, output: Path, name: str) -> dict:
    site = site.resolve()
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    target = output / name
    files = sorted(
        path for path in site.rglob("*")
        if path.is_file() and ".github" not in path.relative_to(site).parts
    )
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            relative = path.relative_to(site).as_posix()
            info = zipfile.ZipInfo(relative, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes(), compresslevel=9)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (output / "SHA256SUMS").write_text(f"{digest}  {name}\n", encoding="utf-8", newline="\n")
    return {
        "schema": "library-release-archive/1",
        "archive": str(target),
        "name": name,
        "files": len(files),
        "compressed_bytes": target.stat().st_size,
        "sha256": digest,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--name", default="kicad-scene-library-v1.0.0-kicad-10.0.8.zip")
    args = parser.parse_args()
    print(json.dumps(build(args.site, args.output, args.name), indent=1))


if __name__ == "__main__":
    main()
