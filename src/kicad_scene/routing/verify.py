"""Authoritative acceptance for routing candidates."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from .. import drc
from .geometry import has_refillable_zones


def verify_candidate(candidate: dict, baseline: dict, *, manufacturer=None,
                     profile=None, stackup=None, dataset=None) -> dict:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        candidate_path = root / "candidate.json"
        baseline_path = root / "baseline.json"
        candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
        baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
        current = drc.check(
            candidate_path,
            manufacturer_name=manufacturer,
            profile_id=profile,
            stackup_id=stackup,
            dataset_path=dataset,
            refill_zones=has_refillable_zones(candidate),
        )
        before = drc.check(
            baseline_path,
            manufacturer_name=manufacturer,
            profile_id=profile,
            stackup_id=stackup,
            dataset_path=dataset,
            refill_zones=has_refillable_zones(baseline),
        )
    previous = {
        (item["rule"], item.get("message", ""))
        for item in before.get("findings", [])
    }
    new = [
        item for item in current.get("findings", [])
        if (item["rule"], item.get("message", "")) not in previous
    ]
    opens = current.get("summary", {}).get("open_nets", 0)
    shorts = current.get("summary", {}).get("shorts", 0)
    unsupported = current.get("coverage", {}).get("unsupported", [])
    accepted = opens == 0 and shorts == 0 and not new and current.get("status") == "clean"
    if accepted:
        status = "accepted"
        reason = None
    elif current.get("status") == "incomplete":
        status = "incomplete"
        reason = "authoritative DRC coverage is incomplete"
    else:
        status = "rejected"
        reason = "authoritative DRC rejected the candidate"
    return {
        "status": status,
        "reason": reason,
        "drc_status": current.get("status"),
        "open_nets": opens,
        "shorts": shorts,
        "new_findings": new,
        "findings": len(current.get("findings", [])),
        "unsupported": unsupported,
    }
