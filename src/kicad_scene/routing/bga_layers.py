"""Experimental BGA interstitial escape + atomic shared trunk layer selection.

Uses real through vias; temporary terminals are confined to a planar search
view. The physical board retains the original BGA lands and is reaudited.
Not an arbitrary mid-route multilayer bundle search or delay/SI qualification.
"""
from copy import deepcopy
import math
from itertools import product
from collections import defaultdict
from shapely.ops import unary_union
from .group import pair_spacing_measurement
from .timing_bundle import _quality, _region_track_copper, window_region
from shapely.geometry import Point
from .geometry import audit, digest, shape, clearance, copper
from .placement import clean, preserves_connections
from .timing_bundle import route_timing_bundle, _angular, audit_bundle_quality, _routing_region, _contains_copper
from ..track_geometry import track_length, track_copper


def dogbone(board, pads, pitch=.8, width=.1, diameter=.48, drill=.25, shift=None, target=None):
    """Try four interstitial offsets, jointly for the entire ordered bank."""
    ids=set(pads); inventory={p['id']:p for p in board['pads']}
    if not ids or len(ids)!=len(pads):raise ValueError('empty or repeated bank')
    if any(not inventory[k]['net'] or inventory[k]['layers']!=['F.Cu'] for k in ids):raise ValueError('expected assigned top lands')
    before=audit(board)
    for dx,dy in ([shift] if shift is not None else product((pitch/2,-pitch/2),repeat=2)):
        if abs(abs(dx)-pitch/2)>1e-8 or abs(abs(dy)-pitch/2)>1e-8:raise ValueError('non-interstitial dogbone')
        c=deepcopy(board);launch={}
        for k in pads:
            p=inventory[k];at=[round(p['at'][0]+dx,6),round(p['at'][1]+dy,6)]
            v={'id':'bga:v:'+k,'net':p['net'],'at':at,'diameter_mm':diameter,'drill_mm':drill,'layers':list(board['layers'])}
            t={'id':'bga:t:'+k,'net':p['net'],'a':p['at'],'b':at,'width_mm':width,'layer':'F.Cu'}
            c['vias'].append(v);c['tracks'].append(t);launch[k]={'via':v,'track':t}
        result=audit(c)
        if clean(result) and preserves_connections(before,result):return c,launch
    return board,None


def return_vias(board, launches, net='GND', diameter=.48,drill=.25):
    """Try nearby symmetric-reference stitching candidates, report misses.

    A via within 1.6 mm of the signal via is a geometric proxy only; the
    plane connectivity/antipads must be checked after filling.
    """
    c=deepcopy(board);result=[];before=audit(c)
    for bank in launches:
        for key in (list(bank)[0],list(bank)[-1]):
            at=bank[key]['via']['at'];accepted=None
            for dx,dy in [(0,-.8),(0,.8),(-.8,0),(.8,0),(-.8,-.8),(.8,.8),(-.8,.8),(.8,-.8),(0,-1.6),(0,1.6),(-1.6,0),(1.6,0)]:
                pos=[round(at[0]+dx,6),round(at[1]+dy,6)]
                existing=next((v for v in c['vias'] if v['net']==net and math.dist(v['at'],pos)<1e-6),None)
                if existing:accepted=existing;break
                v={'id':'return:'+key,'net':net,'at':pos,'diameter_mm':diameter,'drill_mm':drill,'layers':list(c['layers'])}
                c['vias'].append(v);a=audit(c)
                if clean(a) and preserves_connections(before,a):accepted=v;break
                c['vias'].pop()
            result.append({'signal':key,'via':accepted['id'] if accepted else None,'distance_mm':math.dist(at,accepted['at']) if accepted else None})
    return c,result


def audit_bga_bundle(board,request,expected_target=None,*,expected_vias=None):
    """Independent multilayer path audit: pads, real vias and layer-local geometry.

    A projected 2D self-distance test confuses tracks on opposite sides of a
    through via. Audit each physical same-layer chain, and explicitly join
    layers only at a real plated via. No vertical delay qualification.
    """
    spec=request['timing'];policy=request['bundle_routing'];members=[m for p in spec['pairs'] for m in p['group']['members']];nets={m['net'] for m in members};pads={p['id']:p for p in board['pads']};bad=[];lengths={};counts={};layers={};quality={};spacing={};returns=[]
    protected=set(request.get('protected_layers',[]));target=expected_target if expected_target is not None else spec.get('target_length_mm')
    region,guard=_routing_region(board,nets,board['layers'][0],policy)
    ground=[v for v in board['vias'] if v['net']=='GND']
    def node(l,p):return l,tuple(round(x,6) for x in p)
    for m in members:
        n=m['net'];ts=[t for t in board['tracks'] if t['net']==n];vs=[v for v in board['vias'] if v['net']==n];counts[n]=len(vs);lengths[n]=sum(map(track_length,ts));layers[n]=sorted({t['layer'] for t in ts});graph=defaultdict(list);by_layer=defaultdict(list)
        for t in ts:
            l=t['layer'];a,b=node(l,t['a']),node(l,t['b']);graph[a].append(b);graph[b].append(a);by_layer[l].append(t)
            if l in protected:bad.append([n,t['id'],'protected signal layer'])
            if region is not None and not _contains_copper(region,guard,_region_track_copper(t)):bad.append([n,t['id'],'track outside region'])
        for v in vs:
            attached=[node(l,v['at']) for l in v['layers'] if node(l,v['at']) in graph]
            if len(attached)!=2 or v['layers']!=board['layers']:bad.append([n,v['id'],'via must join exactly two routed layers']);continue
            a,b=attached;graph[a].append(b);graph[b].append(a)
            if region is not None and not _contains_copper(region,guard,Point(*v['at']).buffer(v['diameter_mm']/2,quad_segs=128)):bad.append([n,v['id'],'via outside region'])
            returns.append({'net':n,'signal_via':v['id'],'nearest_ground_via_mm':min((math.dist(v['at'],q['at']) for q in ground),default=None)})
        ends=[]
        for side in ('from','to'):
            p=pads.get(m[side]);candidates=[node(l,p['at']) for l in p['layers'] if node(l,p['at']) in graph] if p is not None and p['net']==n else []
            if len(candidates)!=1:bad.append([n,side,'missing exact pad termination'])
            else:ends.extend(candidates)
        if len(ends)==2:
            todo=[ends[0]];seen=set()
            while todo:
                a=todo.pop()
                if a in seen:continue
                seen.add(a);todo.extend(graph[a])
            if seen!=set(graph) or ends[1] not in seen or any(len(v)!=(1 if k in ends else 2) for k,v in graph.items()):bad.append([n,'path is not one open chain'])
        if expected_vias is not None and counts[n]!=expected_vias:bad.append([n,'unexpected via count',counts[n],expected_vias])
        # The two disconnected top-side dogbones are separate physical chains.
        # Audit each, then check their same-layer mutual self-clearance.
        quality[n]={}
        for l,tracks in by_layer.items():
            links=defaultdict(set)
            for i,t in enumerate(tracks):
                for k in ('a','b'):links[node(l,t[k])].add(i)
            left=set(range(len(tracks)));components=[];rows=[]
            while left:
                stack=[min(left)];indices=set()
                while stack:
                    i=stack.pop()
                    if i in indices:continue
                    indices.add(i)
                    for k in ('a','b'):stack.extend(links[node(l,tracks[i][k])]-indices)
                left-=indices;part=[tracks[i] for i in sorted(indices)];r=_quality(part,policy);rows.append(r);components.append(unary_union([track_copper(t) for t in part]));bad.extend([[n,l,*v] for v in r['violations']])
            for i,a in enumerate(components):
                if any(a.distance(b)<policy.get('self_gap_mm',.15)-1e-6 for b in components[i+1:]):bad.append([n,l,'separate same-layer paths too close'])
            quality[n][l]=rows
    bad.extend(_angular(board,nets)['violations'])
    for w in board.get('tuning_windows',[]):
        if region is not None and ({w['net'],w.get('partner_net')}&nets) and not region.covers(window_region(w)):bad.append([w['id'],'tuning reservation outside region'])
    adjusted={};intra={}
    for pair in spec['pairs']:
        g=pair['group'];a,b=[m['net'] for m in g['members']];intra[g['id']]=abs(lengths[a]-lengths[b]);adjusted[g['id']]=(lengths[a]+lengths[b])/2-pair.get('offset_mm',0)
        if intra[g['id']]>g['max_skew_mm']+1e-5:bad.append([g['id'],'intra-pair skew'])
        if counts[a]!=counts[b]:bad.append([g['id'],'asymmetric via count'])
        if lengths[a]>0 and lengths[b]>0:
            gg={**g,'allowed_layers':sorted(set(layers[a]+layers[b]))};inventory={n:[t['id'] for t in board['tracks'] if t['net']==n] for n in (a,b)};r=pair_spacing_measurement(board,gg,inventory);spacing[g['id']]=r
            if r is not None and not r['pass']:bad.append([g['id'],'pair spacing'])
    target=max(adjusted.values()) if target is None else target;inter=max(adjusted.values())-min(adjusted.values());tol=spec['max_inter_skew_mm']
    if inter>tol+1e-5 or any(abs(v-target)>tol+1e-5 for v in adjusted.values()):bad.append(['timing-group length mismatch'])
    if len(set(counts.values()))!=1:bad.append(['asymmetric timing-group via counts'])
    return {'status':'blocked' if bad else 'accepted','violations':bad,'target_length_mm':target,'lengths_mm':lengths,'via_counts':counts,'max_intra_skew_mm':max(intra.values()),'inter_skew_mm':inter,'layers':layers,'quality':quality,'pair_spacing':spacing,'return_proximity':returns,'scope':'physical planar path and symmetric through-via counts; not delay or SI qualification'}


def _bank_shifts(board, members, pitch):
    """Prefer outward escapes with aligned transverse offsets at both banks."""
    pads={p['id']:p for p in board['pads']}
    rows=[[pads[m[k]]['at'] for m in members] for k in ('from','to')]
    normals=[[(r[-1][i]-r[0][i])/math.dist(r[0],r[-1]) for i in range(2)] for r in rows]
    heads=[(n[1],-n[0]) for n in normals]
    offsets=list(product((pitch/2,-pitch/2),repeat=2))
    def dot(a,b):return sum(x*y for x,y in zip(a,b))
    return sorted(product(offsets,repeat=2),key=lambda ab:(-dot(ab[0],heads[0])+dot(ab[1],heads[1]),abs(dot(ab[0],normals[0])-dot(ab[1],normals[1])),ab))


def route_bga_bundle(board,request,layers,*,force_escape=False,pitch=.8,diameter=.48,drill=.25,escape_width=None,max_launch_trials=16,allocated_shifts=None,channel_escape=False,max_channel_trials=4,allocated_channels=None):
    """Select a common trunk layer; fall back atomically to another layer.

    The launch view only changes the terminals of this bundle. Other physical
    through vias remain obstacles. Full-board geometry is the acceptance gate.
    """
    before=audit(board);attempts=[];policy=request['bundle_routing'];pairs=request['timing']['pairs'];members=[m for p in pairs for m in p['group']['members']];nets={m['net'] for m in members}
    if request.get('baseline_digest')!=digest(board):raise ValueError('stale bundle intent')
    if not clean(before):raise ValueError('unclean baseline')
    if any(t['net'] in nets for t in board['tracks']+board['vias']):raise ValueError('expected unrouted bundle')
    if len(layers)!=len(set(layers)) or not set(layers)<=set(board['layers']) or set(layers)&set(request.get('protected_layers',[])):raise ValueError('invalid candidate layers')
    width=pairs[0]['group']['width_mm']
    escape_width=width if escape_width is None else escape_width
    if not 0<escape_width<=width or type(max_launch_trials) is not int or not 1<=max_launch_trials<=16:raise ValueError('invalid escape search policy')
    if type(max_channel_trials) is not int or not 1<=max_channel_trials<=16:raise ValueError('invalid channel search budget')
    if allocated_channels is not None and (not channel_escape or allocated_shifts is None or len(layers)!=1 or len(allocated_channels)!=2):raise ValueError('planned channels require one allocated layer and both banks')
    shifts=_bank_shifts(board,members,pitch)
    if allocated_shifts is not None:
        choice=tuple(tuple(v) for v in allocated_shifts)
        if choice not in shifts:raise ValueError('invalid allocated bank shifts')
        shifts=[choice]
        force_escape=True
    banks=None
    def launch_banks():
        # A site's legality does not depend on the candidate trunk layer:
        # plated through vias occupy every layer. Cache each bank option once.
        choices={side:{} for side in ('from','to')}
        for side in choices:
            for shift in sorted({ab[0 if side=='from' else 1] for ab in shifts}):
                _,launch=dogbone(board,[m[side] for m in members],pitch,escape_width,diameter,drill,shift=shift)
                if launch:choices[side][shift]=launch
        return choices
    for layer in layers:
        if layer=='F.Cu' and force_escape:continue
        q=deepcopy(request);q['baseline_digest']=digest(board)
        for p in q['timing']['pairs']:p['group']['allowed_layers']=[layer]
        if layer=='F.Cu':
            try:c,r=route_timing_bundle(board,q)
            except ValueError as exc:r={'status':'blocked','reason':str(exc)};c=board
            attempts.append({'layer':layer,'status':r['status'],'reason':r.get('reason'),'search':r.get('search')})
            if r['status']=='accepted':
                checked=audit_bga_bundle(c,request,r['target_length_mm'],expected_vias=0)
                if checked['status']!='accepted':attempts[-1].update(status='blocked',reason='physical path audit rejected top route',violations=checked['violations']);continue
                return c,{**r,'physical_audit':checked,'trunk_layer':layer,'layer_attempts':attempts,'launches':{},'via_count_per_signal':0,'physical_lengths_mm':{m['net']:sum(track_length(t) for t in c['tracks'] if t['net']==m['net']) for m in members}}
            continue
        if banks is None:banks=launch_banks()
        if not banks['from'] or not banks['to']:
            attempts.append({'layer':layer,'status':'blocked','reason':'no legal bank offset','source_options':len(banks['from']),'destination_options':len(banks['to'])});continue
        tried=0
        for src_shift,dst_shift in shifts:
            if src_shift not in banks['from'] or dst_shift not in banks['to']:continue
            if tried>=max_launch_trials:break
            tried+=1
            a,z=banks['from'][src_shift],banks['to'][dst_shift]
            c=deepcopy(board)
            for launch in (a,z):
                c['tracks'].extend(deepcopy(x['track']) for x in launch.values())
                c['vias'].extend(deepcopy(x['via']) for x in launch.values())
            if not clean(audit(c)):
                attempts.append({'layer':layer,'source_shift':src_shift,'destination_shift':dst_shift,'status':'blocked','reason':'endpoint banks conflict'});continue
            launch={**a,**z}
            region,guard=_routing_region(c,nets,layer,policy)
            if region is not None and any(not _contains_copper(region,guard,track_copper(v['track'])) or not _contains_copper(region,guard,Point(*v['via']['at']).buffer(diameter/2)) for v in launch.values()):attempts.append({'layer':layer,'source_shift':src_shift,'destination_shift':dst_shift,'status':'blocked','reason':'launch outside authorized region'});continue
            # A physical escape stage can reach a clear ordered bank without
            # forcing the full miter envelope through the via field.
            options=[(None,None)]
            if channel_escape:
                from .bga_channels import bank_channels
                # A reserved channel is regenerated and revalidated against current
                # copper, never trusted as a user-provided route.
                cap=128 if allocated_channels is not None else 8
                left=list(bank_channels(c,a,[m['from'] for m in members],'from',layer,policy,width,escape_width,pitch,region,guard,limit=cap))
                right=list(bank_channels(c,z,[m['to'] for m in members],'to',layer,policy,width,escape_width,pitch,region,guard,limit=cap))
                if allocated_channels is not None:
                    left=[ch for ch in left if ch==allocated_channels[0]];right=[ch for ch in right if ch==allocated_channels[1]]
                combos=sorted(product(left,right),key=lambda ab:(sum(x['neckdown_mm'] for x in ab),sum(x['length_mm'] for x in ab)))
                options=combos[:max_channel_trials]
                if not options:
                    attempts.append({'layer':layer,'source_shift':src_shift,'destination_shift':dst_shift,'status':'blocked','reason':'no clear local escape bank','source_channels':len(left),'destination_channels':len(right)})
            physical_launch=c
            for channels in options:
                c=deepcopy(physical_launch);anchors={k:v['via']['at'] for k,v in launch.items()};extra=math.sqrt(2)*pitch
                if channels[0] is not None:
                    for ch in channels:
                        c['tracks'].extend(ch['tracks']);anchors.update(ch['anchors']);extra+=ch['length_mm']
                    if not clean(audit(c)):continue
                shadow=deepcopy(c);shadow['tracks']=[t for t in shadow['tracks'] if t['net'] not in nets];shadow['vias']=[v for v in shadow['vias'] if v['net'] not in nets]
                for p in shadow['pads']:
                    if p['id'] in launch:
                        at=anchors[p['id']];p.update(at=at,shape={'kind':'circle','at':at,'diameter':width if channels[0] is not None else diameter},layers=[layer])
                q=deepcopy(request)
                for p in q['timing']['pairs']:p['group']['allowed_layers']=[layer]
                q['baseline_digest']=digest(shadow)
                # Both dogbones and both channel escapes add equal planar
                # length to every member; adjust an explicit target accordingly.
                if 'target_length_mm' in q['timing']:q['timing']['target_length_mm']-=extra
                try:core,r=route_timing_bundle(shadow,q)
                except ValueError as exc:core=shadow;r={'status':'blocked','reason':str(exc)}
                attempts.append({'layer':layer,'source_shift':src_shift,'destination_shift':dst_shift,'status':r['status'],'reason':r.get('reason'),'search':r.get('search'),'channel_escape':channels[0] is not None,'channel_lengths_mm':[ch['length_mm'] for ch in channels if ch is not None]})
                if r['status']!='accepted':continue
                c['tracks'] += [t for t in core['tracks'] if t['net'] in nets];c['tuning_windows']=core.get('tuning_windows',[])
                c,returns=return_vias(c,(a,z))
                if any(v['via'] is None for v in returns):attempts[-1].update(status='blocked',reason='return-via placement unavailable');continue
                final=audit(c);physical={n:sum(track_length(t) for t in c['tracks'] if t['net']==n) for n in nets}
                adjusted={p['group']['id']:sum(physical[m['net']] for m in p['group']['members'])/2-p.get('offset_mm',0) for p in pairs}
                tol=q['timing']['max_inter_skew_mm'];target=r['target_length_mm']+extra
                if not clean(final) or not preserves_connections(before,final) or any(final['nets'][n]['components']!=1 for n in nets) or any(final['nets'][n]!=before['nets'][n] for n in set(board['nets'])-nets) or any(abs(v-target)>tol+1e-5 for v in adjusted.values()) or any(abs(physical[p['group']['members'][0]['net']]-physical[p['group']['members'][1]['net']])>p['group']['max_skew_mm']+1e-5 for p in pairs) or _angular(c,nets)['violations']:
                    attempts[-1].update(status='blocked',reason='physical board gate rejected core');continue
                checked=audit_bga_bundle(c,request,target,expected_vias=2)
                if checked['status']!='accepted':attempts[-1].update(status='blocked',reason='physical path audit rejected internal route',violations=checked['violations']);continue
                return c,{'status':'accepted','physical_audit':checked,'trunk_layer':layer,'layer_attempts':attempts,'launches':launch,'return_vias':returns,'via_count_per_signal':2,'physical_lengths_mm':physical,'target_length_mm':target,'adjusted_lengths_mm':adjusted,'core_report':r,'channel_escape':channels if channels[0] is not None else None,'scope':'planar lengths including dogbones; equal through-via counts, no electrical delay/stub qualification'}
    return board,{'status':'blocked','rolled_back':True,'layer_attempts':attempts,'reason':'no accepted shared trunk and launch allocation in budget'}


def route_allocated_bga_bundle(board,request,layers,allocation,**kwargs):
    """Consume only this group's planned launches, preserving other site reservations.

    If the trunk fails, return the original provisional launch board unchanged.
    An allocation is never counted as routed until the physical path audit passes.
    """
    if request.get('baseline_digest')!=digest(board):raise ValueError('stale allocated bundle intent')
    members=[m for p in request['timing']['pairs'] for m in p['group']['members']]
    expected={m[k] for m in members for k in ('from','to')};launch=allocation['launches']
    if set(launch)!=expected:raise ValueError('allocated bank inventory differs')
    base=deepcopy(board);shifts=allocation['shifts'];pads={p['id']:p for p in base['pads']}
    for i,side in enumerate(('from','to')):
        for m in members:
            pid=m[side];row=launch[pid];t=row['track'];v=row['via']
            at=[round(x+d,6) for x,d in zip(pads[pid]['at'],shifts[i])]
            if v['at']!=at or t['b']!=at or t['a']!=pads[pid]['at'] or t['net']!=m['net'] or v['net']!=m['net'] or t not in base['tracks'] or v not in base['vias']:
                raise ValueError('planned launch copper differs from board')
            if t['width_mm']!=kwargs.get('escape_width',.1) or v['diameter_mm']!=kwargs.get('diameter',.48) or v['drill_mm']!=kwargs.get('drill',.25):raise ValueError('planned launch dimensions differ')
            base['tracks'].remove(t);base['vias'].remove(v)
    q=deepcopy(request);q['baseline_digest']=digest(base)
    kwargs.setdefault('escape_width',.1)
    c,r=route_bga_bundle(base,q,layers,allocated_shifts=shifts,**kwargs)
    if r['status']!='accepted':return board,{**r,'rolled_back':True,'reserved_launches_retained':True}
    if any(x not in c['tracks'] for x in (v['track'] for v in launch.values())) or any(x not in c['vias'] for x in (v['via'] for v in launch.values())):
        return board,{'status':'blocked','reason':'trunk did not preserve allocated launches','rolled_back':True}
    return c,{**r,'used_joint_launch_allocation':True}
