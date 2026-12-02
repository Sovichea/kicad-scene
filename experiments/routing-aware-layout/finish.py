"""Finalize independent-audit annotations and metrics, preserving failed attempts."""
import json,math,collections
from pathlib import Path
from shapely.geometry import LineString
from shapely.ops import unary_union
from fill_planes import RF,CRITICAL,clearance
D=Path(__file__).parent
r=json.loads((D/'candidate.json').read_text());a=json.loads((D/'audit.json').read_text());p=json.loads((D/'plane_report.json').read_text());s=a['summary']
def xy(label):return [float(v) for v in label.rsplit('@',1)[1].split(',')]
r.setdefault('failed_attempts',r['unrouted']);r['unrouted']=[]
for name,g in a['net_connectivity'].items():
    groups=[list(u) for u in g['unconnected_groups']];n=r['nets'].index(name)
    while len(groups)>1:
        _,i,j,u,v=min((math.dist(xy(u),xy(v)),i,j,u,v) for i,g0 in enumerate(groups) for j,g1 in enumerate(groups) if i<j for u in g0 for v in g1)
        r['unrouted'].append(dict(net=n,a=u,b=v,reason='Separate copper components in independent geometric audit'));groups[i]+=groups.pop(j)
for u in s['ground']['unattached']:r['unrouted'].append(dict(net=39,a=u,b='GND plane model',reason='Terminal has no plated ground attachment in independent audit'))
assert len(r['unrouted'])==s['non_ground_geometric_links_required']-s['non_ground_geometric_links_connected']+s['ground']['terminals']-s['ground']['attached']
inner=[t for t in r['traces'] if t['layer']=='In2.Cu' and t['net']!=39];cut=unary_union([LineString([t['a'],t['b']]).buffer(t['width']/2+clearance(t['net'])) for t in inner]);crit=[t for t in r['traces'] if t['layer']=='B.Cu' and t['net'] in CRITICAL];p['inner2_new_track_void_crossing_by_critical_bottom_centerline_mm']=round(sum(LineString([t['a'],t['b']]).intersection(cut).length for t in crit),6)
r['plane_report']=p;r['limitations']+=['Inner 1 is protected in this candidate; exceptional signal routing on it was not tested.','Track geometry uses heading-sensitive grid search and straight-run merging; no coupled routing, full RF/clock design closure, current-capacity validation or production fill rules.'];r.setdefault('schema','ct200h-layout-experiment/2')
(D/'candidate.json').write_text(json.dumps(r,separators=(',',':')));(D/'plane_report.json').write_text(json.dumps(p,indent=2))
print('Final unresolved:',len(r['unrouted']));print('Critical B.Cu centerline intersection with new In2 trace void:',p['inner2_new_track_void_crossing_by_critical_bottom_centerline_mm']);
for name,path in [('original',D/'baseline_candidate.json'),('revised',D/'candidate.json')]:
    if not path.exists():continue
    q=json.loads(path.read_text());lengths=[math.dist(t['a'],t['b']) for t in q['traces']];print(name,'short segments <=0.2mm',sum(l<=.200001 for l in lengths),'total',len(lengths),'RF length',sum(math.dist(t['a'],t['b']) for t in q['traces'] if t['net'] in {4,40,41,42,43,54,55}))
