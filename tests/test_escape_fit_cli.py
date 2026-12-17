import json
import sys
from types import ModuleType

import pytest

from kicad_scene.cli import build_parser


@pytest.mark.parametrize("status,expected", [("local-fit", 0), ("tight-fit", 1), ("does-not-fit", 1), ("unsupported", 2)])
def test_escape_fit_cli_status(tmp_path, monkeypatch, capsys, status, expected):
    module = ModuleType("kicad_scene.routing.escape_fit")
    module.diagnose = lambda path, spec: {
        "status": status, "scope": "local-pad-field-only", "ref": spec["ref"],
        "board": path.name,
    }
    monkeypatch.setitem(sys.modules, module.__name__, module)
    spec = tmp_path / "check.json"
    spec.write_text('{"schema":"pcb-escape-fit/1","ref":"U2"}')
    args = build_parser().parse_args(["escape-fit", "board.kicad_pcb", "--spec", str(spec)])
    assert args.func(args) == expected
    assert json.loads(capsys.readouterr().out)["ref"] == "U2"


def test_escape_fit_never_overwrites_report_or_input(tmp_path, monkeypatch, capsys):
    module = ModuleType("kicad_scene.routing.escape_fit")
    module.diagnose = lambda path, spec: {"status": "local-fit"}
    monkeypatch.setitem(sys.modules, module.__name__, module)
    path = tmp_path / "board.kicad_pcb"
    path.write_text("unchanged PCB")
    spec = tmp_path / "check.json"
    spec.write_text("{}")
    args = build_parser().parse_args([
        "escape-fit", str(path), "--spec", str(spec), "--output", str(path),
    ])
    assert args.func(args) == 2
    assert path.read_text() == "unchanged PCB"
    assert "escape-fit:" in capsys.readouterr().err


def test_escape_fit_report_file_and_malformed_spec(tmp_path, monkeypatch, capsys):
    module = ModuleType("kicad_scene.routing.escape_fit")
    module.diagnose = lambda path, spec: {"status": "local-fit", "read_only": True}
    monkeypatch.setitem(sys.modules, module.__name__, module)
    spec = tmp_path / "check.json"
    out = tmp_path / "fit.json"
    spec.write_text("{}")
    args = build_parser().parse_args([
        "escape-fit", "board.kicad_pcb", "--spec", str(spec), "--output", str(out),
    ])
    assert args.func(args) == 0
    assert json.loads(out.read_text())["read_only"]
    spec.write_text("[")
    args.output = str(tmp_path / "invalid.json")
    assert args.func(args) == 2
    assert not (tmp_path / "invalid.json").exists()
    assert "escape-fit:" in capsys.readouterr().err
