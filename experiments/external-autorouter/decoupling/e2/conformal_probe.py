"""Experimental thin-sheet geometry discretization, not a PCB extractor.
Uses existing kicad-scene sparse component solve. Electrodes are explicitly
specified boundary lines, not nearest-cell pad approximations. Uniform triangle
refinement is bounded; a general adaptive board mesher is outside this probe.
"""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass
import math
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from shapely import constrained_delaunay_triangles
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.ops import unary_union
from kicad_scene.pdn.solver import _solve_component

TOL = 1e-8  # mm, contact geometry tolerance, not PCB clearance
MAX_TRIANGLES = 250_000

@dataclass
class Sheet:
    xy: np.ndarray
    triangles: np.ndarray
    boundary: list[tuple[int,int]]
    matrix: object
    labels: np.ndarray
    area_mm2: float


def discretize(geometry, sigma=58e6, thickness_mm=.035, refinement=0):
    if not isinstance(refinement, int) or not 0 <= refinement <= 8:
        raise ValueError('invalid refinement')
    if not math.isfinite(sigma) or not math.isfinite(thickness_mm) or min(sigma,thickness_mm)<=0:
        raise ValueError('invalid material')
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError('invalid copper geometry')
    parts = [geometry] if isinstance(geometry, Polygon) else list(geometry.geoms) if isinstance(geometry, MultiPolygon) else []
    if not parts:
        raise ValueError('expected polygonal copper')
    for i,p in enumerate(parts):
        if any(p.distance(q)<=TOL for q in parts[:i]):
            raise ValueError('ambiguous zero-width or near-touch copper contact')
    base = []
    for p in parts:
        ts = list(constrained_delaunay_triangles(p).geoms)
        if not ts or not math.isclose(sum(t.area for t in ts),p.area,rel_tol=1e-9,abs_tol=1e-12):
            raise ValueError('triangulation area mismatch')
        if p.symmetric_difference(unary_union(ts)).area > max(1e-12,p.area*1e-9):
            raise ValueError('triangulation domain mismatch')
        base.extend(ts)
    if len(base)*4**refinement > MAX_TRIANGLES:
        raise ValueError('triangle budget exceeded')
    points=[]; ids={}; elements=[]
    def node(xy):
        xy=tuple(map(float,xy))
        if xy not in ids: ids[xy]=len(points);points.append(xy)
        return ids[xy]
    for t in base:
        elements.append(tuple(node(x) for x in list(t.exterior.coords)[:-1]))
    for _ in range(refinement):
        mids={}; new=[]
        def midpoint(a,b):
            key=tuple(sorted((a,b)))
            if key not in mids:
                mids[key]=node(tuple((x+y)/2 for x,y in zip(points[a],points[b])))
            return mids[key]
        for a,b,c in elements:
            ab,bc,ca=midpoint(a,b),midpoint(b,c),midpoint(c,a)
            new.extend(((a,ab,ca),(ab,b,bc),(ca,bc,c),(ab,bc,ca)))
        elements=new
    xy=np.array(points); tri=np.array(elements,dtype=np.int32)
    p=xy[tri]; x=p[:,:,0]; y=p[:,:,1]
    # Linear triangular Galerkin stiffness, K = sigma*t*area*grad(N)^T grad(N).
    twice=(x[:,1]-x[:,0])*(y[:,2]-y[:,0])-(x[:,2]-x[:,0])*(y[:,1]-y[:,0])
    if np.any(np.abs(twice)<1e-18): raise ValueError('degenerate triangle')
    area=np.abs(twice)/2
    bx=y[:,[1,2,0]]-y[:,[2,0,1]]; by=x[:,[2,0,1]]-x[:,[1,2,0]]
    k=(sigma*thickness_mm/1000)/(4*area[:,None,None])*(bx[:,:,None]*bx[:,None,:]+by[:,:,None]*by[:,None,:])
    mat=coo_matrix((k.ravel(),(np.repeat(tri,3,axis=1).ravel(),np.tile(tri,(1,3)).ravel())),shape=(len(xy),len(xy))).tocsr()
    mat.eliminate_zeros()
    # Connectivity comes from element incidence, not signs/zeros in stiffness.
    incidence=coo_matrix((np.ones(len(tri)*9),(np.repeat(tri,3,axis=1).ravel(),np.tile(tri,(1,3)).ravel())),shape=mat.shape).tocsr()
    count,labels=connected_components(incidence,directed=False)
    if count!=len(parts): raise ValueError('triangulation topology mismatch')
    edges=Counter(tuple(sorted((a,b))) for t in elements for a,b in zip(t,(t[1],t[2],t[0])))
    if max(edges.values())>2: raise ValueError('non-manifold mesh')
    return Sheet(xy,tri,[e for e,n in edges.items() if n==1],mat,labels,float(area.sum()))


def electrode_nodes(sheet, electrode):
    """Require a positive-length contact covered by actual mesh boundary edges.
    Partial edge contacts fail closed; no nearest-node snapping or extrapolation.
    """
    if electrode.is_empty or electrode.length<=TOL: raise ValueError('empty electrode')
    band=electrode.buffer(TOL)
    edges=[(a,b) for a,b in sheet.boundary if band.covers(LineString(sheet.xy[[a,b]]))]
    if not edges: raise ValueError('electrode not on mesh boundary')
    contact=unary_union([LineString(sheet.xy[[a,b]]) for a,b in edges])
    if not contact.buffer(TOL).covers(electrode) or abs(contact.length-electrode.length)>max(1e-7,electrode.length*1e-7):
        raise ValueError('partial or ambiguous electrode coverage')
    return sorted({i for e in edges for i in e})


def measure(matrix, labels, positive, negative, excitation_v=.001):
    """Use existing DC linear solver and independently check terminal balance."""
    if not math.isfinite(excitation_v) or excitation_v<=0: raise ValueError('invalid excitation')
    pos=np.array(sorted(set(positive)),dtype=int); neg=np.array(sorted(set(negative)),dtype=int)
    if not len(pos) or not len(neg) or set(pos)&set(neg): raise ValueError('invalid or overlapping electrode nodes')
    # Deliberately reject ambiguous multi-island electrodes for this two-port probe.
    if len(set(labels[pos]))!=1 or len(set(labels[neg]))!=1: raise ValueError('electrode spans multiple islands')
    if labels[pos[0]]!=labels[neg[0]]: return {'status':'disconnected'}
    active=np.flatnonzero(labels==labels[pos[0]])
    fixed={**dict.fromkeys(pos,excitation_v),**dict.fromkeys(neg,0.)}
    v,status,info=_solve_component(matrix,active,fixed,np.zeros(matrix.shape[0]))
    if status!='ok' or not np.all(np.isfinite(v[active])): raise ValueError('DC solve failed')
    out=matrix@v; ip=float(out[pos].sum()); im=float(out[neg].sum()); power=float(v@out)
    free=np.setdiff1d(active,np.r_[pos,neg]); residual=float(np.max(np.abs(out[free]))) if len(free) else 0.
    if ip<=0 or abs(ip+im)>max(1e-10,ip*1e-7) or abs(power-excitation_v*ip)>max(1e-12,power*1e-7) or residual>max(1e-10,ip*1e-7):
        raise ValueError('current or energy balance failed')
    return {'status':'connected','resistance_mohm':1000*excitation_v/ip,'current_a':ip,'terminal_imbalance_a':abs(ip+im),'free_residual_a':residual,'power_balance_w':abs(power-excitation_v*ip),'solver_info':info}


def probe(geometry, positive, negative, refinement=0, **material):
    sheet=discretize(geometry,refinement=refinement,**material)
    a,b=electrode_nodes(sheet,positive),electrode_nodes(sheet,negative)
    return {**measure(sheet.matrix,sheet.labels,a,b),'nodes':len(sheet.xy),'triangles':len(sheet.triangles),'area_mm2':sheet.area_mm2,'positive_nodes':len(a),'negative_nodes':len(b)}
