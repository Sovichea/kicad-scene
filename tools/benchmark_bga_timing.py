"""Synthetic BGA interconnect benchmark: no production approval or real device claims."""
from copy import deepcopy
from pathlib import Path
import json,time,sys
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.routing.timing_bundle import route_timing_bundle,audit_bundle_quality,audit_bundle_region,_angular
from kicad_scene.routing.placement import clean
from kicad_scene.routing.timing import audit_timing
from kicad_scene import pcb_model,pcb_export
from kicad_scene.routing.native_input import prepare_native
from kicad_scene.track_geometry import track_length


def rect(bounds):return {'kind':'rect','bounds':bounds}
def save(out,name,obj): (out/(name+'.json')).write_text(json.dumps(obj,indent=2)+'\n')

def fixture():
    b={'schema':'pcb-geometry/1','units':'mm','layers':['F.Cu','In1.Cu','In2.Cu','B.Cu'],'outline':rect([0,0,76,47]),'nets':['GND','VDD_1V8','RESET_N','CONFIG'],'rules':{'clearance_mm':.15,'hole_clearance_mm':.2,'edge_clearance_mm':.2,'net_clearance_mm':{},'smd_drill_clearance_mm':.08},'parts':[],'pads':[],'tracks':[],'vias':[],'regions':[],'keepouts':[],'tuning_windows':[],'native_source':{'name':'synthetic-bga-link.kicad_pcb'}}
    coords={};padmap={}
    alphabet='ABCDEFGHJKLMNPRTUVWY'
    def bga(ref,origin,count):
        x,y=origin; pitch=.8; h=(count-1)*pitch/2;size=h+.7;name=f'BGA-{count*count}_{count}x{count}_P0.8mm_TEST'
        fp=[f'(footprint "{name}" (layer "F.Cu") (fp_rect (start {-size} {-size}) (end {size} {size}) (stroke (width .05) (type default)) (fill none) (layer "F.CrtYd"))',f'(fp_rect (start {-h-.35} {-h-.35}) (end {h+.35} {h+.35}) (stroke (width .1) (type default)) (fill none) (layer "F.SilkS"))']
        for i in range(count):
            for j in range(count):
                pin=alphabet[i]+str(j+1);at=[round(x-h+j*pitch,6),round(y-h+i*pitch,6)];net=None
                if (i,j) in ((2,2),(count-3,count-3)):net='GND'
                elif (i,j)==(2,3):net='VDD_1V8'
                pad={'id':ref+':'+pin,'part':ref,'pin':pin,'at':at,'net':net,'shape':{'kind':'circle','at':at,'diameter':.38},'layers':['F.Cu'],'drill_mm':0,'plated':False}
                b['pads'].append(pad);padmap[ref,i,j]=pad;coords[ref,i,j]=pin
                fp.append(f'(pad "{pin}" smd circle (at {at[0]-x:.6f} {at[1]-y:.6f}) (size .38 .38) (layers "F.Cu" "F.Paste" "F.Mask"))')
        fp.append(')');b['parts'].append({'id':ref,'origin':origin,'fixed':True,'envelope':rect([x-size,y-size,x+size,y+size]),'layer':'F.Cu','angle':0,'footprint':'Test:'+name,'footprint_native':' '.join(fp),'value':name})
    bga('U1',[14,31],16);bga('U2',[58,31],16);bga('U3',[56.4,10],10)
    # Actual 0402-ish passive pad geometry and synthetic net connections.
    def passive(ref,at,nets,value):
        x,y=at;name='Passive_0402_TEST';fp=['(footprint "Passive_0402_TEST" (layer "F.Cu") (fp_rect (start -.9 -.55) (end .9 .55) (stroke (width .05) (type default)) (fill none) (layer "F.CrtYd"))']
        for i,n in enumerate(nets):
            px=x+(-.5 if i==0 else .5);pin=str(i+1);p=[round(px,6),y]
            b['pads'].append({'id':ref+':'+pin,'part':ref,'pin':pin,'at':p,'net':n,'shape':rect([px-.25,y-.25,px+.25,y+.25]),'layers':['F.Cu'],'drill_mm':0,'plated':False});fp.append(f'(pad "{pin}" smd rect (at {px-x} 0) (size .5 .5) (layers "F.Cu" "F.Paste" "F.Mask"))')
        fp.append(')');b['parts'].append({'id':ref,'origin':at,'fixed':True,'envelope':rect([x-.9,y-.55,x+.9,y+.55]),'layer':'F.Cu','angle':0,'footprint':'Test:'+name,'footprint_native':' '.join(fp),'value':value})
    for i,at in enumerate([[6,22],[6,40],[24,39.5],[49,39.5],[66,22],[66,40],[60,4],[63,10]],1):passive('C'+str(i),at,['VDD_1V8','GND'],'100n (synthetic)')
    passive('R1',[8,17],['VDD_1V8','RESET_N'],'10k (synthetic)');passive('R2',[68,31],['GND','CONFIG'],'10k (synthetic)')
    padmap['U1',4,4]['net']='RESET_N';padmap['U2',4,4]['net']='RESET_N';padmap['U3',4,4]['net']='CONFIG'
    # Two explicit non-copper component obstructions and one upper-region obstacle.
    b['keepouts']=[{'id':ref,'layers':['F.Cu'],'shape':rect(bounds)} for ref,bounds in [('K1',[31,23.5,36,25.1]),('K2',[38,32.4,42,33.5]),('K3',[28,13,35,19])]]
    requests=[]
    def group(label,source,dest,region):
        ps=[]
        for i in range(2):
            g={'id':label+f'_P{i}','members':[],'width_mm':.15,'gap_mm':.65,'max_skew_mm':.01,'pair_spacing':{'max_gap_mm':.66,'max_separated_mm':3.},'allowed_layers':['F.Cu']}
            for j,sign in enumerate(('P','N')):
                net=f'{label}_{i}_{sign}';b['nets'].append(net);a=padmap[source[2*i+j]];z=padmap[dest[2*i+j]];a['net']=z['net']=net;g['members'].append({'net':net,'from':a['id'],'to':z['id']})
            ps.append({'group':g})
        policy={'grid_mm':.4,'min_inter_pair_gap_mm':.2,'max_layouts':3,'max_tuning_trials':12,'max_partition_states':24,'min_radius_mm':.45,'min_edge_radius_mm':.375,'min_straight_mm':.15,'self_gap_mm':.15,'max_cells':12,'routing_region':rect(region),'region_guard_mm':.15,'max_tuning_sections':2,'bay_pitches_mm':[2.,2.5,3.]}
        if label=='LINK_C':ps[0]['offset_mm']=-1.0  # Explicit synthetic package-delay compensation.
        if label=='LINK_D':policy.update(max_layouts=2,max_tuning_trials=6,max_partition_states=0)
        requests.append({'schema':'pcb-route-timing/1','timing':{'id':label,'pairs':ps,'max_inter_skew_mm':.01},'bundle_routing':policy})
    for label,rows,bounds in [('LINK_A',range(0,4),[19,23.5,53,29]),('LINK_B',range(6,10),[19,28.5,53,33.7]),('LINK_C',range(12,16),[19,33.5,53,39])]:
        group(label,[('U1',i,15) for i in rows],[('U2',i,0) for i in rows],bounds)
    group('LINK_D',[('U1',0,j) for j in range(5,9)],[('U3',i,0) for i in range(3,7)],[10,3,54,26])
    b['constraints']={'track_width_mm':.15,'net_nominal':{n:{'track_width':.15,'diff_pair_width':.15,'diff_pair_gap':.65} for n in b['nets'] if n.startswith('LINK_')}}
    return b,requests

def run(out):
    b,requests=fixture();out.mkdir(parents=True,exist_ok=True);save(out,'baseline',b);save(out,'intents',requests)
    baseline_audit=audit(b);save(out,'baseline-audit',baseline_audit);assert clean(baseline_audit),baseline_audit['findings']
    c=deepcopy(b);reports={}; t0=time.monotonic()
    for s in requests:
        label=s['timing']['id'];s['baseline_digest']=digest(c);save(out,label+'-intent',s)
        t=time.monotonic()
        try:c2,r=route_timing_bundle(c,s)
        except (ValueError,KeyError,TypeError) as exc:c2,r=c,{'status':'blocked','reason':str(exc),'rolled_back':True}
        r['elapsed_s']=time.monotonic()-t;reports[label]=r;save(out,label+'-report',r);print(label,r['status'],r.get('reason'),r.get('target_length_mm'),r.get('search'),r['elapsed_s'],flush=True)
        if r['status']=='accepted':
            c=c2;assert audit_timing(c,r['resolved_timing'],r['pairs'])['status']=='accepted'
        else:assert c2==c
        save(out,'routed',c)
    final=audit(c);save(out,'audit',final);save(out,'reports',reports);assert clean(final)
    print('total',time.monotonic()-t0,'joined',final['joined_links'],flush=True)
    for title,board in [('baseline',b),('routed',c)]:
        source=out/(title+'.json');dst=out/(title+'.kicad_pcb');cls={'name':'LVDS_TEST','clearance':.15,'track_width':.15,'diff_pair_width':.15,'diff_pair_gap':.65,'via_diameter':.6,'via_drill':.3,'priority':1}
        dst.with_suffix('.kicad_pro').write_text(json.dumps({'net_settings':{'classes':[{'name':'Default','clearance':.15,'track_width':.2,'via_diameter':.6,'via_drill':.3},cls],'netclass_assignments':{n:['LVDS_TEST'] for n in b['nets'] if n.startswith('LINK_')}}},indent=2))
        pcb_export.write_native(source,pcb_model.load(source),dst,project=dst.with_suffix('.kicad_pro'),project_rules={'min_track_width':.15,'min_clearance':.15})
        native=prepare_native(dst);na=audit(native);save(out,title+'-native-audit',na);assert clean(na),na['findings'];assert na['joined_links']==audit(board)['joined_links']
        for n in board['nets']:assert abs(sum(track_length(t) for t in native['tracks'] if t['net']==n)-sum(track_length(t) for t in board['tracks'] if t['net']==n))<1e-5
        if title=='routed':
            save(out,'native',native)
            for request in requests:
                label=request['timing']['id'];rep=reports[label]
                if rep['status']!='accepted':continue
                g=deepcopy(rep['resolved_timing']);rr=deepcopy(rep['pairs']);nn=deepcopy(native);nn['tuning_windows']=deepcopy(c['tuning_windows'])
                old={p['id']:p for p in b['pads']};new={(p['part'],p['pin'],p['net']):p['id'] for p in nn['pads']}
                nets=set()
                for row in g['pairs']:
                    gr=row['group'];r=rr[gr['id']]
                    for m in gr['members']:
                        n=m['net'];nets.add(n)
                        for side in ('from','to'):
                            pp=old[m[side]];m[side]=new[pp['part'],pp['pin'],pp['net']]
                        r['tracks'][n]=[t['id'] for t in nn['tracks'] if t['net']==n]
                check=audit_timing(nn,g,rr);assert check['status']=='accepted',check
                assert not audit_bundle_quality(nn,nets,request['bundle_routing'])['violations']
                assert not _angular(nn,nets)['violations']
                assert audit_bundle_region(nn,nets,'F.Cu',request['bundle_routing'])['status']=='accepted'
                save(out,label+'-native-timing',check)
    return c,reports

if __name__=='__main__':
    _, reports=run(Path(sys.argv[1]))
    raise SystemExit(0 if all(r['status']=='accepted' for r in reports.values()) else 2)
