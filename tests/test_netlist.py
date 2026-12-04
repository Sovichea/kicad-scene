"""Standalone schematic netlist regressions."""
import json

from kicad_scene import netlist
from kicad_scene.cli import main
from test_erc_connectivity import PASS, label, lib, make, symbol


def test_netlist_has_components_nets_and_deterministic_ids(tmp_path):
    body = symbol("P", "R1", 0) + label("SIG", 0, 0, uid="a")
    body += symbol("P", "R2", 10) + label("SIG", 10, 0, uid="b")
    path = make(tmp_path, body, [lib("P", [PASS])])
    first = netlist.build(path)
    second = netlist.build(path)
    assert first == second
    assert first["schema"] == "kicad-scene-netlist/1"
    assert [component["reference"] for component in first["components"]] == ["R1", "R2"]
    assert len(first["nets"]) == 1
    net = first["nets"][0]
    assert net["name"] == "SIG"
    assert [(pin["reference"], pin["pin"]) for pin in net["pins"]] == [("R1", "1"), ("R2", "1")]
    assert net["physical_pins"] == 2


def test_netlist_tracks_no_connect_and_board_exclusion(tmp_path):
    body = symbol("P", "R1", 0)
    body += symbol("P", "R2", 10) + label("A", 10, 0, uid="a")
    path = make(tmp_path, body, [lib("P", [PASS])])
    text = path.read_text(encoding="utf-8").replace(
        '(symbol (lib_id "P") (at 0 0 0) (unit 1)',
        '(symbol (lib_id "P") (at 0 0 0) (unit 1) (dnp yes) (on_board no)',
    ).replace(
        '(symbol (lib_id "P") (at 10 0 0) (unit 1)',
        '(symbol (lib_id "P") (at 10 0 0) (unit 1) (dnp no) (on_board yes)',
    )
    path.write_text(text, encoding="utf-8")
    result = netlist.build(path)
    first = next(component for component in result["components"] if component["reference"] == "R1")
    assert first["dnp"] is True
    assert first["on_board"] is False
    assert result["nets"][0]["physical_pins"] == 1


def test_netlist_cli_json_and_text(tmp_path, capsys):
    path = make(tmp_path, symbol("P", "R1", 0) + label("A", 0, 0, uid="a"), [lib("P", [PASS])])
    assert main(["netlist", str(path)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["components"][0]["reference"] == "R1"
    assert main(["netlist", str(path), "--format", "text"]) == 0
    assert "netlist main:" in capsys.readouterr().out
