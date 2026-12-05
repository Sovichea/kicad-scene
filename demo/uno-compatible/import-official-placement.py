#!/usr/bin/env python3
"""Import the Arduino UNO Rev3e reference placement without reusing its routing.

Input is UNO-TH_Rev3e.brd from Arduino's official A000066 CAD download:
https://docs.arduino.cc/hardware/uno-rev3/
Original hardware is CC BY-SA 4.0. Retain the source archive and license.
The resulting board is a mechanical reference only, not a parity-verified demo.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

REFERENCE_SHA256 = "599de43d9f8a0e1474564f75c732b474fee696529cf7f0cb38ab2511b51261f3"


def spans(text):
    depth = 0
    start = None
    quoted = escaped = False
    for i, ch in enumerate(text):
        if quoted:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                quoted = False
        elif ch == '"':
            quoted = True
        elif ch == "(":
            if depth == 1:
                start = i
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 1 and start is not None:
                yield start, i + 1, text[start:i + 1].split(None, 1)[0][1:]
                start = None
    if depth or quoted:
        raise ValueError("unbalanced KiCad board")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--kicad-cli", default="kicad-cli")
    args = parser.parse_args()
    if hashlib.sha256(args.reference.read_bytes()).hexdigest() != REFERENCE_SHA256:
        raise SystemExit("unexpected official reference hash")
    if args.output.exists():
        raise SystemExit("refusing to overwrite the placement baseline")
    with tempfile.TemporaryDirectory() as directory:
        imported = Path(directory) / "official.kicad_pcb"
        subprocess.run([args.kicad_cli, "pcb", "import", "--format", "eagle",
                        "-o", str(imported), str(args.reference)], check=True)
        text = imported.read_text()
    remove = {"segment", "via", "zone", "arc", "group", "teardrop"}
    counts = {}
    pieces = []
    last = 0
    for a, b, tag in spans(text):
        if tag in remove:
            pieces.append(text[last:a])
            last = b
            counts[tag] = counts.get(tag, 0) + 1
    pieces.append(text[last:])
    result = "".join(pieces)
    old = '(0 "F.Cu" signal)\n\t\t(2 "B.Cu" signal)'
    if old not in result:
        raise SystemExit("unexpected imported layer table")
    result = result.replace(old, '(0 "F.Cu" signal)\n\t\t(4 "In1.Cu" signal)\n\t\t(6 "In2.Cu" signal)\n\t\t(2 "B.Cu" signal)', 1)
    # EAGLE non-electrical graphics with no KiCad layer mapping.
    result = result.replace('(layer "UNDEFINED")', '(layer "Dwgs.User")')
    assert not any(tag in remove for _, _, tag in spans(result))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(result)
    print(json.dumps({"status": "placement-reference-only", "removed": counts,
                      "reference_sha256": REFERENCE_SHA256,
                      "output_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
                      "native_parity": "pending", "manufacturing_release": False}, indent=2))


if __name__ == "__main__":
    main()
