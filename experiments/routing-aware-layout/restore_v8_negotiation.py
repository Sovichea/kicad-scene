"""Restore exact measured V8 geometry from V5 and a compact delta."""
from pathlib import Path
import gzip,json
from restore_v5_power_baseline import restore
from negotiation import digest
D=Path(__file__).resolve().parent

def reconstruct(d=D):
    b=restore(d);delta=json.loads(gzip.decompress((d/'v8_negotiation_delta.json.gz').read_bytes()))
    b['traces']=[b['traces'][i] if i>=0 else delta['new_traces'][-i-1] for i in delta['trace_order']]
    b.update(delta['meta'])
    if digest(b)!=delta['baseline_digest']:raise ValueError('V8 reconstruction fingerprint mismatch; use exact archive baseline')
    return b
if __name__=='__main__':(D/'v8_candidate.json').write_text(json.dumps(reconstruct(),separators=(',',':'),allow_nan=False))
