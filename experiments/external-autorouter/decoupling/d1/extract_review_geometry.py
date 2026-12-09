#!/usr/bin/env python3
"""Read actual native board pad geometry and centerlines for comparison plots.
Only straight tracks supported by this small experimental metric exporter.
Full native board and native DRC remain authoritative.
"""
import json,sys
from pathlib import Path
from kicad_scene.pcb_model import load
from kicad_scene.sexpr import parse_file,tag,value,values

def shape(g):
    if g.geom_type!='Polygon':raise ValueError('nonpolygon plot geometry')
    return {'kind':'polygon','outer':list(map(list,g.exterior.coords)),'holes':[list(map(list,r.coords)) for r in g.interiors]}

b=load(Path(sys.argv[1])); tree=parse_file(Path(sys.argv[1])); ts=[]
for n in tree[1:]:
    if tag(n)=='arc':raise ValueError('arc-aware quality metric not implemented')
    if tag(n)=='segment':
        ts.append({'id':value(n,'uuid'),'net':value(n,'net'),'layer':value(n,'layer'),'a':list(map(float,values(n,'start'))),'b':list(map(float,values(n,'end'))),'width_mm':float(value(n,'width'))})
r={'schema':'routing-review-geometry/1','units':'mm','scope':'native pad/outline geometry, straight track centerlines and actual via spans; not a lossless board representation','outline':shape(b.outline),'layers':list(b.copper_layers),'pads':[{'id':p.id,'part':p.part,'pin':p.number,'net':p.net,'at':list(p.at),'layers':list(p.layers),'shape':shape(p.geometry)} for p in b.pads if p.geometry is not None],'tracks':ts,'vias':[{'id':v.id,'net':v.net,'at':list(v.at),'diameter_mm':v.diameter,'drill_mm':v.drill,'layers':list(v.layers)} for v in b.vias]}
Path(sys.argv[2]).write_text(json.dumps(r,separators=(',',':'))+'\n');print(len(r['pads']),len(ts),len(r['vias']))
