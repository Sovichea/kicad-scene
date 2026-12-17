"""Routing search representation for ``pcb-geometry/1``.

This module validates the search contract and provides fast conservative
geometry for candidate generation. It is not a second acceptance authority:
accepted candidates are rechecked by :mod:`kicad_scene.drc`, and final native
and zone geometry use the production model and filler.
"""
from __future__ import annotations

from ..track_geometry import track_centerline, track_copper

import hashlib
import itertools
import json
import math
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box
from shapely.strtree import STRtree
from ..drill_geometry import internal_drill

SCHEMA='pcb-geometry/1'

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def positive(v,zero=False):
    if type(v) not in (int,float) or not math.isfinite(v) or v<0 or (not zero and v==0):raise ValueError('invalid dimension')
    return v

def xy(p):
    if not isinstance(p,list) or len(p)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p):raise ValueError('invalid point')
    return p

def shape(s):
    k=s['kind']
    if k=='rect':
        b=s['bounds'];xy(b[:2]);xy(b[2:]);
        if b[0]>=b[2] or b[1]>=b[3]:raise ValueError('invalid rectangle')
        g=box(*b)
    elif k=='circle':g=Point(*xy(s['at'])).buffer(positive(s['diameter'])/2,quad_segs=32)
    elif k=='polygon':
        for ring in [s['outer'],*s.get('holes',[])]:
            if len(ring)<3:raise ValueError('invalid ring')
            for p in ring:xy(p)
        g=Polygon(s['outer'],s.get('holes',[]))
    else:raise ValueError('unsupported shape '+str(k))
    if not g.is_valid or g.is_empty or g.area<=0:raise ValueError('invalid copper/region shape')
    return g

def clearance(b,a,z,layer=None):
    rules=b['rules'];base=max(rules['clearance_mm'],rules['net_clearance_mm'].get(a,0),rules['net_clearance_mm'].get(z,0))
    c=b.get('constraints') or {}
    base=max(base,c.get('clearance_mm',0),c.get('net_clearance_mm',{}).get(a,0),c.get('net_clearance_mm',{}).get(z,0))
    if layer is not None:
        values=constraint_layer(b,layer) or {}
        if values.get('clearance') is not None:base=max(base,values['clearance'])
    return base

def constraint_layer(b,layer):
    c=b.get('constraints') or {}
    layers=c.get('layers') or {}
    if not layers:return None
    if layer in layers:return layers[layer]
    names=list(layers)
    try:i=b['layers'].index(layer)
    except ValueError:return None
    if i==0:return layers[names[0]]
    if i==len(b['layers'])-1:return layers[names[-1]]
    for name in names:
        if name not in ('F.Cu','B.Cu',names[0],names[-1]):return layers[name]
    return layers[names[-1]]

def pour_exclusions(b, layers):
    """Validate optional pour-only areas without interpreting them as obstacles."""
    exclusions = b.get("pour_exclusions", [])
    if not isinstance(exclusions, list):
        raise ValueError("invalid pour exclusions")
    ids = {z["id"] for key in ("regions", "keepouts") for z in b.get(key, [])}
    for z in exclusions:
        if not isinstance(z, dict) or set(z) - {"id", "layers", "shape", "name"}:
            raise ValueError("unsupported pour exclusion fields")
        zid = z.get("id")
        if not isinstance(zid, str) or not zid or zid in ids:
            raise ValueError("duplicate/invalid pour exclusion identity")
        ids.add(zid)
        area = shape(z["shape"])
        if area.geom_type != "Polygon" or area.interiors or not area.is_valid or area.is_empty:
            raise ValueError("pour exclusion requires one simple polygon")
        ls = z.get("layers")
        if (not isinstance(ls, list) or not ls or not all(isinstance(v, str) for v in ls)
                or len(set(ls)) != len(ls) or not set(ls) <= set(layers)
                or not isinstance(z.get("name", ""), str)):
            raise ValueError("invalid pour exclusion layers or name")
    return exclusions


def validate(b):
    if b['schema']!=SCHEMA or b['units']!='mm':raise ValueError('unsupported geometry schema/units')
    digest(b);shape(b['outline']);ls=b['layers'];ns=b['nets'];r=b['rules']
    if not ls or len(set(ls))!=len(ls) or not all(isinstance(x,str) and x for x in ls):raise ValueError('invalid layers')
    if len(set(ns))!=len(ns) or not all(isinstance(x,str) and x for x in ns):raise ValueError('invalid nets')
    for k in ('clearance_mm','hole_clearance_mm','edge_clearance_mm'):positive(r[k],True)
    if 'smd_drill_clearance_mm' in r:positive(r['smd_drill_clearance_mm'],True)
    if not set(r['net_clearance_mm'])<=set(ns):raise ValueError('unknown clearance net')
    for v in r['net_clearance_mm'].values():positive(v,True)
    c=b.get('constraints')
    if c is not None:
        if not isinstance(c,dict):raise ValueError('invalid constraints bundle')
        for layer,values in c.get('layers',{}).items():
            if layer not in ls or not isinstance(values,dict):raise ValueError('invalid constraint layer')
            for k in ('min_track_width','clearance','min_edge_clearance'):
                if values.get(k) is not None:positive(values[k],True)
        for net,v in c.get('net_clearance_mm',{}).items():
            if net not in ns:raise ValueError('unknown constrained clearance net')
            positive(v,True)
        for k in ('track_width_mm','hole_clearance_mm','edge_clearance_mm','hole_to_hole_mm'):
            if c.get(k) is not None:positive(c[k],True)
        for k in ('via_diameter_mm','via_drill_mm'):
            if c.get(k) is not None:positive(c[k])
        if c.get('via_ring_mm') is not None:positive(c['via_ring_mm'],True)
        recorded=b.get('constraints_fingerprint')
        if recorded is not None and c.get('fingerprint') not in (None,recorded):
            raise ValueError('stale routing constraints fingerprint')
    def unique(rows):
        ids=[x['id'] for x in rows]
        if len(set(ids))!=len(ids) or not all(isinstance(x,str) and x for x in ids):raise ValueError('duplicate/invalid identity')
    unique(b['parts']);unique(b['pads']+b['tracks']+b['vias']+b['regions']);unique(b['keepouts'])
    refs={p['id'] for p in b['parts']}
    for p in b['parts']:
        shape(p['envelope']);xy(p['origin'])
        if type(p['fixed']) is not bool:raise ValueError('invalid mobility')
    for p in b['pads']:
        if p['part'] not in refs or not isinstance(p['pin'],str):raise ValueError('unknown pad owner/pin')
        shape(p['shape']);xy(p['at']);positive(p['drill_mm'],True)
        if p.get('drill_slot') is not None:internal_drill(p)
        if type(p['plated']) is not bool or p['plated'] and not p['drill_mm']:raise ValueError('invalid plating')
        if not p['layers'] or not set(p['layers'])<=set(ls) or len(set(p['layers']))!=len(p['layers']):raise ValueError('invalid pad layers')
        if p['net'] is not None and p['net'] not in ns:raise ValueError('unknown pad net')
    for t in b['tracks']:
        xy(t['a']);xy(t['b']);positive(t['width_mm'])
        if 'mid' in t:xy(t['mid']);track_centerline(t)
        if t['a']==t['b'] or t['layer'] not in ls or t['net'] not in ns:raise ValueError('invalid track')
        cl=constraint_layer(b,t['layer'])
        minimum=(c or {}).get('track_width_mm')
        if cl and cl.get('min_track_width') is not None:
            minimum=max(minimum or 0,cl['min_track_width'])
        if minimum is not None and t['width_mm']<minimum-1e-9:raise ValueError('track below effective minimum width')
    for v in b['vias']:
        xy(v['at']);positive(v['drill_mm']);positive(v['diameter_mm'])
        if v['diameter_mm']<=v['drill_mm'] or v['net'] not in ns or v['layers']!=ls:raise ValueError('only full-stack through vias supported')
        c=b.get('constraints') or {}
        if c.get('via_diameter_mm') is not None and v['diameter_mm']<c['via_diameter_mm']-1e-9:raise ValueError('via below effective minimum diameter')
        if c.get('via_drill_mm') is not None and v['drill_mm']<c['via_drill_mm']-1e-9:raise ValueError('via drill below effective minimum')
        if c.get('via_ring_mm') is not None and (v['diameter_mm']-v['drill_mm'])/2<c['via_ring_mm']-1e-9:raise ValueError('via annular ring below effective minimum')
    for z in b['regions']:
        shape(z['shape'])
        if z['net'] not in ns or z['layer'] not in ls:raise ValueError('invalid copper region')
        if z.get('fill_status') not in (None,'provisional','generated','stored','unfilled'):
            raise ValueError('invalid region fill status')
        if type(z.get('reserve_outline', False)) is not bool:
            raise ValueError('invalid region reservation')
        if z.get('fill_status') == 'unfilled' and z.get('fills'):
            raise ValueError('unfilled region cannot contain stored copper')
    pour_exclusions(b, ls)
    for k in b['keepouts']:
        shape(k['shape'])
        if not k['layers'] or not set(k['layers'])<=set(ls):raise ValueError('invalid keepout layers')
        if k.get('owner_footprint') is not None and (not isinstance(k['owner_footprint'], str) or not k['owner_footprint']):
            raise ValueError('invalid keepout owner')
        if type(k.get('blocks_footprints',False)) is not bool:
            raise ValueError('invalid keepout footprint rule')
    from .tuning_windows import windows
    windows(b)
    return b

def region_definition(row):
    """Authoritative zone settings, independent of disposable fill evidence."""
    return {k: v for k, v in row.items() if k not in
            ("fills", "fill_status", "fill_algorithm", "fill_fingerprint")}


def has_refillable_zones(board):
    return any(z.get("fill_status") == "unfilled" for z in board["regions"])


@lru_cache(maxsize=4)
def _refilled_regions(serialized):
    """Derived, immutable fill for exactly this routing snapshot, never its parent.

    Use the canonical zone solver and the portable project context. Cache by
    complete input (not zone outline alone): added copper changes antipads.
    """
    from .. import pcb_model, constraints, drc, zone_fill
    data = json.loads(serialized)
    path = Path("routing-snapshot.json")
    board = pcb_model._from_pcb_geometry(data, path)
    catalog, profile, stackup, _ = drc._manufacturer(
        path, None, None, None, None, None, project_context=board.project_context)
    resolver = constraints.ConstraintResolver(
        path, catalog=catalog, profile=profile, stackup=stackup,
        board_rules=board.rules, project_context=board.project_context)
    report = zone_fill.fill(board, resolver)
    errors = [f.message for f in report.findings if f.severity == "error"]
    if errors or report.unsupported:
        raise ValueError("routing zone refill failed: " + "; ".join([*errors, *report.unsupported]))
    return report.fills


def region_copper(board, *, actual=False):
    """Search reservations and derived electrical copper are different views."""
    generated = (_refilled_regions(json.dumps(board, sort_keys=True, separators=(",", ":")))
                 if actual and has_refillable_zones(board) else {})
    for z in board["regions"]:
        status = z.get("fill_status")
        if status == "unfilled":
            if actual:
                g = generated.get(z["id"], {}).get(z["layer"])
                if g is None:
                    raise ValueError("missing regenerated region: " + z["id"])
                for i, p in enumerate([g] if g.geom_type == "Polygon" else getattr(g, "geoms", ())):
                    if not p.is_empty:
                        yield z, f"{z['id']}:fill:{i}", p
            elif z.get("reserve_outline"):
                yield z, z["id"], shape(z["shape"])
        elif status in ("generated", "stored") and "fills" in z:
            for i, p in enumerate(z["fills"]):
                if p.get("layer", z["layer"]) == z["layer"]:
                    yield z, f"{z['id']}:fill:{i}", shape(p["shape"])
        else:
            # Legacy explicitly authored solid/provisional region contract.
            yield z, z["id"], shape(z["shape"])


def copper(b, *, actual=False):
    """Layer-specific shapes; plated pads and vias bridge only their declared layers.
    Unplated/unnamed pads are obstacles, not connections. Round and oval drills use tessellated physical envelopes.
    """
    out=defaultdict(list)
    for p in b['pads']:
        g=shape(p['shape'])
        for l in p['layers']:out[l].append((p['id'],p['net'],g,'pad',p['id'] if p['plated'] else None))
    for t in b['tracks']:out[t['layer']].append((t['id'],t['net'],track_copper(t),'track',None))
    for v in b['vias']:
        g=Point(*v['at']).buffer(v['diameter_mm']/2,quad_segs=32)
        for l in v['layers']:out[l].append((v['id'],v['net'],g,'via',v['id']))
    for z, identifier, geom in region_copper(b, actual=actual):
        out[z['layer']].append((identifier,z['net'],geom,'region',None))
    return out

def holes(b):
    return [(p['id'],internal_drill(p)[0],'pad') for p in b['pads'] if p['drill_mm']]+[(v['id'],Point(*v['at']).buffer(v['drill_mm']/2,quad_segs=24),'via') for v in b['vias']]

def smd_drill_policy(b):
    """Optional physical hole-to-SMD-land rule, independent of electrical net."""
    return b["rules"].get("smd_drill_clearance_mm")


def smd_lands(b):
    return [(p["id"], shape(p["shape"])) for p in b["pads"]
            if not p["drill_mm"] and not p["plated"]]


def hole_spacing(board):
    constraints = board.get("constraints") or {}
    return max(board["rules"]["hole_clearance_mm"],
               constraints.get("hole_clearance_mm") or 0,
               constraints.get("hole_to_hole_mm") or 0)


def audit(b):
    """Independent physical-contact connectivity; all nets, no attempt-log counts."""
    validate(b);out=copper(b, actual=True);parent={};bridges={};term=defaultdict(list);findings=[];pad_findings=[];tol=1e-5
    def find(a):
        parent.setdefault(a,a)
        while parent[a]!=a:parent[a]=parent[parent[a]];a=parent[a]
        return a
    def union(a,z):parent[find(a)]=find(z)
    strict=b['rules'].get('strict_pad_checks',False)
    c=b.get('constraints') or {}
    outline=shape(b['outline'])
    edge_min=max(b['rules']['edge_clearance_mm'],c.get('edge_clearance_mm') or 0)
    edge=outline.buffer(-edge_min);ks=[(k,shape(k['shape'])) for k in b['keepouts']]
    maxc=max([b['rules']['clearance_mm'],*b['rules']['net_clearance_mm'].values(),
              c.get('clearance_mm') or 0,*c.get('net_clearance_mm',{}).values(),
              *[(v.get('clearance') or 0) for v in c.get('layers',{}).values()]])
    for l,items in out.items():
        layer_edge=outline.buffer(-max(edge_min,(constraint_layer(b,l) or {}).get('min_edge_clearance') or 0))
        tree=STRtree([o[2] for o in items])
        for i,(id,n,g,kind,bridge) in enumerate(items):
            u=(l,i);find(u)
            if bridge is not None:
                if bridge in bridges:union(u,bridges[bridge])
                else:bridges[bridge]=u
            if kind=='pad' and n is not None:term[id].append(u)
            if (kind!='pad' or strict) and (not layer_edge.buffer(1e-6).covers(g) or any(l in k['layers'] and g.relate_pattern(s, 'T********') for k,s in ks)):
                findings.append(['edge_or_keepout',l,id])
            for j in tree.query(g.buffer(maxc+tol)):
                j=int(j)
                if j<=i:continue
                id2,n2,g2,k2,_=items[j];d=g.distance(g2)
                if n==n2 and n is not None:
                    if d<1e-7:union(u,(l,j))
                    continue
                if n==n2 and n is None and not strict:continue
                required_clearance=clearance(b,n,n2,l)
                if d<required_clearance-tol or d<1e-7:
                    rec=['short' if d<1e-7 else 'clearance',l,*sorted([id,id2])]
                    (pad_findings if kind==k2=='pad' else findings).append(rec)
    hs=holes(b)
    from .tuning_windows import findings as tuning_findings
    findings.extend(tuning_findings(b,out,hs))
    tree=STRtree([h[1] for h in hs]);hc=max(b['rules']['hole_clearance_mm'],c.get('hole_clearance_mm') or 0)
    hh=hole_spacing(b)
    # Non-plated drills have no electrical connection, even if a pad has a net.
    # Check the actual drill envelope against copper on every layer.
    if strict:
        nonplated={p['id'] for p in b['pads'] if p['drill_mm'] and not p['plated']}
        for id,g,_ in hs:
            if not edge.buffer(1e-6).covers(g):findings.append(['hole_edge',id])
            if id not in nonplated:continue
            for l,items in out.items():
                for id2,n2,g2,k2,_ in items:
                    if id2!=id and (g.distance(g2)<hc-tol or g.intersects(g2)):
                        findings.append(['hole_copper',l,id,id2])
    for i,(id,g,k) in enumerate(hs):
        for j in tree.query(g.buffer(hh+tol)):
            j=int(j)
            if j<=i or (k==hs[j][2]=='pad' and not strict):continue
            if g.distance(hs[j][1])<hh-tol:findings.append(['hole',*sorted([id,hs[j][0]])])
    smd_min = smd_drill_policy(b)
    if smd_min is not None:
        lands = smd_lands(b)
        index = STRtree([land[1] for land in lands])
        for via in b["vias"]:
            drill = Point(*via["at"]).buffer(via["drill_mm"]/2, quad_segs=32)
            for j in index.query(drill.buffer(smd_min+tol)):
                identifier, land = lands[int(j)]
                if drill.intersects(land) or drill.distance(land) < smd_min-tol:
                    findings.append(["via_smd_drill_clearance", via["id"], identifier])
    fixed=[]
    parts=b['parts'];envelopes=[shape(p['envelope']) for p in parts];placement_index=STRtree(envelopes)
    for i,geom in enumerate(envelopes):
        for j in placement_index.query(geom):
            j=int(j)
            if j<=i:continue
            a,z=parts[i],parts[j]
            # Courtyards describe assembly space on a mounting side. Copper
            # and drill checks above still apply across the board thickness.
            if {a.get('layer','F.Cu'),z.get('layer','F.Cu')}=={'F.Cu','B.Cu'}:continue
            if geom.intersection(envelopes[j]).area<=1e-6:continue
            rec=['placement',*sorted([a['id'],z['id']])];(fixed if a['fixed'] and z['fixed'] else findings).append(rec)
    nets={}
    for n in b['nets']:
        # A physical terminal is a pad record; duplicate pin numbers are not magical joins.
        groups=defaultdict(list)
        for p in b['pads']:
            if p['net']==n:
                nodes=term[p['id']];groups[find(nodes[0])].append(p['id'])
                # Non-plated multi-layer pads require explicit bridge, otherwise unsupported.
                if len({find(x) for x in nodes})!=1:raise ValueError('unbridged multi-layer terminal')
        tt=sum(map(len,groups.values()));nets[n]={'terminals':tt,'components':len(groups),'joined':tt-len(groups),'required':max(0,tt-1),'groups':sorted(sorted(g) for g in groups.values())}
    return {'schema':'pcb-geometry-audit/1','digest':digest(b),'nets':nets,'findings':sorted(findings),'baseline_pad_findings':sorted(pad_findings),'fixed_overlap':sorted(fixed),'joined_links':sum(x['joined'] for x in nets.values()),'required_links':sum(x['required'] for x in nets.values()),'limitations':['Extracted pad shapes and round/oval drill geometry; no native rule parity, fabrication, SI/PI or EMC acceptance.','Pad-only findings, source holes and fixed overlaps are not release approval.']}
