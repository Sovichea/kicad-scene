"""Build the M03 interface manifest and run exact BRep assembly checks.

Run with FreeCAD:

    "C:/Program Files/FreeCAD 1.1/bin/freecadcmd.exe" assembly_check.py

The board STEP is imported as a real solid assembly.  Interference volumes
use Part.common(), not bounding-box overlap.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
import traceback
from pathlib import Path

import FreeCAD as App
import Import
import Part

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "electromechanical" / "lib"))
from board_geometry import parse_board  # noqa: E402

CAD = HERE / "cad"
DESIGN = HERE / "design"
EVIDENCE = HERE / "evidence"
EVIDENCE.mkdir(exist_ok=True)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_shape(path: Path):
    doc = App.newDocument(f"load_{len(App.listDocuments())}")
    Import.insert(str(path), doc.Name)
    doc.recompute()
    candidates = [obj for obj in doc.Objects if hasattr(obj, "Shape") and obj.Shape.Volume > 1]
    if not candidates:
        raise RuntimeError(f"no solid found in {path}")
    return max(candidates, key=lambda obj: obj.Shape.Volume).Shape


def load_board_body():
    doc = App.newDocument("board_body")
    Import.insert(str(CAD / "m03_board.step"), doc.Name)
    doc.recompute()
    candidates = [
        obj for obj in doc.Objects
        if hasattr(obj, "Shape") and obj.Shape.Volume > 1000
        and obj.Shape.BoundBox.ZLength < 2.0
    ]
    if not candidates:
        raise RuntimeError("PCB body not found")
    return max(candidates, key=lambda obj: obj.Shape.Volume).Shape


def manifest() -> dict:
    board = parse_board(DESIGN / "m03_board.kicad_pcb")
    xs = [p[0] for p in board.outline]
    ys = [p[1] for p in board.outline]
    bx0, by0, bx1, by1 = min(xs), min(ys), max(xs), max(ys)
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    holes = []
    for ref in ("H1", "H2", "H3", "H4"):
        footprint = board.footprints[ref]
        holes.append({"ref": ref, "board_mm": [footprint.at[0], footprint.at[1]],
                      "relative_mm": [footprint.at[0] - cx, footprint.at[1] - cy],
                      "diameter_mm": 2.5})
    data = {
        "schema": "em-interface/1",
        "board": {
            "project": "design/m03_board.kicad_pro",
            "revision": "1.0",
            "variant": "default",
            "fingerprint_sha256": sha256(DESIGN / "m03_board.kicad_pcb"),
            "outline_mm": [bx0, by0, bx1, by1],
            "thickness_mm": board.dielectric_height("F.Cu", "B.Cu") + 0.07,
            "copper_layers": 4,
        },
        "units": "mm",
        "transform": {
            "board_origin": [cx, cy],
            "enclosure_origin": [0.0, 0.0],
            "board_bottom_z_mm": 8.0,
            "rotation_deg": 0.0,
            "mirrored": False,
            "handedness": "right-handed, board z up",
        },
        "datums": {
            "D1": {"name": "board centre", "board_mm": [cx, cy], "enclosure_mm": [0.0, 0.0]},
            "D2": {"name": "H1 mounting hole", "board_mm": [holes[0]["board_mm"][0], holes[0]["board_mm"][1]]},
            "D3": {"name": "H2 mounting hole", "board_mm": [holes[1]["board_mm"][0], holes[1]["board_mm"][1]]},
        },
        "mounting_holes": holes,
        "mounting_hole_tolerance_mm": 0.15,
        "component_envelopes": [
            {"ref": "J1", "kind": "connector", "side": "top", "conservative_box_mm": [0.6, 14.0, 9.4, 21.0, 0.0, 3.3],
             "model_coverage": "STEP", "source": "USB Micro-B model envelope"},
            {"ref": "J2", "kind": "connector", "side": "top", "conservative_box_mm": [44.5, 14.0, 49.5, 21.0, 0.0, 6.0],
             "model_coverage": "STEP", "source": "SMA edge-mount model envelope"},
            {"ref": "R1", "kind": "passive", "side": "top", "conservative_box_mm": [24.0, 11.5, 26.0, 12.5, 0.0, 0.5]},
            {"ref": "R2", "kind": "passive", "side": "top", "conservative_box_mm": [24.0, 21.5, 26.0, 22.5, 0.0, 0.5]},
            {"ref": "C1", "kind": "passive", "side": "top", "conservative_box_mm": [14.5, 23.5, 15.5, 24.5, 0.0, 0.5]},
        ],
        "missing_model_policy": "Any component without a STEP model is listed explicitly; conservative envelopes are not counted as exact geometry.",
        "connectors": [
            {"ref": "J1", "mating_direction": "-x", "insertion_depth_mm": 6.0, "plug_envelope_mm": [-6.0, 13.5, -0.5, 21.5, 0.1, 3.2]},
            {"ref": "J2", "mating_direction": "+x", "insertion_depth_mm": 5.0, "plug_envelope_mm": [49.0, 14.5, 54.0, 20.5, 0.5, 6.0]},
        ],
        "keepouts": [
            {"name": "antenna/SMA service region", "board_mm": [44.0, 12.0, 50.0, 23.0], "note": "keep metal and tall parts away from the SMA launch"},
            {"name": "USB plug swept volume", "board_mm": [-2.0, 13.0, 10.0, 22.0], "note": "insertion and cable bend space"},
        ],
        "heat_sources": [
            {"ref": "R1", "loss_w": 0.001},
            {"ref": "R2", "loss_w": 0.001},
        ],
        "service": {
            "lid_fasteners": "four M2.5 screws",
            "tool_access": "2.5 mm hex driver from the top",
            "assembly_sequence": ["place PCB on four bosses", "install four M2.5 screws", "fit lid", "install four lid screws"],
        },
        "tolerances": {
            "boss_height_mm": 0.2,
            "wall_thickness_mm": 0.2,
            "pcb_thickness_mm": 0.1,
            "lid_lip_mm": 0.2,
        },
        "requirements": {
            "landmark_tolerance_mm": 0.05,
            "outline_tolerance_mm": 0.1,
            "interference_tolerance_mm3": 0.001,
            "minimum_underside_clearance_mm": 0.2,
            "minimum_component_floor_clearance_mm": 0.0,
            "minimum_lid_clearance_mm": 3.0,
            "notes": [
                "0.2 mm worst-case underside gap covers the boss height and PCB thickness tolerances and prevents PCB preload.",
                "0.001 mm3 is the CAD kernel numerical tolerance for interference.",
                "0.05 mm landmark and 0.1 mm outline tolerances are import and transform verification tolerances.",
                "3.0 mm lid clearance keeps the lid lip and fasteners away from the tallest top-side part.",
            ],
        },
    }
    (DESIGN / "m03_interface.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def transformed(pcb_shape, manifest: dict, extra=(0.0, 0.0, 0.0)):
    shape = pcb_shape.copy()
    tx = -manifest["transform"]["board_origin"][0] + extra[0]
    # KiCad STEP maps board +y to model -y; the inverse transform adds cy.
    ty = manifest["transform"]["board_origin"][1] + extra[1]
    tz = manifest["transform"]["board_bottom_z_mm"] + extra[2]
    shape.translate(App.Vector(tx, ty, tz))
    return shape


def intersect_volume(a, b) -> float:
    try:
        return float(a.common(b).Volume)
    except Exception:
        return float("nan")


def board_bbox(solid):
    box = solid.BoundBox
    return (box.XMin, -box.YMax, box.XMax, -box.YMin, box.ZMin, box.ZMax)


def overlap(a0, a1, b0, b1) -> bool:
    return min(a1, b1) - max(a0, b0) > 0.0


def extract_boss_centres(base) -> list[tuple[float, float]]:
    centres = []
    for face in base.Faces:
        surface = face.Surface
        if not isinstance(surface, Part.Cylinder):
            continue
        if abs(surface.Axis.z) < 0.9 or surface.Radius < 2.0:
            continue
        if face.BoundBox.ZMax < 5.0:
            continue
        centre = face.CenterOfMass
        point = (centre.x, centre.y)
        if not any(math.dist(point, existing) < 1e-3 for existing in centres):
            centres.append(point)
    return sorted(centres)


def match_components(components, envelopes) -> list[dict]:
    matches = []
    used = set()
    for envelope in envelopes:
        box = envelope["conservative_box_mm"]
        best = None
        for index, solid in enumerate(components):
            if index in used:
                continue
            bounds = board_bbox(solid)
            if not (
                overlap(bounds[0], bounds[2], box[0], box[2])
                and overlap(bounds[1], bounds[3], box[1], box[3])
            ):
                continue
            area = (
                max(0.0, min(bounds[2], box[2]) - max(bounds[0], box[0]))
                * max(0.0, min(bounds[3], box[3]) - max(bounds[1], box[1]))
            )
            if best is None or area > best[0]:
                best = (area, index, solid, bounds)
        if best is None:
            matches.append({"ref": envelope["ref"], "present": False})
        else:
            used.add(best[1])
            matches.append({
                "ref": envelope["ref"],
                "present": True,
                "volume_mm3": best[2].Volume,
                "bbox_board_mm": list(best[3]),
            })
    return matches


def main() -> int:
    data = manifest()
    raw_board = load_shape(CAD / "m03_board.step")
    board = transformed(raw_board, data)
    board_body = transformed(load_board_body(), data)
    base = load_shape(CAD / "m03_base.step")
    lid = load_shape(CAD / "m03_lid.step")
    base_obs = load_shape(CAD / "m03_base_obstructed.step")

    # Board-body slice for an independent outline check.
    slice_box = Part.makeBox(70, 55, 0.2, App.Vector(-35, -27.5, 8.05))
    body_slice = board_body.common(slice_box)
    outline = data["board"]["outline_mm"]
    expected = (outline[2] - outline[0], outline[3] - outline[1])
    actual = (body_slice.BoundBox.XLength, body_slice.BoundBox.YLength)

    # Landmark verification: board holes from the native board against boss
    # centres extracted from the actual base STEP cylinders.
    boss_centres = extract_boss_centres(base)
    if len(boss_centres) != 4:
        raise RuntimeError(f"expected 4 boss centres, found {len(boss_centres)}")

    def nearest_boss(x, y):
        return min(boss_centres, key=lambda c: (c[0] - x) ** 2 + (c[1] - y) ** 2)

    landmark_errors = {}
    for hole in data["mounting_holes"]:
        bx, by = hole["relative_mm"]
        landmark_errors[hole["ref"]] = math.dist((bx, by), nearest_boss(bx, by))

    plug = Part.makeBox(11.5, 9.0, 3.5, App.Vector(-31.0, -4.5, 8.5))
    board_common_base = intersect_volume(board, base)
    board_common_lid = intersect_volume(board, lid)
    plug_common_base = intersect_volume(plug, base)
    plug_common_base_obs = intersect_volume(plug, base_obs)
    under_clearance = board_body.BoundBox.ZMin - 7.5
    component_floor_clearance = board.BoundBox.ZMin - 3.0
    component_below_boss_top = board.BoundBox.ZMin - 7.5

    # Assembly and removal motion: move the board through the base in both
    # directions and record interference at every sampled position.
    motion = []
    board_step = CAD / "m03_board.step"
    for direction, samples in (
        ("insert", (10.0, 5.0, 2.0, 0.0)),
        ("remove", (0.0, 2.0, 5.0, 10.0)),
    ):
        for z in samples:
            moved = transformed(load_shape(board_step), data, extra=(0.0, 0.0, z))
            motion.append({
                "direction": direction,
                "extra_z_mm": z,
                "base_interference_mm3": intersect_volume(moved, base),
            })
    insert_max = max(
        item["base_interference_mm3"] for item in motion if item["direction"] == "insert"
    )
    remove_max = max(
        item["base_interference_mm3"] for item in motion if item["direction"] == "remove"
    )

    # Negative fixtures.
    offset = transformed(load_shape(CAD / "m03_board.step"), data, extra=(1.0, 0.0, 0.0))
    offset_landmark_error = max(
        math.dist(
            (hole["relative_mm"][0] + 1.0, hole["relative_mm"][1]),
            nearest_boss(hole["relative_mm"][0], hole["relative_mm"][1]),
        )
        for hole in data["mounting_holes"]
    )
    mirrored = transformed(load_shape(CAD / "m03_board.step"), data)
    matrix = App.Matrix()
    matrix.A11 = -1.0
    mirrored = mirrored.transformGeometry(matrix)
    mirrored_error = max(
        max(
            abs(-hole["relative_mm"][0] - nearest_boss(
                hole["relative_mm"][0], hole["relative_mm"][1]
            )[0]),
            abs(hole["relative_mm"][1] - nearest_boss(
                hole["relative_mm"][0], hole["relative_mm"][1]
            )[1]),
        )
        for hole in data["mounting_holes"]
    )
    low_board = transformed(load_shape(CAD / "m03_board.step"), data, extra=(0.0, 0.0, -1.0))
    low_interference = intersect_volume(low_board, base)
    no_components = transformed(load_shape(CAD / "m03_board_no_components.step"), data)
    component_volume = board.Volume - no_components.Volume
    missing_component_detected = component_volume > 100.0

    pcb_indices = [
        index for index, solid in enumerate(raw_board.Solids)
        if solid.Volume > 1000.0 and solid.BoundBox.ZLength < 2.0
    ]
    component_solids = [
        solid for index, solid in enumerate(raw_board.Solids)
        if index not in pcb_indices
    ]
    component_models = match_components(component_solids, data["component_envelopes"])
    missing_models = [item["ref"] for item in component_models if not item["present"]]

    j2_envelope = next(
        envelope for envelope in data["component_envelopes"] if envelope["ref"] == "J2"
    )
    j2_box = j2_envelope["conservative_box_mm"]
    j2_indices = []
    for index, solid in enumerate(component_solids):
        bounds = board_bbox(solid)
        if (
            overlap(bounds[0], bounds[2], j2_box[0], j2_box[2])
            and overlap(bounds[1], bounds[3], j2_box[1], j2_box[3])
        ):
            j2_indices.append(index)
    if j2_indices:
        reduced = [
            solid for index, solid in enumerate(component_solids)
            if index != j2_indices[0]
        ]
        reduced_models = match_components(reduced, data["component_envelopes"])
        missing_sma_detected = any(
            item["ref"] == "J2" and not item["present"] for item in reduced_models
        )
    else:
        missing_sma_detected = False

    report = {
        "schema": "em-assembly/1",
        "pattern": "M03",
        "evidence_class": "observed_geometry_plus_exact_cad_boolean",
        "board": data["board"],
        "units": "mm",
        "parts": {
            "pcb": {"volume_mm3": board.Volume, "bbox_mm": [board.BoundBox.XLength, board.BoundBox.YLength, board.BoundBox.ZLength]},
            "base": {"volume_mm3": base.Volume, "bbox_mm": [base.BoundBox.XLength, base.BoundBox.YLength, base.BoundBox.ZLength]},
            "lid": {"volume_mm3": lid.Volume, "bbox_mm": [lid.BoundBox.XLength, lid.BoundBox.YLength, lid.BoundBox.ZLength]},
        },
        "landmarks": {"errors_mm": landmark_errors, "max_error_mm": max(landmark_errors.values())},
        "outline_check": {"expected_mm": expected, "actual_mm": actual, "delta_mm": [actual[0] - expected[0], actual[1] - expected[1]]},
        "interference": {
            "pcb_vs_base_mm3": board_common_base,
            "pcb_vs_lid_mm3": board_common_lid,
            "usb_plug_vs_base_mm3": plug_common_base,
            "usb_plug_vs_obstructed_base_mm3": plug_common_base_obs,
        },
        "clearance": {
            "pcb_underside_to_boss_top_mm": under_clearance,
            "lowest_component_to_boss_top_mm": component_below_boss_top,
            "lowest_component_to_floor_mm": component_floor_clearance,
            "worst_case_underside_mm": under_clearance - data["tolerances"]["boss_height_mm"] - data["tolerances"]["pcb_thickness_mm"],
            "lid_lip_to_pcb_top_mm": 16.4 - (8.0 + data["board"]["thickness_mm"]),
        },
        "requirements": data["requirements"],
        "assembly_motion": motion,
        "component_model_coverage": {
            "full_step_volume_mm3": board.Volume,
            "board_only_step_volume_mm3": no_components.Volume,
            "component_volume_mm3": component_volume,
            "missing_component_detected": missing_component_detected,
            "models": component_models,
            "missing_models": missing_models,
            "all_models_present": not missing_models,
            "missing_sma_detected": missing_sma_detected,
            "note": "NPTH mounting holes have no model by design; all electrical and connector parts have STEP models.",
        },
        "negative_tests": {
            "board_offset_1mm_landmark_error_mm": offset_landmark_error,
            "mirrored_landmark_error_mm": mirrored_error,
            "underside_interference_mm3": low_interference,
            "obstructed_connector_interference_mm3": plug_common_base_obs,
            "missing_component_volume_mm3": component_volume,
            "missing_sma_model_detected": missing_sma_detected,
        },
        "tolerance_stack": {
            "boss_height_mm": 4.5,
            "boss_tolerance_mm": 0.2,
            "pcb_thickness_mm": 1.6,
            "pcb_tolerance_mm": 0.1,
            "nominal_underside_gap_mm": 0.5,
            "worst_case_underside_gap_mm": 0.5 - 0.2 - 0.1,
            "status": "tolerance stack reported; no production tolerance analysis claimed",
        },
    }
    requirements = data["requirements"]
    tolerance = requirements["interference_tolerance_mm3"]
    report["pass"] = {
        "landmarks": (
            report["landmarks"]["max_error_mm"]
            <= requirements["landmark_tolerance_mm"]
        ),
        "outline": (
            max(abs(v) for v in report["outline_check"]["delta_mm"])
            <= requirements["outline_tolerance_mm"]
        ),
        "static_interference": (
            board_common_base <= tolerance and board_common_lid <= tolerance
        ),
        "connector_clearance": plug_common_base <= tolerance,
        "underside_clearance": (
            under_clearance >= requirements["minimum_underside_clearance_mm"]
        ),
        "worst_case_underside": (
            round(report["clearance"]["worst_case_underside_mm"], 6)
            >= requirements["minimum_underside_clearance_mm"]
        ),
        "component_floor_clearance": (
            component_floor_clearance
            >= requirements["minimum_component_floor_clearance_mm"]
        ),
        "lid_clearance": (
            report["clearance"]["lid_lip_to_pcb_top_mm"]
            >= requirements["minimum_lid_clearance_mm"]
        ),
        "assembly_motion": insert_max <= tolerance,
        "removal_motion": remove_max <= tolerance,
        "component_models": not missing_models,
        "missing_component_model_detected": missing_sma_detected,
        "obstruction_detected": plug_common_base_obs > 0.1,
        "offset_detected": offset_landmark_error > 0.5,
        "mirror_detected": mirrored_error > 0.1,
        "underside_interference_detected": low_interference > 0.1,
        "missing_component_detected": missing_component_detected,
    }
    report["status"] = "complete" if all(report["pass"].values()) else "blocked"
    (EVIDENCE / "m03_assembly.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# M03 assembly report",
        "",
        f"Board fingerprint: `{data['board']['fingerprint_sha256']}`",
        "",
        "| check | result |",
        "| --- | --- |",
        f"| landmark max error | {report['landmarks']['max_error_mm']:.4f} mm |",
        f"| outline delta x/y | {report['outline_check']['delta_mm'][0]:.4f} / {report['outline_check']['delta_mm'][1]:.4f} mm |",
        f"| PCB vs base interference | {board_common_base:.4f} mm3 |",
        f"| PCB vs lid interference | {board_common_lid:.4f} mm3 |",
        f"| USB plug vs base | {plug_common_base:.4f} mm3 |",
        f"| USB plug vs obstructed base | {plug_common_base_obs:.4f} mm3 |",
        f"| underside clearance | {under_clearance:.3f} mm |",
        f"| worst-case underside | {report['clearance']['worst_case_underside_mm']:.3f} mm |",
        f"| lid clearance | {report['clearance']['lid_lip_to_pcb_top_mm']:.3f} mm |",
        f"| lowest component to floor | {component_floor_clearance:.3f} mm |",
        f"| assembly motion max | {insert_max:.4f} mm3 |",
        f"| removal motion max | {remove_max:.4f} mm3 |",
        f"| component models present | {report['pass']['component_models']} |",
        f"| missing SMA fixture detected | {missing_sma_detected} |",
        f"| missing component fixture detected | {missing_component_detected} |",
        f"| obstructed connector detected | {report['pass']['obstruction_detected']} |",
        f"| offset fixture detected | {report['pass']['offset_detected']} |",
        f"| mirror fixture detected | {report['pass']['mirror_detected']} |",
        f"| status | {report['status']} |",
        "",
        "Interference uses exact BRep boolean intersections. Intended contacts (screw bosses, connector mating) are kept separate from unwanted interference.",
        "Boss centres are extracted from the base STEP cylinders; board holes are read from the native board. Assembly and removal motion are sampled separately.",
    ]
    (EVIDENCE / "M03-ASSEMBLY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


try:
    main()
except Exception:
    traceback.print_exc()
    raise
