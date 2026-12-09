"""Cross-arm geometry, assembly, deterministic repeat and endpoint audit."""
import collections, heapq, json, math, sys
from pathlib import Path
from assembly_policy import violations
from protected_exchange import geometry, items
from kicad_scene.sexpr import parse_file

def read(p):return json.loads(p.read_text())
def track_sig(t):return (t['net'],t['layer'],tuple(sorted((tuple(t['a']),tuple(t['b'])))),t['width_mm'])
def via_sig(v):return (v['net'],tuple(v['at']),v['diameter_mm'],v['drill_mm'],tuple(sorted(v['layers'])))
def sig(g):return [collections.Counter(map(track_sig,g['tracks'])),collections.Counter(map(via_sig,g['vias']))]
def proxy(g,refs):return {r:sum(min(math.dist(p['at'],a['at']) for a in g['pads'] if a['part']=='U1' and a['net']==p['net']) for p in g['pads'] if p['part']==r) for r in refs}
def pad_sig(g,refs):return collections.Counter((p['net'],tuple(p['at']),tuple(p['layers']),json.dumps(p['shape'],sort_keys=True)) for p in g['pads'] if p['part'] in refs)
def connections(g,old,refs):
    oldids={t['id'] for t in old['tracks']};new=[t for t in g['tracks'] if t['id'] not in oldids];out=[]
    for pad in g['pads']:
        if pad['part'] not in refs:continue
        net=pad['net'];q=[(0.,tuple(pad['at']))];visited={};hits=[]
        while q:
            d,x=heapq.heappop(q)
            if x in visited:continue
            visited[x]=d
            for t in new:
                if t['net']!=net or t['layer']!='B.Cu':continue
                for i,j in [('a','b'),('b','a')]:
                    if math.dist(x,t[i])<=.0011:heapq.heappush(q,(d+math.dist(t['a'],t['b']),tuple(t[j])))
        for v in g['vias']:
            if v['net']!=net:continue
            ds=[d for x,d in visited.items() if math.dist(x,v['at'])<=.0011]
            if not ds:continue
            for t in g['tracks']:
                if t['net']!=net or t['layer']!='F.Cu' or min(math.dist(v['at'],t[k]) for k in ('a','b'))>.0011:continue
                for a in g['pads']:
                    if a['part']=='U1' and a['net']==net and min(math.dist(a['at'],t[k]) for k in ('a','b'))<=.0011:
                        hits.append({'existing_via':v['id'],'via_at_mm':v['at'],'u1_ball':a['pin'],'bottom_trace_mm':min(ds),'top_escape_trace_mm':math.dist(t['a'],t['b'])})
        assert len(hits)==1,(pad['part'],net,hits)
        out.append({'ref':pad['part'],'net':net,**hits[0]})
    return sorted(out,key=lambda x:(x['ref'],x['net']))

w=Path(sys.argv[1]);baseline=Path(sys.argv[2]);C=read(baseline/'C-final-geometry.json');D1=read(baseline/'D-final-geometry.json');p=read(baseline/'D-final-poses.json');refs=['C16','C19','C25'];five=['C9','C24',*refs];arms={};gs={}
for arm in ('reference','distance'):
    a=w/arm;g=read(a/'final-geometry.json');poses=read(a/'final-poses.json');plan=read(a/'plan.json');v=read(a/'verification.json');assert not violations(p,poses,{'mode':'double-sided'});assert not violations(p,poses,{'mode':'fixed'});gs[arm]=g
    arms[arm]={'assembly_counts':dict(collections.Counter(x['layer'] for x in poses.values())),'positions':{r:poses[r] for r in refs},'proxy_mm':proxy(g,refs),'five_cap_proxy_mm':proxy(g,five),'connections':connections(g,D1,refs),'added_tracks':v['added_track_count'],'removed_tracks':v['removed_track_count'],'removed_vias':v['removed_via_count'],'added_vias':v['added_via_count'],'board_sha256':v['final_sha256'],'native_counts':v['native_counts'],'total_track_mm':v['final_metrics']['straight_track_length_mm'],'tracks':v['final_metrics']['segments'],'vias':v['final_metrics']['via_count']}
assert sig(gs['reference'])==sig(gs['distance']);assert pad_sig(gs['reference'],refs)==pad_sig(gs['distance'],refs)
a=w/'reference';repeat=geometry(items(parse_file(a/'repeat-scoped.kicad_pcb')));original=geometry(items(parse_file(a/'scoped.kicad_pcb')));assert sig(repeat)==sig(original);assert (a/'repeat-initial-plan.json').read_bytes()==(a/'initial-plan.json').read_bytes()
r={'schema':'experiment-d3-comparison/1','baseline_c_five_cap_proxy_mm':proxy(C,five),'baseline_d1_three_cap_proxy_mm':proxy(D1,refs),'baseline_d1_five_cap_proxy_mm':proxy(D1,five),'arms':arms,'identical_physical_pad_geometry_ignoring_ref':True,'identical_all_track_and_via_geometry_ignoring_uuid':True,'repeat_plan_byte_identical':True,'repeat_scoped_routing_geometry_identical':True,'limitations':['same placement geometry with C16/C25 references exchanged','distance proxy and explicit trace geometry are not impedance or inductance','shared C16/C19 ground via in reference arm','five inherited native DRC ignores','no complete catalog regeneration or repository CI']}
(w/'evidence/comparison.json').write_text(json.dumps(r,indent=2,sort_keys=True)+'\n');print(json.dumps({k:v for k,v in r.items() if k!='arms'},indent=2))
