"""Focused manifest, geometry and export checks for the opt-in experiment."""
import copy
import importlib.util
import json
from pathlib import Path

import pytest

from test_freerouting import fixture as reference
from kicad_scene.routing import freerouting

MODULE = Path(__file__).resolve().parents[1] / "experiments/external-autorouter/corridor_guides.py"
SPEC = importlib.util.spec_from_file_location("corridor_guides", MODULE)
guide = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guide)


def board_policy_manifest():
    b, intent, p = reference()
    original = copy.deepcopy(b["pads"])
    for n, dy in [("aux", 1.0), ("fixed", 3.0)]:
        b["nets"].append(n)
        for i, pad in enumerate(original):
            v = copy.deepcopy(pad)
            v["net"], v["id"] = n, f"{n}:{i}"
            v["at"][1] += dy
            v["shape"]["bounds"][1] += dy
            v["shape"]["bounds"][3] += dy
            b["pads"].append(v)
        p["nets"][n] = dict(p["nets"]["data"])
    p["protected_nets"] = ["fixed", "other"]
    b["outline"]["bounds"][-1] = 307.0
    p["protected_layers"] = ["B.Cu"]
    for v in p["nets"].values():
        v["active_layers"], v["max_vias"] = ["F.Cu"], 0
    b["tracks"] = [
        {"id": f"{n}-guide", "net": n, "layer": "F.Cu", "width_mm": .2,
         "a": [x, y], "b": [z, y]}
        for n, x, z, y in [("data", 203.0, 207.0, 303.0), ("aux", 203.0, 207.0, 304.0),
                           ("fixed", 201.0, 209.0, 306.0)]
    ]
    m = {"schema": guide.SCHEMA, "required_nets": ["data", "aux"],
         "guide_track_ids": ["data-guide", "aux-guide"], "layer": "F.Cu",
         "minimum_clearance_mm": .15}
    i = {"schema": "pcb-route-board/1", "defaults": dict(p["nets"]["data"]),
         "protected_layers": p["protected_layers"], "protected_nets": p["protected_nets"]}
    return b, p, m, i


def test_real_export_projection_is_immutable_and_exact():
    b, p, m, _ = board_policy_manifest()
    original = copy.deepcopy(b)
    tracks, witness, opened = guide.guide_preflight(b, p, m)
    dsn, mapping = freerouting.export_design(b, p)
    emitted = guide.wire_witnesses(dsn, mapping, tracks)
    assert opened == {"aux": 2, "data": 2}
    assert set(g["id"] for g in tracks) == {"data-guide", "aux-guide"}
    assert all(w["clearance_mm"] >= .15 for w in witness)
    assert all(r["type"] == "protect" and r["dsn_width_um"] == 200 for r in emitted)
    assert b == original


@pytest.mark.parametrize("key,value,expected", [
    ("guide_track_ids", ["data-guide", "missing"], "not present"),
    ("guide_track_ids", ["data-guide", "fixed-guide"], "protected guides"),
    ("guide_track_ids", ["data-guide", "data-guide"], "unique"),
    ("required_nets", ["data", "fixed"], "unprotected"),
    ("minimum_clearance_mm", 1.0, "below"),
])
def test_manifest_or_geometry_fails_closed(key, value, expected):
    b, p, m, _ = board_policy_manifest()
    m[key] = value
    with pytest.raises(ValueError, match=expected):
        guide.guide_preflight(b, p, m)


def test_export_must_not_omit_duplicate_or_convert_guide():
    b, p, m, _ = board_policy_manifest()
    rows, _, _ = guide.guide_preflight(b, p, m)
    dsn, mapping = freerouting.export_design(b, p)
    with pytest.raises(ValueError, match="unambiguous protected"):
        guide.wire_witnesses(dsn.replace("(type protect)", "(type route)"), mapping, rows)
    b["tracks"].append({**b["tracks"][0], "id": "duplicate-guided-copper"})
    dsn, mapping = freerouting.export_design(b, p)
    with pytest.raises(ValueError, match="unambiguous protected"):
        guide.wire_witnesses(dsn, mapping, rows)


def test_snapshot_and_intent_hashes_bind_exact_input(tmp_path):
    b, _, m, i = board_policy_manifest()
    paths = [tmp_path / k for k in ("board.json", "intent.json", "guides.json")]
    paths[0].write_text(json.dumps(b))
    paths[1].write_text(json.dumps(i))
    m["snapshot_sha256"] = guide.hash_bytes(paths[0].read_bytes())
    m["intent_sha256"] = guide.hash_bytes(paths[1].read_bytes())
    paths[2].write_text(json.dumps(m))
    paths[1].write_text(paths[1].read_text() + "\n")
    with pytest.raises(ValueError, match="stale scoped intent"):
        guide.prepare(*paths)
    paths[0].write_text(paths[0].read_text() + "\n")
    with pytest.raises(ValueError, match="stale prepared snapshot"):
        guide.prepare(*paths)
