"""Bounded physical escape-channel discovery before shared trunk routing.

The ordered bank is translated through candidate interstitial channels by
cardinal/45-degree segments. Only the local channel may neck down. The trunk
keeps its original width and pitch. No claim of general inner-ball escape.
"""
from itertools import product
import math
from shapely.geometry import Point
from shapely.strtree import STRtree
from .geometry import copper, clearance, shape, constraint_layer, holes
from .timing_bundle import _contains_copper, _region_track_copper
from .tuning_windows import windows
from ..track_geometry import track_length


def bank_channels(board, launch, ordered_pads, side, layer, policy, trunk_width,
                  escape_width, pitch, region=None, guard=0., limit=8, outward=None):
    """Yield bounded translated ordered banks with actual channel copper.

    Each candidate uses the same path vector and width at corresponding
    segments, so its planar length is identical for every member. No pad or
    via is moved. Clearance checks use individual copper, not the full bank
    envelope. The caller must independently audit the full merged route.
    """
    pads={p['id']:p for p in board['pads']};parts={p['id']:p for p in board['parts']}
    pts=[launch[k]['via']['at'] for k in ordered_pads];nets=[pads[k]['net'] for k in ordered_pads]
    if len(pts)==1:
        if outward not in ((1,0),(-1,0),(0,1),(0,-1)):raise ValueError('single-pad escape requires a cardinal outward direction')
        u=list(outward);n=[-u[1],u[0]]
    else:
        if outward is not None:raise ValueError('ordered bank derives its own outward direction')
        n=[(pts[-1][i]-pts[0][i])/math.dist(pts[0],pts[-1]) for i in range(2)]
        if not any(abs(abs(v)-1)<1e-8 for v in n):return
        u=[n[1],-n[0]] if side=='from' else [-n[1],n[0]]
    def dot(a,b):return sum(x*y for x,y in zip(a,b))
    def at(p,s,t):return [round(p[i]+s*u[i]+t*n[i],6) for i in range(2)]
    # A cardinal bank's package edge gives a reproducible search origin, not
    # a manually supplied escape point. Allow extra space to clear the via field.
    edge=max(dot(p,u) for k in ordered_pads for p in shape(parts[pads[k]['part']]['envelope']).exterior.coords)
    start=dot(pts[0],u);step=pitch/2
    base=max(step,math.ceil((edge-start+step)/step-1e-9)*step)
    c=board.get('constraints') or {};cl=constraint_layer(board,layer) or {}
    outline=shape(board['outline']).buffer(-max(board['rules']['edge_clearance_mm'],c.get('edge_clearance_mm') or 0,cl.get('min_edge_clearance') or 0))
    items=copper(board)[layer];ks=[shape(k['shape']) for k in board['keepouts'] if layer in k['layers']]
    ks.extend(s for w,s in windows(board) if w['layer']==layer)
    # NPTHs have no conductive land and need explicit drill clearance.
    npth={p['id'] for p in board['pads'] if p['drill_mm'] and not p['plated']}
    ks.extend(g.buffer(board['rules']['hole_clearance_mm']) for i,g,_ in holes(board) if i in npth)
    foreign={net:[(g,clearance(board,net,m,layer)) for _,m,g,_,_ in items if m!=net] for net in nets}
    trees={n:STRtree([g for g,_ in fs]) for n,fs in foreign.items()}
    cmax={n:max((d for _,d in fs),default=0.) for n,fs in foreign.items()}
    # Match the conservative envelope gate at the synthetic trunk terminal.
    # Otherwise many short channels end before the backbone can start.
    radius=(math.dist(pts[0],pts[-1])/2+trunk_width/2)/math.cos(math.pi/8)+.02
    fullnets=set(nets)
    own={v['via']['id'] for v in launch.values()}
    external=[(g,radius+max(clearance(board,net,m,layer) for net in nets)) for i,m,g,_,_ in items if i not in own and m not in fullnets]
    external.extend((g,radius+board['rules']['hole_clearance_mm']) for i,g,_ in holes(board) if i not in own)
    external.extend((g,radius) for g in ks)
    ext_tree=STRtree([g for g,_ in external]);ext_max=max((d for _,d in external),default=0.)
    def anchor_ok(anchors):
        p=Point(*(sum(a[i] for a in anchors.values())/len(anchors) for i in range(2)))
        return (outline.buffer(-radius).covers(p) and (region is None or region.buffer(-radius-guard).covers(p))
                and not any(p.distance(external[int(i)][0])<external[int(i)][1]-1e-8 for i in ext_tree.query(p.buffer(ext_max))))
    minstraight=policy.get('min_straight_mm',0.)
    def legal(t):
        g=_region_track_copper(t)
        return (outline.covers(g) and (region is None or _contains_copper(region,guard,g))
                and not any(g.intersects(k) for k in ks)
                and not any(g.distance(foreign[t['net']][int(i)][0])<foreign[t['net']][int(i)][1]-1e-6 or g.intersects(foreign[t['net']][int(i)][0]) for i in trees[t['net']].query(g.buffer(cmax[t['net']]+1e-6))))
    options=[]
    for total,shift in product((base+i*step for i in range(9)),(0.,-step,step)):
        # Shift immediately into the channel or after a short straight lead.
        for lead in ([0.] if shift==0 else [0.,step]):
            endj=lead+abs(shift)
            if total-endj<max(minstraight,step)-1e-8:continue
            coords=[(0.,0.)]+([(lead,0.)] if lead else [])+([(endj,shift)] if shift else [])+[(total,shift)]
            anchors={k:at(p,total,shift) for k,p in zip(ordered_pads,pts)}
            if not anchor_ok(anchors):continue
            # Subdivide long straight segments to confine neck-down to the
            # actual pinch point. Merge equal-width neighbors afterwards.
            split=[coords[0]]
            for a,b in zip(coords,coords[1:]):
                count=max(1,int(round((b[0]-a[0])/step))) if a[1]==b[1] else 1
                split.extend(tuple(a[i]+(b[i]-a[i])*j/count for i in range(2)) for j in range(1,count+1))
            coords=split
            tracks=[];narrow=0.;bad=False
            # Keep full width if it fits all lanes. Otherwise neck down only
            # this corresponding segment, restoring width at the next joint.
            for j,(a,b) in enumerate(zip(coords,coords[1:])):
                seg=[{'id':f'bga:channel:{side}:{k}:{j}','net':net,'layer':layer,'a':at(p,*a),'b':at(p,*b),'width_mm':trunk_width} for k,net,p in zip(ordered_pads,nets,pts)]
                if not all(map(legal,seg)):
                    for t in seg:t['width_mm']=escape_width
                    if not all(map(legal,seg)):bad=True;break
                    narrow+=track_length(seg[0])
                if track_length(seg[0])<minstraight-1e-8:bad=True;break
                tracks.extend(seg)
            if bad:continue
            # Same-net joins are intentional. Other lanes must remain clear.
            geoms=[_region_track_copper(t) for t in tracks]
            if any(a['net']!=b['net'] and g.distance(h)<clearance(board,a['net'],b['net'],layer)-1e-6 for i,(a,g) in enumerate(zip(tracks,geoms)) for b,h in zip(tracks[i+1:],geoms[i+1:])):continue
            merged=[]
            for net in nets:
                for t in [t for t in tracks if t['net']==net]:
                    if merged and merged[-1]['net']==net and merged[-1]['width_mm']==t['width_mm'] and merged[-1]['b']==t['a']:
                        a,b,c=merged[-1]['a'],t['a'],t['b']
                        if abs((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]))<1e-8:
                            merged[-1]['b']=t['b'];continue
                    merged.append(t)
            tracks=merged
            length=sum(track_length(t) for t in tracks if t['net']==nets[0])
            options.append(((round(narrow,6),round(length,6),abs(shift),lead,total,shift),{'tracks':tracks,'anchors':anchors,'length_mm':length,'neckdown_mm':narrow,'offset_mm':shift,'outward_mm':total}))
            if len(pts)==1 and limit==1 and narrow==0 and shift==0:
                yield options[-1][1];return
    for _,r in sorted(options,key=lambda x:x[0])[:limit]:yield r
