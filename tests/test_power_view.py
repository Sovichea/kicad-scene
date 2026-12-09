from types import SimpleNamespace

from shapely.geometry import box

from kicad_scene import viewer
from kicad_scene.power_view import build_power_view


def panel(board):
    return build_power_view(board, geom_path=viewer._geom_path,
                            board_panel=viewer._board_panel, svg_text=viewer._svg_text)


def test_empty_power_view():
    board = SimpleNamespace(zones=[], holes=[])
    assert "No stored non-ground power zone fills" in panel(board)


def test_fill_and_union_are_distinct_and_holes_subtracted():
    zone = SimpleNamespace(id="z", keepout=False, net="+3V3", layers=["F.Cu"],
                           fills=[box(1, 1, 5, 3)], fill_layers=["F.Cu"])
    ground = SimpleNamespace(id="g", keepout=False, net="GND", layers=["B.Cu"],
                             fills=[box(1, 1, 5, 3)], fill_layers=["B.Cu"])
    board = SimpleNamespace(zones=[zone, ground], outline=box(0, 0, 10, 10),
                            holes=[SimpleNamespace(geometry=box(2, 1, 3, 2))],
                            pads=[], vias=[], parts=[], tracks=[SimpleNamespace(net="+3V3", layer="F.Cu", geometry=box(4, 1, 6, 3))])
    html = panel(board)
    assert 'data-fill-area="7.000"' in html
    assert 'data-union-area="9.000"' in html
    assert '+3V3 | F.Cu' in html and 'GND | B.Cu' not in html
    assert 'data-power-kind="union"' in html
