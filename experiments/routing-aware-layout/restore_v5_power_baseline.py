"""Reconstruct measured V5 geometry, no previous routing search required."""
import json,hashlib
from pathlib import Path
from restore_v4_candidate import reconstruct
from fill_planes import fill
D=Path(__file__).resolve().parent
def restore(d=D):
    delta=json.loads((d/'v5_power_baseline_delta.json').read_text());v=reconstruct(d);ids=set(delta['replaced_nets'])
    for k in ('traces','vias'):v[k]=[t for t in v[k] if t['net'] not in ids]+delta[k]
    geo={k:v[k] for k in ('parts','traces','vias')};assert hashlib.sha256(json.dumps(geo,sort_keys=True,separators=(',',':')).encode()).hexdigest()==delta['geometry_sha256'],'V5 geometry fingerprint mismatch'
    v={**delta['meta'],**geo};v['plane_fills'],_=fill(v);return v
if __name__=='__main__':(D/'v5_candidate.json').write_text(json.dumps(restore(),separators=(',',':')))
