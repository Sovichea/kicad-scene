"""Reproduce fixed sensor geometry using PR #10 checkpoint acceptance.

This is deterministic replay, not an interactive agent routing run.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path

from kicad_scene.routing.checkpoint import checkpoint_state, render_review, verify_checkpoint
from kicad_scene.routing.constraints import apply, validate
from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.planner import build_plane


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def replay(board_path, plan_path, constraints_path, output, evidence, **flags):
    raw = board_path.read_bytes()
    board, plan, bundle = json.loads(raw), json.loads(plan_path.read_bytes()), json.loads(constraints_path.read_bytes())
    if output.exists() or evidence.exists():
        raise ValueError("output paths must be new")
    if plan.get("schema") != "demo-authored-route-plan/1" or plan.get("baseline_sha256") != hashlib.sha256(raw).hexdigest():
        raise ValueError("route plan does not match exact placement")
    validate(board, bundle)
    board = apply(board, bundle)
    if board["tracks"] or board["vias"] or board["regions"]:
        raise ValueError("expected unrouted baseline")
    initial = audit(board)
    if any(initial[key] for key in ("findings", "baseline_pad_findings", "fixed_overlap")):
        raise ValueError("placement geometry findings")
    evidence.mkdir(parents=True)
    write_json(evidence / "baseline.json", board)
    (evidence / "baseline.review.svg").write_text(render_review(board, checkpoint_state(board, board)), encoding="utf-8")
    summary = []
    for i, stage in enumerate(plan["stages"], 1):
        prefix = evidence / f"stage-{i:02d}"
        candidate = copy.deepcopy(board)
        net, terminals = stage["net"], stage["terminals"]
        pads = {p["id"]: p for p in board["pads"]}
        if len(set(terminals)) != 2 or len(terminals) != 2 or any(p not in pads or pads[p]["net"] != net for p in terminals):
            raise ValueError("invalid branch terminals")
        if any(set(terminals) <= set(g) for g in audit(board)["nets"][net]["groups"]):
            raise ValueError("selected branch already connected")
        for key in ("tracks", "vias"):
            for row in stage[key]:
                if row["net"] != net or (key == "tracks" and row["layer"] != "F.Cu") or (key == "vias" and net != "GND"):
                    raise ValueError("unexpected net or layer in delta")
            candidate[key].extend(copy.deepcopy(stage[key]))
        report = verify_checkpoint(candidate, board, allowed_nets={net}, **flags)
        state = report["checkpoint"]
        if not any(set(terminals) <= set(g) for g in audit(candidate)["nets"][net]["groups"]) or state["joined_after"] != state["joined_before"] + 1:
            report["status"] = "rejected"
            report["issues"].append("delta must connect exactly one selected branch")
        report.update(net=net, terminals=terminals, authored_reason=stage["reason"],
                      replay_only=True, interactive_review_claimed=False)
        write_json(prefix.with_suffix(".report.json"), report)
        prefix.with_suffix(".review.svg").write_text(render_review(candidate, state), encoding="utf-8")
        if report["status"] != "checkpoint-accepted":
            raise RuntimeError(f"branch {i} rejected: {prefix}.report.json")
        write_json(prefix.with_suffix(".json"), candidate)
        summary.append({"stage": i, "net": net, "terminals": terminals, "parent_digest": digest(board),
                        "candidate_digest": digest(candidate), "reason": stage["reason"],
                        "report": prefix.with_suffix(".report.json").name, "review": prefix.with_suffix(".review.svg").name})
        board = candidate
    prefill = audit(board)
    if prefill["joined_links"] != prefill["required_links"]:
        raise RuntimeError("incomplete pre-fill connectivity")
    if plan["planes"] != {"GND": ["In1.Cu", "In2.Cu"]}:
        raise ValueError("unexpected plane policy")
    for layer in plan["planes"]["GND"]:
        build_plane(board, "GND", layer)
    write_json(output, board)
    write_json(evidence / "summary.json", {"status": "checkpoint-replay-accepted", "stages": summary,
        "prefill_audit": prefill, "interactive_review_claimed": False, "final_acceptance": False})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("board", type=Path)
    for key in ("plan", "constraints", "output", "evidence"):
        p.add_argument("--" + key, type=Path, required=True)
    for key in ("manufacturer", "profile", "stackup", "dataset"):
        p.add_argument("--" + key)
    a = p.parse_args()
    replay(a.board, a.plan, a.constraints, a.output, a.evidence,
           manufacturer=a.manufacturer, profile=a.profile, stackup=a.stackup, dataset=a.dataset)


if __name__ == "__main__":
    main()
