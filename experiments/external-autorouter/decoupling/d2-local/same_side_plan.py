"""Same-side placement probe. Reject incompatible catalog hints; do not infer assembly permission."""
import json, math, sys
from pathlib import Path
from shapely.geometry import Polygon, Point, LineString, box
from shapely.affinity import rotate, translate
from shapely.strtree import STRtree

def read(p): return json.loads(Path(p).read_text())
def shape(p): return Polygon(p["outer"], p["holes"])
def run(g, poses, flipped, templates, prior, old_plan):
    refs=("C9","C24")
    hints=[x for x in prior["inspection_hints"] if x["inspect_side"]=="F" and "100n" in x["source_value"]]
    assert not hints, "re-evaluate reference compatibility if catalog changes"
    remove={i for ids in old_plan["removed_copper"].values() for i in ids}
    fixed=[box(*(p["courtyard_bbox"] or p["bbox"])) for r,p in poses.items() if p["layer"]=="F.Cu"]
    obst=[shape(p["shape"]) for p in g["pads"] if p["part"] not in refs and "F.Cu" in p["layers"]]
    obst += [LineString([t["a"],t["b"]]).buffer(t["width_mm"]/2) for t in g["tracks"] if t["id"] not in remove and t["layer"]=="F.Cu"]
    obst += [Point(v["at"]).buffer(v["diameter_mm"]/2) for v in g["vias"] if v["id"] not in remove and "F.Cu" in v["layers"]]
    outline=shape(g["outline"]); u=box(*poses["U1"]["courtyard_bbox"])
    balls={n:[a for a in g["pads"] if a["part"]=="U1" and a["net"]==n] for n in ("+3V3","GND")}
    selected={}; stats={}
    for r in refs:
        ct=STRtree(fixed); copper=STRtree(obst); origin=flipped[r]["at"]; candidates=[]
        pads=[p for p in templates["pads"] if p["part"]==r]
        assert all(p["layers"]==["F.Cu"] for p in pads)
        for a in (0,90,180,270):
            c=rotate(box(*flipped[r]["courtyard_bbox"]),-a,origin=origin)
            ps={p["net"]:rotate(shape(p["shape"]),-a,origin=origin) for p in pads}
            for xi in range(520,641):
                for yi in range(320,441):
                    at=(xi/4,yi/4)
                    dx,dy=at[0]-origin[0],at[1]-origin[1]
                    # Fast bounding prefilter before geometry translation.
                    b=c.bounds; cb=box(b[0]+dx,b[1]+dy,b[2]+dx,b[3]+dy)
                    if cb.distance(u)>6 or not outline.covers(cb): continue
                    if any(cb.distance(fixed[i])<.01 for i in ct.query(cb.buffer(.01))):continue
                    pp={n:translate(s,dx,dy) for n,s in ps.items()}
                    if any(s.distance(obst[i])<.102001 for s in pp.values() for i in copper.query(s.buffer(.103))):continue
                    centers={n:list(s.centroid.coords)[0] for n,s in pp.items()}
                    nearest={n:min((math.dist(v,p["at"]),p["pin"]) for p in balls[n]) for n,v in centers.items()}
                    score=sum(v[0] for v in nearest.values())
                    candidates.append((score,at,a,nearest,centers,cb,pp))
        if not candidates:raise RuntimeError(f"No feasible same-side placement for {r}")
        score,at,a,nearest,centers,cb,pp=min(candidates,key=lambda x:x[:3])
        selected[r]={"at":list(at),"angle":a,"layer":"F.Cu","distance_sum_mm":score,"nearest":nearest,"centers":centers,"courtyard":list(cb.bounds)}
        stats[r]=len(candidates)
        fixed.append(cb);obst.extend(pp.values())
    return {"schema":"experiment-d2-local-plan/1","refs":list(refs),"selected":selected,"removed_copper":old_plan["removed_copper"],"feasible_counts":stats,"compatible_catalog_hints":len(hints),"policy":"F.Cu only for moved caps; 0.25 mm grid; four cardinal rotations; clearance .102 mm; fixed copper/courtyards; search within 6 mm of U1 courtyard; target geometry only; whole board remains double-sided"}
if __name__=="__main__":
    *args,out=sys.argv[1:]
    Path(out).write_text(json.dumps(run(*map(read,args)),sort_keys=True,indent=2)+"\n")
