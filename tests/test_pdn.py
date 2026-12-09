"""Analytical DC PDN regressions and viewer integration."""
import json
import math

import numpy as np
import pytest

from kicad_scene import cli, pdn, viewer
from kicad_scene.pdn import results

SIGMA = 5.8e7
THICKNESS_MM = 0.035
WIDTH_MM = 1.0
LENGTH_MM = 9.0


def _board(*, floating=False):
    parts = [
        {"id": ref, "reference": ref, "footprint": "Test", "origin": at, "angle": 0,
         "envelope": {"kind": "rect", "bounds": [at[0] - 0.5, at[1] - 0.5, at[0] + 0.5, at[1] + 0.5]}}
        for ref, at in (("R1", [0.5, 0.5]), ("R2", [9.5, 0.5]), ("R3", [0.5, 2.5]), ("R4", [9.5, 2.5]))
    ]
    pads = [
        {"id": "R1:1:0", "part": "R1", "pin": "1", "at": [0.5, 0.5], "net": "A",
         "shape": {"kind": "rect", "bounds": [0, 0, 1, 1]}, "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R2:1:0", "part": "R2", "pin": "1", "at": [9.5, 0.5], "net": "A",
         "shape": {"kind": "rect", "bounds": [9, 0, 10, 1]}, "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R3:1:0", "part": "R3", "pin": "1", "at": [0.5, 2.5], "net": "GND",
         "shape": {"kind": "rect", "bounds": [0, 2, 1, 3]}, "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R4:1:0", "part": "R4", "pin": "1", "at": [9.5, 2.5], "net": "GND",
         "shape": {"kind": "rect", "bounds": [9, 2, 10, 3]}, "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
    ]
    tracks = [
        {"id": "tA", "net": "A", "layer": "F.Cu", "a": [0.5, 0.5], "b": [9.5, 0.5], "width_mm": WIDTH_MM},
        {"id": "tG", "net": "GND", "layer": "F.Cu", "a": [0.5, 2.5], "b": [9.5, 2.5], "width_mm": WIDTH_MM},
    ]
    if floating:
        tracks.append({"id": "float", "net": "A", "layer": "F.Cu", "a": [4.0, 1.5], "b": [6.0, 1.5], "width_mm": 0.2})
    return {
        "schema": "pcb-geometry/1",
        "units": "mm",
        "outline": {"kind": "rect", "bounds": [0, 0, 10, 3]},
        "layers": ["F.Cu"],
        "nets": ["A", "GND"],
        "stackup": [
            {"name": "F.Cu", "type": "copper", "thickness_mm": THICKNESS_MM},
            {"name": "core", "type": "core", "thickness_mm": 1.0},
        ],
        "thickness_mm": 1.035,
        "parts": parts,
        "pads": pads,
        "tracks": tracks,
        "vias": [],
        "regions": [],
        "keepouts": [],
    }


def _write_project(tmp_path, *, floating=False, cell_mm=0.1):
    (tmp_path / "simulation" / "pdn").mkdir(parents=True)
    board = tmp_path / "board.json"
    board.write_text(json.dumps(_board(floating=floating)), encoding="utf-8")
    intent = {
        "schema": "kicad-scene-pdn-intent/1",
        "temperature_c": 25.0,
        "material": {
            "copper_conductivity_s_per_m": SIGMA,
            "temperature_coefficient_per_c": 0.00393,
            "plating_thickness_mm": 0.025,
        },
        "mesh": {
            "cell_mm": cell_mm,
            "samples_per_cell": 4,
            "convergence_cell_mm": cell_mm * 0.75,
            "convergence_tolerance_mv": 1.0,
        },
        "scenarios": [{
            "id": "strip",
            "rails": [{
                "id": "A", "net": "A", "ground_net": "GND", "nominal_v": 5.0, "max_drop_mv": 100.0,
                "sources": [{
                    "id": "src", "ref": "R1", "pin": "1", "ground_ref": "R3", "ground_pin": "1",
                    "voltage_v": 5.0, "provenance": "analytical test", "status": "verified",
                }],
                "loads": [{
                    "id": "load", "ref": "R2", "pin": "1", "ground_ref": "R4", "ground_pin": "1",
                    "current_a": 1.0, "max_drop_mv": 100.0, "provenance": "analytical test", "status": "verified",
                }],
            }],
        }],
    }
    (tmp_path / "simulation" / "pdn" / "intent.json").write_text(json.dumps(intent), encoding="utf-8")
    return board


def _analytical_loop_resistance():
    rho = 1.0 / SIGMA
    r_track = rho * (LENGTH_MM / 1000.0) / ((WIDTH_MM / 1000.0) * (THICKNESS_MM / 1000.0))
    return 2.0 * r_track


def test_uniform_strip_matches_analytical_resistance(tmp_path):
    board = _write_project(tmp_path)
    summaries = pdn.solve(board, force=True)
    summary = summaries[0]
    assert summary["status"] == "qualified"
    assert summary["acceptance"] == "pass"
    assert summary["convergence"]["converged"] is True
    expected_mv = _analytical_loop_resistance() * 1.0 * 1000.0
    measured_mv = summary["summary"]["max_voltage_drop_mv"]
    assert measured_mv == pytest.approx(expected_mv, rel=0.15)
    inner = summary["summary"]
    assert inner["current_conservation_error_a"] < 1e-5
    assert abs(inner["power_balance_error_w"]) < 1e-6
    assert inner["source_power_w"] == pytest.approx(5.0, rel=1e-6)
    assert inner["isolated_node_count"] == 0


def test_isolated_copper_is_excluded_from_voltage_maps(tmp_path):
    board = _write_project(tmp_path, floating=True)
    summaries = pdn.solve(board, force=True)
    summary = summaries[0]
    assert summary["summary"]["isolated_node_count"] > 0
    assert summary["summary"]["isolated_area_mm2"] > 0
    assert summary["summary"]["max_voltage_drop_mv"] < 100.0
    dc = results.load_dc(tmp_path / "simulation" / "pdn" / "results" / "strip" / "dc.json")
    layer = dc["layers"]["F.Cu"]
    net_a = next(net["id"] for net in dc["nets"] if net["name"] == "A")
    ix = int((5.0 - dc["mesh"]["origin_mm"][0]) / dc["mesh"]["cell_mm"])
    iy = int((1.5 - dc["mesh"]["origin_mm"][1]) / dc["mesh"]["cell_mm"])
    assert layer["net_ids"][iy, ix] == net_a
    assert np.isnan(layer["voltage_drop_mv"][iy, ix])


def test_status_detects_stale_geometry_and_intent(tmp_path):
    board = _write_project(tmp_path)
    pdn.solve(board, force=True)
    assert pdn.status(board)["results"][0]["fresh"] is True
    data = json.loads(board.read_text(encoding="utf-8"))
    data["tracks"][0]["width_mm"] = 1.2
    board.write_text(json.dumps(data), encoding="utf-8")
    stale = pdn.status(board)
    assert stale["results"][0]["fresh"] is False
    assert "PCB geometry changed" in stale["results"][0]["reasons"]


def test_viewer_pdn_section_embeds_heatmap_controls():
    data = {
        "intent": "C:/project/simulation/pdn/intent.json",
        "results": [{
            "scenario": "strip",
            "summary": {
                "status": "qualified",
                "convergence": {"converged": True, "coarse_worst_drop_mv": 1.0, "fine_worst_drop_mv": 1.1, "delta_mv": 0.1, "tolerance_mv": 1.0},
                "summary": {"worst_load": {"id": "load", "drop_mv": 1.0}, "total_loss_w": 0.001, "sources": [], "loads": []},
                "solver": {"name": "test", "version": "1"},
                "generated_at": "2026-01-01T00:00:00Z",
                "assumptions": [], "limitations": [],
            },
            "mesh": {"origin_mm": [0.0, 0.0], "cell_mm": 0.5, "shape": [10, 10], "node_count": 100, "edge_count": 180},
            "nets": [{"id": 0, "name": "A"}],
            "layers": ["F.Cu"],
            "terminals": [{"role": "source", "id": "src", "at": [0.5, 0.5], "ground_at": [0.5, 2.5]}],
            "vias": [],
            "warnings": [],
            "images": {
                "voltage_drop_mv|F.Cu|A": {
                    "png": "data:image/png;base64,AA==", "min": 0.0, "max": 1.0, "scale_max": 1.0, "unit": "mV",
                    "readout": {
                        "encoding": "base64-int16", "shape": [2, 2], "step_x": 1, "step_y": 1, "cell_mm": 0.5,
                        "origin_mm": [0.0, 0.0], "values": "AAAAAA==", "vmin": 0.0, "vmax": 1.0,
                    },
                }
            },
        }],
        "outdated": [],
        "quantities": [{"id": "voltage_drop_mv", "label": "Voltage drop", "unit": "mV"}],
    }
    html = viewer._pdn_section(data, "<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>")
    for marker in ("pdn-scenario", "pdn-quantity", "pdn-layer", "pdn-net", "pdn-heatmap", "pdn-data", "pdn-legend", "pdn-readout"):
        assert marker in html
    empty = viewer._pdn_section({"intent": data["intent"], "results": [], "outdated": [], "quantities": []}, "<svg></svg>")
    assert "No valid PDN result" in empty
    assert "pdn-data" not in empty


def _series_board():
    data = _board()
    data["tracks"] = [
        {"id": "tA1", "net": "A", "layer": "F.Cu", "a": [0.5, 0.5], "b": [4.5, 0.5], "width_mm": 1.0},
        {"id": "tA2", "net": "A", "layer": "F.Cu", "a": [4.5, 0.5], "b": [9.5, 0.5], "width_mm": 0.5},
        {"id": "tG", "net": "GND", "layer": "F.Cu", "a": [0.5, 2.5], "b": [9.5, 2.5], "width_mm": 1.0},
    ]
    return data


def _parallel_board():
    data = _board()
    data["outline"] = {"kind": "rect", "bounds": [0, 0, 10, 4]}
    data["parts"] = [
        {"id": "R1", "reference": "R1", "footprint": "Test", "origin": [0.5, 0.5], "angle": 0,
         "envelope": {"kind": "rect", "bounds": [0, 0, 1, 1]}},
        {"id": "R2", "reference": "R2", "footprint": "Test", "origin": [9.5, 0.5], "angle": 0,
         "envelope": {"kind": "rect", "bounds": [9, 0, 10, 1]}},
        {"id": "R3", "reference": "R3", "footprint": "Test", "origin": [0.5, 3.0], "angle": 0,
         "envelope": {"kind": "rect", "bounds": [0, 2.5, 1, 3.5]}},
        {"id": "R4", "reference": "R4", "footprint": "Test", "origin": [9.5, 3.0], "angle": 0,
         "envelope": {"kind": "rect", "bounds": [9, 2.5, 10, 3.5]}},
    ]
    data["pads"] = [
        {"id": "R1:1:0", "part": "R1", "pin": "1", "at": [0.5, 0.5], "net": "A",
         "shape": {"kind": "rect", "bounds": [0, 0, 1, 1]}, "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R2:1:0", "part": "R2", "pin": "1", "at": [9.5, 0.5], "net": "A",
         "shape": {"kind": "rect", "bounds": [9, 0, 10, 1]}, "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R3:1:0", "part": "R3", "pin": "1", "at": [0.5, 3.0], "net": "GND",
         "shape": {"kind": "rect", "bounds": [0, 2.5, 1, 3.5]}, "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R4:1:0", "part": "R4", "pin": "1", "at": [9.5, 3.0], "net": "GND",
         "shape": {"kind": "rect", "bounds": [9, 2.5, 10, 3.5]}, "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
    ]
    data["tracks"] = [
        {"id": "a1", "net": "A", "layer": "F.Cu", "a": [0.5, 0.5], "b": [9.5, 0.5], "width_mm": 1.0},
        {"id": "a2", "net": "A", "layer": "F.Cu", "a": [0.5, 1.5], "b": [9.5, 1.5], "width_mm": 1.0},
        {"id": "left", "net": "A", "layer": "F.Cu", "a": [0.5, 0.5], "b": [0.5, 1.5], "width_mm": 1.0},
        {"id": "right", "net": "A", "layer": "F.Cu", "a": [9.5, 0.5], "b": [9.5, 1.5], "width_mm": 1.0},
        {"id": "gnd", "net": "GND", "layer": "F.Cu", "a": [0.5, 3.0], "b": [9.5, 3.0], "width_mm": 1.0},
    ]
    return data


def _via_board():
    data = _board()
    data["layers"] = ["F.Cu", "B.Cu"]
    data["stackup"] = [
        {"name": "F.Cu", "type": "copper", "thickness_mm": 0.035},
        {"name": "core", "type": "core", "thickness_mm": 1.0},
        {"name": "B.Cu", "type": "copper", "thickness_mm": 0.035},
    ]
    data["thickness_mm"] = 1.07
    data["tracks"] = [
        {"id": "aF1", "net": "A", "layer": "F.Cu", "a": [0.5, 0.5], "b": [1.5, 0.5], "width_mm": 1.0},
        {"id": "aB", "net": "A", "layer": "B.Cu", "a": [1.5, 0.5], "b": [8.5, 0.5], "width_mm": 1.0},
        {"id": "aF2", "net": "A", "layer": "F.Cu", "a": [8.5, 0.5], "b": [9.5, 0.5], "width_mm": 1.0},
        {"id": "gF1", "net": "GND", "layer": "F.Cu", "a": [0.5, 2.5], "b": [1.5, 2.5], "width_mm": 1.0},
        {"id": "gB", "net": "GND", "layer": "B.Cu", "a": [1.5, 2.5], "b": [8.5, 2.5], "width_mm": 1.0},
        {"id": "gF2", "net": "GND", "layer": "F.Cu", "a": [8.5, 2.5], "b": [9.5, 2.5], "width_mm": 1.0},
    ]
    data["vias"] = [
        {"id": "vA1", "net": "A", "at": [1.5, 0.5], "diameter_mm": 0.6, "drill_mm": 0.3, "layers": ["F.Cu", "B.Cu"]},
        {"id": "vA2", "net": "A", "at": [8.5, 0.5], "diameter_mm": 0.6, "drill_mm": 0.3, "layers": ["F.Cu", "B.Cu"]},
        {"id": "vG1", "net": "GND", "at": [1.5, 2.5], "diameter_mm": 0.6, "drill_mm": 0.3, "layers": ["F.Cu", "B.Cu"]},
        {"id": "vG2", "net": "GND", "at": [8.5, 2.5], "diameter_mm": 0.6, "drill_mm": 0.3, "layers": ["F.Cu", "B.Cu"]},
    ]
    return data


def _solve_board(tmp_path, board, *, cell_mm=0.1):
    (tmp_path / "simulation" / "pdn").mkdir(parents=True, exist_ok=True)
    path = tmp_path / "board.json"
    path.write_text(json.dumps(board), encoding="utf-8")
    intent = json.loads((tmp_path / "simulation" / "pdn" / "intent.json").read_text(encoding="utf-8"))
    intent["mesh"]["cell_mm"] = cell_mm
    intent["mesh"]["convergence_cell_mm"] = cell_mm * 0.75
    (tmp_path / "simulation" / "pdn" / "intent.json").write_text(json.dumps(intent), encoding="utf-8")
    return pdn.solve(path, force=True)[0]


def test_series_widths_match_analytical_resistance(tmp_path):
    _write_project(tmp_path)
    summary = _solve_board(tmp_path, _series_board())
    rho = 1.0 / SIGMA
    r1 = rho * 0.004 / (0.001 * THICKNESS_MM / 1000.0)
    r2 = rho * 0.005 / (0.0005 * THICKNESS_MM / 1000.0)
    rg = rho * 0.009 / (0.001 * THICKNESS_MM / 1000.0)
    expected_mv = (r1 + r2 + rg) * 1000.0
    assert summary["summary"]["max_voltage_drop_mv"] == pytest.approx(expected_mv, rel=0.18)


def test_parallel_branches_match_analytical_resistance(tmp_path):
    _write_project(tmp_path)
    summary = _solve_board(tmp_path, _parallel_board())
    rho = 1.0 / SIGMA
    branch = rho * 0.009 / (0.001 * THICKNESS_MM / 1000.0)
    ground = branch
    expected_mv = (branch / 2.0 + ground) * 1000.0
    assert summary["summary"]["max_voltage_drop_mv"] == pytest.approx(expected_mv, rel=0.2)


def test_multilayer_via_path_matches_analytical_resistance(tmp_path):
    _write_project(tmp_path)
    summary = _solve_board(tmp_path, _via_board())
    rho = 1.0 / SIGMA
    track = rho * 0.009 / (0.001 * THICKNESS_MM / 1000.0)
    via = pdn.geometry._barrel_resistance_ohm(0.3, 1.035, SIGMA, 0.025)
    expected_mv = 2.0 * (track + 2.0 * via) * 1000.0
    assert summary["summary"]["max_voltage_drop_mv"] == pytest.approx(expected_mv, rel=0.22)


def test_temperature_increases_copper_resistance(tmp_path):
    board = _write_project(tmp_path)
    first = pdn.solve(board, force=True)[0]
    intent_path = tmp_path / "simulation" / "pdn" / "intent.json"
    intent = json.loads(intent_path.read_text(encoding="utf-8"))
    intent["temperature_c"] = 125.0
    intent_path.write_text(json.dumps(intent), encoding="utf-8")
    second = pdn.solve(board, force=True)[0]
    ratio = second["summary"]["max_voltage_drop_mv"] / first["summary"]["max_voltage_drop_mv"]
    expected = (1.0 + 0.00393 * (125.0 - 20.0)) / (1.0 + 0.00393 * (25.0 - 20.0))
    assert ratio == pytest.approx(expected, rel=0.03)


def test_barrel_resistance_formula():
    resistance = pdn.geometry._barrel_resistance_ohm(0.3, 1.035, SIGMA, 0.025)
    expected = (1.0e3 / SIGMA) * 1.035 / (math.pi * ((0.15 + 0.025) ** 2 - 0.15 ** 2))
    assert resistance == pytest.approx(expected)


def test_viewer_reports_failed_result_without_inventing_heatmap(tmp_path):
    board = _write_project(tmp_path)
    failed = tmp_path / "simulation" / "pdn" / "results" / "broken"
    failed.mkdir(parents=True)
    (failed / "summary.json").write_text(json.dumps({
        "schema": "kicad-scene-pdn-result/1",
        "scenario": "broken",
        "status": "failed",
        "error": "solver diverged",
        "acceptance": "fail",
    }), encoding="utf-8")
    data = pdn.build_viewer_data(board)
    assert data["results"] == []
    assert data["outdated"][0]["scenario"] == "broken"
    assert "solver diverged" in data["outdated"][0]["reasons"]


def test_viewer_survives_missing_stackup(tmp_path):
    (tmp_path / "simulation" / "pdn").mkdir(parents=True)
    board_data = _board()
    board_data.pop("stackup", None)
    board_data.pop("thickness_mm", None)
    board = tmp_path / "board.json"
    board.write_text(json.dumps(board_data), encoding="utf-8")
    intent = {
        "schema": "kicad-scene-pdn-intent/1",
        "temperature_c": 25.0,
        "material": {"copper_conductivity_s_per_m": SIGMA, "temperature_coefficient_per_c": 0.00393, "plating_thickness_mm": 0.025},
        "scenarios": [{
            "id": "strip",
            "rails": [{
                "id": "A", "net": "A", "ground_net": "GND", "nominal_v": 5.0, "max_drop_mv": 100.0,
                "sources": [{"id": "src", "ref": "R1", "pin": "1", "ground_ref": "R3", "ground_pin": "1",
                             "voltage_v": 5.0, "provenance": "test", "status": "verified"}],
                "loads": [{"id": "load", "ref": "R2", "pin": "1", "ground_ref": "R4", "ground_pin": "1",
                           "current_a": 1.0, "max_drop_mv": 100.0, "provenance": "test", "status": "verified"}],
            }],
        }],
    }
    (tmp_path / "simulation" / "pdn" / "intent.json").write_text(json.dumps(intent), encoding="utf-8")
    data = pdn.build_viewer_data(board)
    assert data["results"] == []
    assert any("copper thickness" in warning for warning in data.get("warnings", []))


def test_pdn_cli_validate_solve_status(tmp_path, capsys):
    board = _write_project(tmp_path)
    assert cli.main(["pdn", "validate", str(board), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True
    assert cli.main(["pdn", "solve", str(board), "--force", "--format", "json"]) == 0
    solved = json.loads(capsys.readouterr().out)
    assert solved["results"][0]["status"] == "qualified"
    assert cli.main(["pdn", "status", str(board), "--format", "json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["results"][0]["fresh"] is True


def test_viewer_default_material_freshness_and_exact_samples(tmp_path):
    import base64
    from kicad_scene.pdn.render import build_viewer_data

    board = _write_project(tmp_path, floating=True)
    intent_path = tmp_path / "simulation" / "pdn" / "intent.json"
    intent = json.loads(intent_path.read_text())
    del intent["material"]
    intent["scenarios"].append(dict(intent["scenarios"][0], id="second"))
    intent_path.write_text(json.dumps(intent))
    pdn.solve(board, force=True)
    assert all(item["fresh"] for item in pdn.status(board)["results"])
    data = build_viewer_data(board)
    assert not data["outdated"]
    assert len(data["results"]) == 2
    assert data["copper_paths"]["F.Cu|A"].startswith("M ")
    key = "voltage_drop_mv|F.Cu|A"
    first, second = [item["images"][key] for item in data["results"]]
    assert first["scale_max"] == second["scale_max"]
    assert first["scale_min"] == second["scale_min"]
    readout = first["readout"]
    assert readout["encoding"] == "base64-float32-le"
    values = np.frombuffer(base64.b64decode(readout["values"]), dtype="<f4")
    assert values.size == math.prod(readout["shape"])
    assert np.isnan(values).any()
    assert np.isfinite(values).any()


def test_pdn_palette_is_sequential_and_missing_samples_transparent():
    from kicad_scene.pdn.render import PALETTE, _heatmap
    layer = {"net_ids": np.array([[1, 1, 1, 2]]),
             "coverage": np.ones((1, 4)),
             "voltage_drop_mv": np.array([[0., .5, 1., .5]])}
    rgba, low, high = _heatmap(layer, 1, "voltage_drop_mv", 0., 1.)
    assert (low, high) == (0., 1.)
    assert tuple(rgba[0, 0, :3]) == PALETTE[0][1]
    assert tuple(rgba[0, 2, :3]) == PALETTE[-1][1]
    assert np.all(np.diff(rgba[0, :3, :3].astype(int), axis=0) <= 0)
    assert list(rgba[0, :, 3]) == [255, 255, 255, 0]
