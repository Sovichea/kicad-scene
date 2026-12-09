"""Compare exact synthetic domains against the existing production raster mesh.
No native PCB is modified; these are controlled mathematical test coupons.
"""
import argparse,json,math,platform
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import scipy,shapely
from shapely.affinity import rotate,translate
from shapely.geometry import box,LineString,Point,Polygon,MultiPolygon
from shapely.ops import unary_union
from scipy.sparse.csgraph import connected_components
from scipy.sparse import block_diag, coo_matrix
from kicad_scene.pdn.geometry import build_mesh,_barrel_resistance_ohm,_find_cell_node
from kicad_scene.pdn.solver import _system
from conformal_probe import probe,measure,discretize,electrode_nodes

SIGMA=58e6; T=.035; LENGTH=4.; WIDTH=.102

def strip(angle=0,offset=0,width=WIDTH):
    g=box(0,0,LENGTH,width); a=LineString([(0,0),(0,width)]); b=LineString([(LENGTH,0),(LENGTH,width)])
    return tuple(translate(rotate(v,angle,origin=(0,0)),xoff=1.03,yoff=1.07+offset) for v in (g,a,b))


def raster(g,a,b,cell,phase=0):
    # Production build_mesh assembles this exact polygon as a track geometry.
    # Choose all same-net boundary cells whose square overlaps the electrode.
    # This generous boundary fixture intentionally avoids production pad snapping.
    bounds=g.bounds; outline=box(bounds[0]-.55-phase,bounds[1]-.55-phase,bounds[2]+.55,bounds[3]+.55)
    board=SimpleNamespace(copper_layers=['F.Cu'],stackup=[],outline=outline,pads=[],vias=[],zones=[],tracks=[SimpleNamespace(net='A',layer='F.Cu',geometry=g,width=WIDTH)])
    intent={'temperature_c':20,'material':{'copper_conductivity_s_per_m':SIGMA},'stackup':{'copper_thickness_mm':{'F.Cu':T},'layer_z_mm':{'F.Cu':0}},'mesh':{'cell_mm':cell,'samples_per_cell':4}}
    scenario={'rails':[{'id':'test','net':'A','ground_net':'GND','sources':[],'loads':[]}]}
    mesh=build_mesh(board,{},intent,scenario)
    contacts=[[],[]]
    for n,(ix,iy) in enumerate(zip(mesh.node_ix,mesh.node_iy)):
        x,y=mesh.origin[0]+int(ix)*cell,mesh.origin[1]+int(iy)*cell
        square=box(x-1e-10,y-1e-10,x+cell+1e-10,y+cell+1e-10)
        for i,line in enumerate((a,b)):
            if square.intersection(line).length>1e-9: contacts[i].append(n)
    mat=_system(mesh); _,labels=connected_components(mat,directed=False)
    try: r=measure(mat,labels,*contacts)
    except ValueError as e: r={'status':'unresolved','reason':str(e)}
    return {**r,'cell_mm':cell,'phase_mm':phase,'nodes':mesh.node_count,'warnings':mesh.warnings}


def annulus():
    # Known radial sheet resistance, with 128-segment polygon approximation.
    inner=Point(0,0).buffer(.2,quad_segs=32);outer=Point(0,0).buffer(1.0,quad_segs=32)
    return outer.difference(inner),LineString(inner.exterior.coords),LineString(outer.exterior.coords)


def gap():
    return MultiPolygon([box(0,0,1,.102),box(1.03,0,2.03,.102)]),LineString([(0,0),(0,.102)]),LineString([(2.03,0),(2.03,.102)])


def barrel_coupon(refinement, barrel_ohm):
    """Ideal equipotential ring contacts on two radial sheets + lumped barrel.
    The contact is explicitly imposed, not extracted from a manufactured via.
    """
    g,inner,outer=annulus(); sheet=discretize(g,refinement=refinement)
    ring=electrode_nodes(sheet,inner); outer_nodes=electrode_nodes(sheet,outer)
    n=len(sheet.xy); old_to_new=np.arange(2*n)
    for offset in (0,n):
        old_to_new[np.array(ring)+offset]=ring[0]+offset
    _,mapping=np.unique(old_to_new,return_inverse=True)
    size=int(mapping.max())+1
    reduction=coo_matrix((np.ones(2*n),(np.arange(2*n),mapping)),shape=(2*n,size)).tocsr()
    matrix=(reduction.T@block_diag((sheet.matrix,sheet.matrix),format='csr')@reduction).tocsr()
    u,v=int(mapping[ring[0]]),int(mapping[ring[0]+n]);conductance=1/barrel_ohm
    matrix+=coo_matrix(([conductance,-conductance,-conductance,conductance],([u,u,v,v],[u,v,u,v])),shape=(size,size)).tocsr()
    _,labels=connected_components(matrix,directed=False)
    return {**measure(matrix,labels,mapping[outer_nodes],mapping[np.array(outer_nodes)+n]),'nodes':size,'triangles':2*len(sheet.triangles),'refinement':refinement}


def run():
    exact=1000*LENGTH/(SIGMA*(T/1000)*WIDTH)
    rows=[]
    for ang in (0,30,45,90):
        g,a,b=strip(ang)
        f=[{'refinement':i,**probe(g,a,b,i)} for i in (0,2,4)]
        r=[raster(g,a,b,h,phase) for h in (.25,.125,.08,.04) for phase in (0,.027)]
        for item in f+r:
            if item['status']=='connected': item['relative_error']=abs(item['resistance_mohm']/exact-1)
        rows.append({'angle_deg':ang,'analytical_mohm':exact,'conformal':f,'raster':r})
    g,a,b=annulus(); ra=1000*math.log(5)/(2*math.pi*SIGMA*T/1000)
    ar=[{'refinement':i,**probe(g,a,b,i)} for i in range(5)]
    for x in ar: x['relative_error']=abs(x['resistance_mohm']/ra-1)
    g,a,b=gap(); gr=[raster(g,a,b,h) for h in (.25,.125,.08,.04,.02,.01)]
    gf=probe(g,a,b,2)
    # Existing barrel formula cross-checked against independently evaluated SI dimensions.
    drill=.2032; length=1.6; plating=.025
    expected=(length*1e-3)/(SIGMA*math.pi*((drill/2+plating)*1e-3)**2-SIGMA*math.pi*(drill/2*1e-3)**2)
    actual=_barrel_resistance_ohm(drill,length,SIGMA,plating)
    coupled_exact=2*ra+1000*expected
    coupled=[barrel_coupon(i,actual) for i in (2,3,4)]
    for row in coupled: row['relative_error']=abs(row['resistance_mohm']/coupled_exact-1)
    # Production terminal resolver snaps to an existing same-net cell even when
    # the query point has no geometric copper. This tests the primitive only.
    board=SimpleNamespace(copper_layers=['F.Cu'],stackup=[],outline=box(0,0,2,2),pads=[],vias=[],zones=[],tracks=[SimpleNamespace(net='A',layer='F.Cu',geometry=box(.5,.5,1.5,.602),width=.102)])
    intent={'temperature_c':20,'stackup':{'copper_thickness_mm':{'F.Cu':T},'layer_z_mm':{'F.Cu':0}},'mesh':{'cell_mm':.125,'samples_per_cell':4}}
    mesh=build_mesh(board,{},intent,{'rails':[{'id':'test','net':'A','ground_net':'GND','sources':[],'loads':[]}]})
    query=(.9,.8); snapped=_find_cell_node(mesh,*query,mesh.net_ids['A'],['F.Cu'])
    from conformal_probe import electrode_nodes,discretize
    strict_rejected=False
    try: electrode_nodes(discretize(board.tracks[0].geometry),LineString([(0.8,.8),(1.,.8)]))
    except ValueError: strict_rejected=True
    data={'schema':'experimental-conformal-sheet-qualification/1','material':{'sigma_s_per_m':SIGMA,'thickness_mm':T,'temperature_c':20},'strip_length_mm':LENGTH,'strip_width_mm':WIDTH,'strips':rows,'annulus':{'analytical_mohm':ra,'results':ar},'gap':{'gap_mm':.03,'conformal':gf,'raster':gr},'barrel_formula':{'drill_mm':drill,'length_mm':length,'plating_mm':plating,'analytical_mohm':1000*expected,'core_mohm':1000*actual},'ideal_barrel_coupon':{'analytical_mohm':coupled_exact,'results':coupled,'scope':'two radial sheets and ideal equipotential inner ring contacts, lumped barrel, not native via extraction'},'terminal':{'query_mm':query,'point_outside_copper':not board.tracks[0].geometry.covers(Point(query)),'raster_snaps':snapped is not None,'conformal_rejects_missing_boundary_electrode':strict_rejected},'environment':{'python':platform.python_version(),'numpy':np.__version__,'scipy':scipy.__version__,'shapely':shapely.__version__,'geos':shapely.geos_version_string},'scope':'synthetic two-terminal DC sheet only; no PCB via-contact extraction, pad contacts, adaptive refinement, arbitrary native board, AC or PI qualification'}
    data['gates']={'strip_all_refinements_within_0.1_percent':all(x['relative_error']<=.001 for r in rows for x in r['conformal']),'annulus_last_within_1_percent':ar[-1]['relative_error']<=.01,'annulus_last_delta_within_1_percent':abs(ar[-1]['resistance_mohm']-ar[-2]['resistance_mohm'])/ra<=.01,'gap_rejected':gf['status']=='disconnected','barrel_formula_relative_error_lt_1e-12':abs(actual/expected-1)<1e-12,'missing_contact_rejected':strict_rejected,'ideal_barrel_coupon_last_within_0.2_percent':coupled[-1]['relative_error']<=.002,'ideal_barrel_coupon_last_delta_within_0.2_percent':abs(coupled[-1]['resistance_mohm']-coupled[-2]['resistance_mohm'])/coupled_exact<=.002,'full_board_qualified':False}
    return data

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.write_text(json.dumps(run(),sort_keys=True,indent=2)+'\n')
