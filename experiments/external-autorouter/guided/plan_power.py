#!/usr/bin/env python3
"""Experiment B, fixed-placement, explicitly planned power seed. mm; not a PI signoff.
Check clearance against real pad copper and preceding seed objects before serialization.
Usage: plan_power.py BASELINE.kicad_pcb GEOMETRY.json SEED.kicad_pcb LEDGER.json
"""
import sys,json,uuid,math
from pathlib import Path
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
base,geom,out,ledger=map(Path,sys.argv[1:5]);g=json.loads(geom.read_text()); layers=g['layers']; clearance=.102
obs=[]; routes=[]; vias=[]; bodies=[]
for p in g['pads']:
    s=p['shape'];obs.append((p['net'],set(p['layers']),Polygon(s['outer'],s['holes']),p['id']))
outline=Polygon(g['outline']['outer'],g['outline']['holes'])
def check(net,ls,s):
    if not outline.buffer(-clearance).covers(s):return [('outline',0)]
    return [(name,round(s.distance(o),6)) for n,l,o,name in obs if net!=n and ls & l and s.distance(o)<clearance-1e-7]
def tr(net,pts,w,role,layer='F.Cu'):
    # Explicit vertices; no implicit automatic route or snapping.
    for a,b in zip(pts,pts[1:]):
        if a==b:continue
        s=LineString([a,b]).buffer(w/2,quad_segs=32);errors=check(net,{layer},s)
        if errors: raise ValueError((net,role,a,b,w,errors))
        i=str(uuid.uuid5(uuid.NAMESPACE_URL,f'experiment-b/{len(routes)}/{net}/{a}/{b}'))
        routes.append(dict(id=i,net=net,layer=layer,a=a,b=b,width_mm=w,role=role));obs.append((net,{layer},s,i))
def via(net,xy,role):
    s=Point(xy).buffer(.4064/2,quad_segs=32);errors=check(net,set(layers),s)
    if errors:raise ValueError((net,role,xy,errors))
    i=str(uuid.uuid5(uuid.NAMESPACE_URL,f'experiment-b/via/{len(vias)}/{net}/{xy}'))
    vias.append(dict(id=i,net=net,at=xy,diameter_mm=.4064,drill_mm=.2032,layers=layers,role=role));obs.append((net,set(layers),s,i))
def p(ref,pin):return next(tuple(x['at']) for x in g['pads'] if x['part']==ref and x['pin']==pin)
# 5 V entry and distributed trunk. Keep high-current path on outer layer,
# separate the two converters at the input-capacitor branch. Design targets,
# not claimed current or temperature limits.
tr('+5V',[p('J1','1'),(100,59.5),(101.5,58),(109.5,58),(112.475,60.975),p('C1','1')],1.0,'5 V entry trunk')
tr('+5V',[p('C1','1'),(125.5,63.5),(129.25,67.25),p('L2','1')],.65,'backlight supply trunk')
tr('+5V',[(125.5,63.5),(135.5,63.5),(137.525,65.525),p('C58','1')],.5,'backlight input capacitor branch')
tr('+5V',[p('C58','1'),(137.525,69.7125),p('U8','1')],.4,'boost VIN local branch')
tr('+5V',[p('C1','1'),(112.1375,63.8375),p('U2','3')],.5,'buck VIN capacitor to pin')
tr('+5V',[p('U2','3'),p('U2','2')],.25,'enable tie')
# Switch-node copper: direct outer-layer paths; avoid large switch-node polygons.
tr('Net-(U2-SW)',[p('C2','2'),(109.5875,66.725),p('U2','5')],.25,'buck bootstrap return')
tr('BST',[p('C2','1'),(109.5375,68.275),p('U2','6')],.20,'buck bootstrap')
tr('Net-(U2-SW)',[p('U2','5'),(110.65,67),(111,67.35),(111,68.45),(111.55,69),(114.25,69),p('L1','1')],.4,'buck switch to inductor')
# Output path. The feedback connection is not a verified Kelvin sense path;
# fixed placement remains a limitation. Power plane supplies distributed loads.
tr('+3V3',[p('L1','2'),(121.75,69.35),(120.575,70.525),p('C3','1')],.8,'buck output to C3')
tr('+3V3',[p('U2','1'),(113.3,67.95)],.2,'buck feedback plane access')
via('+3V3',(113.3,67.95),'buck feedback plane access')
tr('+3V3',[p('L1','2'),(123.0,67)],.65,'buck output plane entry')
via('+3V3',(123,67),'buck output plane via bank 1')
via('+3V3',(123,67.6),'buck output plane via bank 2')
tr('+3V3',[(123,67),(123,67.6)],.65,'buck output plane via bank link')
tr('+3V3',[p('C4','1'),(105.0,64.475)],.5,'C4 supply plane access')
via('+3V3',(105,64.475),'C4 supply plane access')
# Ground paths: directly join buck input cap and PGND; short dedicated plane drops.
tr('GND',[p('C1','2'),(109.8625,63.8375),p('U2','4')],.5,'buck input return')
for ref,pin,xy,w in [('C1','2',(108.3,63.5),.55),('C1','2',(108.3,62.9),.55),('U2','4',(109.0,66.05),.25),('C3','2',(110.65,73.475),.65),('C3','2',(110.65,74.075),.65),('C4','2',(105.0,61.525),.5),('C58','2',(141.4,67),.45),('U8','4',(140.95,71.95),.25),('C59','2',(138.45,74.5),.45)]:
    tr('GND',[p(ref,pin),xy],w,f'{ref} return plane access');via('GND',xy,f'{ref} return plane access')
# Boost switch path, output rectifier and local output capacitor.
tr('Net-(D2-A)',[p('L2','2'),(136.9125,71.95),p('U8','3')],.4,'boost inductor to SW')
tr('Net-(D2-A)',[p('U8','3'),(138.55,71.95),(138.95,71.55),(138.95,69.75),(139.35,69.35),(145,69.35),p('D2','2')],.4,'boost SW to rectifier')
tr('LCD_BL_A',[p('D2','1'),(142.475,71.875),p('C59','1')],.35,'rectifier to output capacitor')
# Export route objects without touching baseline nonrouting text. Board net names
# in the KiCad 10 input are strings, matching source geometry identities.
s=base.read_text(); assert s.rstrip().endswith(')');s=s.rstrip()[:-1];q=json.dumps
for r in routes:
    s+=f'\n  (segment (start {r["a"][0]} {r["a"][1]}) (end {r["b"][0]} {r["b"][1]}) (width {r["width_mm"]}) (layer {q(r["layer"])}) (net {q(r["net"])}) (uuid {q(r["id"])}))'
for v in vias:
    s+=f'\n  (via (at {v["at"][0]} {v["at"][1]}) (size 0.4064) (drill 0.2032) (layers "F.Cu" "B.Cu") (net {q(v["net"])}) (uuid {q(v["id"])}))'
out.write_text(s+'\n)\n');ledger.write_text(json.dumps({'tracks':routes,'vias':vias,'clearance_mm':clearance,'limitations':'Fixed component poses. Outer-layer trunk widths are provisional geometric targets, not thermal qualification. Plane connections require native refill and verification.'},indent=2)+'\n');print(len(routes),'seed segments',len(vias),'seed vias')
