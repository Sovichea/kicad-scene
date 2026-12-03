"""Route a multi-terminal board using bounded, independently checked branch transactions.
Explicit power planes are geometric polygons, not manufacturing zone fills.
"""
import argparse,copy,json,math
from pathlib import Path
from shapely.geometry import Point,LineString,Polygon
from shapely.ops import unary_union
from geometry_model import audit,copper,holes,shape,clearance,digest
from geometry_route import bind,run,D

def plane_escape(b,p,diam=.5,drill=.2,width=.12):
    net=p['net']; center=p['at']; cu=copper(b); edge=shape(b['outline']).buffer(-b['rules']['edge_clearance_mm'])
    via_obs=unary_union([g.buffer(clearance(b,net,q)+.012) for l in b['layers'] for _,q,g,_,_ in cu[l] if q!=net])
    trace_obs=unary_union([g.buffer(clearance(b,net,q)+.012) for _,q,g,_,_ in cu['F.Cu'] if q!=net])
    hole_obs=unary_union([g.buffer(b['rules']['hole_clearance_mm']+.012) for _,g,_ in holes(b)])
    candidates=[]
    for ix in range(-18,19):
      for iy in range(-18,19):
        if ix==iy==0:continue
        a=[round(center[0]+ix*.1,6),round(center[1]+iy*.1,6)]
        candidates.append((math.hypot(ix,iy),a))
    for _,a in sorted(candidates):
      disk=Point(*a).buffer(diam/2,quad_segs=32);hole=Point(*a).buffer(drill/2,quad_segs=24)
      if not edge.covers(disk) or disk.intersects(via_obs) or hole.intersects(hole_obs):continue
      line=LineString([center,a]).buffer(width/2,quad_segs=16)
      if not edge.covers(line) or line.intersects(trace_obs):continue
      b['tracks'].append(dict(id='escape:t:'+p['id'],net=net,layer='F.Cu',a=center,b=a,width_mm=width))
      b['vias'].append(dict(id='escape:v:'+p['id'],net=net,at=a,diameter_mm=diam,drill_mm=drill,layers=b['layers']))
      return True
    return False

def build_plane(b,net,layer):
    # Exclude all foreign copper on the plane layer, including every through via.
    clear=[g.buffer(clearance(b,net,q)+.035,quad_segs=8) for _,q,g,_,_ in copper(b)[layer] if q!=net]
    # Exclude mechanical holes and explicit layer keepouts as well as copper.
    npth={p['id'] for p in b['pads'] if p['drill_mm'] and not p['plated']}
    clear += [g.buffer(b['rules']['hole_clearance_mm']+.035) for id,g,_ in holes(b) if id in npth]
    clear += [shape(k['shape']).buffer(.035) for k in b['keepouts'] if layer in k['layers']]
    region=shape(b['outline']).buffer(-b['rules']['edge_clearance_mm']-.04).difference(unary_union(clear))
    polygons=list(region.geoms) if region.geom_type=='MultiPolygon' else [region]
    for i,p in enumerate(polygons):
      if p.geom_type!='Polygon' or p.area<.03:continue
      def ring(r):return [[round(x,6),round(y,6)] for x,y in list(r.coords)[:-1]]
      b['regions'].append(dict(id=f'plane:{net}:{i}',net=net,layer=layer,shape=dict(kind='polygon',outer=ring(p.exterior),holes=[ring(h) for h in p.interiors])))

def _route_pass(base,rf,planes,priority=()):
    b=copy.deepcopy(base);initial=audit(b);fail=[];attempts=[]
    if initial['findings'] or initial['baseline_pad_findings'] or initial['fixed_overlap']:
      return b,{'status':'placement_blocked','initial':initial,'audit':initial,'attempts':attempts}
    # First reserve nearby plane escapes at every SMD terminal. Skip pad groups already
    # connected to a plated pad (including exposed-pad thermal vias).
    for net,layer in planes.items():
      pads=[p for p in b['pads'] if p['net']==net]
      plated=[p for p in pads if p['plated'] and layer in p['layers']]
      for p in pads:
        if 'F.Cu' not in p['layers'] or p['plated']:continue
        if any(shape(p['shape']).intersects(shape(q['shape'])) for q in plated):continue
        if not plane_escape(b,p):fail.append(p['id'])
    kernel=bind(D/'corridor.so')
    # Route RF/clock first on top only. Never make a via-based shortcut on RF.
    order=[n for n in b['nets'] if n not in planes]
    rank={n:i for i,n in enumerate(priority)}
    order.sort(key=lambda n:(0,rank[n]) if n in rank else (1 if n in rf else 2,n))
    limits=b['outline']['bounds']
    for n in order:
      pads={p['id']:p for p in b['pads'] if p['net']==n};blocked=set()
      for _ in range(max(0,len(pads)-1)*3):
        before=audit(b);groups=before['nets'][n]['groups']
        if len(groups)<=1:break
        pairs=sorted((math.dist(pads[a]['at'],pads[z]['at']),a,z) for i,g in enumerate(groups) for h in groups[i+1:] for a in g for z in h if tuple(sorted((a,z))) not in blocked)
        if not pairs:break
        _,a,z=pairs[0];blocked.add(tuple(sorted((a,z))))
        aa,zz=pads[a]['at'],pads[z]['at'];active=['F.Cu'] if n in rf else ['F.Cu','B.Cu','In2.Cu']
        ok=False
        for margin in (3.,9.,100.):
          reg=[max(limits[0],min(aa[0],zz[0])-margin),max(limits[1],min(aa[1],zz[1])-margin),min(limits[2],max(aa[0],zz[0])+margin),min(limits[3],max(aa[1],zz[1])+margin)]
          # 0.05 mm endpoint grid for 0.4 mm-pitch QFN; align region origin.
          reg=[math.floor(reg[0]*20)/20,math.floor(reg[1]*20)/20,math.ceil(reg[2]*20)/20,math.ceil(reg[3]*20)/20]
          i=dict(schema='pcb-route-branch/1',baseline_digest=digest(b),net=n,terminals=[a,z],active_layers=active,protected_layers=[],protected_nets=[],width_mm=.12,grid_mm=.05,max_length_mm=90,via_diameter_mm=.5,via_drill_mm=.2,max_vias=0 if n in rf else 4,max_cells=500000,region_mm=reg,costs=dict(layer_weights=[1] if n in rf else [1,1,1.65],via=28,secondary_via_extra=12,bend=5,extra_turn=3))
          c,r=run(b,i,kernel)
          if r['status']=='accepted':b=c;ok=True;blocked.clear();break
        attempts.append({'net':n,'terminals':[a,z],'status':'accepted' if ok else 'blocked','reason':r.get('reason')})
      # Continue with unrelated nets, preserve blocked nets explicitly in final report.
    for n,l in planes.items():build_plane(b,n,l)
    final=audit(b)
    complete=final['joined_links']==final['required_links'] and not final['findings'] and not final['baseline_pad_findings'] and not final['fixed_overlap']
    return b,dict(status='accepted' if complete else 'incomplete',initial=initial,audit=final,plane_escape_failures=fail,attempts=attempts)

def route_board(base,rf,planes,priority=(),max_passes=2):
    """Retry an incomplete candidate from the immutable placement, not a damaged route.

    Within each pass accepted branches are append-only. A second pass promotes
    the actual disconnected signal nets ahead of the original priorities. Keep
    the best audited result if the alternative is no better.
    """
    if not isinstance(max_passes,int) or not 1<=max_passes<=4:raise ValueError('invalid pass budget')
    if not set(priority)<=set(base['nets']) or len(set(priority))!=len(priority):raise ValueError('invalid net priority')
    if not set(planes)<=set(base['nets']) or not set(planes.values())<=set(base['layers']) or len(set(planes.values()))!=len(planes):raise ValueError('invalid independent planes')
    best=None;passes=[];order=list(priority);seen=set()
    for _ in range(max_passes):
      key=tuple(order)
      if key in seen:break
      seen.add(key)
      b,r=_route_pass(base,rf,planes,order)
      a=r['audit'];open_nets=[n for n,g in a['nets'].items() if g['components']>1]
      passes.append(dict(priority=order,status=r['status'],joined=a['joined_links'],required=a['required_links'],open_nets=open_nets))
      score=(r['status']=='accepted',-(len(a['findings'])+len(a['baseline_pad_findings'])+len(a['fixed_overlap'])),a['joined_links'])
      if best is None or score>best[0]:best=(score,b,r)
      if r['status'] in ('accepted','placement_blocked'):break
      order=list(dict.fromkeys([n for n in open_nets if n not in planes]+order))
    _,b,r=best;r['passes']=passes
    r['open_nets']={n:g['groups'] for n,g in r['audit']['nets'].items() if g['components']>1}
    return b,r

def main():
    p=argparse.ArgumentParser();p.add_argument('board',type=Path);p.add_argument('intent',type=Path);p.add_argument('output',type=Path);p.add_argument('report',type=Path);a=p.parse_args()
    base=json.loads(a.board.read_text());i=json.loads(a.intent.read_text())
    b,r=route_board(base,set(i['rfNets']),i['planes'],i.get('routePriority',[]))
    a.output.write_text(json.dumps(b,indent=2,allow_nan=False));a.report.write_text(json.dumps(r,indent=2,allow_nan=False))
    print(r['status'],r['audit']['joined_links'],r['audit']['required_links'],len(r['audit']['findings']),len(r['audit']['baseline_pad_findings']))
    for n,groups in r['open_nets'].items():print('open net',n,groups)
    # Preserve draft for inspection even when incomplete. Acceptance is a separate gate.
if __name__=='__main__':main()
