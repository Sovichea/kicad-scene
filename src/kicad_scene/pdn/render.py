"""Heatmap rendering and viewer data for standardized PDN results."""
from __future__ import annotations

import base64
import math
import struct
import zlib
from pathlib import Path

import numpy as np

from . import geometry, results
from .intent import PdnError

QUANTITIES = (
    ("voltage_drop_mv", "Voltage drop", "mV"),
    ("j_mag_a_per_mm2", "Current density", "A/mm²"),
    ("power_density_w_per_mm2", "Power density", "W/mm²"),
)
PALETTE = (
    (0.00, (18, 28, 84)),
    (0.20, (20, 92, 160)),
    (0.40, (20, 160, 150)),
    (0.60, (80, 180, 90)),
    (0.78, (235, 195, 45)),
    (1.00, (196, 40, 32)),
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
    values = layer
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
    for y, x in zip(*np.nonzero(mask)):
        color = _color(normalized[y, x])
        rgba[y, x] = (*color, 210)
    return rgba, actual_min, actual_max


def _readout(values, mask, vmin, vmax, *, target=120):
    height, width = values.shape
    step_y = max(1, int(math.ceil(height / target)))
    step_x = max(1, int(math.ceil(width / target)))
    out_h = int(math.ceil(height / step_y))
    out_w = int(math.ceil(width / step_x))
    encoded = np.full((out_h, out_w), -32768, dtype=np.int16)
    for oy in range(out_h):
        for ox in range(out_w):
            block = values[oy * step_y:(oy + 1) * step_y, ox * step_x:(ox + 1) * step_x]
            block_mask = mask[oy * step_y:(oy + 1) * step_y, ox * step_x:(ox + 1) * step_x]
            if not np.any(block_mask):
                continue
            value = float(np.nanmean(block[block_mask]))
            scaled = (value - vmin) / max(vmax - vmin, 1e-12)
            encoded[oy, ox] = int(round(min(32766, max(0, scaled * 32766))))
    return {
        "encoding": "base64-int16",
        "shape": [out_w, out_h],
        "step_x": step_x,
        "step_y": step_y,
        "cell_mm": None,
        "values": base64.b64encode(encoded.tobytes(order="C")).decode("ascii"),
        "vmin": float(vmin),
        "vmax": float(vmax),
    }


def _scale_max(results_data, quantity):
    maximum = 0.0
    for result in results_data:
        for net in result["dc"].get("nets", []):
            for layer in result["dc"]["layers"].values():
                values, mask = _finite_values(layer, int(net["id"]), quantity)
                if np.any(mask):
                    maximum = max(maximum, float(np.nanmax(values[mask])))
    return maximum if maximum > 0 else 1.0


def build_viewer_data(project, *, board=None, board_path=None, fills=None):
    try:
        intent = results.load_intent(results.intent_path(project))
    except PdnError:
        return {"intent": str(results.intent_path(project)), "results": [], "outdated": [], "quantities": [
            {"id": q, "label": label, "unit": unit} for q, label, unit in QUANTITIES
        ]}
    warnings = []
    if board is None or board_path is None or fills is None:
        board, board_path, _, fills, warnings = geometry.load_board(project)
    try:
        current = results.current_fingerprints(project, board=board, board_path=board_path, intent=intent, fills=fills)
    except PdnError as exc:
        return {
            "intent": str(results.intent_path(project)),
            "results": [],
            "outdated": [
                {"scenario": item.get("scenario"), "reasons": [str(exc)]}
                for item in results.discover_results(project)
            ],
            "quantities": [{"id": q, "label": label, "unit": unit} for q, label, unit in QUANTITIES],
            "warnings": [str(exc)],
        }
    fresh = []
    outdated = []
    for item in results.discover_results(project):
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
    scale = {quantity: _scale_max(fresh, quantity) for quantity, _, _ in QUANTITIES}
    viewer_results = []
    for item in fresh:
        dc = item["dc"]
        summary = item["summary"]
        images = {}
        for layer_name, layer in dc["layers"].items():
            for net in dc.get("nets", []):
                net_id = int(net["id"])
                for quantity, label, unit in QUANTITIES:
                    rgba, actual_min, actual_max = _heatmap(layer, net_id, quantity, 0.0, scale[quantity])
                    if rgba is None:
                        continue
                    values, mask = _finite_values(layer, net_id, quantity)
                    readout = _readout(values, mask, 0.0, scale[quantity])
                    readout["cell_mm"] = float(dc["mesh"]["cell_mm"])
                    readout["origin_mm"] = list(dc["mesh"]["origin_mm"])
                    key = f"{quantity}|{layer_name}|{net['name']}"
                    images[key] = {
                        "png": "data:image/png;base64," + base64.b64encode(png_rgba(rgba)).decode("ascii"),
                        "min": actual_min,
                        "max": actual_max,
                        "scale_max": scale[quantity],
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
        "outdated": outdated,
        "quantities": [{"id": q, "label": label, "unit": unit} for q, label, unit in QUANTITIES],
        "fingerprints": current,
        "warnings": warnings,
    }
