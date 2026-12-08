"""Bounded, agent-directed copper relocation and rerouting transactions."""
from __future__ import annotations

from ..track_geometry import track_copper

import copy
from shapely.geometry import LineString, Point
from .geometry import digest, shape, validate, xy
from .checkpoint import verify_checkpoint
from .transaction import run
from .kernel import load_kernel


def repair(board, intent, kernel=None, *, bundle=None):
    """Speculatively edit explicit objects; acceptance requires parent verification."""
    validate(board)
    if intent.get('schema') != 'pcb-route-repair/1' or intent.get('baseline_digest') != digest(board):
        raise ValueError('unsupported or stale repair intent')
    if intent.get('constraints_fingerprint') not in (None, board.get('constraints_fingerprint')):
        raise ValueError('stale repair constraints')
    allowed=set(intent['allowed_nets']); protected=set(intent.get('protected_nets', [])); layers=set(intent.get('protected_layers', []))
    if not allowed or len(allowed)>32 or allowed & protected or not (allowed|protected)<=set(board['nets']) or not layers<=set(board['layers']):
        raise ValueError('invalid repair scope')
    region=shape({'kind':'rect','bounds':intent['region_mm']})
    candidate=copy.deepcopy(board)
    def scope(obj, kind):
        if obj['net'] not in allowed or (kind=='tracks' and obj['layer'] in layers):
            raise ValueError('repair touches protected or unrelated copper')
        g=(track_copper(obj) if kind=='tracks' else Point(*obj['at']).buffer(obj['diameter_mm']/2))
        if not region.covers(g):raise ValueError('repair copper outside bounded region')
    moves=intent.get('move_vias',[]); edits=intent.get('edits',{}); branches=intent.get('branches',[])
    if set(edits)-{'tracks','vias'} or len(moves)>64 or len(branches)>32:
        raise ValueError('invalid repair operation budget')
    if sum(len(e.get('remove',[]))+len(e.get('add',[])) for e in edits.values())>512:
        raise ValueError('repair edit budget exceeded')
    seen=set()
    for move in moves:
        identifier=move['id']; new_at=xy(move['at'])
        if identifier in seen:raise ValueError('duplicate via move')
        seen.add(identifier)
        v=next((v for v in candidate['vias'] if v['id']==identifier),None)
        if v is None:raise ValueError('unknown via move')
        scope(v,'vias');old=v['at'];v['at']=list(new_at);scope(v,'vias')
        # Exact-center junctions move with the via. Other contacts are not
        # guessed: independent connectivity verification rejects lost links.
        for t in candidate['tracks']:
            if t['net']!=v['net'] or not any(t[k]==old for k in ('a','b')):continue
            scope(t,'tracks')
            if 'mid' in t:raise ValueError('moving an arc endpoint requires explicit replacement geometry')
            for k in ('a','b'):
                if t[k]==old:t[k]=list(new_at)
            scope(t,'tracks')
    for kind,e in edits.items():
        remove=e.get('remove',[])
        if len(set(remove))!=len(remove):raise ValueError('duplicate repair removal')
        index={o['id']:o for o in candidate[kind]}
        if not set(remove)<=set(index):raise ValueError('unknown repair removal')
        for id in remove:scope(index[id],kind)
        candidate[kind]=[o for o in candidate[kind] if o['id'] not in remove]
        for obj in e.get('add',[]):
            scope(obj,kind);candidate[kind].append(copy.deepcopy(obj))
    zone_edits=intent.get('zone_edits',[])
    if len(zone_edits)>8 or len({z['id'] for z in zone_edits})!=len(zone_edits):
        raise ValueError('invalid zone edit budget')
    for edit in zone_edits:
        z=next((z for z in candidate['regions'] if z['id']==edit['id']),None)
        if (z is None or z['net'] not in allowed or z['layer'] in layers
                or z.get('fill_status')!='unfilled' or not z.get('reserve_outline')):
            raise ValueError('only explicitly authorized reserved refillable power zones may be edited')
        before,after=shape(z['shape']),shape(edit['shape'])
        if not region.covers(before.symmetric_difference(after)):
            raise ValueError('zone change outside repair region')
        z['shape']=copy.deepcopy(edit['shape'])
    validate(candidate)
    reports=[]
    for branch in branches:
        if branch['net'] not in allowed:raise ValueError('branch outside repair net scope')
        if not region.covers(shape({'kind':'rect','bounds':branch['region_mm']})):
            raise ValueError('branch outside repair region')
        if set(branch['active_layers'])&layers:raise ValueError('branch on protected layer')
        b={**branch,'schema':'pcb-route-branch/1','baseline_digest':digest(candidate),
           'constraints_fingerprint':candidate.get('constraints_fingerprint'),
           'protected_nets':sorted(protected),'protected_layers':sorted(layers)}
        if bundle is not None:
            from .intent import normalize_branch_intent
            b=normalize_branch_intent(candidate,b,bundle,candidate['constraints'])
        previous=candidate
        candidate,r=run(candidate,b,kernel or load_kernel());reports.append(r)
        if r["status"]=="accepted":
            for kind in ("tracks", "vias"):
                old={o["id"]:o for o in previous[kind]}
                new={o["id"]:o for o in candidate[kind]}
                for key in old.keys() | new.keys():
                    if old.get(key)!=new.get(key):
                        if key in old:scope(old[key],kind)
                        if key in new:scope(new[key],kind)
        if r['status']!='accepted':
            return board,{'status':'blocked','reason':'repair branch blocked','branches':reports,'candidate_digest':digest(board)}
    return candidate,{'status':'accepted','baseline_digest':digest(board),'candidate_digest':digest(candidate),'branches':reports,'allowed_nets':sorted(allowed),'changed_zones':[z['id'] for z in zone_edits], 'electrical_requalification_required':bool(zone_edits)}


def evaluate_repair(board, intent, kernel=None, *, bundle=None, **verify_kwargs):
    """Atomic repair with authoritative refill/DRC and partition rollback."""
    candidate,report=repair(board,intent,kernel,bundle=bundle)
    if report['status']=='accepted':
        result=verify_checkpoint(candidate,board,allowed_nets=intent['allowed_nets'],allow_rebuild=True,allowed_region_ids=[z["id"] for z in intent.get("zone_edits",[])],**verify_kwargs)
        report['verification']=result
        if result['status']!='checkpoint-accepted':
            report['status']='rejected';report['reason']=result['reason'];report['rejected_candidate_digest']=report['candidate_digest'];report['candidate_digest']=digest(board);return board,report
    return candidate,report
