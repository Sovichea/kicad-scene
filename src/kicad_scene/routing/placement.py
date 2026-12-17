"""Bounded routing-aware placement: test actual copper before accepting a pose.

The caller owns the permitted poses and electrical routing constraints. Existing
copper and every previously connected pad group are preserved. No global placement
or signal-integrity certification is implied by a successful transaction.
"""
from __future__ import annotations

from ..track_geometry import track_copper, track_length

import copy
import math

from shapely.geometry import LineString, Point, box
from shapely.strtree import STRtree

from .geometry import audit, clearance, constraint_layer, copper, digest, holes, shape, xy, positive
from .group import route_group, group_nets
from .group_search import search_group
from .kernel import load_kernel
from .transaction import route_two_terminal
from .tuning_windows import obstacles as tuning_obstacles, courtyard_conflicts, drill_obstacles


def moved_board(base, poses, movable, protected_nets=(), *, allow_drilled=False):
    """Apply cardinal rigid transforms to existing native-backed geometry."""
    if poses and any(k.get('blocks_footprints') for k in base['keepouts']):
        raise ValueError('native footprint placement rules require manual verification')
    owners={k.get('owner_footprint') for k in base['keepouts']}
    if owners.intersection(poses):
        raise ValueError('cannot move a component that owns a native keepout')
    if poses and base.get('regions'):
        raise ValueError('placement search requires pre-fill geometry')
    board=copy.deepcopy(base)
    parts={p['id']:p for p in board['parts']}
    outline=shape(board['outline'])
    edge_regions={layer:outline.buffer(-max(board['rules']['edge_clearance_mm'],(board.get('constraints') or {}).get('edge_clearance_mm') or 0,(constraint_layer(board,layer) or {}).get('min_edge_clearance') or 0)) for layer in board.get('layers', [])}
    keepouts=[(set(k['layers']),shape(k['shape'])) for k in board['keepouts']]
    for ref,pose in poses.items():
        if ref not in movable or ref not in parts or parts[ref]['fixed']:
            raise ValueError(f'fixed or unauthorized component: {ref}')
        part=parts[ref];old=part['origin'];new=xy(pose['origin'])
        angle=pose.get('angle',part.get('angle',0))
        if type(angle) not in (float,int) or not math.isfinite(angle):
            raise ValueError('invalid placement angle')
        delta=angle-part.get('angle',0)
        if delta%90:
            raise ValueError('placement rotation must be a cardinal relative rotation')
        pads=[p for p in board['pads'] if p['part']==ref]
        if not allow_drilled and any(p['drill_mm'] for p in pads):
            raise ValueError('placement search only moves surface-mount parts')
        if any(p['net'] in protected_nets for p in pads):
            raise ValueError(f'component touches protected net: {ref}')
        co,si=round(math.cos(math.radians(delta))),round(math.sin(math.radians(delta)))
        def transform(q):
            x,y=q[0]-old[0],q[1]-old[1]
            return [round(new[0]+co*x-si*y,6),round(new[1]+si*x+co*y,6)]
        def transform_shape(s):
            if s['kind']=='rect':
                x,y,u,v=s['bounds'];points=[transform([x,y]),transform([x,v]),transform([u,y]),transform([u,v])]
                s['bounds']=[min(p[0] for p in points),min(p[1] for p in points),max(p[0] for p in points),max(p[1] for p in points)]
            elif s['kind']=='circle':s['at']=transform(s['at'])
            elif s['kind']=='polygon':
                s['outer']=[transform(p) for p in s['outer']]
                s['holes']=[[transform(p) for p in ring] for ring in s.get('holes',[])]
            else:raise ValueError('unsupported placement shape')
        transform_shape(part['envelope'])
        if not outline.covers(shape(part['envelope'])):
            raise ValueError(f'component courtyard outside board: {ref}')
        if courtyard_conflicts(board,part):
            raise ValueError(f'component courtyard intersects tuning window: {ref}')
        if 'reference_at' in part:part['reference_at']=transform(part['reference_at'])
        for pad in pads:
            pad['at']=transform(pad['at']);transform_shape(pad['shape'])
            if 'angle_deg' in pad:pad['angle_deg']=(pad['angle_deg']-delta)%360
            if pad.get('drill_slot'):
                pad['drill_slot']['angle_deg']=(pad['drill_slot']['angle_deg']+delta)%360
            g=shape(pad['shape'])
            for layer in pad['layers']:
                if not edge_regions[layer].covers(g):
                    raise ValueError(f'moved pad violates edge clearance: {pad["id"]}')
                if any(layer in layers and g.intersects(region) for layers,region in keepouts):
                    raise ValueError(f'moved pad intersects keepout: {pad["id"]}')
                if any(g.intersects(r) for r in tuning_obstacles(board,layer,kind='pad')):
                    raise ValueError(f'moved pad intersects tuning window: {pad["id"]}')
        owned_ids={p['id'] for p in pads}
        if any(g.intersects(r) for identifier,g,_ in holes({**board,'vias':board.get('vias',[])}) if identifier in owned_ids for r in drill_obstacles(board)):
            raise ValueError(f'moved drill intersects tuning window: {ref}')
        part['origin']=list(new);part['angle']=angle%360
        if 'native_angle_deg' in part:part['native_angle_deg']=(part['native_angle_deg']-delta)%360
    return board


def preserves_connections(before,after):
    return all(any(set(g)<=set(h) for h in after['nets'][n]['groups'])
               for n,net in before['nets'].items() for g in net['groups'])


def clean(result):
    return not any(result[k] for k in ('findings','baseline_pad_findings','fixed_overlap'))


def enumerate_poses(board, request):
    """Rank legal-looking grid poses before spending routing trials on them.

    The prefilter checks courtyard, copper and drills; final audit and actual
    route trials remain authoritative. Grid size and returned options are bounded.
    """
    ref=request['ref'];part=next((p for p in board['parts'] if p['id']==ref),None)
    if part is None or part['fixed']:
        raise ValueError('unknown or fixed placement search component')
    region=request['region_mm'];shape({'kind':'rect','bounds':region})
    step=positive(request.get('step_mm',.25));angles=request.get('angles',[part.get('angle',0)])
    limit=request.get('max_options',8)
    if type(limit) is not int or not 1<=limit<=32 or not 1<=len(angles)<=4:
        raise ValueError('invalid pose search options')
    nx,ny=[math.floor((region[i+2]-region[i])/step+1e-8)+1 for i in range(2)]
    if nx*ny*len(angles)>4096:
        raise ValueError('pose grid exceeds budget')
    owned=[p for p in board['pads'] if p['part']==ref];owned_ids={p['id'] for p in owned}
    other_parts=[shape(p['envelope']) for p in board['parts'] if p['id']!=ref];index=STRtree(other_parts)
    others={l:[(n,g) for identifier,n,g,_,_ in items if identifier not in owned_ids] for l,items in copper(board).items()}
    copper_indexes={l:STRtree([g for _,g in items]) for l,items in others.items()}
    drills=[g for identifier,g,_ in holes(board) if identifier not in owned_ids];drill_index=STRtree(drills)
    min_drill=board['rules'].get('smd_drill_clearance_mm')
    max_clear=max([board['rules']['clearance_mm'],*board['rules']['net_clearance_mm'].values(),
        (board.get('constraints') or {}).get('clearance_mm') or 0,*((board.get('constraints') or {}).get('net_clearance_mm') or {}).values(),
        *[(v.get('clearance') or 0) for v in ((board.get('constraints') or {}).get('layers') or {}).values()]])
    focus=set(request.get('focus_nets',[]));targets={n:[p['at'] for p in board['pads'] if p['part']!=ref and p['net']==n] for n in {p['net'] for p in owned} if n is not None}
    outline=shape(board['outline']);keepouts=[(k['layers'],shape(k['shape'])) for k in board['keepouts']]
    small={**{k:board[k] for k in ('outline','rules','layers','keepouts')},'constraints':board.get('constraints'),'tuning_windows':board.get('tuning_windows',[]),'nets':board['nets'],'parts':[part],'pads':owned,'vias':[]}
    ranked=[]
    for ix in range(nx):
        for iy in range(ny):
            for angle in angles:
                pose={'origin':[round(region[0]+ix*step,6),round(region[1]+iy*step,6)],'angle':angle}
                try:trial=moved_board(small,{ref:pose},{ref})
                except ValueError:continue
                envelope=shape(trial['parts'][0]['envelope'])
                if any(envelope.intersection(other_parts[int(j)]).area>1e-6 for j in index.query(envelope)):
                    continue
                legal=True;wire=0.
                for p in trial['pads']:
                    g=shape(p['shape']);net=p['net']
                    if not outline.buffer(-board['rules']['edge_clearance_mm']).covers(g):legal=False;break
                    if any(set(p['layers'])&set(ls) and g.intersects(k) for ls,k in keepouts):legal=False;break
                    for layer in p['layers']:
                        if layer not in copper_indexes:continue
                        for j in copper_indexes[layer].query(g.buffer(max_clear+1e-5)):
                            n,z=others[layer][int(j)];d=g.distance(z)
                            if (net!=n or net is None) and (d<clearance(board,net,n,layer)-1e-5 or d<1e-7):legal=False;break
                        if not legal:break
                    if not legal:break
                    if min_drill is not None and not p['drill_mm'] and any(g.intersects(drills[int(j)]) or g.distance(drills[int(j)])<min_drill-1e-5 for j in drill_index.query(g.buffer(min_drill+1e-5))):legal=False;break
                    if net in targets and targets[net] and (not focus or net in focus):wire+=min(math.dist(p['at'],q) for q in targets[net])
                if legal:
                    ranked.append((wire,math.dist(part['origin'],pose['origin']),ix,iy,angle,pose))
    ranked.sort(key=lambda item:item[:5])
    return [item[-1] for item in ranked[:limit]]


def local_branch(board,request,kernel):
    """Search a bounded window, then recheck the appended geometry globally.

    Crop obstacles, never physical terminal semantics. Keep a conservative
    margin and preserve the full original outline and all routing constraints.
    """
    settings=copy.deepcopy(request)
    pads={p['id']:p for p in board['pads']}
    terminals=[pads[x] for x in settings['terminals']]
    if any(p['net']!=settings['net'] for p in terminals):
        raise ValueError('branch terminal/net mismatch')
    margin=settings.pop('margin_mm',4)
    if not 1<=margin<=30:raise ValueError('invalid branch margin')
    step=settings['grid_mm'];a,b=[p['at'] for p in terminals]
    x0,y0,x1,y1=shape(board['outline']).bounds
    bounds=[max(x0,math.floor((min(a[0],b[0])-margin)/step)*step),max(y0,math.floor((min(a[1],b[1])-margin)/step)*step),min(x1,math.ceil((max(a[0],b[0])+margin)/step)*step),min(y1,math.ceil((max(a[1],b[1])+margin)/step)*step)]
    # Search-only cropping is not an acceptance authority.
    window=box(*bounds).buffer(3)
    near=lambda g:g.intersects(window)
    local={**board,'pads':[p for p in board['pads'] if near(shape(p['shape'])) or p['id'] in settings['terminals']],
           'tracks':[t for t in board['tracks'] if near(track_copper(t))],
           'vias':[v for v in board['vias'] if near(Point(*v['at']).buffer(v['diameter_mm']/2))],
           'regions':[r for r in board['regions'] if near(shape(r['shape']))],
           'keepouts':[k for k in board['keepouts'] if near(shape(k['shape']))]}
    owners={p['part'] for p in local['pads']}
    local['parts']=[{k:v for k,v in p.items() if k!='footprint_native'} for p in board['parts'] if p['id'] in owners or near(shape(p['envelope']))]
    settings.update(schema='pcb-route-branch/1',baseline_digest=digest(local),region_mm=bounds)
    candidate,report=route_two_terminal(local,settings,kernel)
    if report['status']!='accepted':return board,report
    result=copy.deepcopy(board)
    occupied={p['id'] for k in ('pads','tracks','vias','regions') for p in result[k]}
    for key in ('tracks','vias'):
        for obj in candidate[key][len(local[key]):]:
            obj=copy.deepcopy(obj)
            while obj['id'] in occupied:obj['id']+=':'
            occupied.add(obj['id']);result[key].append(obj)
    before,after=audit(board),audit(result)
    net=settings['net']
    if not clean(after) or not preserves_connections(before,after) or not any(set(settings['terminals'])<=set(g) for g in after['nets'][net]['groups']):
        return board,{'status':'blocked','reason':'global branch audit rejected candidate','net':net}
    return result,{**report,'audit':after,'candidate_digest':digest(result)}


def optimize_placement(base,intent,kernel=None):
    """Compare bounded coordinated poses by verified route transactions.

    Every trial uses the same target groups/branches. Evaluate the unchanged
    placement as the control. Commit only a strict connectivity improvement,
    without changing any original copper or disconnecting prior terminals.
    """
    if intent.get('schema')!='pcb-placement-route/1' or intent.get('baseline_digest')!=digest(base):
        raise ValueError('unsupported or stale placement intent')
    budget=intent.get('max_trials',16);trials=copy.deepcopy(intent.get('trials',[]))
    for request in intent.get('search',[]):
        if request['ref'] not in intent.get('movable',[]):raise ValueError('unauthorized placement search component')
        for index,pose in enumerate(enumerate_poses(base,request)):
            trials.append({'id':f"grid:{request['ref']}:{index}",'poses':{request['ref']:pose}})
    if len({t.get('id') for t in trials})!=len(trials) or any(not t.get('id') or t['id']=='unchanged' for t in trials):
        raise ValueError('invalid or duplicate placement trial id')
    if type(budget) is not int or not 1<=budget<=128 or len(trials)+1>budget:
        raise ValueError('invalid placement trial budget')
    movable=set(intent.get('movable',[]));protected=set(intent.get('protected_nets',[]))
    groups=intent.get('groups',[]);branches=intent.get('branches',[])
    grouped={n for g in groups for n in group_nets(g)}
    if len(grouped)!=sum(len(group_nets(g)) for g in groups) or grouped&{r['net'] for r in branches}:
        raise ValueError('grouped nets cannot be routed independently')
    targets=grouped|{r['net'] for r in branches}
    if not targets or targets&protected or not targets<=set(base['nets']):
        raise ValueError('invalid placement routing targets')
    before=audit(base)
    if not clean(before):raise ValueError('baseline geometry must be clean')
    kernel=kernel or load_kernel();rows=[];best=base;best_audit=before;best_score=None;winner=None
    original={p['id']:p for p in base['parts']}
    for index,trial in enumerate([{'id':'unchanged','poses':{}},*trials]):
        row={'id':trial.get('id',str(index)),'poses':trial['poses'],'status':'blocked','routes':[]}
        try:
            board=moved_board(base,trial['poses'],movable,protected)
            placed=audit(board)
            if not clean(placed) or not preserves_connections(before,placed):
                row['reason']='placement clearance or existing connectivity';rows.append(row);continue
            for group in groups:
                router=search_group if group.get('trunk_search') is not None else route_group
                board,report=router(board,group,kernel,protected)
                row['routes'].append({'id':group['id'],'status':report['status'],'reason':report.get('reason'),'report':report})
            if any(r['status']!='accepted' for r in row['routes']):
                row['reason']='required group routing blocked';rows.append(row);continue
            for branch in branches:
                board,report=local_branch(board,branch,kernel)
                row['routes'].append({'net':branch['net'],'status':report['status'],'reason':report.get('reason')})
            after=audit(board)
            if not clean(after) or not preserves_connections(before,after):
                row['reason']='final geometry or prior connectivity';rows.append(row);continue
            gain=sum(after['nets'][n]['joined']-before['nets'][n]['joined'] for n in targets)
            length=sum(track_length(t) for t in board['tracks'][len(base['tracks']):])
            vias=len(board['vias'])-len(base['vias'])
            displacement=sum(math.dist(original[r]['origin'],p['origin']) for r,p in trial['poses'].items())
            score=(gain,-vias,-length,-displacement)
            row.update(status='evaluated',gained_target_links=gain,joined_links=after['joined_links'],added_track_mm=length,added_vias=vias,displacement_mm=displacement)
            if gain>0 and (best_score is None or score>best_score):
                best,best_audit,best_score,winner=board,after,score,row['id']
        except ValueError as error:
            row['reason']=str(error)
        rows.append(row)
    return best,{'schema':'pcb-placement-route-report/1','status':'accepted' if winner else 'blocked','winner':winner,'baseline_digest':digest(base),'candidate_digest':digest(best),'baseline_links':before['joined_links'],'joined_links':best_audit['joined_links'],'required_links':before['required_links'],'trials':rows,'scope':'bounded caller-authorized poses; geometry-only; existing copper and connectivity preserved'}
