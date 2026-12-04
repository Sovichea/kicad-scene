"""Standalone ERC coverage for connectivity and configurable policy."""
import json

from kicad_scene import erc

PASS = "(pin passive line (at 0 0 0) (length 0) (name \"P\") (number \"1\"))"


def lib(name, pins, *, power=None, extra=""):
    power_tag = f" ({power})" if power else ""
    return (f'(symbol "{name}"{power_tag} (pin_names (offset 0)) '
            f'(in_bom yes) (on_board yes) {extra} '
            f'(property "Reference" "U" (at 0 0 0)) '
            f'(property "Value" "{name}" (at 0 0 0)) '
            f'(symbol "{name}_1_1" ' + " ".join(pins) + "))")


def pin(typ, number, x=0, y=0, name="P", hide=False, angle=0):
    hidden = " (hide yes)" if hide else ""
    return (f'(pin {typ} line (at {x} {y} {angle}) (length 0){hidden} '
            f'(name "{name}") (number "{number}"))')


def symbol(libid, ref, x=0, y=0, *, unit=1, pins=("1",), value=None, uid=None):
    uid = uid or ref
    pin_text = " ".join(f'(pin "{number}" (uuid "{uid}-{number}"))' for number in pins)
    return (f'(symbol (lib_id "{libid}") (at {x} {y} 0) (unit {unit}) '
            f'(in_bom yes) (on_board yes) (dnp no) (uuid "{uid}") '
            f'(property "Reference" "{ref}" (at {x} {y} 0)) '
            f'(property "Value" "{value or libid}" (at {x} {y} 0)) '
            f'{pin_text})')


def wire(x1, y1, x2, y2, uid):
    return f'(wire (pts (xy {x1} {y1}) (xy {x2} {y2})) (uuid "{uid}"))'


def bus(x1, y1, x2, y2, uid):
    return f'(bus (pts (xy {x1} {y1}) (xy {x2} {y2})) (uuid "{uid}"))'


def entry(x, y, dx, dy, uid):
    return f'(bus_entry (at {x} {y}) (size {dx} {dy}) (uuid "{uid}"))'


def label(name, x, y=0, kind="label", uid=None):
    return (f'({kind} "{name}" (at {x} {y} 0) (uuid "{uid or name}"))')


def nc(x, y, uid):
    return f'(no_connect (at {x} {y}) (uuid "{uid}"))'


def make(tmp_path, body, libs, *, name="main", project=None):
    path = tmp_path / f"{name}.kicad_sch"
    path.write_text(
        f'(kicad_sch (version 20260306) (uuid "{name}") (paper "A4") '
        f'(lib_symbols ' + " ".join(libs) + ") " + body + ")",
        encoding="utf-8",
    )
    if project is not None:
        (tmp_path / f"{name}.kicad_pro").write_text(json.dumps(project), encoding="utf-8")
    return path


def rules(report):
    return {finding["rule"] for finding in report["findings"]}


def net_pins(report):
    return {(net["name"], frozenset((p["reference"], p["number"]) for p in net["pins"]))
            for net in report["nets"]}


def test_bus_vector_members_and_entries(tmp_path):
    body = bus(0, 0, 0, 20, "b")
    body += label("D[0..3]", 0, 0, uid="bl")
    body += entry(0, 4, 4, 4, "e1") + wire(4, 8, 20, 8, "w1") + label("D0", 20, 8, uid="l0")
    body += entry(0, 12, 4, 4, "e2") + wire(4, 16, 20, 16, "w2") + label("D2", 20, 16, uid="l2")
    body += symbol("P", "R1", 20, 8) + symbol("P", "R2", 20, 16)
    report = erc.check(make(tmp_path, body, [lib("P", [PASS])]))
    assert report["status"] == "clean", report
    assert net_pins(report) == {
        ("D0", frozenset({("R1", "1")})),
        ("D2", frozenset({("R2", "1")})),
    }


def test_bus_group_and_prefixed_alias(tmp_path):
    body = bus(0, 0, 0, 20, "b")
    body += label("P{MYBUS}", 0, 0, uid="bl")
    body += entry(0, 4, 4, 4, "e1") + wire(4, 8, 20, 8, "w1") + label("P.AA", 20, 8, uid="l0")
    body += entry(0, 12, 4, 4, "e2") + wire(4, 16, 20, 16, "w2") + label("P.BB", 20, 16, uid="l2")
    body += symbol("P", "R1", 20, 8) + symbol("P", "R2", 20, 16)
    project = {"erc": {"pin_map": None}}
    report = erc.check(make(
        tmp_path, body, [lib("P", [PASS])], project=project,
    ).with_suffix(".kicad_sch"))
    # Add the alias definition by writing the file directly.
    path = tmp_path / "main.kicad_sch"
    text = path.read_text(encoding="utf-8").replace(
        "(lib_symbols", '(bus_alias "MYBUS" (members "AA" "BB")) (lib_symbols'
    )
    path.write_text(text, encoding="utf-8")
    report = erc.check(path)
    assert report["status"] == "clean", report
    assert {net["name"] for net in report["nets"]} == {"P.AA", "P.BB"}


def test_connected_bus_groups_merge_by_member_identity(tmp_path):
    body = bus(0, 0, 20, 0, "b")
    body += label("A{P Q}", 0, 0, uid="la") + label("B{P Q}", 20, 0, uid="lb")
    body += symbol("P", "R1", 0, 10) + label("A.P", 0, 10, uid="l1")
    body += symbol("P", "R2", 20, 10) + label("B.P", 20, 10, uid="l2")
    report = erc.check(make(tmp_path, body, [lib("P", [PASS])]))
    assert len(report["nets"]) == 1
    assert {pin["reference"] for pin in report["nets"][0]["pins"]} == {"R1", "R2"}


def test_connected_vectors_merge_by_index(tmp_path):
    body = bus(0, 0, 20, 0, "b")
    body += label("A[0..3]", 0, 0, uid="la") + label("B[0..3]", 20, 0, uid="lb")
    body += symbol("P", "R1", 0, 10) + label("A0", 0, 10, uid="l1")
    body += symbol("P", "R2", 20, 10) + label("B0", 20, 10, uid="l2")
    report = erc.check(make(tmp_path, body, [lib("P", [PASS])]))
    assert len(report["nets"]) == 1
    assert {pin["reference"] for pin in report["nets"][0]["pins"]} == {"R1", "R2"}


def test_child_bus_alias_is_available_to_parent_sheet_pin(tmp_path):
    child = ('(bus_alias "MYBUS" (members "AA" "BB")) '
             + symbol("P", "R1", 0) + label("P.AA", 0, 0, uid="l")
             + label("P{MYBUS}", 0, 0, kind="hierarchical_label", uid="h"))
    make(tmp_path, child, [lib("P", [PASS])], name="child")
    sheet = ('(sheet (at 0 20) (size 20 20) (uuid "s1") '
             '(property "Sheetname" "S1" (at 0 20 0)) '
             '(property "Sheetfile" "child.kicad_sch" (at 0 20 0)) '
             '(pin "P{MYBUS}" input (at 0 0 0) (uuid "s1-P")))')
    report = erc.check(make(tmp_path, sheet, [], name="main"))
    assert report["status"] == "violations"
    assert "ERC-MULTIPLE-NET-NAMES" in rules(report)
    assert [pin["reference"] for net in report["nets"] for pin in net["pins"]] == ["R1"]


def test_symbol_transform_rotation_and_mirror(tmp_path):
    lib_def = lib("T", [pin("passive", "1", x=-2.54), pin("passive", "2", x=2.54, angle=180)])
    body = (f'(symbol (lib_id "T") (at 10 10 270) (mirror x) (unit 1) '
            f'(uuid "U1") (property "Reference" "U1" (at 10 10 0)) '
            f'(pin "1" (uuid "U1-1")) (pin "2" (uuid "U1-2")))')
    body += label("A", 10, 12.54, uid="a") + label("B", 10, 7.46, uid="b")
    report = erc.check(make(tmp_path, body, [lib_def]))
    nets = {net["name"]: [(p["reference"], p["number"]) for p in net["pins"]]
            for net in report["nets"]}
    assert nets["A"] == [("U1", "1")]
    assert nets["B"] == [("U1", "2")]


def test_bus_member_conflict(tmp_path):
    body = bus(0, 0, 0, 20, "b") + label("D[0..3]", 0, 0, uid="bl")
    body += entry(0, 4, 4, 4, "e") + wire(4, 8, 20, 8, "w") + label("D9", 20, 8, uid="l")
    body += symbol("P", "R1", 20, 8)
    report = erc.check(make(tmp_path, body, [lib("P", [PASS])]))
    assert "ERC-NET-NOT-BUS-MEMBER" in rules(report)


def test_project_pin_map_and_ignore(tmp_path):
    body = symbol("O", "U1", 0) + symbol("O", "U2", 10) + wire(0, 0, 10, 0, "w")
    libs = [lib("O", [pin("output", "1")])]
    path = make(tmp_path, body, libs, project={"erc": {}})
    assert "ERC-OUTPUT-CONFLICT" in rules(erc.check(path))
    path = make(tmp_path, body, libs, project={
        "erc": {"rule_severities": {"pin_to_pin": "ignore"}}
    })
    assert "ERC-OUTPUT-CONFLICT" not in rules(erc.check(path))
    zero = [[0] * 12 for _ in range(12)]
    path = make(tmp_path, body, libs, project={"erc": {"pin_map": zero}})
    assert "ERC-OUTPUT-CONFLICT" not in rules(erc.check(path))


def test_global_and_local_power_scope(tmp_path):
    child = (symbol("GND", "#PWR1", 0) + symbol("LOCPWR", "#PWR2", 10)
             + symbol("P", "R1", 0) + symbol("P", "R2", 10))
    child_path = make(tmp_path, child, [
        lib("GND", [pin("power_in", "1")], power="power"),
        lib("LOCPWR", [pin("power_in", "1")], power="power local"),
        lib("P", [PASS]),
    ], name="child")
    sheet = ('(sheet (at 0 20) (size 20 20) (uuid "s1") '
             '(property "Sheetname" "S1" (at 0 20 0)) '
             '(property "Sheetfile" "child.kicad_sch" (at 0 20 0)))')
    root = (symbol("GND", "#PWR3", 0) + symbol("LOCPWR", "#PWR4", 10)
            + symbol("P", "R3", 0) + symbol("P", "R4", 10) + sheet)
    report = erc.check(make(tmp_path, root, [
        lib("GND", [pin("power_in", "1")], power="power"),
        lib("LOCPWR", [pin("power_in", "1")], power="power local"),
        lib("P", [PASS]),
    ], name="main"))
    gnd = next(net for net in report["nets"] if net["name"] == "GND")
    assert {p["reference"] for p in gnd["pins"] if not p["reference"].startswith("#")} == {"R1", "R3"}
    local = [net for net in report["nets"] if net["name"] == "LOCPWR"]
    assert len(local) == 2
    assert {frozenset(p["reference"] for p in net["pins"] if not p["reference"].startswith("#"))
            for net in local} == {frozenset({"R2"}), frozenset({"R4"})}


def test_stacked_pins_do_not_conflict(tmp_path):
    symbol_def = lib("S", [pin("output", "1", name="OUT"), pin("output", "2", name="OUT")])
    body = symbol("S", "U1", 0, pins=("1", "2"))
    report = erc.check(make(tmp_path, body, [symbol_def]))
    assert report["status"] == "clean", report


def test_duplicate_pin_jumpers(tmp_path):
    jumper = lib(
        "J", [pin("passive", "1", x=0), pin("passive", "1", x=10)],
        extra="(duplicate_pin_numbers_are_jumpers yes)",
    )
    body = (symbol("J", "U1", 0, pins=("1",))
            + wire(0, 0, -10, 0, "wa") + label("A", -10, 0, uid="la")
            + wire(10, 0, 20, 0, "wb") + label("B", 20, 0, uid="lb"))
    report = erc.check(make(tmp_path, body, [jumper]))
    assert not (rules(report) & {"ERC-DUPLICATE-PIN", "ERC-PIN-CONFLICT"})
    assert len(report["nets"]) == 1
    assert report["nets"][0]["name"] in ("A", "B")


def test_duplicate_pin_without_jumpers(tmp_path):
    jumper = lib("J", [pin("passive", "1", x=0), pin("passive", "1", x=10)])
    body = (symbol("J", "U1", 0, pins=("1",))
            + wire(0, 0, -10, 0, "wa") + label("A", -10, 0, uid="la")
            + wire(10, 0, 20, 0, "wb") + label("B", 20, 0, uid="lb"))
    report = erc.check(make(tmp_path, body, [jumper]))
    assert "ERC-DUPLICATE-PIN" in rules(report)


def test_multiunit_shared_pin_conflict(tmp_path):
    multi = ('(symbol "M" (pin_names (offset 0)) (in_bom yes) (on_board yes) '
             '(property "Reference" "U" (at 0 0 0)) '
             '(property "Value" "M" (at 0 0 0)) '
             '(symbol "M_1_1" (pin passive line (at 0 0 0) (length 0) '
             '(name "P") (number "1"))) '
             '(symbol "M_2_1" (pin passive line (at 0 0 0) (length 0) '
             '(name "P") (number "1"))))')
    body = (symbol("M", "U1", 0, unit=1) + label("A", 0, 0, uid="a")
            + symbol("M", "U1", 10, unit=2) + label("B", 10, 0, uid="b"))
    report = erc.check(make(tmp_path, body, [multi]))
    assert "ERC-DIFFERENT-UNIT-NET" in rules(report)


def test_no_connect_on_nc_type_pin(tmp_path):
    nc_lib = lib("N", [pin("no_connect", "1")])
    body = symbol("N", "U1") + nc(0, 0, "n")
    report = erc.check(make(tmp_path, body, [nc_lib]))
    assert report["status"] == "clean", report


def test_dangling_label_and_wire(tmp_path):
    body = wire(0, 0, 10, 0, "w") + label("A", 0, 0, uid="l")
    report = erc.check(make(tmp_path, body, []))
    assert "ERC-LABEL-DANGLING" in rules(report)
    assert "ERC-UNCONNECTED-WIRE-ENDPOINT" in rules(report)


def test_unresolved_variable(tmp_path):
    body = symbol("P", "R1") + label("${MISSING}", 0, 0, uid="l")
    report = erc.check(make(tmp_path, body, [lib("P", [PASS])]))
    assert "ERC-UNRESOLVED-VARIABLE" in rules(report)


def test_exclusion_suppresses_finding(tmp_path):
    body = symbol("P", "R1")
    project = {"erc": {"erc_exclusions": [
        f"pin_not_connected|0|0|R1-1|||/main|"
    ]}}
    report = erc.check(make(tmp_path, body, [lib("P", [PASS])], project=project))
    assert report["status"] == "clean"
    assert report["excluded"]
    assert not report["findings"]


def test_verify_integration_keeps_standalone_result_separate(tmp_path, capsys):
    from kicad_scene.cli import main
    path = make(tmp_path, symbol("P", "R1") + nc(0, 0, "n"), [lib("P", [PASS])])
    assert main(["verify", str(path), "--erc", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["standalone_erc"]["status"] == "clean"
    assert "native" not in payload
