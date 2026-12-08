"""Six-layer synthetic routing stress fixture. No route waypoints or solved geometry."""
from copy import deepcopy
from pathlib import Path
import json,sys,time,signal,math
from collections import Counter
from benchmark_bga_timing import fixture as previous_fixture,rect,save
from kicad_scene.routing.geometry import audit,digest,_refilled_regions,shape
from kicad_scene.routing.placement import clean,preserves_connections
from kicad_scene.routing.bga_layers import route_bga_bundle,dogbone
from kicad_scene.routing.transaction import route_two_terminal
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.timing_bundle import _angular,audit_bundle_quality
from kicad_scene.track_geometry import track_length
from kicad_scene import pcb_model,pcb_export,zone_fill
from kicad_scene.routing.native_input import prepare_native
from shapely.geometry import Point

LAYERS=['F.Cu','In1.Cu','In2.Cu','In3.Cu','In4.Cu','B.Cu']
SIGNAL=['F.Cu','In2.Cu','B.Cu']; PROTECTED=['In1.Cu','In3.Cu','In4.Cu']
RAILS=['GND','VDD_1V0','VDD_1V8','VDD_3V3']

def fixture():
    b,_=previous_fixture(); b['layers']=LAYERS; b['nets']=RAILS.copy(); b['rules'].update(clearance_mm=.1,hole_clearance_mm=.2,smd_drill_clearance_mm=.08);b['constraints']={'track_width_mm':.1}; b['keepouts']=[]
    alphabet='ABCDEFGHJKLMNPRTUVWY';pm={(p['part'],p['pin']):p for p in b['pads']}
    def pad(ref,r,c):return pm[ref,alphabet[r]+str(c+1)]
    for p in b['pads']:p['net']=None
    requests=[]; ordinary=[]
    def link(label,src,dst,force,region,offset=0):
        pairs=[]
        for k in range(2):
            g={'id':label+f'_P{k}','members':[],'width_mm':.15,'gap_mm':.65,'max_skew_mm':.01,'pair_spacing':{'max_gap_mm':.67,'max_separated_mm':3.},'allowed_layers':['F.Cu']}
            for j,s in enumerate('PN'):
                n=f'{label}_{k}_{s}';b['nets'].append(n);a=pad(*src[2*k+j]);z=pad(*dst[2*k+j]);assert a['net'] is None and z['net'] is None;(a.update(net=n),z.update(net=n));g['members'].append({'net':n,'from':a['id'],'to':z['id']})
            pairs.append({'group':g,**({'offset_mm':offset} if k==0 and offset else {})})
        req={'schema':'pcb-route-timing/1','protected_layers':PROTECTED,'protected_nets':RAILS,'timing':{'id':label,'pairs':pairs,'max_inter_skew_mm':.01},'bundle_routing':{'grid_mm':.4,'max_grid_states':25000,'min_inter_pair_gap_mm':.15,'max_layouts':2,'max_tuning_trials':12,'max_partition_states':0,'min_radius_mm':.45,'min_edge_radius_mm':.375,'min_straight_mm':.15,'self_gap_mm':.15,'max_cells':8,'routing_region':rect(region),'region_guard_mm':.1,'max_tuning_sections':2,'bay_pitches_mm':[2.,2.5,3.]}}
        requests.append({'force_escape':force,'intent':req})
    # Eight banks use outer and second rows, four more use a third row.
    # Geometric regions overlap deliberately, not derived from routed paths.
    for depth in range(3):
        for row in range(4):
            rs=range(4*row,4*row+4);label=f'LINK_{depth*4+row+1:02}'
            link(label,[('U1',i,15-depth) for i in rs],[('U2',i,depth) for i in rs],depth>0,[16,22.5+row*3.2,56,28.7+row*3.2],-1. if (depth,row)==(0,1) else 0)
    # Vertical links between U2 and U3, two depths, two contiguous banks.
    # Ordering follows the common travel normal (right-to-left for north).
    for depth in range(2):
        for k in range(2):
            cols=list(range(3+4*k,7+4*k))
            # U3 col 0 is x=52.8; U2 col 1 is x=52.8.
            link(f'LINK_{13+depth*2+k:02}', [('U2',depth,j) for j in cols], [('U3',9-depth,j-1) for j in cols],depth>0,[51,12,65,28],0)
    # Ordinary nets: unique remaining ball pairs including interior and outer lands.
    available=lambda ref:[p for p in b['pads'] if p['part']==ref and p['net'] is None]
    for i in range(18):
        n=f'SIG_{i+1:02}';a=next(p for p in available('U1') if p['pin']==alphabet[4+i%9]+str(3+i//9))
        z=next(p for p in available('U2' if i<12 else 'U3') if p['pin']==alphabet[3+i%6]+str(6+i//6)) if i<12 else next(p for p in available('U3') if p['pin']==alphabet[1+(i-12)]+str(3))
        a['net']=z['net']=n;b['nets'].append(n);ordinary.append({'net':n,'terminals':[a['id'],z['id']]})
    # Three supplies, decouplers and configuration straps.
    for ref in ['U1','U2','U3']:
        for n,(r,c) in zip(RAILS,[(2,2),(2,3),(4,2),(5,3)]):
            p=pad(ref,r,c)
            if p['net'] is not None:p=next(p for p in available(ref) if p['pin'][0] in 'DEFG')
            p['net']=n
    for i in range(1,9):
        pm[f'C{i}','1']['net']=RAILS[1+(i-1)%3];pm[f'C{i}','2']['net']='GND'
    pm['R1','1']['net']='VDD_3V3';pm['R1','2']['net']='SIG_01';pm['R2','1']['net']='GND';pm['R2','2']['net']='SIG_02'
    # Obstructions on different layers so a common top-layer path is not guaranteed.
    for ref,l,bounds in [('K1','F.Cu',[31,23.5,36,25.1]),('K2','F.Cu',[38,32.4,42,33.5]),('K3','In2.Cu',[32,27.2,37,29.1]),('K4','B.Cu',[41,34.2,46,35.8]),('K5','F.Cu',[54,17,57,20])]:b['keepouts'].append({'id':ref,'layers':[l],'shape':rect(bounds)})
    b['constraints']['net_nominal']={n:{'track_width':.15,'diff_pair_width':.15,'diff_pair_gap':.65} for n in b['nets'] if n.startswith('LINK_')}
    return b,requests,ordinary

class TrialTimeout(Exception):pass
def limit(sig,frame):raise TrialTimeout('per-group wall-clock budget exhausted')
signal.signal(signal.SIGALRM,limit)
def bounded(fn,seconds):
    signal.alarm(seconds)
    try:return fn()
    finally:signal.alarm(0)

def zone_specs():
    # Ground planes uninterrupted apart from antipads; split power plane.
    zones=[('GND_L2','GND','In1.Cu',[.5,.5,75.5,46.5]),('GND_L5','GND','In4.Cu',[.5,.5,75.5,46.5])]
    zones += [(f'PWR_{n}',n,'In3.Cu',bounds) for n,bounds in [('VDD_1V0',[.5,.5,25,46.5]),('VDD_1V8',[25.5,.5,50,46.5]),('VDD_3V3',[50.5,.5,75.5,46.5])]]
    return [dict(id=i,net=n,layer=l,shape=rect(b),fill_status='unfilled',reserve_outline=False,connect_clearance=.12,min_thickness=.15,connect_pads='yes',pad_connection=2) for i,n,l,b in zones]

def filled(board):
    c=deepcopy(board);c['regions']=zone_specs();fills=_refilled_regions(json.dumps(c,sort_keys=True,separators=(',',':')))
    for z in c['regions']:
        g=fills[z['id']][z['layer']];z['fill_status']='generated';z['fills']=[{'layer':z['layer'],'shape':{'kind':'polygon','outer':[list(x) for x in p.exterior.coords[:-1]],'holes':[[list(x) for x in h.coords[:-1]] for h in p.interiors]}} for p in zone_fill._polygons(g)]
    return c

def export(out,title,board):
    save(out,title,board);src=out/(title+'.json');dst=out/(title+'.kicad_pcb')
    cls={'name':'DIFF_TEST','clearance':.1,'track_width':.15,'diff_pair_width':.15,'diff_pair_gap':.65,'via_diameter':.48,'via_drill':.25,'priority':1}
    dst.with_suffix('.kicad_pro').write_text(json.dumps({'net_settings':{'classes':[{'name':'Default','clearance':.1,'track_width':.15,'via_diameter':.48,'via_drill':.25},cls],'netclass_assignments':{n:['DIFF_TEST'] for n in board['nets'] if n.startswith('LINK_')}}},indent=2))
    pcb_export.write_native(src,pcb_model.load(src),dst,project=dst.with_suffix('.kicad_pro'),project_rules={'min_track_width':.1,'min_clearance':.1,'min_via_diameter':.48,'min_through_hole_diameter':.25,'min_hole_clearance':.2})
    native=prepare_native(dst);na=audit(native);save(out,title+'-native',native);save(out,title+'-native-audit',na);return native,na

def run(out):
    out.mkdir(parents=True,exist_ok=True);b,reqs,ordinary=fixture();save(out,'baseline',b);save(out,'intents',reqs);save(out,'ordinary-intents',ordinary);save(out,'plane-intents',zone_specs());a=audit(b);save(out,'baseline-audit',a);assert clean(a),a['findings'];print('baseline',len(b['pads']),len(b['nets']),len(reqs),flush=True)
    c=deepcopy(b);reports={}
    for spec in reqs:
        q=spec['intent'];label=q['timing']['id'];q['baseline_digest']=digest(c);t=time.monotonic();pre=c
        try:c2,r=bounded(lambda:route_bga_bundle(c,q,SIGNAL,force_escape=spec['force_escape']),8)
        except (TrialTimeout,ValueError,KeyError,TypeError) as exc:c2,r=c,{'status':'blocked','reason':str(exc),'rolled_back':True}
        if r['status']=='accepted':c=c2
        else:assert c2==c
        r['elapsed_s']=round(time.monotonic()-t,3);reports[label]=r;save(out,'timing-reports',reports);save(out,'signal-routed',c);print(label,r['status'],r.get('trunk_layer'),r.get('reason'),r.get('layer_attempts'),r['elapsed_s'],flush=True)
    kernel=load_kernel();print('kernel',kernel.name if hasattr(kernel,'name') else kernel,flush=True);normal={}
    for row in ordinary:
        n=row['net'];q={'schema':'pcb-route-branch/1' if sum(p['net']==n for p in c['pads'])>2 else 'pcb-route-intent/1','baseline_digest':digest(c),**row,'active_layers':SIGNAL,'protected_layers':PROTECTED,'protected_nets':RAILS,'width_mm':.15,'grid_mm':.2,'max_length_mm':100.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':4,'max_cells':500000,'region_mm':[.5,.5,75.5,46.5],'costs':{'layer_weights':[1.,1.,1.25],'via':5.,'secondary_via_extra':1.,'bend':.2,'extra_turn':.5}}
        try:c2,r=bounded(lambda:route_two_terminal(c,q,kernel),3)
        except (TrialTimeout,ValueError,KeyError,TypeError) as exc:c2,r=c,{'status':'blocked','reason':str(exc),'rolled_back':True}
        if r['status']=='accepted':c=c2
        normal[n]=r;save(out,'ordinary-reports',normal);save(out,'signal-routed',c);print(n,r['status'],r.get('reason'),flush=True)
    # Power/ground breakout uses actual assigned balls, not dummy terminals.
    supply={}
    for p in b['pads']:
        if p['net'] not in RAILS:continue
        try:c2,r=dogbone(c,[p['id']],width=.1)
        except ValueError:c2,r=c,None
        if r:c=c2
        supply[p['id']]=bool(r)
    save(out,'supply-escapes',supply);save(out,'pre-fill',c);print('supply',sum(supply.values()),len(supply),flush=True)
    try:c=filled(c)
    except Exception as exc:print('fill failed',repr(exc),flush=True);save(out,'fill-error',{'error':str(exc)});c['regions']=zone_specs()
    save(out,'routed',c)
    try:final=audit(c);save(out,'audit',final);print('final',len(final['findings']),final['joined_links'],final['required_links'],flush=True)
    except Exception as exc:print('audit failed',repr(exc),flush=True)
    # Native board export keeps actual through vias, arcs and filled polygons.
    for title,board in [('baseline',b),('routed',c)]:
        try:native,na=export(out,title,board);print('native',title,len(na['findings']),na['joined_links'],flush=True)
        except Exception as exc:print('native export failed',title,repr(exc),flush=True);save(out,title+'-native-error',{'error':str(exc)})
    return c,reports

if __name__=='__main__':run(Path(sys.argv[1]))
