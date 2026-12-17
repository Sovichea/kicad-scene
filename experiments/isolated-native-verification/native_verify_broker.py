"""Opt-in local native-KiCad verifier for blind placed-board trials.

Requires trusted kicad-scene source on PYTHONPATH. The coordinator, not the
agent, starts this offline worker. No network listener or shell dispatch.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time

from kicad_scene import sexpr

SCHEMA = "kicad-scene.native-handoff/1"
MAX_BOARD = 12 * 1024 * 1024
MAX_REPORT = 12 * 1024 * 1024
MAX_NODES = 40_000
SUFFIXES = (".kicad_pcb", ".kicad_pro", ".kicad_sch", ".kicad_dru")
STEM = re.compile(r"[\w][\w.+ -]{0,130}", re.ASCII)
UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
N = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
L = re.compile(r"(?:F|B|In[1-9][0-9]?)\.Cu")
ROUTE = {"segment", "arc", "via", "zone"}
FORBIDDEN = {"keepout", "rule_area", "property", "model", "path", "embedded_files",
             "generator", "locked", "footprint", "image", "file"}

def read_regular(path, limit):
    # Agent may replace a mailbox entry. Never follow Linux symlinks or Windows
    # reparse points. The inbox parent must not be writable by the agent.
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or (
        getattr(before, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    ):
        raise ValueError("request is not an ordinary single-link file")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    with os.fdopen(fd, "rb") as f:
        opened = os.fstat(f.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
            raise ValueError("request changed during open")
        if opened.st_size > limit:
            raise ValueError("file exceeds accepted size")
        raw = f.read(limit + 1)
        after = os.fstat(f.fileno())
        if len(raw) != opened.st_size or len(raw) > limit or opened.st_mtime_ns != after.st_mtime_ns:
            raise ValueError("request changed during read")
    return raw

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def tree(raw):
    try:
        t = sexpr.parse(raw.decode("utf-8-sig"))
    except (UnicodeError, RecursionError, ValueError) as e:
        raise ValueError("invalid KiCad board") from e
    if sexpr.tag(t) != "kicad_pcb" or any(not sexpr.tag(r) for r in t[1:]):
        raise ValueError("not a KiCad PCB")
    return t

def mutable(x):
    return sexpr.tag(x) in ROUTE and not (sexpr.tag(x) == "zone" and sexpr.has(x, "keepout"))

def freeze(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))

def leaf(node):
    if not isinstance(node, list) or not node or not isinstance(node[0], str):
        raise ValueError("bad route expression")
    return node[0]

def number(x, *, positive=False):
    if not isinstance(x, str) or len(x) > 40 or not N.fullmatch(x):
        raise ValueError("invalid geometry value")
    f = float(x)
    if not math.isfinite(f) or abs(f) >= 10000 or positive and f <= 0:
        raise ValueError("invalid geometry bounds")

def fields(row, allowed, required, repeat=frozenset()):
    acc = {}
    for x in row[1:]:
        k = leaf(x)
        if k not in allowed or k in acc and k not in repeat:
            raise ValueError("unsupported geometry field")
        acc.setdefault(k, []).append(x[1:])
    if not required <= acc.keys():
        raise ValueError("missing geometry fields")
    return acc

def common(f, nets):
    if "uuid" in f:
        vs = f["uuid"][0]
        if len(vs) != 1 or not isinstance(vs[0], str) or not UUID.fullmatch(vs[0]):
            raise ValueError("invalid routing UUID")
    ns = f["net"][0]
    if not 1 <= len(ns) <= 2 or any(not isinstance(n, str) for n in ns) or not (
        tuple(ns) in nets or (len(ns) == 1 and (ns[0],) in nets)
    ):
        raise ValueError("route net is not one of the fixture nets")

def point(args, n=2):
    if len(args) != n:
        raise ValueError("invalid coordinate count")
    for v in args:
        number(v)

def new_route(row, nets):
    tag = leaf(row)
    if tag in {"segment", "arc"}:
        req = {"start", "end", "width", "layer", "net"}
        if tag == "arc":
            req.add("mid")
        f = fields(row, req | {"uuid"}, req)
        common(f, nets)
        for k in req & {"start", "mid", "end"}:
            point(f[k][0])
        w = f["width"][0]
        if len(w) != 1:
            raise ValueError("invalid width")
        number(w[0], positive=True)
        la = f["layer"][0]
        if len(la) != 1 or not isinstance(la[0], str) or not L.fullmatch(la[0]):
            raise ValueError("invalid trace layer")
    elif tag == "via":
        req = {"at", "size", "drill", "layers", "net"}
        f = fields(row, req | {"uuid"}, req)
        common(f, nets)
        point(f["at"][0])
        for k in ("size", "drill"):
            one = f[k][0]
            if len(one) != 1:
                raise ValueError("invalid via size or drill")
            number(one[0], positive=True)
        if f["layers"][0] != ["F.Cu", "B.Cu"]:
            raise ValueError("only whole-board vias supported by this broker")
    elif tag == "zone":
        # Only bounded KiCad copper-zone data accepted. Explicitly disallow
        # arbitrary strings and embedded or directive-like objects.
        req = {"net", "layer", "polygon", "hatch", "connect_pads", "min_thickness", "fill"}
        opts = {"uuid","net_name","name","priority","filled_polygon","island_removal_mode","island_area_min","filled_areas_thickness","attr"}
        f = fields(row, req | opts, req, {"filled_polygon"})
        common(f, nets)
        la = f["layer"][0]
        if len(la) != 1 or not isinstance(la[0], str) or not L.fullmatch(la[0]):
            raise ValueError("invalid zone layer")
        if "net_name" in f:
            ns = f["net_name"][0]
            if len(ns) != 1 or not isinstance(ns[0], str) or (ns[0],) not in nets:
                raise ValueError("invalid zone net name")
        if "name" in f:
            z = f["name"][0]
            if len(z) != 1 or not isinstance(z[0], str) or len(z[0]) > 80 or any(c in z[0] for c in '/\\:\n\r\t'):
                raise ValueError("invalid zone name")
        safe_atoms = {"edge", "none", "full", "yes", "no", "thermal", "solid", "thru_hole_only", "hatched",
                      "chamfer", "fillet", "island", "solid_copper", "teardrop"}
        safe_inner = {"pts","xy","layer","clearance","thermal_gap","thermal_bridge_width","smoothing","radius",
                      "mode","island_removal_mode","island_area_min","hatch_thickness","hatch_gap","hatch_orientation",
                      "hatch_smoothing_level","hatch_smoothing_value","hatch_border_algorithm","hatch_min_hole_area",
                      "island","island_removal_area_threshold","hatch_offset","teardrop"}
        def zone_atom(x, depth=0):
            if depth > 8:
                raise ValueError("overly nested copper zone")
            if isinstance(x, list):
                k = leaf(x)
                if k in FORBIDDEN or k not in safe_inner:
                    raise ValueError("unsupported authored zone setting")
                if k == "xy":
                    point(x[1:])
                else:
                    for a in x[1:]:
                        zone_atom(a, depth+1)
            elif x not in safe_atoms and not L.fullmatch(x):
                number(x)
        for k in f:
            if k not in {"net","net_name","uuid","name"}:
                for values in f[k]:
                    for atom in values:
                        zone_atom(atom)

def geometry(original, candidate):
    a, b = tree(original), tree(candidate)
    if [x for x in a[1:] if not mutable(x)] != [x for x in b[1:] if not mutable(x)]:
        raise ValueError("candidate changed protected native objects or order")
    existing = Counter(freeze(x) for x in a[1:] if mutable(x))
    nets = set()
    uuids = set()
    pending = list(a[1:])
    while pending:
        x = pending.pop()
        k = sexpr.tag(x)
        if k == "net" and len(x) > 1 and all(isinstance(v,str) for v in x[1:]):
            ns = tuple(x[1:])
            nets.add(ns)
            if len(ns) == 2:
                nets.update((n,) for n in ns)
        if k == "uuid" and len(x) == 2 and isinstance(x[1],str):
            uuids.add(x[1].lower())
        pending.extend(v for v in x[1:] if isinstance(v,list))
    additions = Counter()
    for x in b[1:]:
        if not mutable(x):
            continue
        k = freeze(x)
        if existing[k]:
            existing[k] -= 1
            continue
        new_route(x, nets)
        uid = sexpr.value(x, "uuid")
        if not uid or uid.lower() in uuids:
            raise ValueError("authored copper must carry unique UUIDs")
        uuids.add(uid.lower())
        additions[sexpr.tag(x)] += 1
        if sum(additions.values()) > MAX_NODES:
            raise ValueError("too many authored objects")
    if any(existing.values()):
        raise ValueError("previous copper removed or modified")
    return dict(additions)

def atomic(path, blob):
    fd, n = tempfile.mkstemp(prefix=".runner-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
        os.replace(n,path)
    finally:
        if os.path.exists(n):
            os.unlink(n)

def emit(path, data):
    atomic(path,(json.dumps(data, ensure_ascii=False, indent=2)+"\n").encode())

def counts(r):
    for k in ("violations", "unconnected_items", "schematic_parity"):
        if not isinstance(r.get(k),list):
            raise ValueError("native JSON missing required DRC fields")
    if any(v.get("severity") not in {"warning","error","exclusion","ignore"} for v in r["violations"]):
        raise ValueError("unknown native violation severity")
    return {
        "opens":len(r["unconnected_items"]), "parity":len(r["schematic_parity"]),
        "errors":sum(v["severity"]=="error" for v in r["violations"]),
        "warnings":sum(v["severity"]=="warning" for v in r["violations"]),
        "violations":dict(Counter(v["type"]+":"+v["severity"] for v in r["violations"])),
    }

def diagnostics(r):
    return {
        k:[{"type":v["type"],"description":str(v.get("description",""))[:250],
            "severity":v.get("severity"),"items":[{key:i[key] for key in ("uuid","pos","description")
               if key in i} for i in v.get("items",[])[:8]]} for v in r[k][:200]]
        for k in ("violations","unconnected_items","schematic_parity")
    }

def issue_ids(r):
    return Counter((v["type"],v["severity"],tuple(sorted(str(i.get("uuid","")) for i in v.get("items",[])))) for v in r["violations"])

def launch(exe, args, tmp, timeout):
    # Only pass the operating system essentials and server-owned temporary
    # directories. No inherited search configuration, project variables or keys.
    env = {k:os.environ[k] for k in ["SystemRoot","WINDIR","COMSPEC","PATHEXT"] if k in os.environ}
    env.update({"HOME":str(tmp),"USERPROFILE":str(tmp),"TMP":str(tmp),"TEMP":str(tmp),
      "TMPDIR":str(tmp), "XDG_CACHE_HOME":str(tmp/"cache"),"XDG_CONFIG_HOME":str(tmp/"config"),
      "XDG_DATA_HOME":str(tmp/"data"),"KICAD_CONFIG_HOME":str(tmp/"config"),"LC_ALL":"C","LANG":"C"})
    for key in ("APPDATA","LOCALAPPDATA"):
        env[key]=str(tmp)
    with (tmp/"tool.stderr").open("wb") as err, (tmp/"tool.stdout").open("wb") as out:
        proc=subprocess.run([str(exe),*map(str,args)], cwd=tmp, env=env, stdin=subprocess.DEVNULL,
                             stderr=err, stdout=out, timeout=timeout, check=False)
    if proc.returncode:
        raise RuntimeError(f"native command exited {proc.returncode}")
    return (tmp/"tool.stdout").read_text(errors="replace")[:500].strip()

def library_report(pro, dru):
    p=json.loads(pro)
    n=p["net_settings"]
    ks=("clearance","track_width","diff_pair_width","diff_pair_gap","via_diameter","via_drill","diff_pair_via_gap")
    return {"native_custom_rules_present":dru is not None,
             "net_classes":[{"name":c["name"],**{k:c[k] for k in ks if k in c}}
                          for c in n["classes"]],
             "assignments":n["netclass_patterns"],"native_direct_assignments":n.get("netclass_assignments"),
             "coverage_note":"Native DRC applies the preserved board/project/custom-rule settings. Net-class preferred differential width/gap are router targets, not by themselves DRC min/max. Independently review target conformity and signal integrity."}

class Verifier:
    def __init__(self, args, manifest):
        self.exe=args.kicad.resolve(strict=True)
        self.root=args.fixture.resolve(strict=True)
        self.tmp=args.scratch.resolve(strict=True)
        self.timeout=args.check_seconds
        self.m=manifest
        self.stem=self.m["stem"]
        if self.m["schema"]!=SCHEMA or not STEM.fullmatch(self.stem):
            raise ValueError("invalid manifest")
        self.data={}
        for ext in SUFFIXES:
            s=self.root/(self.stem+ext)
            present=ext in self.m["sha256"]
            if not present and ext==".kicad_dru" and not s.exists():
                continue
            if not present:
                raise ValueError("missing digest or unpinned custom rule exists")
            self.data[ext]=read_regular(s,MAX_BOARD)
            if sha(self.data[ext])!=self.m["sha256"][ext]:
                raise ValueError("fixture hash mismatch")
        if set(self.data)!=set(self.m["sha256"]):
            raise ValueError("manifest includes unsupported input")
        self.rule=library_report(self.data[".kicad_pro"],self.data.get(".kicad_dru"))
        self.ref=self.native(self.data[".kicad_pcb"])
        self.ref_count=counts(self.ref["native"])
        if self.ref["kicad_version"]!=self.m["kicad_version"] or any(
              self.ref_count[k]!=v for k,v in self.m["expected_baseline"].items()):
            raise ValueError("native baseline doesn't match pinned evidence")

    def native(self, board):
        with tempfile.TemporaryDirectory(prefix="native-", dir=self.tmp) as p:
            q=Path(p)
            for ext,payload in self.data.items():
                (q/(self.stem+ext)).write_bytes(board if ext==".kicad_pcb" else payload)
            pcb=q/(self.stem+".kicad_pcb")
            drc=q/"drc.json"
            version=launch(self.exe,["version"],q,min(5,self.timeout))
            launch(self.exe,["pcb","drc","--refill-zones","--save-board","--schematic-parity","--severity-all",
                             "--format","json","-o",drc,pcb],q,self.timeout)
            raw=read_regular(drc,MAX_REPORT)
            return {"kicad_version":version,"native":json.loads(raw),"native_report_sha256":sha(raw),
                    "native_refilled_board_sha256":sha(read_regular(pcb,MAX_BOARD))}

    def evidence(self):
        return {"schema":SCHEMA,"kind":"preflight","publication":self.m["publication"],"fixture_sha256":self.m["sha256"],
          "kicad_version":self.ref["kicad_version"],"baseline":self.ref_count,
          "baseline_report_sha256":self.ref["native_report_sha256"],"rule_coverage":self.rule}

    def check(self, cand):
        original=self.data[".kicad_pcb"]
        additions=geometry(original,cand)
        e=self.native(cand)
        if e["kicad_version"]!=self.m["kicad_version"]:
            raise ValueError("native KiCad version changed after preflight")
        r=e.pop("native")
        before=issue_ids(self.ref["native"]);after=issue_ids(r)
        d=counts(r)
        new=Counter()
        for (t,s,_),n in (after-before).items():
            new[t+":"+s]+=n
        return {"schema":SCHEMA,"kind":"candidate","input_board_sha256":sha(cand),"fixture_board_sha256":sha(original),
          "unchanged_fixture":cand==original,"authored_objects":additions,"before":self.ref_count,"candidate":d,
          "new_violations":dict(new),"mandatory_native_gate_pass":not(cand==original or d["opens"] or d["parity"] or d["errors"] or new),
          **e,"findings":diagnostics(r),"rule_coverage":self.rule}

def freeze_fixture(ns):
    if not STEM.fullmatch(ns.stem):
        raise ValueError("invalid fixture stem")
    h={}
    for ext in SUFFIXES:
        path=ns.fixture/(ns.stem+ext)
        if ext==".kicad_dru" and not path.exists():
            continue
        h[ext]=sha(read_regular(path, MAX_BOARD))
    out={"schema":SCHEMA,"stem":ns.stem,"sha256":h,"kicad_version":ns.version,"publication":ns.publication,
         "expected_baseline":{"opens":ns.opens,"errors":ns.errors,"warnings":ns.warnings,"parity":ns.parity}}
    emit(ns.manifest,out)

def serve(ns,v):
    inbox=ns.inbox.resolve(strict=True); out=ns.reports.resolve(strict=True)
    if not inbox.is_dir() or not out.is_dir() or inbox==out or out.is_relative_to(inbox) or inbox.is_relative_to(out):
        raise ValueError("inbox and reports must be distinct, disjoint directories")
    if any(out.glob("r*.json")):
        raise ValueError("fresh report directory required")
    deadline=time.monotonic()+ns.worker_seconds
    for index in range(1,ns.requests+1):
        name=f"r{index:03d}"
        req=inbox/(name+".kicad_pcb")
        while True:
            if time.monotonic() >= deadline:
                return
            try:
                req.lstat()
                break
            except FileNotFoundError:
                time.sleep(.15)
        remaining=int(deadline-time.monotonic())-6
        if remaining<1:
            return
        original_timeout=v.timeout
        try:
            v.timeout=min(v.timeout,remaining)
            report=v.check(read_regular(req,MAX_BOARD))
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
            # No unrestricted native stdout or host environment details.
            reason=str(exc) if isinstance(exc,(ValueError,RuntimeError)) else type(exc).__name__
            report={"schema":SCHEMA,"kind":"rejected","reason":reason[:240]}
        finally:
            v.timeout=original_timeout
        emit(out/(name+".json"),report)

def cli():
    p=argparse.ArgumentParser(description=__doc__)
    common=argparse.ArgumentParser(add_help=False)
    for k in ("fixture","manifest"):
        common.add_argument("--"+k,type=Path,required=True)
    q=p.add_subparsers(dest="cmd",required=True)
    f=q.add_parser("freeze",parents=[common])
    for k in ("stem","version","publication"):
        f.add_argument("--"+k,required=True)
    for k in ("opens","errors","warnings","parity"):
        f.add_argument("--"+k,type=int,required=True)
    run=argparse.ArgumentParser(add_help=False,parents=[common])
    for k in ("scratch","kicad"):
        run.add_argument("--"+k,type=Path,required=True)
    run.add_argument("--check-seconds",type=int,choices=range(1,91),default=30)
    s=q.add_parser("preflight",parents=[run]);s.add_argument("--report",type=Path,required=True)
    s=q.add_parser("verify",parents=[run]);s.add_argument("--candidate",type=Path,required=True);s.add_argument("--report",type=Path,required=True)
    s=q.add_parser("serve",parents=[run]);s.add_argument("--inbox",type=Path,required=True);s.add_argument("--reports",type=Path,required=True)
    s.add_argument("--requests",type=int,choices=range(1,17),default=6)
    s.add_argument("--worker-seconds",type=int,choices=range(1,1801),default=600)
    ns=p.parse_args()
    if ns.cmd=="freeze":
        return freeze_fixture(ns)
    v=Verifier(ns,json.loads(read_regular(ns.manifest,65536)))
    if ns.cmd=="preflight":
        emit(ns.report,v.evidence())
    elif ns.cmd=="verify":
        emit(ns.report,v.check(read_regular(ns.candidate,MAX_BOARD)))
    else:
        serve(ns,v)

if __name__=="__main__":
    cli()
