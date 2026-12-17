"""Style-only regression from the public Easyduino guided launch."""
import importlib.util
from pathlib import Path

import pytest

MODULE = Path(__file__).resolve().parents[1] / "experiments/external-autorouter/corridor_seam_style.py"
SPEC = importlib.util.spec_from_file_location("corridor_seam_style", MODULE)
style = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(style)


def route(net, points):
    return [
        dict(id=f"{net}:{i}", net=net, layer="F.Cu", a=a, b=b)
        for i, (a, b) in enumerate(zip(points, points[1:]))
    ]


def test_guided_short_steps_have_sorted_exact_witnesses():
    gpio2 = route("/GPIO2", [(139.085, 100.9), (139.085, 96),
                            (139.2017, 95.8833), (139.2017, 95)])
    gpio3 = route("/GPIO3", [(138.726, 96), (138.726, 94.9959),
                            (138.8068, 94.9151), (138.8068, 94)])
    found = style.short_steps(gpio3 + gpio2)
    assert [(w["net"], w["a"], w["b"]) for w in found] == [
        ("/GPIO2", (139.085, 96), (139.2017, 95.8833)),
        ("/GPIO3", (138.726, 94.9959), (138.8068, 94.9151)),
    ]
    assert [w["length_mm"] for w in found] == pytest.approx([0.1650387227, 0.1142684558])
    assert all(w["deflections_deg"] == [45.0, 45.0] and w["severity"] == "warning" for w in found)
    assert found == style.short_steps(reversed(gpio3 + gpio2))


def test_native_verified_pair_and_collinear_join_do_not_warn():
    gpio2 = route("/GPIO2", [(135.534, 82.439), (139.665, 86.57),
                            (139.665, 94.93), (139.085, 95.51),
                            (139.085, 96), (139.085, 100.9)])
    gpio3 = route("/GPIO3", [(135.534, 84.979), (136.6004, 84.979),
                            (139.28, 87.6586), (139.28, 94.76),
                            (138.726, 95.314), (138.726, 96),
                            (138.726, 100.9)])
    collinear = route("/GPIO5", [(1, 1), (2, 1), (2.2139, 1), (3.2139, 2)])
    assert style.short_steps(gpio2 + gpio3 + collinear) == []
