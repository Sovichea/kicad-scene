"""Actual filled-copper extraction and structured-grid PDN mesh."""
from __future__ import annotations

import hashlib
import json
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from shapely import contains_xy
from shapely.ops import unary_union

from .. import constraint_bundle, pcb_model, zone_fill
from .intent import PdnError, find_pad, load_intent

DEFAULT_COVERAGE_THRESHOLD = 0.02
DEFAULT_MIXED_THRESHOLD = 0.10


@dataclass
class Mesh:
    origin: tuple[float, float]
    cell_mm: float
    samples: int
    shape: tuple[int, int]
    layers: list[str]
    net_names: list[str]
    net_ids: dict[str, int]
    coverage: dict[str, np.ndarray]
    net_index: dict[str, np.ndarray]
    node_index: dict[str, np.ndarray]
    node_layer: np.ndarray
    node_ix: np.ndarray
    node_iy: np.ndarray
    edge_i: np.ndarray
    edge_j: np.ndarray
    edge_g: np.ndarray
    edge_kind: list[str]
    edge_id: list[str | None]
    edge_net: np.ndarray
    terminals: list[dict] = field(default_factory=list)
    barrels: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    min_feature_mm: float | None = None
    thickness_mm: dict[str, float] = field(default_factory=dict)

    @property
    def node_count(self) -> int:
        return len(self.node_layer)


def resolve_project(project="."):
    requested = Path(project).expanduser().resolve()
    if requested.is_dir():
        projects = sorted(requested.glob("*.kicad_pro"))
        if len(projects) > 1:
            raise PdnError("multiple KiCad projects in this directory; specify a .kicad_pro")
        if not projects:
            raise PdnError(f"no .kicad_pro found in {requested}")
        project_path = projects[0]
    elif requested.is_file() and requested.suffix.lower() == ".kicad_pro":
        project_path = requested
    elif requested.is_file() and requested.suffix.lower() in (".kicad_pcb", ".json"):
        project_path = requested.with_suffix(".kicad_pro")
        if not project_path.is_file():
            # Internal pcb-geometry JSON is a supported analysis input without a project.
            return requested.parent, None, requested
    else:
        raise PdnError(f"expected a project directory or .kicad_pro: {requested}")
    board_path = project_path.with_suffix(".kicad_pcb")
    if not board_path.is_file():
        boards = sorted(project_path.parent.glob("*.kicad_pcb"))
        if len(boards) == 1:
            board_path = boards[0]
        else:
            raise PdnError(f"no unambiguous .kicad_pcb beside {project_path.name}")
    return project_path.parent, project_path, board_path


def _normalize_fills(fills):
    result = {}
    for zone_id, layers in (fills or {}).items():
        result[zone_id] = {}
        for layer, value in (layers or {}).items():
            result[zone_id][layer] = list(value) if isinstance(value, (list, tuple)) else [value]
    return result


def stored_fills(board):
    fills = {}
    for zone in board.zones:
        if zone.keepout:
            continue
        layers = {}
        for fill, layer in zip(zone.fills, zone.fill_layers):
            if fill is not None and not fill.is_empty:
                layers.setdefault(layer, []).append(fill)
        if layers:
            fills[zone.id] = layers
    return fills


def load_board(project=".", *, refill=True):
    directory, project_path, board_path = resolve_project(project)
    warnings = []
    if board_path.suffix.lower() == ".kicad_pcb" and refill:
        try:
            board, resolver = constraint_bundle.resolver_context(board_path)
            report = zone_fill.fill(board, resolver)
            fills = _normalize_fills(report.fills)
            if report.findings:
                for finding in report.findings:
                    if finding.severity in ("error", "warning"):
                        warnings.append(f"zone fill: {finding.message}")
        except Exception as exc:
            raise PdnError(f"could not refill native zones: {exc}") from exc
    else:
        board = pcb_model.load(board_path)
        fills = stored_fills(board)
        if refill and any(not zone.keepout and zone.id not in fills for zone in board.zones):
            try:
                _, resolver = constraint_bundle.resolver_context(board_path)
                report = zone_fill.fill(board, resolver)
                fills = _normalize_fills(report.fills)
                warnings.append("stored zone fills were missing; zones were refilled in memory")
            except Exception as exc:
                warnings.append(f"could not refill stored zones: {exc}")
    return board, board_path, project_path, fills, warnings


def board_fingerprint(board_path: Path) -> str:
    return hashlib.sha256(Path(board_path).read_bytes()).hexdigest()


def fill_fingerprint(fills: dict) -> str:
    digest = hashlib.sha256()
    for zone_id in sorted(fills, key=str):
        layers = fills[zone_id]
        for layer in sorted(layers, key=str):
            for geometry in layers[layer]:
                if geometry is None or geometry.is_empty:
                    continue
                digest.update(str(zone_id).encode("utf-8"))
                digest.update(layer.encode("utf-8"))
                digest.update(struct.pack("<d", round(float(geometry.area), 6)))
                digest.update(geometry.wkb)
    return digest.hexdigest()


def layer_thickness_mm(board, intent) -> dict[str, float]:
    overrides = (intent.get("stackup") or {}).get("copper_thickness_mm") or {}
    stack = {}
    for entry in board.stackup:
        if str(entry.get("type", "")).lower() == "copper" and entry.get("thickness_mm"):
            stack[str(entry.get("name"))] = float(entry["thickness_mm"])
    result = {}
    for layer in board.copper_layers:
        value = overrides.get(layer, stack.get(layer))
        if value is None:
            raise PdnError(
                f"copper thickness is not defined for {layer}; add stackup.copper_thickness_mm to the intent"
            )
        result[layer] = float(value)
    return result


def layer_z_mm(board, intent) -> dict[str, float]:
    overrides = (intent.get("stackup") or {}).get("layer_z_mm") or {}
    if overrides:
        result = {layer: float(overrides[layer]) for layer in board.copper_layers if layer in overrides}
        missing = [layer for layer in board.copper_layers if layer not in result]
        if missing:
            raise PdnError("stackup.layer_z_mm is missing layers: " + ", ".join(missing))
        return result
    if not board.stackup:
        raise PdnError("board has no stackup; add stackup.layer_z_mm or stackup.copper_thickness_mm to the intent")
    z = 0.0
    result = {}
    for entry in board.stackup:
        thickness = float(entry.get("thickness_mm") or 0.0)
        if str(entry.get("type", "")).lower() == "copper":
            result[str(entry.get("name"))] = z + thickness / 2.0
        z += thickness
    missing = [layer for layer in board.copper_layers if layer not in result]
    if missing:
        raise PdnError("stackup does not define copper layers: " + ", ".join(missing))
    return result


def stackup_fingerprint(board, intent, thickness, z_positions) -> str:
    payload = {
        "board_stackup": board.stackup,
        "board_thickness_mm": board.thickness_mm,
        "board_material": board.material,
        "copper_thickness_mm": thickness,
        "layer_z_mm": z_positions,
        "intent_material": (intent.get("material") or {}),
        "intent_stackup": (intent.get("stackup") or {}),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def collect_copper(board, fills, layer: str, net: str):
    geometries = []
    for pad in board.pads:
        if pad.net == net and layer in pad.layers and pad.geometry is not None and not pad.geometry.is_empty:
            geometries.append(pad.geometry)
    for track in board.tracks:
        if track.net == net and track.layer == layer and track.geometry is not None and not track.geometry.is_empty:
            geometries.append(track.geometry)
    for zone in board.zones:
        if zone.keepout or zone.net != net:
            continue
        if layer not in zone.layers:
            continue
        for geometry in (fills.get(zone.id) or {}).get(layer, []):
            if geometry is not None and not geometry.is_empty:
                geometries.append(geometry)
        if zone.id not in fills:
            for fill, fill_layer in zip(zone.fills, zone.fill_layers):
                if fill_layer == layer and fill is not None and not fill.is_empty:
                    geometries.append(fill)
    for via in board.vias:
        if via.net == net and layer in via.layers and via.geometry is not None and not via.geometry.is_empty:
            geometries.append(via.geometry)
    return geometries


def _rasterize(geometry, origin, cell_mm, shape, samples):
    nx, ny = shape
    if geometry is None or geometry.is_empty:
        return np.zeros((ny, nx), dtype=np.float32)
    sub = cell_mm / samples
    xs = origin[0] + (np.arange(nx * samples) + 0.5) * sub
    ys = origin[1] + (np.arange(ny * samples) + 0.5) * sub
    mask = np.zeros((ny * samples, nx * samples), dtype=bool)
    for start in range(0, len(ys), 256):
        yy = ys[start:start + 256]
        xx, YY = np.meshgrid(xs, yy)
        mask[start:start + len(yy)] = contains_xy(geometry, xx, YY)
    return mask.reshape(ny, samples, nx, samples).mean(axis=(1, 3)).astype(np.float32)


def _find_cell_node(mesh: Mesh, x, y, net_id, layers, *, radius=2):
    for layer in layers:
        index = mesh.node_index.get(layer)
        if index is None:
            continue
        ix = int(math.floor((x - mesh.origin[0]) / mesh.cell_mm))
        iy = int(math.floor((y - mesh.origin[1]) / mesh.cell_mm))
        best = None
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                xx, yy = ix + dx, iy + dy
                if not (0 <= xx < mesh.shape[0] and 0 <= yy < mesh.shape[1]):
                    continue
                node = int(index[yy, xx])
                if node < 0 or mesh.net_index[layer][yy, xx] != net_id:
                    continue
                distance = dx * dx + dy * dy
                if best is None or distance < best[0]:
                    best = (distance, node, layer, (xx, yy))
        if best is not None:
            return best[1], best[2], best[3]
    return None


def _barrel_resistance_ohm(drill_mm, length_mm, sigma, plating_mm):
    if drill_mm <= 0 or length_mm <= 0:
        return None
    outer = drill_mm / 2.0 + plating_mm
    inner = drill_mm / 2.0
    area_mm2 = math.pi * (outer * outer - inner * inner)
    if area_mm2 <= 0:
        return None
    rho_mm = 1.0e3 / sigma
    return rho_mm * length_mm / area_mm2


def build_mesh(board, fills, intent, scenario, *, cell_mm=None, samples=None) -> Mesh:
    mesh_cfg = intent.get("mesh") or {}
    cell_mm = float(cell_mm if cell_mm is not None else mesh_cfg.get("cell_mm", 0.5))
    samples = int(samples if samples is not None else mesh_cfg.get("samples_per_cell", 4))
    if cell_mm <= 0 or samples < 1:
        raise PdnError("invalid mesh cell or samples")
    sigma = float((intent.get("material") or {}).get("copper_conductivity_s_per_m", 5.8e7))
    temp = float(intent.get("temperature_c", 25.0))
    alpha = float((intent.get("material") or {}).get("temperature_coefficient_per_c", 0.00393))
    sigma = sigma / (1.0 + alpha * (temp - 20.0))
    plating = float((intent.get("material") or {}).get("plating_thickness_mm", 0.025))
    thickness = layer_thickness_mm(board, intent)
    z_positions = layer_z_mm(board, intent)
    if board.outline is None or board.outline.is_empty:
        raise PdnError("PDN analysis requires a closed board outline")
    minx, miny, maxx, maxy = board.outline.bounds
    nx = max(1, int(math.ceil((maxx - minx) / cell_mm)))
    ny = max(1, int(math.ceil((maxy - miny) / cell_mm)))
    origin = (minx, miny)
    shape = (nx, ny)
    array_shape = (ny, nx)
    layers = list(board.copper_layers)
    net_names = sorted({rail["net"] for rail in scenario["rails"]} | {rail["ground_net"] for rail in scenario["rails"]})
    net_ids = {name: index for index, name in enumerate(net_names)}
    warnings = []
    if any((not zone.keepout) and zone.id not in fills for zone in board.zones):
        warnings.append("some copper zones have no stored fill; PDN uses the available filled copper")

    coverage = {}
    net_index = {}
    mixed_total = 0
    for layer in layers:
        per_net = {}
        for net in net_names:
            items = collect_copper(board, fills, layer, net)
            geometry = unary_union(items) if items else None
            per_net[net] = _rasterize(geometry, origin, cell_mm, shape, samples)
        best = np.zeros(array_shape, dtype=np.float32)
        index = np.full(array_shape, -1, dtype=np.int16)
        overlap = np.zeros(array_shape, dtype=np.int16)
        for net, cov in per_net.items():
            better = cov > best
            index[better] = net_ids[net]
            best[better] = cov[better]
            overlap += (cov > DEFAULT_MIXED_THRESHOLD).astype(np.int16)
        active = best > DEFAULT_COVERAGE_THRESHOLD
        index[~active] = -1
        mixed_total += int(np.count_nonzero((overlap > 1) & active))
        coverage[layer] = np.where(active, best, 0.0).astype(np.float32)
        net_index[layer] = index
    if mixed_total:
        warnings.append(f"{mixed_total} grid cells contain more than one net above {DEFAULT_MIXED_THRESHOLD:.0%} coverage")

    node_index = {}
    node_layer = []
    node_ix = []
    node_iy = []
    next_node = 0
    for layer_number, layer in enumerate(layers):
        index = np.full(array_shape, -1, dtype=np.int32)
        active = net_index[layer] >= 0
        iy, ix = np.nonzero(active)
        if len(ix):
            ids = np.arange(next_node, next_node + len(ix), dtype=np.int32)
            index[iy, ix] = ids
            node_layer.extend([layer_number] * len(ix))
            node_ix.extend(ix.tolist())
            node_iy.extend(iy.tolist())
            next_node += len(ix)
        node_index[layer] = index

    mesh = Mesh(
        origin=origin,
        cell_mm=cell_mm,
        samples=samples,
        shape=shape,
        layers=layers,
        net_names=net_names,
        net_ids=net_ids,
        coverage=coverage,
        net_index=net_index,
        node_index=node_index,
        node_layer=np.asarray(node_layer, dtype=np.int16),
        node_ix=np.asarray(node_ix, dtype=np.int32),
        node_iy=np.asarray(node_iy, dtype=np.int32),
        edge_i=np.empty(0, dtype=np.int32),
        edge_j=np.empty(0, dtype=np.int32),
        edge_g=np.empty(0, dtype=np.float64),
        edge_kind=[],
        edge_id=[],
        edge_net=np.empty(0, dtype=np.int16),
        warnings=warnings,
        thickness_mm=thickness,
    )

    edge_i, edge_j, edge_g, edge_net = [], [], [], []
    for layer in layers:
        index = mesh.node_index[layer]
        net = mesh.net_index[layer]
        cov = mesh.coverage[layer]
        t_m = thickness[layer] / 1000.0
        same = (net[:, :-1] >= 0) & (net[:, :-1] == net[:, 1:])
        g = sigma * t_m * np.minimum(cov[:, :-1], cov[:, 1:])
        mask = same & (g > 0)
        edge_i.append(index[:, :-1][mask])
        edge_j.append(index[:, 1:][mask])
        edge_g.append(g[mask])
        edge_net.append(net[:, :-1][mask])
        same = (net[:-1, :] >= 0) & (net[:-1, :] == net[1:, :])
        g = sigma * t_m * np.minimum(cov[:-1, :], cov[1:, :])
        mask = same & (g > 0)
        edge_i.append(index[:-1, :][mask])
        edge_j.append(index[1:, :][mask])
        edge_g.append(g[mask])
        edge_net.append(net[:-1, :][mask])
    if edge_i:
        mesh.edge_i = np.concatenate(edge_i).astype(np.int32)
        mesh.edge_j = np.concatenate(edge_j).astype(np.int32)
        mesh.edge_g = np.concatenate(edge_g).astype(np.float64)
        mesh.edge_net = np.concatenate(edge_net).astype(np.int16)
        mesh.edge_kind = ["sheet"] * len(mesh.edge_i)
        mesh.edge_id = [None] * len(mesh.edge_i)

    # Barrel connections for vias and plated through-hole pads.
    seen_barrels = set()
    barrel_i, barrel_j, barrel_g, barrel_ids, barrel_nets = [], [], [], [], []
    barrel_records = []
    for kind, items in (("via", board.vias), ("pad", [pad for pad in board.pads if pad.plated and pad.drill_mm > 0])):
        for item in items:
            net = item.net
            if net not in net_ids:
                continue
            participating = [layer for layer in layers if layer in item.layers]
            if len(participating) < 2:
                continue
            nodes = []
            for layer in participating:
                found = _find_cell_node(mesh, item.at[0], item.at[1], net_ids[net], [layer])
                if found is not None:
                    nodes.append((layer, found[0]))
            if len(nodes) < 2:
                mesh.warnings.append(f"{kind} {item.id} has no resolvable copper node on at least two layers")
                continue
            nodes.sort(key=lambda row: z_positions[row[0]])
            drill = float(item.drill if kind == "via" else item.drill_mm)
            for (layer_a, node_a), (layer_b, node_b) in zip(nodes, nodes[1:]):
                key = (round(item.at[0], 3), round(item.at[1], 3), net, layer_a, layer_b)
                if key in seen_barrels:
                    continue
                seen_barrels.add(key)
                resistance = _barrel_resistance_ohm(drill, abs(z_positions[layer_b] - z_positions[layer_a]), sigma, plating)
                if resistance is None or resistance <= 0:
                    continue
                barrel_i.append(node_a)
                barrel_j.append(node_b)
                barrel_g.append(1.0 / resistance)
                barrel_ids.append(str(item.id))
                barrel_nets.append(net_ids[net])
                barrel_records.append({
                    "id": str(item.id), "kind": kind, "net": net, "at": list(item.at),
                    "layers": [layer_a, layer_b], "resistance_ohm": resistance,
                })
    if barrel_i:
        mesh.edge_i = np.concatenate([mesh.edge_i, np.asarray(barrel_i, dtype=np.int32)])
        mesh.edge_j = np.concatenate([mesh.edge_j, np.asarray(barrel_j, dtype=np.int32)])
        mesh.edge_g = np.concatenate([mesh.edge_g, np.asarray(barrel_g, dtype=np.float64)])
        mesh.edge_net = np.concatenate([mesh.edge_net, np.asarray(barrel_nets, dtype=np.int16)])
        mesh.edge_kind.extend(["barrel"] * len(barrel_i))
        mesh.edge_id.extend(barrel_ids)
    mesh.barrels = barrel_records

    # Resolve physical terminals.
    for rail in scenario["rails"]:
        net, ground = rail["net"], rail["ground_net"]
        if net not in net_ids or ground not in net_ids:
            raise PdnError(f"rail {rail['id']} nets are missing from the PDN mesh")
        for source in rail["sources"]:
            pad = find_pad(board, source, role="source")
            ground_spec = {
                "ref": source.get("ground_ref"), "pin": source.get("ground_pin"),
                "pad": source.get("ground_pad"),
            }
            ground_pad = find_pad(board, ground_spec, role="source ground")
            node = _find_cell_node(mesh, pad.at[0], pad.at[1], net_ids[net], [layer for layer in layers if layer in pad.layers])
            ground_node = _find_cell_node(mesh, ground_pad.at[0], ground_pad.at[1], net_ids[ground], [layer for layer in layers if layer in ground_pad.layers])
            if node is None or ground_node is None:
                raise PdnError(f"source terminal {pad.id} or its ground has no resolved copper node")
            mesh.terminals.append({
                "role": "source", "rail": rail["id"], "id": str(source.get("id") or pad.id),
                "pad": pad.id, "ground_pad": ground_pad.id, "net": net, "ground_net": ground,
                "node": node[0], "ground_node": ground_node[0], "at": list(pad.at),
                "ground_at": list(ground_pad.at), "layer": node[1], "ground_layer": ground_node[1],
                "voltage_v": float(source["voltage_v"]), "provenance": source.get("provenance"),
                "status": source.get("status", "provisional"),
            })
        for load in rail["loads"]:
            pad = find_pad(board, load, role="load")
            ground_spec = {
                "ref": load.get("ground_ref"), "pin": load.get("ground_pin"),
                "pad": load.get("ground_pad"),
            }
            ground_pad = find_pad(board, ground_spec, role="load ground")
            node = _find_cell_node(mesh, pad.at[0], pad.at[1], net_ids[net], [layer for layer in layers if layer in pad.layers])
            ground_node = _find_cell_node(mesh, ground_pad.at[0], ground_pad.at[1], net_ids[ground], [layer for layer in layers if layer in ground_pad.layers])
            if node is None or ground_node is None:
                raise PdnError(f"load terminal {pad.id} or its ground has no resolved copper node")
            budget = load.get("max_drop_mv")
            if budget is None:
                budget = rail.get("max_drop_mv")
            mesh.terminals.append({
                "role": "load", "rail": rail["id"], "id": str(load.get("id") or pad.id),
                "pad": pad.id, "ground_pad": ground_pad.id, "net": net, "ground_net": ground,
                "node": node[0], "ground_node": ground_node[0], "at": list(pad.at),
                "ground_at": list(ground_pad.at), "layer": node[1], "ground_layer": ground_node[1],
                "current_a": float(load["current_a"]), "max_drop_mv": float(budget),
                "provenance": load.get("provenance"), "status": load.get("status", "provisional"),
            })

    widths = [track.width for track in board.tracks if track.width > 0]
    mesh.min_feature_mm = min(widths) if widths else None
    if mesh.min_feature_mm is not None and mesh.min_feature_mm < cell_mm * 0.5:
        mesh.warnings.append(
            f"minimum track width {mesh.min_feature_mm:.3f} mm is below half the {cell_mm:.3f} mm mesh cell; "
            "sub-cell coverage is approximate"
        )
    return mesh
