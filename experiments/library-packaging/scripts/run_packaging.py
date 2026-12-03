#!/usr/bin/env python3
"""Build and verify a compressed catalog package with timing and peak RSS."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

try:
    import psutil
except ImportError:
    psutil = None


def run_measured(command: list[str], log_path: Path, cwd: Path) -> dict:
    start = time.perf_counter()
    peak = 0
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8", newline="\n") as log:
        process = subprocess.Popen(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, text=True)
        while process.poll() is None:
            if psutil is not None:
                try:
                    root = psutil.Process(process.pid)
                    rss = root.memory_info().rss
                    for child in root.children(recursive=True):
                        rss += child.memory_info().rss
                    peak = max(peak, rss)
                except psutil.Error:
                    pass
            time.sleep(0.1)
    return {"command": command, "exit_code": process.returncode, "elapsed_seconds": round(time.perf_counter() - start, 3), "peak_rss_bytes": peak or None, "log": str(log_path)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--quality", type=int, default=6)
    parser.add_argument("--lgwin", type=int, default=22)
    parser.add_argument("--shard-bytes", type=int, default=0)
    parser.add_argument("--shard-min-bytes", type=int, default=0)
    args = parser.parse_args()
    output = Path(args.output)
    report_path = Path(args.report)
    repo = Path.cwd()
    if output.exists():
        raise SystemExit("output already exists")
    build = run_measured([
        sys.executable, "-m", "kicad_scene", "library", "package", args.catalog,
        "--output", str(output), "--quality", str(args.quality), "--lgwin", str(args.lgwin),
        "--shard-bytes", str(args.shard_bytes), "--shard-min-bytes", str(args.shard_min_bytes), "--source-revision", "source-v1",
    ], report_path.with_suffix(".build.log"), repo)
    verify = run_measured([
        sys.executable, "-m", "kicad_scene", "library", "package-verify", str(output), "--original", args.catalog,
    ], report_path.with_suffix(".verify.log"), repo)
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    files = [path for path in output.rglob("*") if path.is_file()]
    payload = {
        "schema": "library-package-run/1",
        "catalog": str(Path(args.catalog).resolve()),
        "package": str(output.resolve()),
        "quality": args.quality,
        "lgwin": args.lgwin,
        "shard_bytes": args.shard_bytes,
        "shard_min_bytes": args.shard_min_bytes,
        "build": build,
        "verify": verify,
        "package_id": manifest.get("package_id"),
        "catalog_id": manifest.get("catalog_id"),
        "counts": manifest.get("counts"),
        "distribution_bytes": sum(path.stat().st_size for path in files),
        "files": len(files),
        "search": manifest.get("search"),
        "indexes": manifest.get("indexes"),
        "libraries": {
            "symbols": len(manifest.get("libraries", {}).get("symbols", [])),
            "footprints": len(manifest.get("libraries", {}).get("footprints", [])),
        },
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({key: payload[key] for key in ("package_id", "counts", "distribution_bytes", "files", "build", "verify")}, indent=2))
    return 0 if build["exit_code"] == 0 and verify["exit_code"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
