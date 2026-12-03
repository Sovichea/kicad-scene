"""Optional independent KiCad acceptance of the authored schematic fixtures.

No KiCad installation is required for structural CI. This command fails closed
when native loading, ERC, or exported net partition comparison is unavailable.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


def partitions(netlist):
    return {tuple(sorted(pins)) for pins in netlist.values() if pins}


def compare_xml(xml_path, intent):
    expected = partitions(intent["netlist"])
    nc = set(intent["no_connects"])
    known = {pin for group in expected for pin in group}
    if known & nc:
        raise ValueError("pin is both connected and intentionally open")
    actual = set()
    seen = set()
    for net in ET.parse(xml_path).getroot().findall("./nets/net"):
        pins = {f"{node.attrib['ref']}.{node.attrib['pin']}"
                for node in net.findall("node")}
        if not pins:
            continue
        if pins & seen:
            raise ValueError("pin exported in multiple nets")
        seen.update(pins)
        if pins & nc:
            if len(pins) != 1:
                raise ValueError(f"intentional NC is connected: {sorted(pins)}")
            # Native export may include or omit intentional open singleton nets.
            continue
        if pins - known:
            raise ValueError(f"unexpected native net terminal(s): {sorted(pins - known)}")
        actual.add(tuple(sorted(pins)))
    return {
        "status": "pass" if actual == expected else "mismatch",
        "expected_partitions": len(expected),
        "actual_partitions": len(actual),
        "missing": sorted(expected - actual),
        "extra": sorted(actual - expected),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schematic", required=True, type=Path)
    parser.add_argument("--intent", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    output = args.output.resolve()
    report = {"status": "not_run", "native_erc": "not_run", "native_netlist": "not_run"}
    def run(name, command, check=False):
        result = subprocess.run([cli, *command], text=True, capture_output=True,
                                timeout=args.timeout, check=False)
        (output / (name + ".log")).write_text(result.stdout + "\n" + result.stderr, encoding="utf-8")
        if check and result.returncode:
            raise RuntimeError(f"{name} failed: {result.returncode}")
        return result
    try:
        cli = shutil.which(args.kicad_cli)
        if cli is None:
            report["status"] = "unavailable"
            raise RuntimeError("kicad-cli not found")
        version = run("version", ["version"], check=True)
        report["kicad_version"] = version.stdout.strip()
        intent = json.loads(args.intent.read_text(encoding="utf-8"))
        source = args.schematic.resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix="schematic-acceptance-") as work:
            # Native tools work against a copy, never the original project.
            copied = Path(work) / "project"
            shutil.copytree(source.parent, copied)
            schematic = str(copied / source.name)
            erc_help = run("erc-help", ["sch", "erc", "--help"], check=True).stdout
            if "--exit-code-violations" not in erc_help or "--format" not in erc_help:
                raise RuntimeError("installed KiCad CLI does not expose required ERC options")
            erc = run("erc", ["sch", "erc", "--format", "json",
                              "--exit-code-violations", "-o", str(output / "erc.json"), schematic])
            report["native_erc"] = {"exit_code": erc.returncode, "status": "pass" if erc.returncode == 0 else "failed"}
            if not (output / "erc.json").is_file():
                raise RuntimeError("native ERC report missing")
            json.loads((output / "erc.json").read_text(encoding="utf-8"))
            run("export-help", ["sch", "export", "netlist", "--help"], check=True)
            run("netlist", ["sch", "export", "netlist", "--format", "kicadxml",
                            "-o", str(output / "native-netlist.xml"), schematic], check=True)
            report["native_netlist"] = compare_xml(output / "native-netlist.xml", intent)
            report["status"] = "pass" if erc.returncode == 0 and report["native_netlist"]["status"] == "pass" else "failed"
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired, ET.ParseError) as exc:
        if report["status"] != "unavailable":
            report["status"] = "failed"
        report["diagnostic"] = str(exc)
    (output / "acceptance.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
