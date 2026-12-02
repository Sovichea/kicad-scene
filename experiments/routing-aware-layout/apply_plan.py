"""Replay local trial copper, reserve chosen escape vias, and route remaining nets.
Uses the previous V2 experimental router and its independent audit afterwards.
"""
import json
from pathlib import Path
import route as R

D=Path(__file__).resolve().parent
plan=json.loads((D/'escape_report.json').read_text())['selected']
if plan['failures']:raise SystemExit('Local plan incomplete; refuse to seed')
parents={}
def key(p):return p['ref'],str(p['pin'])
def find(a):
    parents.setdefault(a,a)
    while parents[a]!=a:a=parents[a]
    return a
for t in plan['routes']:
    for a,b in zip(t['points'],t['points'][1:]):R.stamp_segment(t['net'],0,a,b,t['width'])
    if 'terminals' in t:
        a,b=map(tuple,t['terminals']);parents[find(a)]=find(b)
escapes={(e['ref'],e['pin']):e for e in plan['escape_sites']}
for e in escapes.values():R.stamp_via(e['net'],e['at'])
original_pair=R.routepair
original_ground=R.attach_ground
def routepair(n,p,q):
    a,b=key(p),key(q)
    if find(a)==find(b):
        R.attempts.append(dict(net=n,a=R.label(p),b=R.label(q),status='routed',method='reserved local trial'))
        return True
    def virtual(p):
        e=escapes.get(key(p))
        if e is None:return p
        return {**p,'x':e['at'][0],'y':e['at'][1],'drill':.2}
    ok=original_pair(n,virtual(p),virtual(q))
    if ok:parents[find(a)]=find(b)
    return ok
def ground(ps):
    for p in ps:
        e=escapes.get(key(p))
        if e and e['net']==39:R.gpass.append(dict(pad=R.label(p),status='reserved local via',via=e['at']))
        else:original_ground([p])
R.routepair=routepair;R.attach_ground=ground
if __name__=='__main__':R.main()
