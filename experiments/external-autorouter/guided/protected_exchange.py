#!/usr/bin/env python3
"""Experiment B: add fixed wiring to the verified A exchange and restore it after SES import.
Freerouting 2.6.0 omits INPUT_FIXED items from SES (input-fixed routes belong to DSN).
Preserve all source seed UUIDs and original dimensions; do not round them to DSN coordinates.
"""
import argparse,collections,hashlib,json,math,shutil
from pathlib import Path
from benchmark import spans,head,sha,metrics,immutable_diff,dsn_audit,copy_native
from kicad_scene.sexpr import parse,parse_file,child,child_all,tag,value,values
TOL=.0011 # mm, native exporter rounds DSN coordinates to integer um for many vertices.

def read(p):return json.loads(p.read_text())
def write(p,d):p.write_text(json.dumps(d,indent=2)+'\n')
def items(tree):return [n for n in tree[1:] if tag(n) in ('segment','via','arc')]
def geometry(nodes):
    ts=[];vs=[]
    for n in nodes:
        if tag(n)=='segment':ts.append({'id':value(n,'uuid'),'net':value(n,'net'),'layer':value(n,'layer'),'a':list(map(float,values(n,'start'))),'b':list(map(float,values(n,'end'))),'width_mm':float(value(n,'width'))})
        elif tag(n)=='via':vs.append({'id':value(n,'uuid'),'net':value(n,'net'),'at':list(map(float,values(n,'at'))),'diameter_mm':float(value(n,'size')),'drill_mm':float(value(n,'drill')),'layers':values(n,'layers')})
        else:raise ValueError('arcs not supported in seed experiment')
    return {'tracks':ts,'vias':vs}

def uncovered(t,tracks,tol=TOL):
    a,b=t['a'],t['b'];L=math.dist(a,b);u=[(b[i]-a[i])/L for i in range(2)];iv=[]
    for x in tracks:
        if x['net']!=t['net'] or x['layer']!=t['layer'] or abs(x['width_mm']-t['width_mm'])>1e-6:continue
        v=[[p[i]-a[i] for i in range(2)] for p in (x['a'],x['b'])]
        if any(abs(w[0]*u[1]-w[1]*u[0])>tol for w in v):continue
        lo,hi=sorted(sum(u[i]*w[i] for i in range(2)) for w in v)
        if hi>=0 and lo<=L:iv.append((max(0.,lo-tol),min(L,hi+tol)))
    end=0.;missing=0.
    for lo,hi in sorted(iv):
        if lo>end:missing+=lo-end
        end=max(end,hi)
    return missing+max(0.,L-end)

def via_match(v,candidate,tol=TOL):
    return any(x['net']==v['net'] and math.dist(x['at'],v['at'])<=tol and abs(x['diameter_mm']-v['diameter_mm'])<1e-6 and abs(x['drill_mm']-v['drill_mm'])<1e-6 and set(x['layers'])==set(v['layers']) for x in candidate)

def coverage(seed,result,tol=TOL):
    tracks=[{'id':t['id'],'missing_mm':uncovered(t,result['tracks'],tol),'net':t['net']} for t in seed['tracks']]
    missing_vias=[v['id'] for v in seed['vias'] if not via_match(v,result['vias'],tol)]
    missing_tracks=[t for t in tracks if t['missing_mm']>tol]
    return {'expected_segments':len(tracks),'expected_vias':len(seed['vias']),'missing_segments':missing_tracks,'missing_vias':missing_vias,'tolerance_mm':tol,'passed':not(missing_tracks or missing_vias)}

def prepare(source,seed_dsn,seed_board,out,*,via_padstacks=None):
    if via_padstacks is None:
        via_padstacks={"Via[0-5]_406.4:203.2_um":(.4064,.2032,["F.Cu","B.Cu"])}
    # Preserve everything outside wiring, including the exact original pin token syntax.
    s=source.read_text();a=s.index('  (wiring\n');d=seed_dsn.read_text();b=d.index('  (wiring\n');w=d[b:];assert parse(s[a:s.rfind(')')].strip())==['wiring']
    nodes=parse(w[:w.rfind(')')].strip());assert all(tag(n) in ('wire','via') and value(n,'type')=='route' for n in nodes[1:]);g=geometry(items(parse_file(seed_board)))
    # Audit fixed wires against native seed, allowing only exporter quantization and collinear merge.
    ds={'tracks':[],'vias':[]}
    for n in nodes[1:]:
        if tag(n)=='wire':
            p=child(n,'path');pts=[[float(p[i])/1000,-float(p[i+1])/1000] for i in range(3,len(p),2)]
            for x,y in zip(pts,pts[1:]):ds['tracks'].append({'net':value(n,'net'),'layer':p[1],'a':x,'b':y,'width_mm':float(p[2])/1000,'id':str(len(ds['tracks']))})
        else:
            if n[1] not in via_padstacks:
                raise ValueError(f'Unrecognized via padstack: {n[1]}')
            diameter,drill,layers=via_padstacks[n[1]]
            ds['vias'].append({'id':str(len(ds['vias'])),'net':value(n,'net'),'at':[float(n[2])/1000,-float(n[3])/1000],'diameter_mm':diameter,'drill_mm':drill,'layers':layers})
    forward=coverage(g,ds);reverse=coverage(ds,g)
    if not forward['passed'] or not reverse['passed']:raise ValueError((forward,reverse))
    assert len(g['vias'])==len(ds['vias'])
    new=s[:a]+w.replace('(type route)','(type fix)');out.write_text(new)
    return {'input_sha256':sha(source),'output_sha256':sha(out),'seed_sha256':sha(seed_board),'wires':len(child_all(nodes,'wire')),'vias':len(ds['vias']),'native_to_dsn':forward,'dsn_to_native':reverse,'prefix_unchanged':new[:a]==s[:a]}

def merge(seed_board,imported,out):
    s=seed_board.read_text();n=imported.read_text();gs=geometry(items(parse(s)));gr=geometry(items(parse(n)));pre=coverage(gs,gr)
    # Fixed inputs are expected absent. Fail if any is unexpectedly covered or partially overlapped
    # by equal-width output. This prevents duplicate routes on other SES dialects.
    overlap=[t['id'] for t in gs['tracks'] if math.dist(t['a'],t['b'])-uncovered(t,gr['tracks'])>3*TOL]
    duplicates=[v['id'] for v in gs['vias'] if any(x['net']==v['net'] and math.dist(x['at'],v['at'])<=TOL for x in gr['vias'])]
    if overlap or duplicates:raise ValueError(('unexpected overlapping exported fixed input',overlap,duplicates,pre))
    blocks=[s[a:b] for a,b in spans(s) if head(s[a:b]) in ('segment','via')];assert len(blocks)==len(gs['tracks'])+len(gs['vias'])
    existing={value(x,'uuid') for x in items(parse(n))};seedids={x['id'] for x in gs['tracks']+gs['vias']};assert not existing&seedids
    out.write_text(n.rstrip()[:-1]+'\n'+'\n'.join(blocks)+'\n)\n')
    final=coverage(gs,geometry(items(parse_file(out))),tol=1e-8);assert final['passed']
    return {'imported_sha256':sha(imported),'seed_sha256':sha(seed_board),'merged_sha256':sha(out),'raw_import_coverage':pre,'merged_coverage':final,'restored_native_objects':len(blocks)}

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    s=sub.add_parser('prepare');s.add_argument('source',type=Path);s.add_argument('seed_dsn',type=Path);s.add_argument('seed',type=Path);s.add_argument('output',type=Path);s.add_argument('ledger',type=Path)
    s=sub.add_parser('merge');s.add_argument('seed',type=Path);s.add_argument('imported',type=Path);s.add_argument('output',type=Path);s.add_argument('ledger',type=Path)
    s=sub.add_parser('audit');s.add_argument('seed',type=Path);s.add_argument('candidate',type=Path);s.add_argument('ledger',type=Path)
    a=p.parse_args()
    if a.mode=='prepare':r=prepare(a.source,a.seed_dsn,a.seed,a.output)
    elif a.mode=='merge':r=merge(a.seed,a.imported,a.output)
    else:
        r=coverage(geometry(items(parse_file(a.seed))),geometry(items(parse_file(a.candidate))),tol=1e-8)
    write(a.ledger,r);print(json.dumps(r,indent=2))
    if a.mode=='audit' and not r['passed']:raise SystemExit(2)
if __name__=='__main__':main()
