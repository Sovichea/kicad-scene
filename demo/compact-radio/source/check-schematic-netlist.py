"""Compare KiCad's exported XML netlist with compact-radio electrical intent."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree


MCU_FUNCTIONS = {
    "1": "PC00/SPI_MOSI",
    "2": "PC01/SPI_MISO",
    "3": "PC02/SPI_SCLK",
    "4": "PC03/SPI_CS#",
    "30": "PA01/SWCLK",
    "31": "PA02/SWDIO",
    "32": "PA03/SWO",
    "55": "PD01/LFXTAL_I",
    "56": "PD00/LFXTAL_O",
}


def compare(project):
    intent_path = Path(__file__).with_name("design-intent.json")
    parts = json.loads(intent_path.read_text(encoding="utf-8"))["parts"]
    root = ElementTree.parse(project / "native-netlist.xml").getroot()
    components = {item.get("ref"): item for item in root.findall("./components/comp")}
    library_pins = {
        (item.get("lib"), item.get("part")): {
            pin.get("num"): pin.get("name") for pin in item.findall("./pins/pin")
        }
        for item in root.findall("./libparts/libpart")
    }
    errors = []
    expected_nets = defaultdict(set)
    expected_nc = set()
    expected_refs = {part["ref"] for part in parts}
    expected_dnp = {part["ref"] for part in parts if part.get("dnp")}
    actual_dnp = {
        ref for ref, item in components.items() if item.find("./property[@name='dnp']") is not None
    }
    if set(components) != expected_refs:
        errors.append(f"Component differences: {sorted(set(components) ^ expected_refs)}")
    if actual_dnp != expected_dnp:
        errors.append(f"DNP differences: {sorted(actual_dnp ^ expected_dnp)}")
    for part in parts:
        ref = part["ref"]
        for pin, name in part["pins"].items():
            if name is None:
                expected_nc.add((ref, pin))
            else:
                expected_nets[name].add((ref, pin))
        component = components.get(ref)
        if component is None:
            continue
        lib, symbol = part["symbol"].split(":")
        if ref == "U2":
            lib, symbol = "Compact", "MX25R3235FM1xx0_CompactRadio"
        source = component.find("./libsource")
        key = (source.get("lib"), source.get("part"))
        if key != (lib, symbol):
            errors.append(f"{ref}: unexpected symbol {key}")
        pins = library_pins.get(key, {})
        if set(pins) != set(part["pins"]):
            errors.append(f"{ref}: physical pin inventory differs")
        if ref == "U1" and any(pins.get(pin) != name for pin, name in MCU_FUNCTIONS.items()):
            errors.append("U1: assigned peripheral names differ")
        if component.findtext("./footprint") != part["footprint"]:
            errors.append(f"{ref}: footprint differs")
        if component.findtext("./fields/field[@name='MPN']") != part["mpn"]:
            errors.append(f"{ref}: MPN differs")

    actual_nets = {}
    actual_nc = set()
    for net in root.findall("./nets/net"):
        name = net.get("name")
        pins = [(node.get("ref"), node.get("pin")) for node in net.findall("./node")]
        if not pins or len(set(pins)) != len(pins):
            errors.append(f"{name}: empty net or duplicate pin")
        if name.startswith("unconnected-"):
            if len(pins) != 1 or net.find("./node").get("pintype", "").split("+")[-1] != "no_connect":
                errors.append(f"{name}: missing explicit no-connect or not a singleton")
            actual_nc.update(pins)
        else:
            if name in actual_nets:
                errors.append(f"{name}: duplicate name")
            actual_nets[name] = frozenset(pins)
    if expected_nc != actual_nc:
        errors.append(f"No-connect differences: {sorted(actual_nc ^ expected_nc)}")
    expected_partitions = Counter(frozenset(pins) for pins in expected_nets.values())
    actual_partitions = Counter(actual_nets.values())
    if expected_partitions != actual_partitions:
        errors.append("Native pin partitions differ from design intent")
    shared_nets = {
        "VMCU": "+3V3",
        "USB_5V": "+5V",
        "GND": "GND",
        "RESET": "/Clock oscillators and reset/RESET",
    }
    for intent_name, native_name in shared_nets.items():
        if actual_nets.get(native_name) != expected_nets[intent_name]:
            errors.append(f"{native_name}: shared or hierarchical net differs")

    return {
        "status": "fail" if errors else "pass",
        "native_tool": root.findtext("./design/tool"),
        "intent_sha256": hashlib.sha256(intent_path.read_bytes()).hexdigest(),
        "components": len(components),
        "physical_pins": sum(len(pins) for pins in actual_nets.values()) + len(actual_nc),
        "connected_pins": sum(len(pins) for pins in actual_nets.values()),
        "partitions": len(actual_nets),
        "intentional_no_connects": len(actual_nc),
        "dnp": sorted(actual_dnp),
        "errors": errors,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="directory with native-netlist.xml")
    args = parser.parse_args()
    report = compare(args.project)
    data = json.dumps(report, indent=2) + "\n"
    (args.project / "native-netlist-parity.json").write_text(data, encoding="utf-8")
    print(data, end="")
    raise SystemExit(report["status"] != "pass")
