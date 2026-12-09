import argparse,json,hashlib
from pathlib import Path
from kicad_scene.pdn import load_board,board_fingerprint
from native_contacts import audit,build_fixture,inventory_planes,SIGMA,THICKNESS

def run(coupon,coupon_native,d3,d3_native,trace,out,refinements,grid_mm=None,local_origin=False):
    results={}
    for name,boardpath,invpath in [('coupon',coupon,coupon_native),('d3',d3,d3_native)]:
        b,p,_,fills,w=load_board(boardpath,refill=False);n=json.loads(Path(invpath).read_text());before=board_fingerprint(p)
        if before!=n['board_sha256']:raise ValueError('inventory fingerprint mismatch')
        a=audit(b,n);print(name,'audit',a['pads'],a['vias'],a['max_hausdorff_mm'],flush=True);cases=[]
        if name=='coupon':
            for net,refs in [('STRIP',[['P1','1'],['P2','1']]),('BARREL',[['P3','1'],['P4','1']]),('GAP',[['P5','1'],['P6','1']])]:cases.append((net,net,refs,[t['id'] for t in n['tracks'] if t['net']==net],[v['id'] for v in n['vias'] if v['net']==net]))
        else:
            tr=json.loads(Path(trace).read_text())
            for ref in ('C9','C16','C19','C25'):
                for net,pin in [('+3V3','1'),('GND','2')]:
                    q=tr['paths'][ref][net];cases.append((ref+':'+net,net,[[ref,pin],['U1',q['u1_ball']]],q['track_ids'],q['via_ids']))
        rows={}
        for label,net,refs,ts,vs in cases:
            rr=[]
            for i in refinements:
                try:r=build_fixture(n,b,net,refs,ts,vs,i,grid_mm,local_origin)
                except ValueError as e:r={'status':'unqualified','reason':str(e),'refinement':i}
                rr.append(r);print(name,label,i,r['status'],r.get('resistance_mohm'),r.get('reason',''),r.get('triangles'),flush=True)
                if r['status']=='unqualified':break
            rows[label]={'net':net,'refs':refs,'track_ids':ts,'via_ids':vs,'results':rr}
        assert before==board_fingerprint(p)
        results[name]={'board_sha256':before,'native_inventory_sha256':hashlib.sha256(Path(invpath).read_bytes()).hexdigest(),'audit':a,'cases':rows,'warnings':w,'native_stackup':b.stackup}
        if name=='d3':results[name]['full_board_complexity_screen']=inventory_planes(b,fills)
    results['coupon']['strip_analytical_mohm']=1000*4/(SIGMA*(THICKNESS/1000)*.102)
    Path(out).write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('coupon');p.add_argument('coupon_native');p.add_argument('d3');p.add_argument('d3_native');p.add_argument('trace');p.add_argument('out');p.add_argument('--refinements',nargs='+',type=int,default=[0,1,2,3]);p.add_argument('--grid-mm',type=float);p.add_argument('--local-origin',action='store_true');a=p.parse_args();run(a.coupon,a.coupon_native,a.d3,a.d3_native,a.trace,a.out,a.refinements,a.grid_mm,a.local_origin)
