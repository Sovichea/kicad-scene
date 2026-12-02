"""Recreate the measured V4 routing snapshot, without rerunning its old router."""
import hashlib, json
from pathlib import Path
from restore_baseline import restore
from group_plan import plan
D=Path(__file__).resolve().parent

def reconstruct(d=D):
    r=json.loads((d/'v4_baseline_meta.json').read_text())
    h=json.loads((d/'hierarchy.json').read_text());c=json.loads((d/'group_intent.json').read_text())
    p,_=plan(restore(d),h,c)
    digest=hashlib.sha256(json.dumps(p,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if digest!=r.pop('parts_sha256'):raise RuntimeError('V4 placement fingerprint mismatch')
    r['parts']=p;r['traces']=[];r['vias']=[]
    copper=(d/'v4_copper.txt').read_text()
    if hashlib.sha256(copper.encode()).hexdigest()!=r.pop('copper_sha256'):raise RuntimeError('V4 copper fingerprint mismatch')
    for line in copper.splitlines():
        kind,n,*a=line.split('|');n=int(n)
        if kind=='t':
            l,*v=a;x,y,u,z,w=map(float,v);r['traces'].append(dict(net=n,layer=l,a=[x,y],b=[u,z],width=w))
        elif kind=='v':
            x,y,diam,dr=map(float,a);r['vias'].append(dict(net=n,at=[x,y],diameter=diam,drill=dr))
        else:raise ValueError('Unknown snapshot record')
    return r

if __name__=='__main__':
    (D/'v4_candidate.json').write_text(json.dumps(reconstruct(),separators=(',',':')))
