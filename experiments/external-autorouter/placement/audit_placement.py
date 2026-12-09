#!/usr/bin/env python3
"""Audit moved native pad locations against requested rigid transformations."""
import json,sys,math
from pathlib import Path
from collections import Counter
import numpy as np
from kicad_scene.sexpr import parse_file,child_all,tag,values,value
from benchmark import immutable_diff

def read(p):return json.loads(Path(p).read_text())
old,new,oldg,newg,moves,oldboard,newboard,out=sys.argv[1:9];p,q,g,h,m=map(read,[old,new,oldg,newg,moves]); assert set(p)==set(q); actual={r for r in p if p[r]['at']!=q[r]['at'] or (p[r]['angle']-q[r]['angle'])%360>1e-6};assert actual==set(m)
for r in m:
 assert math.dist(q[r]['at'],m[r]['at'])<1e-6 and abs((q[r]['angle']-m[r]['angle']+180)%360-180)<1e-6
A={(x['part'],x['pin'],x['id']):x for x in g['pads']};B={(x['part'],x['pin'],x['id']):x for x in h['pads']};assert A.keys()==B.keys();err=[]
for k,a in A.items():
 b=B[k];r=k[0];assert a['net']==b['net'] and a['layers']==b['layers'];d=math.radians(p[r]['angle']-q[r]['angle']);R=np.array([[math.cos(d),-math.sin(d)],[math.sin(d),math.cos(d)]]);expected=(np.array(a['at'])-p[r]['at'])@R.T+q[r]['at'];err.append(float(np.linalg.norm(expected-b['at'])))
assert max(err)<2e-6
# All non-footprint board objects must be identical, except plane fill cache.
x=parse_file(Path(oldboard));y=parse_file(Path(newboard));defilter=lambda t:[t[0],*[n for n in t[1:] if tag(n)!='footprint']];diff=immutable_diff(defilter(x),defilter(y));assert not any(diff.values()),diff
# Fixed component parsed objects identical; moved retain all pad identities, net associations and footprint properties.
def fps(tree):return {next(i[2] for i in child_all(f,'property') if i[1]=='Reference'):f for f in child_all(tree,'footprint')}
fa,fb=fps(x),fps(y);fixed_diff=[r for r in fa if r not in m and fa[r]!=fb[r]];assert not fixed_diff,fixed_diff
report={'changed_poses':sorted(actual),'fixed_footprints':len(p)-len(actual),'fixed_footprint_object_differences':fixed_diff,'physical_pad_count':len(A),'max_pad_transform_error_mm':max(err),'net_or_layer_mismatches':0,'non_footprint_non_routing_diff':diff}
Path(out).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
