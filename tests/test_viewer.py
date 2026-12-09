"""Project-local viewer launch, generation and discovery."""
import json
import shutil
from pathlib import Path
from unittest.mock import Mock

import pytest

from kicad_scene import cli, viewer

FIXTURE = Path(__file__).parent / "fixtures" / "native"


def native_project(tmp_path):
    for suffix in (".kicad_pro", ".kicad_pcb", ".kicad_sch"):
        shutil.copyfile(FIXTURE / ("minimal" + suffix), tmp_path / ("minimal" + suffix))
    return tmp_path / "minimal.kicad_pro"


def page(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("<!doctype html><title>Review</title>", encoding="utf-8")
    return path


def test_early_project_and_headless(tmp_path, monkeypatch, capsys):
    html = page(tmp_path / "review" / "index.html")
    browser = Mock(side_effect=AssertionError("headless must not open browser"))
    monkeypatch.setattr(viewer.webbrowser, "open", browser)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["viewer", "--no-open", "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["project"] is None
    assert report["viewer"] == str(html)
    assert report["uri"] == html.as_uri()
    assert report["browser_opened"] is None
    browser.assert_not_called()


def test_native_project_namespaced(tmp_path):
    a = tmp_path / "A.kicad_pro"
    b = tmp_path / "B.kicad_pro"
    a.touch()
    b.touch()
    page(tmp_path / "review" / "index.html")
    expected = page(tmp_path / "review" / "A" / "index.html")
    assert viewer.resolve_viewer(a)[2] == expected
    with pytest.raises(ValueError, match="multiple"):
        viewer.resolve_viewer(tmp_path)
    with pytest.raises(ValueError, match="no project review"):
        viewer.resolve_viewer(b)


def test_open_existing_viewer(tmp_path, monkeypatch, capsys):
    project = tmp_path / "project with spaces.kicad_pro"
    project.touch()
    html = page(project.with_suffix(".review.html"))
    browser = Mock(return_value=True)
    monkeypatch.setattr(viewer.webbrowser, "open", browser)
    assert cli.main(["viewer", str(project), "--format", "json"]) == 0
    browser.assert_called_once_with(html.as_uri(), new=2)
    assert json.loads(capsys.readouterr().out)["browser_opened"] is True


def test_browser_failure_returns_html(tmp_path, monkeypatch, capsys):
    html = page(tmp_path / "review" / "index.html")
    monkeypatch.setattr(viewer.webbrowser, "open", Mock(return_value=False))
    assert cli.main(["viewer", str(tmp_path), "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["browser_opened"] is False
    assert report["viewer"] == str(html)


def test_explicit_html(tmp_path):
    html = page(tmp_path / "custom.html")
    assert viewer.resolve_viewer(tmp_path, "custom.html")[2] == html
    with pytest.raises(ValueError, match="no project review"):
        viewer.resolve_viewer(tmp_path, "missing.html")


def test_missing_viewer_is_not_generated(tmp_path, capsys):
    assert cli.main(["viewer", str(tmp_path), "--no-open"]) == 2
    assert "export the review artifact first" in capsys.readouterr().err
    assert not (tmp_path / "review").exists()


def test_export_single_file_review(tmp_path):
    native_project(tmp_path)
    output = viewer.export_review(tmp_path)
    assert output == tmp_path / "minimal.review.html"
    text = output.read_text(encoding="utf-8")
    assert text.startswith("<!doctype html>")
    assert "KiCad Scene" in text
    assert 'data-section="specification"' in text
    assert 'data-section="components"' in text
    assert 'data-section="routing"' in text
    assert 'data-section="verification"' in text
    assert 'id="component-table"' in text
    assert 'data-schematic-zoom="in"' in text
    assert 'data-content="' in text
    assert '<rect x="5" y="5"' not in text
    assert "Drag to pan" in text
    assert 'src="http' not in text and 'href="http' not in text
    assert viewer.resolve_viewer(tmp_path)[2] == output.resolve()
    with pytest.raises(ValueError, match="already exists"):
        viewer.export_review(tmp_path)
    assert viewer.export_review(tmp_path, force=True) == output


def test_export_custom_output(tmp_path):
    native_project(tmp_path)
    output = viewer.export_review(tmp_path, output="custom.html")
    assert output == tmp_path / "custom.html"
    assert output.is_file()


def test_export_uses_review_overrides(tmp_path):
    native_project(tmp_path)
    (tmp_path / "review.json").write_text(json.dumps({
        "title": "Controller review",
        "specification": [{"requirement": "Controller", "design": "ATmega test"}],
    }), encoding="utf-8")
    text = viewer.export_review(tmp_path).read_text(encoding="utf-8")
    assert "Controller review" in text
    assert "ATmega test" in text


def test_cli_export_headless(tmp_path, monkeypatch, capsys):
    native_project(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["viewer", "--export", "--no-open", "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["browser_opened"] is None
    assert Path(report["generated"]).is_file()
    assert Path(report["viewer"]).name == "minimal.review.html"


def test_export_requires_native_project(tmp_path):
    with pytest.raises(ValueError, match="no .kicad_pro"):
        viewer.export_review(tmp_path)


def test_roles_prefer_main_controller_over_usb_bridge():
    components = [
        {"ref": "U1", "value": "ATmega328P-PU", "footprint": "Package_DIP:DIP-28", "pins": list(range(28))},
        {"ref": "U2", "value": "ATmega16U2-MU", "footprint": "Package_DFN_QFN:QFN-32", "pins": list(range(32))},
        {"ref": "U3", "value": "NCP1117-5.0", "footprint": "Package_TO_SOT_SMD:SOT-223", "pins": [1, 2, 3]},
    ]
    roles = dict(viewer._derive_roles(components))
    assert "U1" in roles["Controller"]
    assert "U2" in roles["USB"]
    assert "U3" in roles["Power"]


def test_board_views_use_layer_colors_and_neutral_pdn(tmp_path):
    from kicad_scene import pcb_model
    project = native_project(tmp_path)
    board = pcb_model.load(project.with_suffix(".kicad_pcb"))
    routing = viewer._board_svg(board, mode="routing")
    placement = viewer._board_svg(board, mode="placement")
    pdn = viewer._board_svg(board, mode="pdn")
    assert viewer._layer_color("F.Cu") != viewer._layer_color("B.Cu")
    assert 'fill="#a74e3d"' in routing
    assert 'fill="#77818a"' in placement
    assert 'fill="#a74e3d"' not in placement
    assert 'data-layers=' not in pdn and 'data-layer=' not in pdn
    assert 'id="pdn-labels"' in pdn
