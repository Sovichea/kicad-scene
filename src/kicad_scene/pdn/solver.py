"""Thin-sheet DC PDN solver with explicit ground returns and barrel vias."""
from __future__ import annotations

import math
import time
from collections import defaultdict

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix, diags
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import cg, spsolve

from .intent import PdnError
from .geometry import Mesh

SOLVER_NAME = "kicad-scene-dc-mesh"
SOLVER_VERSION = "1"


def _system(mesh: Mesh):
    n = mesh.node_count
    if n == 0:
        raise PdnError("PDN mesh has no conducting nodes")
    i = mesh.edge_i
    j = mesh.edge_j
    g = mesh.edge_g
    diagonal = np.bincount(i, weights=g, minlength=n) + np.bincount(j, weights=g, minlength=n)
    rows = np.concatenate([i, j, np.arange(n, dtype=np.int32)])
    cols = np.concatenate([j, i, np.arange(n, dtype=np.int32)])
    data = np.concatenate([-g, -g, diagonal])
    matrix = coo_matrix((data, (rows, cols)), shape=(n, n)).tocsr()
    return matrix


def _solve_component(matrix, component_nodes, fixed, injections):
    nodes = np.asarray(component_nodes, dtype=np.int64)
    fixed_nodes = np.asarray([node for node in nodes if node in fixed], dtype=np.int64)
    free_nodes = np.asarray([node for node in nodes if node not in fixed], dtype=np.int64)
    voltage = np.zeros(matrix.shape[0], dtype=np.float64)
    if not len(fixed_nodes):
        voltage[nodes] = np.nan
        if np.any(np.abs(injections[nodes]) > 1e-12):
            return voltage, "disconnected", 0.0
        return voltage, "isolated", 0.0
    fixed_v = np.asarray([fixed[node] for node in fixed_nodes], dtype=np.float64)
    voltage[fixed_nodes] = fixed_v
    if not len(free_nodes):
        return voltage, "ok", 0.0
    sub = matrix[free_nodes][:, free_nodes]
    rhs = injections[free_nodes].astype(np.float64, copy=True)
    if len(fixed_nodes):
        rhs -= matrix[free_nodes][:, fixed_nodes] @ fixed_v
    diagonal = sub.diagonal()
    diagonal = np.where(np.abs(diagonal) > 1e-18, diagonal, 1.0)
    precond = diags(1.0 / diagonal)
    maxiter = max(1000, min(80_000, 8 * len(free_nodes)))
    solution, info = cg(sub, rhs, rtol=1e-10, atol=1e-13, maxiter=maxiter, M=precond)
    if info != 0 or not np.all(np.isfinite(solution)):
        if len(free_nodes) <= 120_000:
            solution = spsolve(sub, rhs)
        else:
            raise PdnError(f"DC solver did not converge on a {len(free_nodes)}-node component (info={info})")
    voltage[free_nodes] = solution
    return voltage, "ok", float(info)


def _components(matrix):
    return connected_components(matrix, directed=False, return_labels=True)


def _cell_fields(mesh: Mesh, voltage: np.ndarray, edge_current: np.ndarray, sigma: float,
                 thickness: dict, references: dict, ground_nets):
    layers = {}
    shape = (mesh.shape[1], mesh.shape[0])
    edge_kind = np.asarray(mesh.edge_kind)
    sheet = edge_kind == "sheet"
    edge_i = mesh.edge_i[sheet]
    edge_j = mesh.edge_j[sheet]
    current = np.where(np.isfinite(edge_current[sheet]), edge_current[sheet], 0.0)
    for layer_number, layer in enumerate(mesh.layers):
        net_ids = mesh.net_index[layer].astype(np.int16)
        coverage = mesh.coverage[layer].astype(np.float32)
        values = np.full(shape, np.nan, dtype=np.float64)
        index = mesh.node_index[layer]
        active = index >= 0
        if np.any(active):
            values[active] = voltage[index[active]]
        t_m = thickness[layer] / 1000.0
        jx_sum = np.zeros(shape, dtype=np.float64)
        jy_sum = np.zeros(shape, dtype=np.float64)
        jx_count = np.zeros(shape, dtype=np.float64)
        jy_count = np.zeros(shape, dtype=np.float64)
        mask = (mesh.node_layer[edge_i] == layer_number) & (mesh.node_layer[edge_j] == layer_number)
        ii, jj, cur = edge_i[mask], edge_j[mask], current[mask]
        if len(ii):
            ix_i, iy_i = mesh.node_ix[ii], mesh.node_iy[ii]
            ix_j, iy_j = mesh.node_ix[jj], mesh.node_iy[jj]
            cov_i = coverage[iy_i, ix_i]
            cov_j = coverage[iy_j, ix_j]
            area = t_m * mesh.cell_mm * 1.0e3 * np.maximum(np.minimum(cov_i, cov_j), 0.02)
            density = cur / area
            dx = ix_j - ix_i
            dy = iy_j - iy_i
            horizontal = dx != 0
            if np.any(horizontal):
                values_x = density[horizontal] * np.sign(dx[horizontal])
                np.add.at(jx_sum, (iy_i[horizontal], ix_i[horizontal]), values_x)
                np.add.at(jx_sum, (iy_j[horizontal], ix_j[horizontal]), values_x)
                np.add.at(jx_count, (iy_i[horizontal], ix_i[horizontal]), 1.0)
                np.add.at(jx_count, (iy_j[horizontal], ix_j[horizontal]), 1.0)
            vertical = dy != 0
            if np.any(vertical):
                values_y = density[vertical] * np.sign(dy[vertical])
                np.add.at(jy_sum, (iy_i[vertical], ix_i[vertical]), values_y)
                np.add.at(jy_sum, (iy_j[vertical], ix_j[vertical]), values_y)
                np.add.at(jy_count, (iy_i[vertical], ix_i[vertical]), 1.0)
                np.add.at(jy_count, (iy_j[vertical], ix_j[vertical]), 1.0)
        jx = jx_sum / np.maximum(jx_count, 1.0)
        jy = jy_sum / np.maximum(jy_count, 1.0)
        jmag = np.hypot(jx, jy)
        power = (jmag * 1.0e6) ** 2 / sigma * t_m / 1.0e6
        valid = np.isfinite(values) & (net_ids >= 0)
        reference = np.zeros(shape, dtype=np.float64)
        polarity = np.ones(shape, dtype=np.float64)
        for net_id, net_name in enumerate(mesh.net_names):
            net_mask = net_ids == net_id
            reference[net_mask] = references.get(net_name, 0.0)
            polarity[net_mask] = 1.0 if net_name in ground_nets else -1.0
        drop_mv = np.where(valid, polarity * (values - reference) * 1000.0, np.nan)
        layers[layer] = {
            "net_ids": net_ids,
            "coverage": coverage,
            "voltage_v": values.astype(np.float32),
            "voltage_drop_mv": drop_mv.astype(np.float32),
            "j_mag_a_per_mm2": np.where(valid, jmag, np.nan).astype(np.float32),
            "j_x_a_per_mm2": np.where(valid, jx, np.nan).astype(np.float32),
            "j_y_a_per_mm2": np.where(valid, jy, np.nan).astype(np.float32),
            "power_density_w_per_mm2": np.where(valid, power, np.nan).astype(np.float32),
        }
    return layers


def solve_mesh(mesh: Mesh, intent, scenario):
    """Solve one mesh and return a complete DC result payload."""
    sigma = float((intent.get("material") or {}).get("copper_conductivity_s_per_m", 5.8e7))
    temp = float(intent.get("temperature_c", 25.0))
    alpha = float((intent.get("material") or {}).get("temperature_coefficient_per_c", 0.00393))
    sigma = sigma / (1.0 + alpha * (temp - 20.0))
    thickness = mesh.thickness_mm
    if not thickness:
        raise PdnError("mesh is missing copper thickness metadata")
    matrix = _system(mesh)
    fixed = {}
    injections = np.zeros(mesh.node_count, dtype=np.float64)
    terminal_nodes = []
    rail_voltage = {}
    references = {}
    ground_nets = set()
    for rail in scenario["rails"]:
        source_voltage = max(float(source["voltage_v"]) for source in rail["sources"])
        rail_voltage[rail["id"]] = source_voltage
        references[rail["net"]] = source_voltage
        references[rail["ground_net"]] = 0.0
        ground_nets.add(rail["ground_net"])
        for terminal in mesh.terminals:
            if terminal["rail"] != rail["id"]:
                continue
            if terminal["role"] == "source":
                node = terminal["node"]
                if node in fixed and abs(fixed[node] - terminal["voltage_v"]) > 1e-12:
                    raise PdnError(f"source conflict at node {node}: {fixed[node]} V vs {terminal['voltage_v']} V")
                fixed[node] = float(terminal["voltage_v"])
                fixed[terminal["ground_node"]] = 0.0
            else:
                # A load is a current sink at the supply terminal and a source at the return terminal.
                injections[terminal["node"]] -= float(terminal["current_a"])
                injections[terminal["ground_node"]] += float(terminal["current_a"])
    count, labels = _components(matrix)
    voltage = np.full(mesh.node_count, np.nan, dtype=np.float64)
    solve_status = "ok"
    max_info = 0.0
    isolated_nodes = []
    for component in range(count):
        nodes = np.where(labels == component)[0]
        solved, status, info = _solve_component(matrix, nodes, fixed, injections)
        voltage[nodes] = solved[nodes]
        if status == "disconnected":
            solve_status = "disconnected"
        elif status == "isolated":
            isolated_nodes.extend(nodes.tolist())
        max_info = max(max_info, info)
    if solve_status == "disconnected":
        missing = [
            terminal["id"] for terminal in mesh.terminals
            if not np.isfinite(voltage[terminal["node"]]) or not np.isfinite(voltage[terminal["ground_node"]])
        ]
        raise PdnError("PDN network is disconnected at: " + (", ".join(missing) or "an unidentified terminal"))
    active = np.isfinite(voltage)
    residual = matrix @ np.where(active, voltage, 0.0) - injections
    free = active.copy()
    if fixed:
        free[np.asarray(list(fixed), dtype=np.int64)] = False
    current_error = float(np.max(np.abs(residual[free]))) if np.any(free) else 0.0
    finite_edges = np.isfinite(voltage[mesh.edge_i]) & np.isfinite(voltage[mesh.edge_j])
    edge_current = np.where(finite_edges, mesh.edge_g * (voltage[mesh.edge_i] - voltage[mesh.edge_j]), 0.0)
    node_out = np.bincount(mesh.edge_i, weights=edge_current, minlength=mesh.node_count) - np.bincount(
        mesh.edge_j, weights=edge_current, minlength=mesh.node_count
    )
    loss = float(np.sum(np.where(finite_edges & (mesh.edge_g > 0), edge_current * edge_current / np.maximum(mesh.edge_g, 1e-30), 0.0)))
    isolated_area = 0.0
    if isolated_nodes:
        isolated_mask = np.zeros(mesh.node_count, dtype=bool)
        isolated_mask[np.asarray(isolated_nodes, dtype=np.int64)] = True
        for layer_number, layer in enumerate(mesh.layers):
            mask = isolated_mask & (mesh.node_layer == layer_number)
            if np.any(mask):
                isolated_area += float(np.sum(mesh.coverage[layer][mesh.node_iy[mask], mesh.node_ix[mask]])) * mesh.cell_mm ** 2
        mesh.warnings.append(
            f"{len(isolated_nodes)} mesh nodes of isolated copper are excluded from voltage maps"
        )
    source_power = 0.0
    source_currents = defaultdict(float)
    for terminal in mesh.terminals:
        if terminal["role"] == "source":
            current = float(node_out[terminal["node"]])
            source_currents[terminal["id"]] += current
            source_power += float(terminal["voltage_v"]) * current
    load_power = 0.0
    load_results = []
    worst = None
    for terminal in mesh.terminals:
        if terminal["role"] != "load":
            continue
        v_pos = float(voltage[terminal["node"]])
        v_neg = float(voltage[terminal["ground_node"]])
        v_load = v_pos - v_neg
        source_v = rail_voltage[terminal["rail"]]
        drop_mv = (source_v - v_load) * 1000.0
        budget = float(terminal["max_drop_mv"])
        passed = drop_mv <= budget + 1e-9
        power = v_load * float(terminal["current_a"])
        load_power += power
        row = {
            "id": terminal["id"], "rail": terminal["rail"], "net": terminal["net"],
            "ground_net": terminal["ground_net"], "at": terminal["at"],
            "ground_at": terminal["ground_at"], "current_a": terminal["current_a"],
            "source_voltage_v": source_v, "voltage_v": v_load,
            "drop_mv": drop_mv, "budget_mv": budget, "pass": passed,
            "power_w": power, "provenance": terminal["provenance"], "status": terminal["status"],
        }
        load_results.append(row)
        if worst is None or drop_mv > worst["drop_mv"]:
            worst = row
    source_results = []
    for terminal in mesh.terminals:
        if terminal["role"] != "source":
            continue
        source_results.append({
            "id": terminal["id"], "rail": terminal["rail"], "net": terminal["net"],
            "ground_net": terminal["ground_net"], "at": terminal["at"],
            "ground_at": terminal["ground_at"], "voltage_v": terminal["voltage_v"],
            "current_a": float(source_currents.get(terminal["id"], node_out[terminal["node"]])),
            "provenance": terminal["provenance"], "status": terminal["status"],
        })
    via_rows = []
    by_id = defaultdict(list)
    for index, (kind, identifier) in enumerate(zip(mesh.edge_kind, mesh.edge_id)):
        if kind == "barrel" and identifier:
            by_id[identifier].append(index)
    for barrel in mesh.barrels:
        indices = by_id.get(barrel["id"], [])
        currents = [float(edge_current[index]) for index in indices]
        via_rows.append({
            **barrel,
            "current_a": max((abs(value) for value in currents), default=0.0),
            "currents_a": currents,
        })
    via_rows.sort(key=lambda row: row["current_a"], reverse=True)
    layers = _cell_fields(mesh, voltage, edge_current, sigma, thickness, references, ground_nets)
    bottlenecks = []
    for layer_name, fields in layers.items():
        current = fields["j_mag_a_per_mm2"]
        net_ids = fields["net_ids"]
        for net_id, net_name in enumerate(mesh.net_names):
            mask = (net_ids == net_id) & np.isfinite(current)
            if not np.any(mask):
                continue
            values = current[mask]
            threshold = float(np.percentile(values, 95.0))
            candidates = np.argwhere(mask & (current >= threshold))
            candidates = sorted(
                (tuple(int(value) for value in row) for row in candidates),
                key=lambda row: float(current[row[0], row[1]]),
                reverse=True,
            )[:5]
            for iy, ix in candidates:
                bottlenecks.append({
                    "layer": layer_name,
                    "net": net_name,
                    "at": [
                        mesh.origin[0] + (ix + 0.5) * mesh.cell_mm,
                        mesh.origin[1] + (iy + 0.5) * mesh.cell_mm,
                    ],
                    "current_density_a_per_mm2": float(current[iy, ix]),
                    "coverage": float(mesh.coverage[layer_name][iy, ix]),
                    "power_density_w_per_mm2": float(fields["power_density_w_per_mm2"][iy, ix]),
                })
    bottlenecks.sort(key=lambda row: row["current_density_a_per_mm2"], reverse=True)
    bottlenecks = bottlenecks[:20]
    status = "qualified" if solve_status == "ok" and all(row["pass"] for row in load_results) else "unqualified"
    summary = {
        "status": status,
        "worst_load": worst,
        "max_voltage_drop_mv": max((row["drop_mv"] for row in load_results), default=0.0),
        "total_loss_w": loss,
        "source_power_w": source_power,
        "load_power_w": load_power,
        "power_balance_error_w": source_power - (load_power + loss),
        "current_conservation_error_a": current_error,
        "solver_residual_max": current_error,
        "isolated_node_count": len(isolated_nodes),
        "isolated_area_mm2": isolated_area,
        "bottlenecks": bottlenecks[:5],
        "solver_iteration_info": max_info,
        "loads": load_results,
        "sources": source_results,
    }
    return {
        "scenario": scenario["id"],
        "status": status,
        "mesh": {
            "kind": "structured-grid",
            "origin_mm": list(mesh.origin),
            "cell_mm": mesh.cell_mm,
            "samples_per_cell": mesh.samples,
            "shape": list(mesh.shape),
            "node_count": mesh.node_count,
            "edge_count": int(len(mesh.edge_i)),
        },
        "nets": [{"id": index, "name": name} for index, name in enumerate(mesh.net_names)],
        "reference_v": references,
        "layers": layers,
        "terminals": mesh.terminals,
        "vias": via_rows,
        "bottlenecks": bottlenecks,
        "summary": summary,
        "warnings": mesh.warnings,
    }


def compare_convergence(coarse: dict, fine: dict, tolerance_mv: float):
    coarse_worst = coarse["summary"]["max_voltage_drop_mv"]
    fine_worst = fine["summary"]["max_voltage_drop_mv"]
    delta = abs(fine_worst - coarse_worst)
    return {
        "converged": delta <= tolerance_mv,
        "coarse_cell_mm": coarse["mesh"]["cell_mm"],
        "fine_cell_mm": fine["mesh"]["cell_mm"],
        "coarse_worst_drop_mv": coarse_worst,
        "fine_worst_drop_mv": fine_worst,
        "delta_mv": delta,
        "tolerance_mv": tolerance_mv,
    }
