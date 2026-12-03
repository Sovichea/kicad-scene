"""Standalone ERC regressions, with deliberately broken electrical fixtures."""
import json

from kicad_scene import erc
from kicad_scene.cli import main


def lib(typ):
    return f'(symbol "{typ}" (symbol "{typ}_1_1" (pin {typ} line (at 0 0 0) (length 0) (name "P") (number "1"))))'


def sym(ref, typ, x, y=0):
    return f'(symbol (lib_id "{typ}") (at {x} {y} 0) (unit 1) (uuid "{ref}") (property "Reference" "{ref}") (pin "1" (uuid "{ref}-pin")))'


def wire(x1, y1, x2, y2):
    return f'(wire (pts (xy {x1} {y1}) (xy {x2} {y2})))'


def label(name, x, y=0, kind="label"):
    return f'({kind} "{name}" (at {x} {y} 0))'


def make(tmp_path, body, name="main", uuid="root"):
    path = tmp_path / f"{name}.kicad_sch"
    path.write_text(f'(kicad_sch (uuid "{uuid}") (lib_symbols '
                    + "".join(lib(t) for t in ("input", "output", "passive", "power_in", "power_out", "no_connect"))
                    + ")" + body + ")", encoding="utf-8")
    return path


def rules(report):
    return {f["rule"] for f in report["findings"]}


def test_remote_labels_and_power(tmp_path):
    path = make(tmp_path, sym("U1", "output", 0) + sym("U2", "input", 10)
                + label("S", 0) + label("S", 10)
                + sym("U3", "power_in", 20) + sym("U4", "power_out", 30)
                + label("V", 20) + label("V", 30))
    result = erc.check(path)
    assert result["status"] == "clean"
    assert len(result["nets"]) == 2


def test_defects_and_cli(tmp_path, capsys):
    path = make(tmp_path, sym("U1", "output", 0) + sym("U2", "output", 10)
                + wire(0, 0, 10, 0) + sym("U3", "power_in", 20)
                + sym("U4", "input", 30) + '(no_connect (at 30 0))')
    result = erc.check(path)
    assert rules(result) == {"ERC-OUTPUT-CONFLICT", "ERC-PIN-UNCONNECTED", "ERC-POWER-UNDRIVEN"}
    assert result == erc.check(path)
    assert main(["erc", str(path), "--format", "json", "--strict"]) == 1
    assert json.loads(capsys.readouterr().out) == json.loads(json.dumps(result))


def test_crossing_requires_anchor(tmp_path):
    body = (sym("A1", "passive", 0, 5) + sym("A2", "passive", 10, 5)
            + sym("B1", "passive", 5, 0) + sym("B2", "passive", 5, 10)
            + wire(0, 5, 10, 5) + wire(5, 0, 5, 10))
    assert len(erc.check(make(tmp_path, body))["nets"]) == 2
    assert len(erc.check(make(tmp_path, body + '(junction (at 5 5))'))["nets"]) == 1


def test_no_connect_and_incomplete(tmp_path):
    path = make(tmp_path, sym("U1", "passive", 0) + sym("U2", "no_connect", 10)
                + wire(0, 0, 10, 0) + '(no_connect (at 0 0))'
                + '(bus (pts (xy 20 0) (xy 30 0)))')
    result = erc.check(path)
    assert rules(result) == {"ERC-NC-CONNECTED", "ERC-NC-PIN"}
    assert result["status"] == "incomplete"
    assert erc.exit_code(result, strict=True) == 3


def test_repeated_sheet_instances(tmp_path):
    child = (sym("U1", "passive", 0) + label("X", 0, kind="hierarchical_label"))
    child = child.replace('(pin "1" (uuid "U1-pin")))',
                          '(pin "1" (uuid "U1-pin")) (instances (project "main" '
                          '(path "/root/s1" (reference "U1") (unit 1)) '
                          '(path "/root/s2" (reference "U2") (unit 1)))))')
    make(tmp_path, child, name="child", uuid="child")
    body = sym("J1", "passive", 0) + sym("J2", "passive", 10)
    for uid, x in (("s1", 0), ("s2", 10)):
        body += f'(sheet (uuid "{uid}") (property "Sheetfile" "child.kicad_sch") (pin "X" input (at {x} 0 0)))'
    result = erc.check(make(tmp_path, body))
    assert result["status"] == "clean"
    assert result["sheets"] == 3
    assert {frozenset(p["reference"] for p in n["pins"]) for n in result["nets"]} == {
        frozenset(("J1", "U1")), frozenset(("J2", "U2"))}


def test_missing_sheet_and_unresolved_symbol(tmp_path):
    path = make(tmp_path, sym("U1", "missing", 0)
                + '(sheet (uuid "missing") (property "Sheetfile" "absent.kicad_sch"))')
    result = erc.check(path)
    assert result["status"] == "incomplete"
    assert len(result["unsupported"]) == 2
