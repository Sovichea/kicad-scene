"""Exact replay of explicitly scoped native PCB corrections.

Preserve source bytes, immutable board settings and physical pin/net identity.
No placement or routing algorithm; independent current DRC, parity, fill,
fanout and electrical review remain mandatory for milestone qualification.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import json
from pathlib import Path
import sys

from . import pcb, pcb_model, sexpr
from .native_corrections import _chunks, _hash, _ordered
from .constraint_bundle import load_context

SCHEMA = "kicad-scene-native-pcb-corrections/1"
COPPER = {"segment", "arc", "via", "zone"}


def _tree(text):
    tree = sexpr.parse(text)
    if sexpr.tag(tree) != "kicad_pcb":
        raise ValueError("expected native PCB")
    return tree


def _footprints(tree):
    rows = {}
    for node in sexpr.child_all(tree, "footprint"):
        ref = pcb._property(node, "Reference")
        if not ref or ref in rows:
            raise ValueError("missing or duplicate physical reference")
        rows[ref] = node
    return rows


def _normalized_footprint(node, *, legend, silkscreen_graphics=False):
    """Normalize a rigid same-side pose and explicitly authorized silk edits.

    Native board pad angles are absolute; preserve their relative angle.
    Non-silk graphics, drill/land dimensions, net membership, model
    definitions, UUIDs and every other property remain immutable.
    """
    pose = sexpr.floats(node, "at")
    if len(pose) < 2:
        raise ValueError("missing footprint pose")
    angle = pose[2] if len(pose) > 2 else 0
    out = copy.deepcopy(node[:2])
    for child in node[2:]:
        tag = sexpr.tag(child)
        if tag == "at":
            continue
        if (silkscreen_graphics and tag in {"fp_line", "fp_rect", "fp_poly", "fp_arc", "fp_circle", "fp_curve"}
                and sexpr.value(child, "layer") == {"F.Cu": "F.SilkS", "B.Cu": "B.SilkS"}.get(sexpr.value(node, "layer"))):
            continue
        item = copy.deepcopy(child)
        if tag == "pad":
            at = sexpr.child(item, "at")
            if at is None or len(at) < 3:
                raise ValueError("missing native pad pose")
            local_angle = (float(at[3]) if len(at)>3 else 0) - angle
            at[:] = ["at", at[1], at[2], format(local_angle % 360, ".9g")]
        if legend and ((tag == "property" and item[1] == "Reference") or
                       (tag == "fp_text" and item[1] == "reference")):
            # Retain the exact reference string and all non-presentation data.
            item = [x for x in item if sexpr.tag(x) not in ("at", "effects", "layer")]
        out.append(item)
    return out


def _copper_by_net(tree):
    mapping = {str(n[1]): str(n[2]) for n in sexpr.child_all(tree, "net") if len(n)>2}
    result = {}
    for node in tree[1:]:
        tag = sexpr.tag(node)
        if tag not in COPPER or (tag == "zone" and sexpr.child(node, "keepout") is not None):
            continue
        net = pcb._net_name(node, mapping)
        if not net:
            raise ValueError("unnamed copper object is outside correction contract")
        result.setdefault(net, []).append(node)
    return {n:_ordered(rows) for n,rows in result.items()}


def _immutable(tree):
    return _ordered(n for n in tree[1:] if sexpr.tag(n) != "footprint" and
                    (sexpr.tag(n) not in COPPER or sexpr.child(n,"keepout") is not None))


def _check(before, after, scope):
    a,b = _tree(before),_tree(after)
    if _immutable(a) != _immutable(b):
        raise ValueError("board settings, outline, keepouts or unscoped graphics changed")
    left,right = _footprints(a),_footprints(b)
    if left.keys()!=right.keys():
        raise ValueError("physical footprint inventory changed")
    parts, nets = set(scope["parts"]), set(scope["nets"])
    if not parts <= left.keys():
        raise ValueError("unknown allowed footprint")
    modified_parts = []
    for ref in sorted(left):
        if left[ref] == right[ref]:
            continue
        if ref not in parts:
            raise ValueError("unapproved footprint change: "+ref)
        if (_normalized_footprint(left[ref],legend=scope["reference_text"], silkscreen_graphics=scope.get("silkscreen_graphics", False)) !=
                _normalized_footprint(right[ref],legend=scope["reference_text"], silkscreen_graphics=scope.get("silkscreen_graphics", False))):
            raise ValueError("footprint definition, side or pin identity changed: "+ref)
        modified_parts.append(ref)
    old,new = _copper_by_net(a),_copper_by_net(b)
    known = {str(n[2]) for n in sexpr.child_all(a,"net") if len(n)>2}
    # New KiCad files may use named net properties without a top-level table.
    known.update(p.net for p in pcb_model._from_kicad(a,Path("baseline.kicad_pcb")).pads if p.net)
    known.update(old)
    if not nets <= known:
        raise ValueError("unknown allowed copper net")
    modified_nets=[]
    for net in sorted(old.keys()|new.keys()):
        if old.get(net,[]) != new.get(net,[]):
            if net not in nets:
                raise ValueError("unapproved copper change: "+net)
            modified_nets.append(net)
    models=[pcb_model._from_kicad(tree,Path("reviewed.kicad_pcb")) for tree in (a,b)]
    if any(model.unsupported or not model.outline_closed for model in models):
        raise ValueError("unsupported or incomplete native geometry")
    def pads(model):
        return Counter((p.part,p.number,p.net,p.pad_type,p.plated,tuple(p.size),tuple(p.drill_size_mm))
                       for p in model.pads)
    if pads(models[0]) != pads(models[1]):
        raise ValueError("physical pad inventory or pin mapping changed")
    return {"modified_parts":modified_parts,"modified_nets":modified_nets,
            "physical_pads":len(models[1].pads)}


def _scope(parts,nets,reference_text,silkscreen_graphics=False):
    if any(not isinstance(x,str) or not x for x in (*parts,*nets)):
        raise ValueError("invalid correction scope")
    return {"parts":sorted(set(parts)),"nets":sorted(set(nets)),
            "reference_text":bool(reference_text),
            **({"silkscreen_graphics": True} if silkscreen_graphics else {})}


def capture_pcb_corrections(baseline, finalized, *, intent_revision, constraints_fingerprint,
                            allowed_parts=(), allowed_nets=(), allow_reference_text=False,
                            allow_silkscreen_graphics=False):
    """Capture an exact UTF-8 board delta bound to approved input identities."""
    if not intent_revision or not constraints_fingerprint:
        raise ValueError("approved intent and effective constraint fingerprint required")
    scope=_scope(allowed_parts,allowed_nets,allow_reference_text,allow_silkscreen_graphics)
    changes=_check(baseline,finalized,scope)
    known={_hash(text) for node,text in _chunks(baseline) if node}
    chunks=[{"node":_hash(text)} if node and _hash(text) in known else {"text":text}
            for node,text in _chunks(finalized)]
    record={"schema":SCHEMA,"intent_revision":intent_revision,"constraints_fingerprint":constraints_fingerprint,
            "scope":scope,"baseline_sha256":_hash(baseline),"finalized_sha256":_hash(finalized),
            "changes":changes,"chunks":chunks}
    if replay_pcb_corrections(baseline,record,intent_revision=intent_revision,
                             constraints_fingerprint=constraints_fingerprint)!=finalized:
        raise ValueError("native PCB replay differs")
    return record


def replay_pcb_corrections(baseline, record, *, intent_revision, constraints_fingerprint):
    if (record.get("schema")!=SCHEMA or record.get("intent_revision")!=intent_revision or
            record.get("constraints_fingerprint")!=constraints_fingerprint or
            record.get("baseline_sha256")!=_hash(baseline)):
        raise ValueError("stale native PCB correction baseline, intent or constraints")
    scope=record["scope"]
    if _scope(scope["parts"],scope["nets"],scope["reference_text"],scope.get("silkscreen_graphics",False))!=scope:
        raise ValueError("invalid PCB correction scope")
    known={_hash(text):text for node,text in _chunks(baseline) if node}
    output=[]
    for chunk in record["chunks"]:
        if set(chunk)=={"text"} and isinstance(chunk["text"],str):
            output.append(chunk["text"])
        elif set(chunk)=={"node"} and chunk["node"] in known:
            output.append(known[chunk["node"]])
        else:
            raise ValueError("invalid PCB correction chunk")
    finalized="".join(output)
    if _hash(finalized)!=record["finalized_sha256"]:
        raise ValueError("native PCB correction hash mismatch")
    if _check(baseline,finalized,scope)!=record["changes"]:
        raise ValueError("native PCB correction scope evidence differs")
    return finalized


def _read(path):
    path=Path(path)
    if path.suffix!=".kicad_pcb" or path.is_symlink():
        raise ValueError("expected regular native PCB path")
    return path.read_bytes().decode("utf-8")


def _constraints(path):
    _,bundle=load_context(path)
    if bundle.get("routing",{}).get("unsupported"):
        raise ValueError("unsupported effective constraints")
    return bundle["fingerprint"]


def cli(args):
    try:
        baseline=_read(args.baseline)
        fingerprint=_constraints(args.baseline)
        output=Path(args.output)
        if args.operation=="capture":
            if fingerprint!=_constraints(args.finalized):
                raise ValueError("native project constraints changed; reopen affected approval")
            record=capture_pcb_corrections(baseline,_read(args.finalized),
                intent_revision=args.intent_revision,constraints_fingerprint=fingerprint,
                allowed_parts=args.allow_part,allowed_nets=args.allow_net,
                allow_reference_text=args.allow_reference_text,
                allow_silkscreen_graphics=args.allow_silkscreen_graphics)
            raw=json.dumps(record,ensure_ascii=False,indent=2)+"\n"
        else:
            record=json.loads(Path(args.record).read_text(encoding="utf-8"))
            raw=replay_pcb_corrections(baseline,record,intent_revision=args.intent_revision,
                                       constraints_fingerprint=fingerprint)
        output.parent.mkdir(parents=True,exist_ok=True)
        with output.open("xb") as stream:
            stream.write(raw.encode("utf-8"))
        print(json.dumps({"status":"reproduced" if args.operation=="replay" else "captured",
                          "changes":record["changes"],"output":str(output)}))
        return 0
    except (OSError,ValueError,KeyError,TypeError) as error:
        print("pcb-corrections: "+str(error),file=sys.stderr)
        return 2


def add_parser(sub):
    parser=sub.add_parser("pcb-corrections",help="capture/replay exact scoped native PCB corrections")
    commands=parser.add_subparsers(dest="operation",required=True)
    for operation in ("capture","replay"):
        p=commands.add_parser(operation)
        p.add_argument("baseline")
        p.add_argument("--intent-revision",required=True)
        p.add_argument("-o","--output",required=True)
        p.set_defaults(func=cli)
        if operation=="capture":
            p.add_argument("finalized")
            p.add_argument("--allow-part",action="append",default=[])
            p.add_argument("--allow-net",action="append",default=[])
            p.add_argument("--allow-reference-text",action="store_true")
            p.add_argument("--allow-silkscreen-graphics",action="store_true")
        else:
            p.add_argument("record")
