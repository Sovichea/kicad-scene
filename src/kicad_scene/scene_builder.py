"""Build an authored schematic and PCB scene through strict verification.

The project supplies its composition entry point and routing strategy. A
checkpoint replay is a source-specific authoring step, not a generic router.
"""
from __future__ import annotations
import json
from pathlib import Path
import shutil
import sys
from .native import discover

def filled_audit_model(board):
    """Audit generated conducting islands, not their unfilled zone outlines.

    This adapter is for completed fills only. Preserve the source model and
    require every region to contain generated islands on its declared layer.
    """
    audit_regions = []
    for region in board["regions"]:
        if region.get("fill_status") != "generated" or not region.get("fills"):
            raise ValueError("missing generated copper fill for " + region["id"])
        for index, island in enumerate(region["fills"]):
            if island["layer"] != region["layer"]:
                raise ValueError("unexpected fill layer for " + region["id"])
            audit_regions.append({
                "id": f'{region["id"]}:{index}', "net": region["net"],
                "layer": island["layer"], "shape": island["shape"],
            })
    return {**board, "regions": audit_regions}


def build_scene_project(source, out, stem, catalog, dataset, run, cli, *,
                        route_mode, replay_script=None, render_scene=True,
                        placement_only=False, native_netlist=False, kicad_cli_path=None):
    source, out = Path(source), Path(out)
    if route_mode not in ("route", "fill", "replay"):
        raise ValueError("unknown scene routing strategy")
    if route_mode == "replay" and replay_script is None:
        raise ValueError("checkpoint replay requires an authored replay script")
    export = out / "export"
    verification = export / "verification"
    generate = ["node", str(source / "generate-project.mjs"), catalog]
    generate.append(str(out))
    run("compose schematic and PCB", generate)
    fab = json.loads((out / "fabrication.json").read_text(encoding="utf-8"))
    flags = ["--manufacturer", fab["manufacturer"], "--profile", fab["profile"],
             "--stackup", fab["stackup_id"]]
    if dataset:
        flags += ["--dataset", dataset]
    board = out / "board.json"
    sch = out / (stem + ".kicad_sch")
    baseline = json.loads(board.read_text(encoding="utf-8"))
    cli("resolve fabrication constraints", "constraints", board,
        *flags, "-o", out / "constraints.json")
    cli("schematic ERC", "erc", sch, "--strict",
        stdout=out / "erc.txt")
    cli("schematic parity", "parity", sch, "--board", board, "--strict",
        stdout=out / "parity.txt")
    if placement_only:
        project = export / "project" / f"{stem}.kicad_pro"
        pcb = project.with_suffix(".kicad_pcb")
        code = cli("export unrouted placement", "export-native", board, "-o", pcb,
                   "--schematic", sch, "--project", project, *flags, required=False)
        if code not in (0, 1) or not (project.is_file() and pcb.is_file()):
            raise RuntimeError("placement project export failed")
        cli("serialized native parity", "parity", project, "--strict")
        print(f"Unrouted placement project: {project}")
        return None
    routed = out / "routed.json"
    if route_mode == "replay":
        prefill = out / "reviewed-prefill.json"
        run("replay exact authored routing checkpoints", [sys.executable,
            str(replay_script), str(board), "--plan",
            str(out / "route-plan.json"), "--constraints", str(out / "constraints.json"),
            "--output", str(prefill), "--evidence", str(out / "checkpoints"), *flags])
        cli("fill reviewed sensor geometry", "fill", prefill, "-o", routed,
            *flags, "--report", out / "fill-report.json")
    elif route_mode == "fill":
        # Preserve explicitly authored power-loop copper; do not
        # replace it with an unconstrained automatic route.
        cli("fill authored power layout", "fill", board, "-o", routed,
            *flags, "--report", out / "fill-report.json")
    else:
        cli("route and fill", "route", "--backend", "bounded", board, "--intent",
            out / "routing-intent.json", "-o", routed, "--report",
            out / "routing-report.json", *flags, "--fill",
            "--allow-partial", "--format", "json")
    final = json.loads(routed.read_text(encoding="utf-8"))
    anchors = {p["id"]: p for p in baseline["parts"] if p.get("fixed")}
    current = {p["id"]: p for p in final["parts"]}
    for ref, part in anchors.items():
        for key in ("origin", "angle", "footprint", "envelope"):
            if current[ref][key] != part[key]:
                raise ValueError(f"mechanical anchor moved: {ref} {key}")
    (out / "mechanical-placement.json").write_text(json.dumps({
        "status": "reference-layout-proposal",
        "anchors": [{"ref": ref, "origin": p["origin"], "angle": p["angle"],
                     "footprint": p["footprint"]} for ref, p in anchors.items()],
        "verification": "fixed geometry preserved; enclosure fit unverified",
    }, indent=2) + "\n", encoding="utf-8")
    audit_input = routed
    if route_mode == "fill":
        # The routing audit treats region outlines as copper. For a
        # completed fill, audit each actual conducting island separately,
        # not the unfilled outline (which can cross other-net copper).
        # The original filled board still receives strict DRC below.
        audit_input = out / "filled-audit-input.json"
        audit_input.write_text(json.dumps(filled_audit_model(final),
                                           indent=2) + "\n", encoding="utf-8")
    cli("independent geometry audit", "route", audit_input, "--audit",
        "-o", out / "audit.json")
    audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
    if audit["joined_links"] != audit["required_links"] or any(
            audit[k] for k in ("findings", "baseline_pad_findings", "fixed_overlap")):
        raise RuntimeError("geometry or physical connectivity is incomplete")
    cli("strict fabrication DRC", "drc", routed, *flags, "--strict",
        "-o", out / "drc.json", "--format", "json")
    if render_scene:
        run("render exact routed board", [*generate, "render"])
    native = export / "project"
    native.mkdir(parents=True)
    verification.mkdir()
    pcb = native / (stem + ".kicad_pcb")
    export_options = []
    if native_netlist:
        kicad_cli = discover(kicad_cli_path)
        if kicad_cli is None:
            raise RuntimeError("KiCad CLI is required for native export verification")
        native_netlist = verification / "schematic.net"
        run("export native schematic netlist",
            [str(kicad_cli), "sch", "export", "netlist", "-o",
             str(native_netlist), str(sch)])
        export_options = ["--native-netlist", native_netlist, "--place-references"]
    cli("native export", "export-native", routed, "-o", pcb,
        "--schematic", sch, "--project", native / (stem + ".kicad_pro"),
        *flags, *export_options, "--format", "json", stdout=out / "native-export.json")
    # Refill in place so the verified, opened and plotted board is
    # the exact same file and shares its project basename and rules.
    cli("serialized native fill", "fill", pcb, "-o", pcb, "--force", *flags,
        "--report", out / "native-fill.json")
    project = native / (stem + ".kicad_pro")
    cli("serialized native parity", "parity", project,
        "--strict", stdout=out / "native-parity.txt")
    cli("serialized native DRC", "drc", project, *flags, "--strict",
        "--require-current-zones", "--format", "json",
        "-o", out / "native-drc.json")
    for name in ("fabrication.json", "constraints.json", "audit.json",
                 "erc.txt", "parity.txt", "drc.json", "native-export.json",
                 "native-fill.json", "native-parity.txt", "native-drc.json",
                 "routing-report.json", "fill-report.json", "mechanical-placement.json"):
        if (out/name).is_file():
            shutil.copyfile(out/name, verification/name)
    if route_mode == "replay":
        shutil.copytree(out / "checkpoints", verification / "checkpoints")
        shutil.copyfile(out / "route-plan.json", verification / "route-plan.json")
    return project
