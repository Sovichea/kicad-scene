"""Heatmap rendering and viewer data for standardized PDN results."""
from __future__ import annotations

import base64
import struct
import zlib
from pathlib import Path

import numpy as np
from shapely.ops import unary_union

from . import geometry, results
from .intent import PdnError

QUANTITIES = (
    ("voltage_drop_mv", "Voltage drop", "mV"),
    ("j_mag_a_per_mm2", "Current density", "A/mm²"),
    ("power_density_w_per_mm2", "Power density", "W/mm²"),
)
# Sequential light-to-dark blue: color conveys magnitude, not net identity.
PALETTE = (
    (0.00, (237, 244, 250)),
    (0.25, (182, 213, 234)),
    (0.50, (107, 174, 214)),
    (0.75, (33, 113, 181)),
    (1.00, (8, 48, 107)),
)


def _color(value):
    value = min(1.0, max(0.0, float(value)))
    for (left_pos, left), (right_pos, right) in zip(PALETTE, PALETTE[1:]):
        if value <= right_pos:
            span = max(right_pos - left_pos, 1e-12)
            t = (value - left_pos) / span
            return tuple(int(round(left[i] + (right[i] - left[i]) * t)) for i in range(3))
    return PALETTE[-1][1]


def png_rgba(rgba: np.ndarray) -> bytes:
    rgba = np.ascontiguousarray(rgba, dtype=np.uint8)
    height, width = rgba.shape[:2]
    raw = b"".join(b"\x00" + rgba[y].tobytes() for y in range(height))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def _active(layer, net_id):
    net_ids = layer["net_ids"]
    coverage = layer["coverage"]
    return (net_ids == net_id) & (coverage > 0.02)


def _finite_values(layer, net_id, quantity):
    values = np.asarray(layer[quantity], dtype=np.float64)
    mask = _active(layer, net_id) & np.isfinite(values)
    return values, mask


def _heatmap(layer, net_id, quantity, vmin, vmax):
    values, mask = _finite_values(layer, net_id, quantity)
    if not np.any(mask):
        return None, None, None
    actual_min = float(np.nanmin(values[mask]))
    actual_max = float(np.nanmax(values[mask]))
    if vmax <= vmin:
        vmax = max(actual_max, vmin + 1e-12)
    normalized = np.zeros_like(values, dtype=np.float64)
    normalized[mask] = (values[mask] - vmin) / (vmax - vmin)
    rgba = np.zeros((*values.shape, 4), dtype=np.uint8)
    positions = np.array([position for position, _ in PALETTE])
    colors = np.array([color for _, color in PALETTE])
    for channel in range(3):
        rgba[..., channel][mask] = np.rint(np.interp(normalized[mask], positions, colors[:, channel])).astype(np.uint8)
    rgba[..., 3][mask] = 255
    return rgba, actual_min, actual_max


def _readout(values, mask, vmin, vmax):
    """Store exact mesh samples, not block averages that leak across gaps."""
    encoded = np.where(mask, values, np.nan).astype("<f4")
    height, width = encoded.shape
    return {
        "encoding": "base64-float32-le",
        "shape": [width, height],
        "step_x": 1, "step_y": 1,
        "values": base64.b64encode(encoded.tobytes(order="C")).decode("ascii"),
        "vmin": float(vmin), "vmax": float(vmax),
    }


def _scale_range(results_data, quantity, net_name):
    """One scale per net/quantity across scenarios and layers."""
    minimum = maximum = 0.0
    for result in results_data:
        for net in result["dc"].get("nets", []):
            if net["name"] != net_name:
                continue
            for layer in result["dc"]["layers"].values():
                values, mask = _finite_values(layer, int(net["id"]), quantity)
                if np.any(mask):
                    minimum = min(minimum, float(np.min(values[mask])))
                    maximum = max(maximum, float(np.max(values[mask])))
    return minimum, max(maximum, minimum + 1e-12)


def _copper_path(board, fills, layer, net):
    """Native mm coordinates, including polygon holes; no mesh enlargement."""
    items = geometry.collect_copper(board, fills, layer, net)
    if not items:
        return ""
    copper = unary_union(items).intersection(board.outline)
    holes = [hole.geometry for hole in board.holes
             if hole.geometry is not None and not hole.geometry.is_empty]
    if holes:
        copper = copper.difference(unary_union(holes))
    def path(shape):
        if shape.is_empty:
            return ""
        if shape.geom_type == "Polygon":
            return " ".join(
                "M " + " L ".join(f"{x:.5f} {y:.5f}" for x, y in ring.coords) + " Z"
                for ring in [shape.exterior, *shape.interiors])
        return " ".join(path(part) for part in getattr(shape, "geoms", []))
    return path(copper)


def build_viewer_data(project, *, board=None, board_path=None, fills=None):
    intent_path = results.intent_path(project)
    try:
        intent = results.load_intent(intent_path)
    except PdnError:
        return {"intent": str(intent_path), "results": [], "outdated": [], "quantities": [
            {"id": q, "label": label, "unit": unit} for q, label, unit in QUANTITIES
        ]}
    discovered = results.discover_results(project)
    if not discovered:
        warnings = []
        if board is None or board_path is None or fills is None:
            board, board_path, _, fills, warnings = geometry.load_board(project, refill=False)
        try:
            results.current_fingerprints(project, board=board, board_path=board_path,
                                         intent=intent, fills=fills)
        except PdnError as exc:
            warnings.append(str(exc))
        return {
            "intent": str(intent_path),
            "results": [],
            "outdated": [],
            "quantities": [{"id": q, "label": label, "unit": unit}
                           for q, label, unit in QUANTITIES],
            "warnings": warnings,
        }
    warnings = []
    if board is None or board_path is None or fills is None:
        board, board_path, _, fills, warnings = geometry.load_board(project)
    try:
        current = results.current_fingerprints(project, board=board, board_path=board_path, intent=intent, fills=fills)
    except PdnError as exc:
        return {
            "intent": str(intent_path),
            "results": [],
            "outdated": [
                {"scenario": item.get("scenario"), "reasons": [str(exc)]}
                for item in discovered
            ],
            "quantities": [{"id": q, "label": label, "unit": unit} for q, label, unit in QUANTITIES],
            "warnings": [str(exc)],
        }
    fresh = []
    outdated = []
    for item in discovered:
        if "summary" not in item:
            outdated.append({"scenario": item["scenario"], "reasons": [item.get("error", "unreadable result")]})
            continue
        summary = item["summary"]
        if summary.get("status") == "failed":
            outdated.append({
                "scenario": item["scenario"],
                "path": item["path"],
                "reasons": [summary.get("error") or "solver failed"],
                "status": "failed",
            })
            continue
        freshness = results.result_freshness(summary, current)
        if not freshness["fresh"]:
            outdated.append({
                "scenario": item["scenario"],
                "path": item["path"],
                "reasons": freshness["reasons"],
                "status": summary.get("status", "unknown"),
            })
            continue
        try:
            dc = results.load_dc(Path(item["directory"]) / "dc.json")
        except PdnError as exc:
            outdated.append({"scenario": item["scenario"], "reasons": [str(exc)]})
            continue
        fresh.append({
            "scenario": item["scenario"],
            "path": item["path"],
            "summary": summary,
            "dc": dc,
            "freshness": freshness,
        })
    order = {scenario["id"]: index for index, scenario in enumerate(intent.get("scenarios") or [])}
    fresh.sort(key=lambda item: order.get(item["scenario"], 999))
    outdated.sort(key=lambda item: order.get(item.get("scenario"), 999))
    net_names = {net["name"] for item in fresh for net in item["dc"].get("nets", [])}
    scale = {(quantity, net): _scale_range(fresh, quantity, net)
             for quantity, _, _ in QUANTITIES for net in net_names}
    copper_paths = {}
    viewer_results = []
    for item in fresh:
        dc = item["dc"]
        summary = item["summary"]
        images = {}
        for layer_name, layer in dc["layers"].items():
            for net in dc.get("nets", []):
                net_id = int(net["id"])
                for quantity, label, unit in QUANTITIES:
                    low, high = scale[quantity, net["name"]]
                    rgba, actual_min, actual_max = _heatmap(layer, net_id, quantity, low, high)
                    if rgba is None:
                        continue
                    values, mask = _finite_values(layer, net_id, quantity)
                    readout = _readout(values, mask, low, high)
                    copper_key = f"{layer_name}|{net['name']}"
                    if copper_key not in copper_paths:
                        copper_paths[copper_key] = _copper_path(board, fills, layer_name, net["name"])
                    readout["cell_mm"] = float(dc["mesh"]["cell_mm"])
                    readout["origin_mm"] = list(dc["mesh"]["origin_mm"])
                    key = f"{quantity}|{layer_name}|{net['name']}"
                    images[key] = {
                        "png": "data:image/png;base64," + base64.b64encode(png_rgba(rgba)).decode("ascii"),
                        "min": actual_min,
                        "max": actual_max,
                        "scale_min": low,
                        "scale_max": high,
                        "unit": unit,
                        "readout": readout,
                    }
        viewer_results.append({
            "scenario": item["scenario"],
            "summary": summary,
            "mesh": dc["mesh"],
            "nets": dc.get("nets", []),
            "layers": list(dc["layers"].keys()),
            "terminals": dc.get("terminals", []),
            "vias": dc.get("vias", [])[:20],
            "bottlenecks": dc.get("bottlenecks", [])[:20],
            "warnings": dc.get("warnings", []),
            "images": images,
        })
    return {
        "intent": str(results.intent_path(project)),
        "results": viewer_results,
        "copper_paths": copper_paths,
        "outdated": outdated,
        "quantities": [{"id": q, "label": label, "unit": unit} for q, label, unit in QUANTITIES],
        "fingerprints": current,
        "warnings": warnings,
    }
