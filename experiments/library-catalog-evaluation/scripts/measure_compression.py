#!/usr/bin/env python3
"""Measure gzip and Brotli size of a catalog directory as a tar stream."""

from __future__ import annotations

import argparse
import json
import tarfile
import time
import zlib
from pathlib import Path

try:
    import brotli
except ImportError:  # pragma: no cover
    brotli = None


class Sink:
    def __init__(self, compressor):
        self.compressor = compressor
        self.size = 0

    def write(self, data):
        if hasattr(self.compressor, "compress"):
            out = self.compressor.compress(data)
        else:
            out = self.compressor.process(data)
        self.size += len(out)
        return len(data)

    def finish(self):
        if hasattr(self.compressor, "flush"):
            out = self.compressor.flush()
        else:
            out = self.compressor.finish()
        self.size += len(out)
        return self.size


def compress_tree(root: Path, mode: str) -> dict:
    start = time.perf_counter()
    if mode == "gzip":
        sink = Sink(zlib.compressobj(level=6, wbits=31))
    else:
        if brotli is None:
            return {"status": "unavailable"}
        sink = Sink(brotli.Compressor(quality=5, lgwin=22))
    with tarfile.open(fileobj=sink, mode="w|") as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                archive.add(path, arcname=path.relative_to(root).as_posix())
    return {
        "status": "ok",
        "compressed_bytes": sink.finish(),
        "elapsed_seconds": round(time.perf_counter() - start, 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.catalog).resolve() / "api/v1"
    sources = sum(path.stat().st_size for path in root.rglob("*") if path.is_file())
    report = {
        "schema": "library-compression/1",
        "catalog": str(root.parent),
        "uncompressed_bytes": sources,
        "gzip": compress_tree(root, "gzip"),
    }
    if brotli is not None:
        report["brotli"] = compress_tree(root, "brotli")
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
