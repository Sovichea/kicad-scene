"""Transactional repair of open, explicitly permitted, two-terminal front-SMD nets.
V4 geometry and successful copper are the baseline, not a new floorplan.
Compare both outer-only and weighted multilayer searches; independently audit
before replacing candidate.json. No native verification or physical claims.
"""
import argparse, ctypes, json, math, shutil, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
D=Path(__file__).resolve().parent
SUPPORT=('route.py','layer_policy.py','layer_policy.json','nets.json','router.so','corridor.so','audit.py','fill_planes.py','finish.py')
CHECKS=('new_copper_clearance_pairs','new_copper_overlap_pairs','hole_clearance_pairs','edge_or_keepout_pairs')

def bind(path):
    f=ctypes.CDLL(str(path)).corridor_multi
    f.argtypes=[np.ctypeslib.ndpointer(dtype=np.uint8,flags='C_CONTIGUOUS')]*2+[ctypes.c_int]*9+[np.ctypeslib.ndpointer(dtype=np.int32,flags='C_CONTIGUOUS'),ctypes.c_int,np.ctypeslib.ndpointer(dtype=np.float32,flags='C_CONTIGUOUS')]
    f.restype=ctypes.c_int
    return f

def search(f,b,v,w,h,a,z,allow,policy,grid):
    v=v.copy();n=w*h;buf=np.zeros(20000,np.int32)
    for _ in range(8):
        k=f(b,v,w,h,*a,*z,allow,buf,len(buf),policy.values)
        if not k:return None
        path=[(int(t%n%w),int(t%n//w),int(t//n)) for t in buf[:k]]
        vv=[a[:2] for a,b in zip(path,path[1:]) if a[2]!=b[2]]
        bad=next((z for i,a in enumerate(vv) for z in vv[i+1:] if math.dist(a,z)*grid<.45-1e-8),None)
        if bad is None:return path
        v[bad[1],bad[0]]=0
    return None

def worker(ids,allow):
    import route as R
    r=json.loads((D/'candidate.json').read_text());f=bind(D/'corridor.so')
    for t in r['traces']:
        if t['net'] not in ids:R.stamp_segment(t['net'],['F.Cu','B.Cu','In2.Cu'].index(t['layer']),t['a'],t['b'],t['width'])
    for v in r['vias']:
        if v['net'] not in ids:R.stamp_via(v['net'],v['at'])
    records=[]
    for n in ids:
        ps=R.npads[n]
        if len(ps)!=2 or any(p['drill'] or p['shape']=='b' for p in ps):raise ValueError('Only two-terminal front SMD nets supported')
        if n in R.RF|R.HOT|R.USB|{21,22,39}:raise ValueError('Protected net excluded from generic repair')
        permitted=min(allow,2 if n in R.INNER_ALLOWED else 1);p,q=ps
        # Do not shrink nominal width to force success.
        w=.2;b,v=R.masks(n,w);path=search(f,b,v,R.W,R.H,R.node(p),R.node(q),permitted,R.policy,R.S)
        if not path:raise RuntimeError('No route for '+R.nets[n])
        R.commit(n,path,w);records.append(dict(net=n,name=R.nets[n],width=w,permission=permitted,cost=R.policy.score(path),terminals=[R.label(p),R.label(q)],method='obstacle-informed corridor search'))
    r['traces']=R.traces;r['vias']=R.vias;r.pop('plane_fills',None);r.pop('plane_report',None)
    r['schema']='ct200h-layout-experiment/5'
    r['repair_attempts']=r.get('repair_attempts',[])+[dict(x,status='routed_trial') for x in records]
    for e in r.get('escape_reservations',[]):
        if e['net'] in ids:e['status']='superseded_by_corridor_repair'
    r['corridor_trial']=dict(allow=allow,order=ids,paths=records,weighted_cost=sum(x['cost'] for x in records))
    (D/'candidate.json').write_text(json.dumps(r,separators=(',',':')))

def audit(folder):
    for script in ('fill_planes.py','audit.py','finish.py'):
        subprocess.run([sys.executable,str(folder/script)],cwd=folder,stdout=subprocess.DEVNULL,check=True,timeout=90)
    return tuple(json.loads((folder/p).read_text()) for p in ('candidate.json','audit.json','plane_report.json'))

def gate(base,old,oldplanes,new,report,planes,ids):
    errors=[];a=old['summary'];b=report['summary']
    if base['parts']!=new['parts']:errors.append('placement changed')
    for k in ('traces','vias'):
        if [x for x in base[k] if x['net'] not in ids]!=[x for x in new[k] if x['net'] not in ids]:errors.append('protected '+k+' changed')
    if any(b[k]!=0 for k in CHECKS) or b['movable_courtyard_overlaps']:errors.append('new geometric findings')
    if b['native_pad_envelope_clearance_pairs']!=a['native_pad_envelope_clearance_pairs'] or b['fixed_bbox_overlaps']!=a['fixed_bbox_overlaps']:errors.append('source geometry changed')
    if b['non_ground_geometric_links_required']!=a['non_ground_geometric_links_required'] or b['non_ground_geometric_links_connected']<=a['non_ground_geometric_links_connected']:errors.append('no connectivity improvement')
    if b['non_ground_geometric_links_connected']!=b['non_ground_geometric_links_required']:errors.append('incomplete non-ground connectivity')
    if b['ground']['attached']<a['ground']['attached'] or b['ground']['model_connected_groups']>a['ground']['model_connected_groups']:errors.append('ground connectivity regression')
    for l in ('In1.Cu','In2.Cu'):
        if planes['layers'][l]['components']!=oldplanes['layers'][l]['components'] or planes['layers'][l]['removed_floating_islands']>oldplanes['layers'][l]['removed_floating_islands']:errors.append(l+' plane fragmentation')
    if planes['inner2_new_track_void_crossing_by_critical_bottom_centerline_mm']>oldplanes['inner2_new_track_void_crossing_by_critical_bottom_centerline_mm']+1e-6:errors.append('critical reference crossing')
    for p,q in zip(oldplanes['critical_reference_projection'],planes['critical_reference_projection']):
        if p['coverage_fraction'] is not None and (q['coverage_fraction'] is None or q['coverage_fraction']<p['coverage_fraction']-1e-6):errors.append('critical reference projection regressed')
    return errors

def run(baseline,net_names):
    base=json.loads(baseline.read_text());ids=[base['nets'].index(n) for n in net_names]
    if len(ids)!=len(set(ids)) or not ids:raise ValueError('Explicit unique net list required')
    with tempfile.TemporaryDirectory(prefix='corridor-') as temp:
        root=Path(temp)
        def setup(name):
            folder=root/name;folder.mkdir()
            for fn in SUPPORT+('corridor_repair.py',):shutil.copy2(D/fn,folder/fn)
            (folder/'candidate.json').write_text(json.dumps(base));(folder/'placement.json').write_text(json.dumps(base['parts']));return folder
        basefolder=setup('baseline');base,old,oldplanes=audit(basefolder)
        for n in ids:
            if not old['net_connectivity'][base['nets'][n]]['unconnected_groups']:raise ValueError('Refuse to rip up already connected net')
        candidates=[];winner=None
        for allow in (1,2):
            for order in (ids,list(reversed(ids))):
                folder=setup(f'trial-{len(candidates)}');row=dict(allow=allow,order=order)
                try:
                    subprocess.run([sys.executable,str(folder/'corridor_repair.py'),'--worker',str(allow),*[str(n) for n in order]],cwd=folder,check=True,timeout=90)
                    new,rep,pl=audit(folder);errors=gate(base,old,oldplanes,new,rep,pl,ids)
                    row.update(cost=new['corridor_trial']['weighted_cost'],paths=new['corridor_trial']['paths'],summary=rep['summary'],planes=pl,errors=errors)
                    if not errors and (winner is None or row['cost']<winner[0]):winner=(row['cost'],folder,row)
                except (subprocess.SubprocessError,ValueError,RuntimeError) as e:row['errors']=[str(e)]
                candidates.append(row);print('trial',allow,order,'cost',row.get('cost'),'errors',row['errors'],flush=True)
        report=dict(status='accepted' if winner else 'rolled_back',source_revision=base['source_revision'],target_nets=net_names,baseline=old['summary'],baseline_planes=oldplanes,trials=candidates,selected=None if not winner else {'allow':winner[2]['allow'],'order':winner[2]['order'],'cost':winner[0]},limits='Bounded order and layer-policy comparison, no global optimality or electrical validation')
        if winner:
            for fn in ('candidate.json','audit.json','plane_report.json'):shutil.copy2(winner[1]/fn,D/fn)
        (D/'corridor_report.json').write_text(json.dumps(report,indent=2))
        print(report['status'],report['selected']);return 0 if winner else 1

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--baseline',type=Path,default=D/'candidate.json');ap.add_argument('--net',action='append',default=[]);ap.add_argument('--worker',nargs='+',type=int);a=ap.parse_args()
    if a.worker:worker(a.worker[1:],a.worker[0]);return 0
    return run(a.baseline,a.net)
if __name__=='__main__':raise SystemExit(main())
