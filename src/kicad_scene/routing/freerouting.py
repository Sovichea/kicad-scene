"""Default, isolated Specctra batch adapter for Freerouting 2.6.

The session is untrusted: only new track/via geometry is imported. Existing
objects remain authoritative, and the caller must run independent DRC.
"""
from __future__ import annotations

import copy
import math
import os
from pathlib import Path
import subprocess
import tempfile

from shapely.geometry import Point, Polygon

from ..toolchain_paths import discover_freerouting as discover
from ..sexpr import parse_file, child, child_all
from .geometry import audit, clearance, constraint_layer, digest, hole_spacing, holes, shape, validate
from . import power_reservation


def _um(value):
    return round(float(value) * 1000)


def _point(p):
    return f'{_um(p[0])} {-_um(p[1])}'


def _ring(poly, origin=(0, 0)):
    if poly.geom_type != 'Polygon' or poly.interiors:
        raise ValueError('Freerouting requires simple polygons without holes')
    return ' '.join(_point((x-origin[0], y-origin[1])) for x, y in poly.exterior.coords)


def _pad_shape(pad, layer):
    s, (x, y) = pad['shape'], pad['at']
    if s['kind'] == 'rect':
        a, b, c, d = s['bounds']
        return f'(rect {layer} {_point((a-x,d-y))} {_point((c-x,b-y))})'
    if s['kind'] == 'circle':
        return f'(circle {layer} {_um(s["diameter"])} {_point((s["at"][0]-x,s["at"][1]-y))})'
    geom = shape(s)
    if pad.get('pad_shape') == 'circle' and len(pad.get('size_mm', [])) == 2:
        w, h = pad['size_mm']
        if (abs(w-h) < 1e-9 and w > 0 and not geom.interiors
                and geom.hausdorff_distance(Point(x,y).buffer(w/2, quad_segs=64)) <= .001):
            return f'(circle {layer} {_um(w)})'
    # Quantization can turn a mathematically convex rounded rectangle into
    # hundreds of tiny reflex corners. Freerouting decomposes these into
    # auxiliary obstacles, which needlessly blocks dense pad access. Keep
    # true custom concavity; use the hull of the quantized points only for
    # physically convex lands. The native geometry remains authoritative.
    if not geom.interiors and geom.convex_hull.area - geom.area <= 1e-9:
        projected = Polygon([(_um(a-x), -_um(b-y)) for a,b in geom.exterior.coords]).convex_hull
        if projected.geom_type != 'Polygon':
            raise ValueError('pad collapsed during Specctra coordinate quantization')
        return f'(polygon {layer} 0 ' + ' '.join(f'{int(a)} {int(b)}' for a,b in projected.exterior.coords) + ')'
    return f'(polygon {layer} 0 {_ring(geom, (x,y))})'


def _via_name(diameter, drill, layers):
    return f'Via[0-{len(layers)-1}]_{_um(diameter)}:{_um(drill)}_um'


def _track_key(t):
    return (t['net'],t['layer'],_um(t['width_mm']),tuple(sorted((_point(t['a']),_point(t['b'])))))


def _via_key(v):
    return (v['net'],_point(v['at']),_um(v['diameter_mm']),_um(v['drill_mm']))


def export_design(board, policy):
    validate(board)
    if policy.get('planes') or policy.get('groups') or policy.get('fanout') or policy.get('rf_nets'):
        raise ValueError('Freerouting batch does not implement plane creation, RF, group or fanout intent')
    layers = board['layers']
    if not board['nets']:
        raise ValueError('Freerouting requires at least one net')
    if len(layers) < 2:
        raise ValueError('Freerouting requires at least two copper layers')
    lm = {l: ('F.Cu' if i == 0 else 'B.Cu' if i == len(layers)-1 else f'In{i}.Cu') for i,l in enumerate(layers)}
    nm = {n:f'N{i}' for i,n in enumerate(board['nets'])}
    settings = policy['nets']
    protected = set(policy.get('protected_nets', []))
    if protected:
        baseline_audit = audit(board)
        if any(baseline_audit['nets'][n]['components'] > 1 for n in protected):
            raise ValueError('Freerouting requires protected nets to be connected before batch routing')
    pl = set(policy.get('protected_layers', []))
    active = set(layers)-pl
    filled = []
    for z in board['regions']:
        if z.get('fill_status') == 'unfilled' and not z.get('reserve_outline'):
            if z['net'] in protected or z['layer'] in pl:
                raise ValueError(f"Freerouting cannot omit protected region {z['id']!r} "
                                 f"on net {z['net']!r}, layer {z['layer']}: "
                                 'its fill is absent from the routing input. '
                                 'Keep the approved native copper and use a protected-plane '
                                 'input with actual fill geometry, or route this stage separately.')
            continue
        # Export actual protected copper, not a zone outline. On a routing
        # layer, the plane record reserves just this filled region, not its
        # entire layer. Never import a router's modified plane.
        if (z['net'] not in protected or
                z.get('fill_status') not in ('stored','generated') or not z.get('fills')):
            raise ValueError('Freerouting supports only refillable unreserved zones or '
                             'actual filled protected planes on protected nets; '
                             f"region {z['id']!r}, net {z['net']!r}, layer {z['layer']}, "
                             f"fill status {z.get('fill_status', 'missing')}")
        for f in z['fills']:
            if f.get('layer', z['layer']) != z['layer']:
                raise ValueError('filled plane layer mismatch')
            filled.append((z, shape(f['shape'])))
    reservations = power_reservation.resolve(board, policy)
    reserved_ids = {region['id'] for region, _ in reservations}
    if any(z['layer'] in active and z['id'] not in reserved_ids for z, _ in filled) and any(
            s['max_vias'] != 0 for net, s in settings.items() if net not in protected):
        raise ValueError('Freerouting requires a zero-new-via policy for unreserved protected fills on routing layers')
    from .intent import _validate_layer_width
    for net, s in settings.items():
        if net in protected:
            continue
        if set(s['active_layers']) != active or not active:
            raise ValueError('Freerouting requires the same active layers for every unprotected net')
        if any(not math.isfinite(float(s[k])) or float(s[k]) <= 0 for k in ('width_mm','via_diameter_mm','via_drill_mm','max_length_mm')):
            raise ValueError('invalid Freerouting routing dimensions')
        if s['via_drill_mm'] >= s['via_diameter_mm'] or s['max_vias'] < 0:
            raise ValueError('invalid Freerouting via policy')
        _validate_layer_width(net, s, board.get('constraints') or {})
    if not any(p['net'] is not None for p in board['pads']):
        raise ValueError('Freerouting requires connected pads')
    if any(p['net'] is not None and p['drill_mm'] and not p['plated'] for p in board['pads']):
        raise ValueError('Freerouting cannot route a net-connected nonplated drill')
    if any((set(p['layers']) != set(layers) if p['plated'] else len(p['layers']) != 1) for p in board['pads'] if p['net'] is not None):
        raise ValueError('Freerouting requires single-layer SMD or full-stack plated pads')
    if any(set(v['layers']) != set(layers) for v in board['vias']):
        raise ValueError('Freerouting requires full-stack vias')
    # Scene's pairwise clearance is the maximum of the two net minima and
    # the layer minimum. Encode the net minima separately rather than making
    # the most restrictive power class apply to every fine-pitch signal.
    # Exact geometry is still independently audited on return.
    net_gap = {n: max(clearance(board,n,n,l) for l in layers) for n in nm}
    c = max(net_gap.values())
    default_gap = min(net_gap.values())
    edge = max(board['rules']['edge_clearance_mm'],(board.get('constraints') or {}).get('edge_clearance_mm') or 0,
               *[(constraint_layer(board,l) or {}).get('min_edge_clearance') or 0 for l in layers])
    boundary = shape(board['outline']).buffer(-edge-0.005, join_style=2)
    # Fill reservation and layer-usage policy are independent. A local
    # shaped protected pour does not turn an active layer into a power layer.
    plane_layers = {z["layer"] for z, _ in filled if z["layer"] in pl}
    structure = [f'(layer {lm[l]} (type {"power" if l in plane_layers else "signal"}) (property (index {i})))' for i,l in enumerate(layers)]
    structure.append(f'(boundary (path pcb 0 {_ring(boundary)}))')
    for z, poly in filled:
        # A micrometre-scale surrogate is sufficient for search connectivity:
        # the exact original fill and geometry remain acceptance authority.
        poly = poly.simplify(.001, preserve_topology=True)
        layer = lm[z['layer']]
        def polygon(ring):
            points = list(dict.fromkeys(_point(p) for p in ring.coords))
            if len(points) < 3:
                raise ValueError('filled plane ring collapsed during quantization')
            return f'(polygon {layer} 0 {" ".join(points)})'
        structure.append(f'(plane {nm[z["net"]]} {polygon(poly.exterior)} '+
                         ' '.join(f'(window {polygon(h)})' for h in poly.interiors)+')')
    def keepout(geom, blocked_layers, tag="keepout"):
        # Clip keepouts to the routing boundary; Freerouting can reject
        # areas outside the board.
        clipped = geom.intersection(boundary)
        polygons = [clipped] if clipped.geom_type == 'Polygon' else list(getattr(clipped, 'geoms', []))
        for poly in polygons:
            if poly.geom_type != 'Polygon' or poly.is_empty:
                continue
            for l in blocked_layers:
                structure.append(f'({tag} (polygon {lm[l]} 0 {_ring(poly)}))')
    for obstacle, blocked_layers, tag in power_reservation.search_obstacles(board, policy, reservations):
        keepout(obstacle, blocked_layers, tag)
    for k in board['keepouts']:
        keepout(shape(k['shape']), k['layers'])
    hole_map = {identifier: geom for identifier, geom, _ in holes(board)}
    # Full-stack plated slots are electrically equivalent to other plated
    # terminals for routing, provided their drill is enclosed by the
    # projected land. Preserve the actual slot geometry for drill spacing.
    # A via-only keepout excludes new via copper around each slot drill
    # without blocking a same-net track from reaching its plated terminal.
    min_ring = min((s['via_diameter_mm'] - s['via_drill_mm'])/2 for s in settings.values())
    drill_margin = max(0., hole_spacing(board) - min_ring) + .005
    for pad in board['pads']:
        if pad.get('drill_slot') and pad['net'] is not None:
            if not pad['plated'] or not shape(pad['shape']).buffer(1e-6).covers(hole_map[pad['id']]):
                raise ValueError('Freerouting requires a plated slot contained within its land')
            keepout(hole_map[pad['id']].buffer(drill_margin), layers, tag='via_keepout')
    hole_clearance = max(board['rules']['hole_clearance_mm'], (board.get('constraints') or {}).get('hole_clearance_mm') or 0)
    for pad in board['pads']:
        if pad['net'] is None:
            keepout(shape(pad['shape']).buffer(c+0.005), pad['layers'])
            if pad['id'] in hole_map:
                keepout(hole_map[pad['id']].buffer(hole_clearance+0.005), layers)
    images, pads, places, wires, networks = [], [], [], [], []
    pinmap = {n:[] for n in nm}
    vias = {}
    for i,p in enumerate(board['pads']):
        if p['net'] is None:
            continue
        images.append(f'(image I{i} (pin S{i} 1 0 0))')
        pads.append(f'(padstack S{i} '+ ' '.join(f'(shape {_pad_shape(p,lm[l])})' for l in p['layers'])+' (attach off))')
        places.append(f'(component I{i} (place P{i} {_point(p["at"])} front 0))')
        pinmap[p['net']].append(f'P{i}-1')
    classes = {}
    ignored_classes = []
    for n,s in settings.items():
        name = _via_name(s['via_diameter_mm'],s['via_drill_mm'],layers)
        vias[name] = (s['via_diameter_mm'],s['via_drill_mm'])
        if pinmap[n] or any(t['net']==n for t in board['tracks']+board['vias']) or any(z['net']==n for z,_ in filled):
            networks.append(f'(net {nm[n]} (pins {" ".join(pinmap[n])}))')
            # Group equal routing rules to keep the explicit mixed-class
            # clearance matrix small. Never use a protected layer as signal.
            key = (s['width_mm'], name, tuple(l for l in layers if l in s['active_layers'] and l not in pl), net_gap[n], n in protected)
            classes.setdefault(key, []).append(nm[n])
    class_rows = list(classes.items())
    for i, ((width, via, allowed, gap, locked_class), members) in enumerate(class_rows):
        if locked_class:
            ignored_classes.append(f'C{i}')
        if not allowed:
            allowed = tuple(l for l in layers if l not in pl)
        networks.append(f'(class C{i} {" ".join(members)} (circuit (use_via "{via}") (use_layer {" ".join(lm[l] for l in allowed)})) (rule (width {_um(width)}) (clearance {_um(gap)})))')
    for i, (first, _) in enumerate(class_rows):
        for j, (second, _) in enumerate(class_rows[:i]):
            networks.append(f'(class_class (classes C{j} C{i}) (rule (clearance {_um(max(first[3], second[3]))})))')
    collapsed_track_ids = []
    for t in board['tracks']:
        if 'mid' in t:
            raise ValueError(f"Freerouting cannot project existing curved track {t['id']!r} as a straight chord")
        key = _track_key(t)
        if key[3][0] == key[3][1]:
            # The DSN cannot encode a nonzero track shorter than its grid at
            # this coordinate. Never delete it from the authoritative board.
            collapsed_track_ids.append(t['id'])
            continue
        wires.append(f'(wire (path {lm[t["layer"]]} {_um(t["width_mm"])} {_point(t["a"])} {_point(t["b"])}) (net {nm[t["net"]]}) (type protect))')
    for v in board['vias']:
        name = _via_name(v['diameter_mm'],v['drill_mm'],layers)
        vias[name]=(v['diameter_mm'],v['drill_mm'])
        wires.append(f'(via "{name}" {_point(v["at"])} (net {nm[v["net"]]}) (type protect))')
    for name,(d,_drill) in vias.items():
        pads.append(f'(padstack "{name}" '+ ' '.join(f'(shape (circle {lm[l]} {_um(d)}))' for l in layers)+' (attach off))')
    structure.append('(via '+' '.join(f'"{name}"' for name in vias)+')')
    structure.append(f'(rule (width {_um(min(s["width_mm"] for s in settings.values()))}) (clearance {_um(default_gap)}))')
    identity = {"board": board, "power_reservations": sorted(reserved_ids)} if reserved_ids else board
    name = 'scene_'+digest(identity)[:16]
    dsn = (f'(pcb {name}\n (parser (string_quote ") (space_in_quoted_tokens on) (host_cad "kicad-scene") (host_version "10.0"))\n'
           ' (resolution um 10) (unit um)\n'+ '\n'.join(f' ({tag} '+ '\n  '.join(rows)+')' for tag,rows in (
               ('structure',structure),('placement',places),('library',images+pads),('network',networks),('wiring',wires)))+')\n')
    return dsn, {'name':name,'layers':{v:k for k,v in lm.items()},'nets':{v:k for k,v in nm.items()},'vias':vias,
                 'ignored_classes':ignored_classes, 'collapsed_track_ids':collapsed_track_ids,
                 'reserved_power_regions':sorted(reserved_ids)}


def import_session(board, policy, mapping, path):
    if power_reservation.region_ids(policy.get("reserve_power_regions", [])) != mapping.get("reserved_power_regions", []):
        raise ValueError("Freerouting session projection does not match the power reservations")
    root = parse_file(path)
    routes = child(root,'routes')
    if root[:2] != ['session',mapping['name']] or child(root,'base_design') != ['base_design',mapping['name']] or not routes:
        raise ValueError('Freerouting session does not match the input design')
    resolution = child(routes,'resolution')
    if not resolution or len(resolution)!=3 or resolution[1] not in ('um','mm','mil','inch'):
        raise ValueError('unsupported Freerouting session resolution')
    scale = {'um':.001,'mm':1,'mil':.0254,'inch':25.4}[resolution[1]]/float(resolution[2])
    if not math.isfinite(scale) or scale<=0:
        raise ValueError('invalid session resolution')
    def pt(a,b):
        return [round(float(a)*scale,9),round(-float(b)*scale,9)]
    candidate = copy.deepcopy(board)
    collapsed = set(mapping.get('collapsed_track_ids', []))
    tracks = {_track_key(t) for t in board['tracks'] if t['id'] not in collapsed}
    vias = {_via_key(v) for v in board['vias']}
    seen_t, seen_v = set(),set()
    ids = {x['id'] for k in ('pads','tracks','vias','regions') for x in board[k]}
    def identifier(kind):
        i=len(ids)
        while f'freerouting:{kind}:{i}' in ids: i+=1
        value=f'freerouting:{kind}:{i}'; ids.add(value); return value
    network = child(routes,'network_out')
    if network is None:
        raise ValueError('Freerouting session is missing network_out')
    for row in network[1:]:
        if not isinstance(row,list) or row[0]!='net' or row[1] not in mapping['nets']:
            raise ValueError('unknown Freerouting session net')
        net = mapping['nets'][row[1]]
        for item in row[2:]:
            if item[0]=='wire':
                p=child(item,'path')
                if not p or len(p)<7 or (len(p)-3)%2 or p[1] not in mapping['layers']:
                    raise ValueError('unsupported Freerouting wire')
                width=round(float(p[2])*scale,9)
                points=[pt(*p[i:i+2]) for i in range(3,len(p),2)]
                for a,b in zip(points,points[1:]):
                    if a==b: continue
                    t={'net':net,'layer':mapping['layers'][p[1]],'a':a,'b':b,'width_mm':width}
                    key=_track_key(t)
                    if key in tracks: seen_t.add(key); continue
                    if key in seen_t: continue
                    seen_t.add(key); t['id']=identifier('t'); candidate['tracks'].append(t)
            elif item[0]=='via':
                if len(item)<4 or item[1] not in mapping['vias']:
                    raise ValueError('unknown Freerouting via padstack')
                diameter,drill=mapping['vias'][item[1]]
                v={'net':net,'at':pt(*item[2:4]),'diameter_mm':diameter,'drill_mm':drill,'layers':list(board['layers'])}
                key=_via_key(v)
                if key in vias: seen_v.add(key); continue
                if key in seen_v: continue
                seen_v.add(key); v['id']=identifier('v'); candidate['vias'].append(v)
            else:
                raise ValueError('unsupported Freerouting session geometry')
    if not tracks <= seen_t or not vias <= seen_v:
        missing_t, missing_v = tracks-seen_t, vias-seen_v
        raise ValueError(f'Freerouting changed or omitted existing copper; refusing session '
                         f'({len(missing_t)} tracks, {len(missing_v)} vias)')
    validate(candidate)
    for n,s in policy['nets'].items():
        ts=[t for t in candidate['tracks'][len(board['tracks']):] if t['net']==n]
        vs=[v for v in candidate['vias'][len(board['vias']):] if v['net']==n]
        if n in policy.get('protected_nets',[]) and (ts or vs):
            raise ValueError(f'Freerouting modified a protected net {n!r}')
        allowed = sorted(set(s['active_layers']) - set(policy.get('protected_layers', [])))
        for t in ts:
            if t['layer'] not in allowed:
                raise ValueError(f'Freerouting violated track layer policy for {n!r}: '
                                 f"{t['layer']} at {t['a']} to {t['b']} mm; "
                                 f"allowed: {', '.join(allowed) or 'none'}")
            if abs(t['width_mm'] - s['width_mm']) > 0.001:
                raise ValueError(f'Freerouting violated track width policy for {n!r} on {t["layer"]}: '
                                 f"{t['width_mm']:g} mm, expected {s['width_mm']:g} mm "
                                 f"at {t['a']} to {t['b']} mm")
        if vs and policy.get('protected_layers'):
            layers = ', '.join(sorted(policy['protected_layers']))
            raise ValueError(f'Freerouting via crosses a protected layer for {n!r} at {vs[0]["at"]} mm: '
                             f'{layers}; place approved transitions before batch routing')
        if any(abs(v['diameter_mm']-s['via_diameter_mm'])>0.001 or abs(v['drill_mm']-s['via_drill_mm'])>0.001 for v in vs):
            raise ValueError('Freerouting violated via geometry policy')
        if len(vs)>s['max_vias'] or sum(math.dist(t['a'],t['b']) for t in ts)>s['max_length_mm']+1e-6:
            raise ValueError('Freerouting exceeded net via or length budget')
    power_reservation.require_clear(board, candidate, policy)
    return candidate


def route(board, policy, executable=None, timeout=300, *, fanout_plan=None):
    if fanout_plan is not None:
        from .fanout_audit import require_materialized
        require_materialized(board, fanout_plan)
    exe=discover(executable)
    if not exe:
        raise ValueError('Freerouting executable unavailable; run python tools/em_toolchain.py install --profile routing --yes, or set --freerouting / KICAD_SCENE_FREEROUTING')
    if not 1 <= policy['max_passes'] <= 100:
        raise ValueError('Freerouting pass budget must be between 1 and 100')
    if not math.isfinite(timeout) or timeout<=0:
        raise ValueError('Freerouting timeout must be positive')
    design,mapping=export_design(board,policy)
    with tempfile.TemporaryDirectory(prefix='kicad-scene-freerouting-') as tmp:
        root=Path(tmp); dsn=root/(mapping['name']+'.dsn'); ses=root/(mapping['name']+'.ses')
        dsn.write_text(design,encoding='utf-8')
        env=os.environ.copy()
        env['JAVA_TOOL_OPTIONS']=(env.get('JAVA_TOOL_OPTIONS','')+' -Djava.awt.headless=true').strip()
        env['APPIMAGE_EXTRACT_AND_RUN']='1'
        env['XDG_CONFIG_HOME']=str(root/'config'); env['XDG_STATE_HOME']=str(root/'state')
        env['XDG_DATA_HOME']=str(root/'data'); env['XDG_CACHE_HOME']=str(root/'cache')
        args=[str(Path(exe).resolve()),'-de',str(dsn),'-do',str(ses),'-mp',str(policy['max_passes']),'-mt','1','--gui.enabled=false','--usage_and_diagnostic_data.disable_analytics=true','--profile.allow_telemetry=false','--profile.allow_contact=false',
              '--router.fanout.enabled=false', '--router.automatic_neckdown=false',
              # In v2.6, the independent default continue-auto-neck fallback
              # enables 150um regardless of automatic_neckdown=false. Never
              # ask the router to make an output this strict importer rejects.
              '--router.autorouter.fallback_strategies=direct-first,fanout-retry,short-escape,open-escape,no-fanout',
              '--router.autorouter.explore_fallback_strategies=none',
              f'--router.hole_to_hole_um={_um(hole_spacing(board))}',
              f'--router.hole_clearance_um={_um(max(board["rules"]["hole_clearance_mm"], (board.get("constraints") or {}).get("hole_clearance_mm") or 0))}']
        if mapping['ignored_classes']:
            args.append('--router.autorouter.ignore_net_classes='+','.join(mapping['ignored_classes']))
        if policy.get('protected_layers') or all(
            settings['max_vias'] == 0 for net, settings in policy['nets'].items()
            if net not in policy.get('protected_nets', ())
        ):
            # Enforce global zero-via intent in search as well as on import.
            # This adapter also prohibits drilling through protected layers.
            args.append('--router.allowed_via_types=false')
        try:
            run=subprocess.run(args,cwd=root,env=env,capture_output=True,text=True,errors='replace',timeout=timeout,check=False)
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f'Freerouting timed out after {timeout:g} seconds') from exc
        if run.returncode or not ses.is_file():
            raise ValueError(f'Freerouting failed (exit {run.returncode}): {(run.stderr+run.stdout)[-1500:]}')
        try:
            candidate=import_session(board,policy,mapping,ses)
        except (IndexError, KeyError, TypeError, ZeroDivisionError, OverflowError) as exc:
            raise ValueError('malformed Freerouting session') from exc
    result=audit(candidate)
    opens={n:r['groups'] for n,r in result['nets'].items() if r['components']>1}
    from .fanout_audit import geometry_findings
    unwaived = list(geometry_findings(candidate, fanout_plan or {}, result))
    if fanout_plan is not None:
        # Direct API users must receive the same witness protection as the CLI.
        require_materialized(candidate, fanout_plan)
    accepted=not opens and not unwaived
    return candidate,{'schema':'pcb-route-report/1','status':'accepted' if accepted else 'incomplete',
        'reason':None if accepted else 'independent geometry audit found open nets or violations',
        'backend':'freerouting','kernel':{'status':'available','backend':'freerouting','path':str(exe)},
        'baseline_digest':digest(board),'candidate_digest':digest(candidate),'constraints_fingerprint':board.get('constraints_fingerprint'),
        'search_projection':{'preserved_subgrid_tracks':mapping['collapsed_track_ids'],
                             'ignored_protected_classes':mapping['ignored_classes'],
                             'reserved_power_regions':mapping['reserved_power_regions']},
        'audit':result,'unwaived_findings':unwaived,'open_nets':opens,'tracks':len(candidate['tracks']),'vias':len(candidate['vias']),
        'path_length_mm':round(sum(math.dist(t['a'],t['b']) for t in candidate['tracks']),6),
        'unsupported':['Freerouting search does not implement bounded-router costs, grid, priority or lookahead; independent DRC is required.']}
