#!/usr/bin/env python3
"""Diagnostic reference registration; no placement is approved or modified.
Align the ST BGA pad locations by physical ball ID, then evaluate target pad
separations at candidate memory centers and rotations. No collision or routing proof.
"""
import sys,json,numpy as np,math
from pathlib import Path
from kicad_scene.sexpr import parse_file,child_all,child,value,values
s,g,b,o=map(Path,sys.argv[1:5]);ref=json.loads(s.read_text());geom=json.loads(g.read_text());board=parse_file(b)
by={x['ref']:x for x in ref['components']};st={p['name'].split('-')[-1]:p['position_mm'] for p in by['U6']['pads']};cu={p['pin']:p['at'] for p in geom['pads'] if p['part']=='U1'};ns=sorted(st.keys()&cu.keys());assert len(ns)==len(st)==len(cu)==265
X=np.array([st[n] for n in ns]);Y=np.array([cu[n] for n in ns]);U,S,V=np.linalg.svd((X-X.mean(0)).T@(Y-Y.mean(0)));R=U@V;T=Y.mean(0)-X.mean(0)@R;err=np.linalg.norm(X@R+T-Y,axis=1);assert err.max()<.001
poses={}
for f in child_all(board,'footprint'):
    r=next((x[2] for x in child_all(f,'property') if x[1]=='Reference'),None)
    if r:poses[r]=list(map(float,values(f,'at')))
pose=poses['U3'];center=np.array(pose[:2]);ref_center=np.array(by['U7']['origin_mm'])@R+T
u={x['net']:x['at'] for x in geom['pads'] if x['part']=='U1' and x['net'] and x['net'].startswith('SD_')};m={x['net']:x['at'] for x in geom['pads'] if x['part']=='U3' and x['net'] and x['net'].startswith('SD_')};nets=sorted(u.keys()&m.keys());assert len(nets)==38
rows=[]
for name,c,rot in [('existing',center,0),*[('reference-center',ref_center,r) for r in (0,90,180,270)]]:
    # Relative rotation in PCB board axes, not an assertion about source footprint orientation.
    q=math.radians(rot);M=np.array([[math.cos(q),-math.sin(q)],[math.sin(q),math.cos(q)]])
    lens=[float(np.linalg.norm(np.array(u[n])-(M@(np.array(m[n])-center)+c))) for n in nets]
    rows.append({'center':c.tolist(),'label':name,'relative_board_axes_rotation_deg':rot,'sum_direct_pad_distance_mm':sum(lens),'mean_mm':sum(lens)/len(lens),'max_mm':max(lens)})
out={'matching_balls':len(ns),'registration_matrix':R.tolist(),'translation_mm':T.tolist(),'max_error_mm':float(err.max()),'source_axes':'ODB+ Y-up vs KiCad board coordinates; reflection is coordinate convention','reference_positions':{r:(np.array(by[r]['origin_mm'])@R+T).tolist() for r in ['U6','U7','U9','CN1','U33','X1']},'current_native_poses':{r:poses[r] for r in ['U1','U3','U7','J8','DS1','Y1']},'sdram_pairs':len(nets),'diagnostic_candidates':rows,'limitations':'Reference SDRAM is a different package and 32-bit topology with termination resistors. Direct pad distance ignores collisions, topology, escape, routing, tuning and support placement. No component moved.'}
o.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
