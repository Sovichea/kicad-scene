#!/usr/bin/env python3
"""Remove copper on explicitly unconnected singleton nets; require independent DRC on result.
Run using pcbnew-enabled Python. Writes a separate board and a removal ledger.
"""
import collections, json, sys
from pathlib import Path
import pcbnew as p
src, dest, ledger=map(Path,sys.argv[1:4]); b=p.LoadBoard(str(src))
counts=collections.Counter(x.GetNetname() for f in b.GetFootprints() for x in f.Pads() if x.GetNetname())
zone_nets={z.GetNetname() for z in b.Zones() if z.GetNetname()}
allowed={n for n,c in counts.items() if c==1 and n.startswith('unconnected-(') and n not in zone_nets}
removed=[]
for t in list(b.GetTracks()):
    if t.GetNetname() in allowed:
        removed.append({'uuid':t.m_Uuid.AsString(),'net':t.GetNetname(),'kind':'via' if isinstance(t,p.PCB_VIA) else 'track'})
        b.Remove(t)
b.BuildConnectivity();p.SaveBoard(str(dest),b)
ledger.write_text(json.dumps({'explicit_singleton_nets':sorted(allowed),'removed':removed},indent=2)+'\n')
