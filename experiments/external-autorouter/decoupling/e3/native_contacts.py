"""Native, trace-only fixture: ideal SMD-area contacts and circular annular
barrel contacts, using E2 discretization and core DC solver. No plane model."""
import numpy as np
from scipy.sparse import coo_matrix,block_diag
from scipy.sparse.csgraph import connected_components
from shapely.geometry import Polygon,LineString
from shapely import set_precision
from shapely.affinity import translate
from shapely.ops import unary_union
from kicad_scene.pdn.geometry import _barrel_resistance_ohm,collect_copper
from conformal_probe import discretize,electrode_nodes,measure,TOL
SIGMA=58e6; THICKNESS=.035; PLATING=.025
LAYERS=('F.Cu','B.Cu')

def native_geometry(row,layer):
    g=unary_union([Polygon(p['outer'],p['holes']) for p in row['polygons'][layer]])
    if not g.is_valid or g.is_empty or g.area<=0:raise ValueError('invalid native polygon')
    return g

def audit(board,inv):
    if set(board.copper_layers)!=set(inv['layers']):raise ValueError('layer mismatch')
    pads={p.id.rsplit(':',1)[-1]:p for p in board.pads}; tracks={t.id:t for t in board.tracks}; vias={v.id:v for v in board.vias}
    npads={p['id']:p for p in inv['pads'] if p['layers']}; nt={t['id']:t for t in inv['tracks']}; nv={v['id']:v for v in inv['vias']}
    if set(pads)!=set(npads) or set(tracks)!=set(nt) or set(vias)!=set(nv):raise ValueError('object identity mismatch')
    diffs=[]; flashes=[]
    def close(a,b):return np.allclose(a,b,atol=1e-6,rtol=0)
    def polygons(obj,row,kind):
        for l in row.get('polygons',{}):
            n=native_geometry(row,l);g=obj.geometry
            diffs.append(dict(id=row['id'],kind=kind,layer=l,hausdorff_mm=g.hausdorff_distance(n),relative_area_difference=g.symmetric_difference(n).area/n.area,core_status=obj.status))
    for id,p in pads.items():
        n=npads[id]
        if (p.part,p.number,p.net or '')!=(n['ref'],n['pin'],n['net']) or set(p.layers)!=set(n['layers']) or not close(p.at,n['at']) or not close(p.size,n['size']) or not close(p.drill_size_mm,n['drill']):raise ValueError('pad mismatch '+id)
        if set(n['flashed'])!=set(n['layers']):flashes.append(id)
        polygons(p,n,'pad')
    for id,t in tracks.items():
        n=nt[id]
        if t.net!=n['net'] or t.layer!=n['layer'] or not close(t.width,n['width_mm']):raise ValueError('track mismatch '+id)
        polygons(t,n,'track')
    for id,v in vias.items():
        n=nv[id]
        if v.net!=n['net'] or set(v.layers)!=set(n['layers']) or not close(v.at,n['at']) or not close(v.drill,n['drill_mm']) or any(not close(v.diameter,w) for w in n['width_mm'].values()):raise ValueError('via mismatch '+id)
        if set(n['flashed'])!=set(n['layers']):flashes.append(id)
        polygons(v,n,'via')
    return {'pads':len(pads),'noncopper_native_pads':len(inv['pads'])-len(pads),'tracks':len(tracks),'vias':len(vias),'partial_flashes':sorted(flashes),'polygons_compared':len(diffs),'max_hausdorff_mm':max(d['hausdorff_mm'] for d in diffs),'max_relative_area_difference':max(d['relative_area_difference'] for d in diffs),'polygon_differences':sorted(diffs,key=lambda d:(d['id'],d['layer']))}

def pad_contact(sheet,domain,pad,tol=TOL):
    band=pad.boundary.buffer(tol)
    edges=[(a,b) for a,b in sheet.boundary if band.covers(LineString(sheet.xy[[a,b]]))]
    length=sum(LineString(sheet.xy[[a,b]]).length for a,b in edges); expected=domain.boundary.intersection(band).length
    if length<=1e-6 or abs(length-expected)>max(12*tol,1e-6,expected*1e-5):raise ValueError('missing or partial pad contact')
    return sorted({i for e in edges for i in e}),length

def build_fixture(inv,board,net,refs,track_ids,via_ids,refinement,grid_mm=None,local_origin=False):
    pads=[next(p for p in inv['pads'] if (p['ref'],p['pin'])==tuple(r)) for r in refs]
    if any(p['net']!=net or len(p['flashed'])!=1 or p['flashed'][0] not in LAYERS or any(p['drill']) for p in pads):raise ValueError('unsupported terminal')
    tracks=[t for t in inv['tracks'] if t['id'] in track_ids]; vias=[v for v in inv['vias'] if v['id'] in via_ids]
    if len(tracks)!=len(set(track_ids)) or len(vias)!=len(set(via_ids)) or any(t['net']!=net or t['layer'] not in LAYERS for t in tracks) or any(v['net']!=net or not set(LAYERS)<=set(v['flashed']) for v in vias):raise ValueError('fixture selection mismatch')
    vm={v.id:v for v in board.vias};holes={v['id']:vm[v['id']].drill_geometry for v in vias}
    for v in vias:
        if set(v['layers'])!=set(board.copper_layers) or holes[v['id']] is None or v['drill_mm']<=0:raise ValueError('unsupported via span')
    sheets={};groups={};contacts={};base=0;stats=[]
    origin=pads[0]['at']
    def local(g):return translate(g,xoff=-origin[0],yoff=-origin[1]) if grid_mm or local_origin else g
    def snap(g):return set_precision(g,grid_mm) if grid_mm else g
    holes={id:local(h) for id,h in holes.items()}
    for layer in LAYERS:
        lp=[(i,local(native_geometry(p,layer))) for i,p in enumerate(pads) if layer in p['flashed']]
        traces=[local(native_geometry(t,layer)) for t in tracks if t['layer']==layer];annuli=[local(native_geometry(v,layer)) for v in vias]
        if not lp and not traces and not annuli:continue
        tg=unary_union(traces)
        for i,g in lp:
            if g.intersection(tg).area<=1e-9:raise ValueError('no positive area pad-to-track overlap')
        domain=unary_union(traces+annuli+[g for _,g in lp]).difference(unary_union(list(holes.values())+[g for _,g in lp]))
        precision=None
        if grid_mm:
            raw=domain
            lp=[(i,snap(g)) for i,g in lp];traces=[snap(g) for g in traces];annuli=[snap(g) for g in annuli];tg=unary_union(traces)
            domain=unary_union(traces+annuli+[g for _,g in lp]).difference(unary_union([snap(h) for h in holes.values()]+[g for _,g in lp]))
            def topology(g):
                ps=[g] if g.geom_type=='Polygon' else list(g.geoms)
                return sorted(len(p.interiors) for p in ps)
            domain=set_precision(domain,0)
            precision={'grid_mm':grid_mm,'hausdorff_mm':raw.hausdorff_distance(domain),'relative_area_difference':raw.symmetric_difference(domain).area/raw.area,'topology_before':topology(raw),'topology_after':topology(domain)}
            if precision['hausdorff_mm']>2*grid_mm or precision['relative_area_difference']>1e-4 or precision['topology_before']!=precision['topology_after']:raise ValueError('grid correction changes domain: '+str(precision))
        sheet=discretize(domain,refinement=refinement,sigma=SIGMA,thickness_mm=THICKNESS);sheets[layer]=sheet
        for i,g in lp:
            ns,length=pad_contact(sheet,domain,g,2*grid_mm if grid_mm else TOL);groups['pad:'+str(i)]=np.array(ns)+base;contacts['pad:'+str(i)]={'layer':layer,'length_mm':length,'nodes':len(ns)}
        for v in vias:
            id=v['id'];hole=set_precision(snap(holes[id]),0);ann=snap(local(native_geometry(v,layer)))
            if not ann.covers(hole) or ann.intersection(tg).area<=1e-9:raise ValueError('invalid annular contact')
            ns=electrode_nodes(sheet,hole.boundary);groups[id+':'+layer]=np.array(ns)+base;contacts[id+':'+layer]={'layer':layer,'length_mm':hole.boundary.length,'nodes':len(ns),'drill_mm':v['drill_mm']}
        stats.append({'layer':layer,'area_mm2':domain.area,'triangles':len(sheet.triangles),'nodes':len(sheet.xy),'islands':len(set(sheet.labels)),'precision':precision});base+=len(sheet.xy)
    mapping=np.arange(base);seen=set()
    for key,ns in groups.items():
        if seen.intersection(ns):raise ValueError('overlapping contacts')
        seen.update(ns);mapping[ns]=ns[0]
    _,m=np.unique(mapping,return_inverse=True);size=int(m.max())+1
    R=coo_matrix((np.ones(base),(np.arange(base),m)),shape=(base,size)).tocsr();K=(R.T@block_diag([s.matrix for s in sheets.values()],format='csr')@R).tocsr();barrels=[];gi=[];gj=[];off=0
    for s in sheets.values():
        tri=m[s.triangles+off];gi.extend(np.repeat(tri,3,axis=1).ravel());gj.extend(np.tile(tri,(1,3)).ravel());off+=len(s.xy)
    for v in vias:
        id=v['id'];a,b=(int(m[groups[id+':'+l][0]]) for l in LAYERS);r=_barrel_resistance_ohm(v['drill_mm'],board.thickness_mm,SIGMA,PLATING)
        if r is None or a==b:raise ValueError('invalid barrel')
        c=1/r;K+=coo_matrix(([c,-c,-c,c],([a,a,b,b],[a,b,a,b])),shape=K.shape).tocsr();barrels.append({'id':id,'resistance_mohm':1000*r,'length_mm':board.thickness_mm});gi.extend([a,b]);gj.extend([b,a])
    _,labels=connected_components(coo_matrix((np.ones(len(gi)),(gi,gj)),shape=K.shape).tocsr(),directed=False)
    return {**measure(K,labels,m[groups['pad:0']],m[groups['pad:1']]),'refinement':refinement,'contacts':contacts,'barrels':barrels,'sheets':stats,'reduced_nodes':size,'triangles':sum(s['triangles'] for s in stats)}

def inventory_planes(board,fills):
    # No-Steiner-point triangles for planar unions, before drill cuts.
    rows=[]
    for net in ('+3V3','GND'):
        for layer in board.copper_layers:
            items=collect_copper(board,fills,layer,net)
            if not items:continue
            g=unary_union(items);ps=[g] if g.geom_type=='Polygon' else list(g.geoms)
            if not g.is_valid or any(p.geom_type!='Polygon' for p in ps):raise ValueError('invalid polygon union')
            count=sum(len(p.exterior.coords)-3+sum(len(h.coords)-1+2 for h in p.interiors) for p in ps)
            rows.append({'net':net,'layer':layer,'polygons':len(ps),'area_mm2':g.area,'base_triangles_no_drill_cuts':count,'uniform_refinement_2_triangles':16*count,'uniform_refinement_3_triangles':64*count})
    return rows
