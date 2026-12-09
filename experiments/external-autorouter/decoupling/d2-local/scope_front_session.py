"""Filter an SES import to endpoint-connected copper for the explicitly moved pads.
This bounded case permits conventional through vias connected to the selected tracks.
Native merge/DRC remains authoritative.
"""
import json,math,sys
from pathlib import Path
from benchmark import edit,head,sha
from protected_exchange import geometry,items,TOL
from kicad_scene.sexpr import parse_file,parse,value
raw,plan,dst,ledger=map(Path,sys.argv[1:]);d=json.loads(plan.read_text());g=geometry(items(parse_file(raw)))
selected=set();paths=[]
for r in d["refs"]:
    for net,at in d["selected"][r]["centers"].items():
        todo=[("F.Cu",at)];seen=set();component=set()
        while todo:
            layer,a=todo.pop();key=(layer,*a)
            if key in seen:continue
            seen.add(key)
            for t in g["tracks"]:
                if t["net"]!=net or t["layer"]!=layer or t["id"] in component:continue
                if min(math.dist(a,t[k]) for k in ("a","b"))<=TOL:
                    component.add(t["id"]);todo.extend([(layer,t["a"]),(layer,t["b"])])
            for v in g["vias"]:
                if v["net"]!=net or v["id"] in component or layer not in v["layers"]:continue
                if math.dist(a,v["at"])<=TOL:
                    assert set(v["layers"])=={"F.Cu","B.Cu"} and abs(v["diameter_mm"]-.4064)<1e-6 and abs(v["drill_mm"]-.2032)<1e-6
                    component.add(v["id"]);todo.extend([(l,v["at"]) for l in ("F.Cu","In3.Cu","B.Cu")])
        assert component and not component&selected,(r,net,component)
        selected.update(component);paths.append({"ref":r,"net":net,"new_ids":sorted(component)})
removed=[]
def one(s):
    if head(s) not in ("segment","via","arc"):return s
    id=value(parse(s),"uuid")
    if id not in selected:removed.append(id);return ""
    return s
dst.write_text(edit(raw.read_text(),one))
assert len(selected)+len(removed)==len(g["tracks"])+len(g["vias"])
ledger.write_text(json.dumps({"raw_sha256":sha(raw),"filtered_sha256":sha(dst),"paths":paths,"retained_tracks":sum(t["id"] in selected for t in g["tracks"]),"retained_vias":sum(v["id"] in selected for v in g["vias"]),"discarded_ids":sorted(removed)},indent=2)+"\n")
