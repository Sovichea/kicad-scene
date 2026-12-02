import json, math, itertools, collections
from pathlib import Path
from shapely.geometry import box, Point, LineString, Polygon
from shapely.strtree import STRtree
D=Path(__file__).parent;r=json.loads((D/'candidate.json').read_text());p=r['parts'];netnames=r['nets'];RF={4,5,6,15,16,40,41,42,43,54,55};objs=[[],[],[],[]];hole=[];B=box(54.25,50.25,106.75,94.75);keepout=box(83.45,94.95,96.65,100.35)
def add(l,n,g,kind,label,bridge=None,term=None):objs[l].append(dict(net=n,geometry=g,kind=kind,label=label,bridge=bridge,term=term))
terms={};padkeys=set()
for a in p:
  for i,z in enumerate(a['world_pads']):
    n=z['net'];x,y,w,h=z['x'],z['y'],z['w'],z['h'];sh=z['shape'];dr=z['drill'];name=f"{a['ref']}.{z['pin']}@{x:.3f},{y:.3f}";g=Point(x,y).buffer(w/2,quad_segs=32) if sh in ('c','n') else box(x-w/2,y-h/2,x+w/2,y+h/2)
    if sh=='p':continue
    if dr:hole.append((Point(x,y).buffer(dr/2,quad_segs=24),name,'native'))
    term=(a['ref'],n,x,y) if n>0 and sh not in ('n','b') else None
    if term:terms[term]=name
    for l in ([0,1,2,3] if dr else [1] if sh=='b' else [0]):add(l,n,g,'pad',name,('native',a['ref'],i) if dr and sh!='n' else None,term)
for i,z in enumerate(r['traces']):add(['F.Cu','B.Cu','In2.Cu'].index(z['layer']),z['net'],LineString([z['a'],z['b']]).buffer(z['width']/2,quad_segs=16),'track',f'track {i}')
for i,v in enumerate(r['vias']):
  g=Point(*v['at']).buffer(v['diameter']/2,quad_segs=32);hole.append((Point(*v['at']).buffer(v['drill']/2,quad_segs=24),f'via {i}','new'))
  for l in (0,1,2,3):add(l,v['net'],g,'via',f'via {i}',('via',i))
for i,z in enumerate(r.get('power_polygons',[])):
  g=Polygon(z['outer'],z['holes'])
  if not g.is_valid or g.is_empty: raise ValueError('invalid power polygon')
  add(['F.Cu','B.Cu','In2.Cu','In1.Cu'].index(z['layer']),z['net'],g,'power_polygon',f'power polygon {i}')
for layer,polys in r.get('plane_fills',{}).items():
  for i,g in enumerate(polys):
    add(['F.Cu','B.Cu','In2.Cu','In1.Cu'].index(layer),39,Polygon(g['outer'],g['holes']),'plane',layer+' fill '+str(i))
# Audit exact distance on conservative envelopes; pad-to-pad from original footprints
# is separate, since curved corners and paste geometries are not reproduced.
viol=[];edge=[];shorts=[];nativ=[];minclear=1e9;parents={};bridges={};terminal_nodes=collections.defaultdict(list);groundnodes=set()
def find(a):
  parents.setdefault(a,a)
  while parents[a]!=a:parents[a]=parents[parents[a]];a=parents[a]
  return a
def union(a,b):parents[find(a)]=find(b)
for l,oo in enumerate(objs):
  geoms=[o['geometry'] for o in oo];tree=STRtree(geoms)
  for i,o in enumerate(oo):
    g=o['geometry'];n=o['net'];u=(l,i);find(u)
    if o['term']:terminal_nodes[o['term']].append(u)
    if o['bridge']:
      if o['bridge'] in bridges:union(u,bridges[o['bridge']])
      else:bridges[o['bridge']]=u
      if n==39:groundnodes.add(u)
    if o['kind']!='pad' and (not B.buffer(1e-6).covers(g) or g.intersects(keepout)):edge.append(dict(layer=l,object=o['label']))
    for j in tree.query(g.buffer(.201)):
      j=int(j)
      if j<=i:continue
      q=oo[j];d=g.distance(q['geometry']);nn=q['net']
      if n==nn:
        if n>0 and d<1e-7:union(u,(l,j))
        continue
      c=.2 if n in RF or nn in RF else .15
      if d<c-1e-5:
        rec=dict(layer=['F.Cu','B.Cu','In2.Cu','In1.Cu'][l],a=o['label'],b=q['label'],net_a=n,net_b=nn,distance_mm=round(d,5),required_mm=c)
        if o['kind']==q['kind']=='pad':nativ.append(rec)
        else:
          viol.append(rec)
          if d<1e-7:shorts.append(rec)
      if o['kind']!='pad' or q['kind']!='pad':minclear=min(minclear,d)
# Connect same coincident pad terminals only where actual copper touching; no magical same net joins.
# Plane copper not filled; GND attachment is a separate local reachability check.
net_groups={};total_needed=0;total_joined=0
for n in range(1,56):
  tt=[k for k in terms if k[1]==n];roots=collections.defaultdict(list)
  for k in tt:
    ns=terminal_nodes[k];roots[find(ns[0])].append(terms[k])
  if n!=39:
    required=max(0,len(tt)-1);joined=len(tt)-len(roots);total_needed+=required;total_joined+=joined
    net_groups[netnames[n]]=dict(terminals=len(tt),connected_groups=len(roots),joined_links=joined,required_links=required,unconnected_groups=list(roots.values()) if len(roots)>1 else [])
  else:
    rr={find(a) for a in groundnodes};ground=dict(terminals=len(tt),attached=sum(find(terminal_nodes[k][0]) in rr for k in tt),unattached=[terms[k] for k in tt if find(terminal_nodes[k][0]) not in rr],model_connected_groups=len(roots),largest_model_group=max((len(v) for v in roots.values()),default=0),plane_model_present=bool(r.get('plane_fills')))
# Hole-to-hole clearance. Source/native duplicate drilled pads not counted as new faults.
hole_v=[];tree=STRtree([a[0] for a in hole])
for i,(g,name,kind) in enumerate(hole):
  for j in tree.query(g.buffer(.251)):
    j=int(j)
    if j<=i or kind==hole[j][2]=='native':continue
    d=g.distance(hole[j][0]);
    if d<.25-1e-5:hole_v.append([name,hole[j][1],round(d,5)])
# Placement envelope audit: fixed-fixed overlaps separately; overhanging fixed anchors intentional, not qualified.
place_coll=[];fixed_overlap=[]
for a,b in itertools.combinations(p,2):
  q=box(*a['world_box']).intersection(box(*b['world_box']))
  if q.area>1e-6:(fixed_overlap if a['fixed'] and b['fixed'] else place_coll).append([a['ref'],b['ref'],round(q.area,3)])
summary=dict(footprints=len(p),fixed_anchors=sum(x['fixed'] for x in p),pad_records=sum(len(x['pads']) for x in p),copper_nets=len([n for n,g in net_groups.items() if g['terminals']>1])+1,segments=len(r['traces']),vias=len(r['vias']),route_length_mm=round(sum(math.dist(t['a'],t['b']) for t in r['traces']),2),non_ground_links_attempted=len(r['attempts']),non_ground_grid_success=sum(t['status']=='routed' for t in r['attempts']),non_ground_geometric_links_connected=total_joined,non_ground_geometric_links_required=total_needed,non_ground_nets_connected=sum(g['terminals']>1 and g['connected_groups']==1 for g in net_groups.values()),non_ground_nets_total=sum(g['terminals']>1 for g in net_groups.values()),ground=ground,new_copper_clearance_pairs=len(viol),new_copper_overlap_pairs=len(shorts),native_pad_envelope_clearance_pairs=len(nativ),hole_clearance_pairs=len(hole_v),edge_or_keepout_pairs=len(edge),movable_courtyard_overlaps=place_coll,fixed_bbox_overlaps=fixed_overlap)
report=dict(summary=summary,net_connectivity=net_groups,clearance_findings=viol,overlaps=shorts,pad_only_envelope_findings=nativ,hole_clearance=hole_v,edge_findings=edge,limitations=['Conservative rectangular pad envelopes not exact native pad polygons; geometric distance audit only.','Counts of violation pairs may include multiple segments of one underlying issue.','Inner plane connectivity is evaluated only if geometric plane proxies are present; not native zone fill verification.','Source board net labels used; no independent schematic parity or functional validation.'])
(D/'audit.json').write_text(json.dumps(report,indent=2));print(json.dumps(summary,indent=2));print('top clearance findings',viol[:12]);print('overlaps',shorts[:12])
