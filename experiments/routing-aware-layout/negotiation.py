"""Bounded local negotiation: explicit intent, trial routes, independent audit.
No EMC/SI acceptance; input geometry and agent-approved constraints only.
"""
import argparse, copy, ctypes, hashlib, json, math, os, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from shapely import intersects_xy
from shapely.geometry import Point, LineString, box
from shapely.ops import unary_union
from pair_transition import search
from power_shape import copper, BOARD, KEEP, RF
from fill_planes import fill
from pair_route import clean, terminal
from escape_placement import pose
from layer_policy import LayerPolicy, LAYERS
from usb_chain import report as usb_report
D=Path(__file__).resolve().parent
CHECKS=('new_copper_clearance_pairs','new_copper_overlap_pairs','hole_clearance_pairs','edge_or_keepout_pairs','movable_courtyard_overlaps')
def read(p):return json.loads(Path(p).read_text())
def digest(c):return hashlib.sha256(json.dumps(c,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def segment_key(t):return (t['net'],t['layer'],tuple(sorted((tuple(t['a']),tuple(t['b'])))))
def select_spur(base,sp):
    n=base['nets'].index(sp['net']);keys={ (n,sp['layer'],tuple(sorted((tuple(a),tuple(b))))) for a,b in zip(sp['path'],sp['path'][1:]) }
    selected=[t for t in base['traces'] if segment_key(t) in keys]
    if len(selected)!=len(keys):raise ValueError('spur selection stale or ambiguous')
    return keys

def validate(base,cfg):
    if cfg['schema']!='layout-negotiation/1':raise ValueError('unsupported intent')
    if cfg['baseline_digest']!=digest(base):raise ValueError('stale baseline')
    if type(cfg['max_trials']) is not int or cfg['max_trials']<1 or cfg['max_trials']>24:raise ValueError('invalid trial budget')
    if not cfg['trials'] or len(cfg['trials'])>cfg['max_trials']:raise ValueError('invalid trial count')
    allowed=set(cfg['mutable_nets']);pair={m['net'] for m in cfg['pair']['members']};sp=cfg['spur']['net']
    if len(pair)!=2 or not pair|{sp}<=allowed:raise ValueError('unauthorized pair or spur')
    if allowed&set(cfg['protected_nets']):raise ValueError('protected net mutable')
    for n in allowed:base['nets'].index(n)
    if not 0<cfg['grid_mm']<=.1 or not math.isfinite(cfg['placement_gap_mm']) or cfg['placement_gap_mm']<0:raise ValueError('invalid grid')
    for trial in cfg['trials']:
        if not set(trial['ripup_nets'])<=allowed-pair-{sp}:raise ValueError('unauthorized rip-up')
        if len(trial['ripup_nets'])!=len(set(trial['ripup_nets'])):raise ValueError('duplicate rip-up')
        for name in trial['ripup_nets']:
            if name not in cfg['net_rules']:raise ValueError('missing net rule')
        for m in trial.get('moves',[]):
            if m['ref'] not in cfg.get('mobility',{}):raise ValueError('move not authorized')
    for rule in [cfg['spur'],*cfg['net_rules'].values()]:
        if rule['max_layer'] not in (0,1,2) or not 0<rule['width_mm']<=2 or not math.isfinite(rule['max_length_mm']) or rule['max_length_mm']<=0:raise ValueError('invalid route constraint')
    select_spur(base,cfg['spur'])

def apply_moves(c,base,trial,cfg):
    """Move only declared flexible parts within their original sheet's region.
    All incident nets must be explicitly scheduled for full rebuild (no hidden stubs).
    Ground-bearing, polygon-bearing and plated components are not supported yet.
    """
    moved=set();full=set(trial['ripup_nets'])|{m['net'] for m in cfg['pair']['members']}
    for m in trial.get('moves',[]):
        f=next(p for p in c['parts'] if p['ref']==m['ref']);rule=cfg['mobility'][m['ref']]
        if f['fixed'] or rule['state']!='flexible' or f['ref'] in moved:raise ValueError('protected or duplicate move')
        if f.get('sheet_instance')!=rule['sheet_instance']:raise ValueError('sheet mismatch')
        if len(m['origin'])!=2 or not all(math.isfinite(x) for x in m['origin']) or type(m['turn']) is not int or m['turn'] not in range(4) or not math.isfinite(rule['max_displacement_mm']) or not 0<=math.dist(f['origin'],m['origin'])<=rule['max_displacement_mm']:raise ValueError('move exceeds budget')
        if any(p['drill'] or p['shape']=='b' or (p['shape']!='p' and c['nets'][p['net']] not in full) for p in f['world_pads']):raise ValueError('incident net rebuild incomplete')
        q=pose(f,*m['origin'],m['turn']);q['sheet_instance']=f['sheet_instance'];bb=box(*q['world_box'])
        if not box(*rule['region_mm']).covers(bb) or not BOARD.covers(bb) or KEEP.intersects(bb):raise ValueError('move outside allowed region')
        if any(bb.distance(box(*p['world_box']))<cfg['placement_gap_mm']-1e-8 for p in c['parts'] if p['ref']!=f['ref']):raise ValueError('move collides')
        c['parts'][c['parts'].index(f)]=q;moved.add(f['ref'])
    return moved

def bind():
    f=ctypes.CDLL(str(D/'corridor.so')).corridor_multi
    f.argtypes=[np.ctypeslib.ndpointer(dtype=np.uint8,flags='C_CONTIGUOUS')]*2+[ctypes.c_int]*9+[np.ctypeslib.ndpointer(dtype=np.int32,flags='C_CONTIGUOUS'),ctypes.c_int,np.ctypeslib.ndpointer(dtype=np.float32,flags='C_CONTIGUOUS')];f.restype=ctypes.c_int
    return f

def reroute(c,n,a,b,rule,grid,policy,kernel):
    """Conservative polygon rasterization, bounded crop, exact audit afterwards."""
    w=rule['width_mm'];allow=rule['max_layer'];vd=.45;dr=.2;clear=.15
    x0,y0,x1,y1=rule['region_mm'];W=round((x1-x0)/grid)+1;H=round((y1-y0)/grid)+1;N=W*H
    if W<2 or H<2 or N>500000:raise ValueError('route crop budget exceeded')
    crop=box(x0,y0,x1,y1);xx=x0+grid*np.arange(W)[None,:];yy=y0+grid*np.arange(H)[:,None]
    cu,_,_=copper(c);blocked=np.zeros((3,H,W),np.uint8);via=np.ones((H,W),np.uint8)
    def mark(g):return intersects_xy(g,xx,yy)
    edge=BOARD.buffer(-w/2-.015);ve=BOARD.buffer(-vd/2-.015)
    for i,l in enumerate(LAYERS):
        gs=[g.buffer((.2 if k in RF or n in RF else clear)+w/2+.014) for (k,ll),gg in cu.items() if k!=n and ll==l for g in gg if crop.distance(g)<1]
        blocked[i]=mark(unary_union(gs+[KEEP.buffer(w/2+.015)]))|~mark(edge)
    gs=[g.buffer((.2 if k in RF or n in RF else clear)+vd/2+.014) for (k,l),gg in cu.items() if k!=n for g in gg if crop.distance(g)<1]
    for p in c['parts']:
        for q in p['world_pads']:
            if q['drill']:gs.append(Point(q['x'],q['y']).buffer(q['drill']/2+dr/2+.25+.015))
            if q['net']==n and q['shape'] not in ('p','b','n'):gs.append(Point(q['x'],q['y']).buffer(max(q['w'],q['h'])/2+vd/2+.04))
    for v in c['vias']:gs.append(Point(*v['at']).buffer(v['drill']/2+dr/2+.25+.015))
    via[:]=(~mark(unary_union(gs+[KEEP.buffer(vd/2+.015)])))&mark(ve)
    def idx(p):return round((p[0]-x0)/grid),round((p[1]-y0)/grid),0
    start,end=idx(a),idx(b)
    if not all(0<=p[0]<W and 0<=p[1]<H for p in (start,end)):raise ValueError('terminal outside crop')
    buf=np.zeros(20000,np.int32);path=None
    for _ in range(8):
        k=kernel(blocked,via,W,H,*start,*end,allow,buf,len(buf),policy.values)
        if not k:return None
        path=[(int(v%N%W),int(v%N//W),int(v//N)) for v in buf[:k]]
        sites=[p[:2] for p,q in zip(path,path[1:]) if p[2]!=q[2]]
        bad=next((q for i,p in enumerate(sites) for q in sites[i+1:] if math.dist(p,q)*grid<.45+.015),None)
        if bad is None:break
        via[bad[1],bad[0]]=0
    else:return None
    def mm(p):return [round(x0+p[0]*grid,6),round(y0+p[1]*grid,6)]
    traces=[];vias=[];piece=[mm(path[0])]
    def emit(layer,points):
        traces.extend(dict(net=n,layer=LAYERS[layer],a=list(a),b=list(b),width=w) for a,b in zip(clean(points),clean(points)[1:]))
    for p,q in zip(path,path[1:]):
        if p[2]!=q[2]:emit(p[2],piece);vias.append(dict(net=n,at=mm(p),diameter=vd,drill=dr));piece=[mm(q)]
        else:piece.append(mm(q))
    emit(path[-1][2],piece)
    length=sum(math.dist(t['a'],t['b']) for t in traces)
    if length>rule['max_length_mm'] or len(vias)>rule['max_vias']:return None
    c['traces']+=traces;c['vias']+=vias
    return dict(net=c['nets'][n],length_mm=length,vias=len(vias),cost=policy.score(path))

def audit(c):
    with tempfile.TemporaryDirectory() as td:
        p=Path(td);(p/'candidate.json').write_text(json.dumps(c,separators=(',',':'),allow_nan=False));(p/'audit.py').write_bytes((D/'audit.py').read_bytes());subprocess.run([sys.executable,str(p/'audit.py')],stdout=subprocess.DEVNULL,check=True,timeout=90);return read(p/'audit.json')

def gate(base,c,cfg,trial,baseline_a,a):
    pair={base['nets'].index(m['net']) for m in cfg['pair']['members']};ns=pair|{base['nets'].index(n) for n in trial['ripup_nets']};sp=select_spur(base,cfg['spur']);spur_n=base['nets'].index(cfg['spur']['net']);moved={m['ref'] for m in trial.get('moves',[])}
    if [p for p in base['parts'] if p['ref'] not in moved]!=[p for p in c['parts'] if p['ref'] not in moved]:raise ValueError('protected placement changed')
    if base['nets']!=c['nets'] or base['outline']!=c['outline'] or base['layers']!=c['layers']:raise ValueError('source identity changed')
    if base['power_polygons']!=c['power_polygons']:raise ValueError('protected power polygons changed')
    for k in ('traces','vias'):
        expected=[t for t in base[k] if t['net'] not in ns and (k!='traces' or segment_key(t) not in sp)]
        # Spur restoration may add new copper on the same net; retained copper must be exact and in order.
        actual=[t for t in c[k] if t['net'] not in ns and t['net']!=spur_n]
        if actual!=[t for t in expected if t['net']!=spur_n]:raise ValueError('foreign copper changed')
        remaining=[t for t in c[k] if t['net']==spur_n]
        for t in [t for t in expected if t['net']==spur_n]:
            if t not in remaining:raise ValueError('retained spur copper missing')
            remaining.remove(t)
    s=a['summary'];old=baseline_a['summary']
    if any(s[k] for k in CHECKS):raise ValueError('new geometry violations')
    if s['native_pad_envelope_clearance_pairs']>old['native_pad_envelope_clearance_pairs'] or s['fixed_bbox_overlaps']>old['fixed_bbox_overlaps']:raise ValueError('source geometry regression')
    if s['non_ground_geometric_links_connected']!=s['non_ground_geometric_links_required'] or s['non_ground_geometric_links_required']!=old['non_ground_geometric_links_required']:raise ValueError('connectivity regression')
    if set(a['net_connectivity'])!=set(baseline_a['net_connectivity']):raise ValueError('net identity changed')
    for name,item in a['net_connectivity'].items():
        if item['terminals']!=baseline_a['net_connectivity'][name]['terminals'] or item['connected_groups']!=1:raise ValueError('net connectivity regression '+name)
    if s['ground']['attached']!=s['ground']['terminals'] or s['ground']['model_connected_groups']!=1:raise ValueError('ground regression')
    if any(q['components']!=1 for q in c['plane_report']['layers'].values()):raise ValueError('plane fragmentation')
    return True

def run(base,cfg):
    validate(base,cfg);old=audit(base);old_usb=usb_report(base);kernel=bind();policy=LayerPolicy.load();rows=[];winner=None
    for trial in cfg['trials']:
        c=copy.deepcopy(base);row={'trial':trial,'status':'rejected'}
        try:
            moved=apply_moves(c,base,trial,cfg);ns={base['nets'].index(n) for n in trial['ripup_nets']};sp=select_spur(base,cfg['spur']);c['traces']=[t for t in c['traces'] if t['net'] not in ns and segment_key(t) not in sp];c['vias']=[t for t in c['vias'] if t['net'] not in ns]
            if any(p['net'] in ns for p in c['power_polygons']):raise ValueError('polygon-bearing net cannot rip up')
            c,r=search(c,cfg['pair']);row['pair']=r
            if r['status']!='geometric_candidate':raise ValueError(r['status'])
            spcfg=cfg['spur'];n=base['nets'].index(spcfg['net']);a=terminal(c,*spcfg['terminal'],n);b=tuple(spcfg['junction']);rep=reroute(c,n,a,b,spcfg,cfg['grid_mm'],policy,kernel)
            if rep is None:raise ValueError('spur restore blocked')
            row['repairs']=[rep]
            for name in trial['ripup_nets']:
                n=base['nets'].index(name);rule=cfg['net_rules'][name];terms={(p['ref'],q['pin']) for p in c['parts'] for q in p['world_pads'] if q['net']==n and q['shape'] not in ('p','b','n')}
                if terms!={tuple(v) for v in rule['terminals']}:raise ValueError('two declared terminals required')
                a,b=[terminal(c,*t,n) for t in rule['terminals']];rep=reroute(c,n,a,b,rule,cfg['grid_mm'],policy,kernel)
                if rep is None:raise ValueError('repair blocked '+name)
                row['repairs'].append(rep)
            f,p=fill(c);c['plane_fills']=f;c['plane_report']=p;audit_result=audit(c);row['audit']=audit_result['summary'];gate(base,c,cfg,trial,old,audit_result);u=usb_report(c);row['usb']=u
            before=max(abs(x['signed_planar_mismatch_mm']) for x in old_usb.values());after=max(abs(x['signed_planar_mismatch_mm']) for x in u.values());row['score']=[after,sum(math.dist(t['a'],t['b']) for t in c['traces']),len(c['vias'])]
            if after>=before:raise ValueError('no chain skew improvement')
            row['status']='accepted_trial'
            if winner is None or row['score']<winner[0]:winner=(row['score'],c,audit_result,row)
        except (ValueError,RuntimeError,subprocess.SubprocessError) as e:row['reason']=str(e)
        rows.append(row);print('trial',trial['name'],row['status'],row.get('reason',''),flush=True)
    result=dict(status='accepted' if winner else 'rolled_back',baseline_digest=digest(base),trials=rows,baseline_usb=old_usb,selected=winner[3]['trial']['name'] if winner else None,scope='Bounded geometric negotiation; agent owns electrical and EMC acceptance.')
    return (winner[1],winner[2],result) if winner else (base,old,result)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--baseline',type=Path,default=D/'v8_candidate.json');ap.add_argument('--intent',type=Path,default=D/'negotiation_intent.json');ap.add_argument('--output',type=Path,default=D/'v9_candidate.json');a=ap.parse_args();base=read(a.baseline);cfg=read(a.intent);c,au,r=run(base,cfg)
    if r['status']=='accepted':
        for p,data in ((a.output,c),(D/'v9_audit.json',au)):
            tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(data,separators=(',',':'),allow_nan=False));os.replace(tmp,p)
    (D/'negotiation_report.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n');return 0 if r['status']=='accepted' else 2
if __name__=='__main__':raise SystemExit(main())
