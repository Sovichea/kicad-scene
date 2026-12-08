"""Recombine previously audited whole routes on the immutable BGA fixture."""
import argparse,shutil
from copy import deepcopy
from pathlib import Path
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.routing.placement import clean
from kicad_scene.routing.bga_negotiation import group_nets,object_owners,commit_if_improved
from kicad_scene.routing.bga_layers import audit_bga_bundle
from kicad_scene.routing.route_portfolio import select_routes
from recover_bga_congestion import read,filled_like
from benchmark_six_layer_bga import save,export


def run(source,out,alternatives,attempts=5):
    if source.resolve()==out.resolve():raise ValueError('immutable checkpoint')
    out.mkdir(parents=True,exist_ok=True)
    old=read(source,'power-improved');before=audit(old);assert clean(before)
    baseline=read(source,'baseline');qs={x['intent']['timing']['id']:x['intent'] for x in read(source,'intents')};prior=read(source,'timing-reports');ordinary={n for n in old['nets'] if n.startswith('SIG_')}
    unitnets={**{k:group_nets(q) for k,q in qs.items()},**{k:{k} for k in ordinary}}
    def owns(w,ns):return bool({w['net'],w.get('partner_net')}&ns)
    def objects(b,owner,k):
        return {**{kind:[t for t in b[kind] if owner.get(t['id'])=={k}] for kind in ('tracks','vias')},'tuning_windows':[w for w in b.get('tuning_windows',[]) if owns(w,unitnets[k])]}
    owners=object_owners(old,qs,prior,ordinary);fixed={**old,'regions':[],'tracks':[t for t in old['tracks'] if not owners.get(t['id'])],'vias':[t for t in old['vias'] if not owners.get(t['id'])],'tuning_windows':[w for w in old.get('tuning_windows',[]) if not any(owns(w,ns) for ns in unitnets.values())]}
    required={k for k,ns in unitnets.items() if any(before['nets'][n]['joined'] for n in ns)};options=[];seen=set()
    for folder in [source,*alternatives]:
        if read(folder,'baseline')!=baseline or read(folder,'intents')!=read(source,'intents'):raise ValueError('fixture mismatch '+str(folder))
        b=read(folder,'power-improved');r=read(folder,'timing-reports');a=audit({**b,'regions':[]});assert clean(a),folder
        owner=object_owners(b,qs,r,ordinary)
        for k,ns in sorted(unitnets.items()):
            if k in qs and r[k]['status']!='accepted':continue
            if any(not any(set(g)<=set(h) for h in a['nets'][n]['groups']) for n in ns for g in before['nets'][n]['groups']):continue
            joined=sum(a['nets'][n]['joined'] for n in ns)
            if not joined or any(a['nets'][n]['components']>1 for n in ns):continue
            o=objects(b,owner,k);key=(k,digest(o))
            if key in seen:continue
            seen.add(key);options.append({**o,'unit':k,'joined':joined,'source':folder.name,'reference':folder==source,'report':r[k] if k in qs else None})
        print('catalog',folder.name,len(options),flush=True)
    save(out,'route-catalog',[{k:v for k,v in o.items() if k not in ('tracks','vias','tuning_windows','report')} for o in options]);excluded=[];trials=[]
    for _ in range(attempts):
        ids,rep=select_routes(old,fixed,options,required,exclude=excluded);rep['selected']=[{'unit':options[i]['unit'],'source':options[i]['source']} for i in ids];trials.append(rep);save(out,'portfolio-report',trials);print(rep,flush=True)
        if not ids or rep['selected_joined']<=sum(before['nets'][n]['joined'] for ns in unitnets.values() for n in ns):break
        excluded.append(ids);c=deepcopy(fixed);reports={k:{'status':'blocked','reason':'not selected'} for k in qs}
        for i in ids:
            o=options[i]
            for k in ('tracks','vias','tuning_windows'):c[k].extend(deepcopy(o[k]))
            if o['unit'] in qs:reports[o['unit']]=o['report']
        try:
            raw=audit(c)
            if not clean(raw):rep['prefill_findings']=raw['findings'];continue
            c=filled_like(c,old);selected,gate=commit_if_improved(old,c,before=before);rep['gate']=gate
            if gate['status']!='accepted':continue
            checks={k:audit_bga_bundle(c,qs[k],r['target_length_mm'],expected_vias=r['via_count_per_signal']) for k,r in reports.items() if r['status']=='accepted'}
            if any(v['status']!='accepted' for v in checks.values()):rep['timing_failures']=[k for k,v in checks.items() if v['status']!='accepted'];continue
            for name in ('baseline.json','intents.json','fp-lib-table','baseline.kicad_sch','ball-map.csv'):shutil.copy2(source/name,out/name)
            shutil.copytree(source/'libraries',out/'libraries',dirs_exist_ok=True)
            save(out,'timing-reports',reports);save(out,'power-improved-audit',audit(c));native,na=export(out,'power-improved',c);assert clean(na) and na['joined_links']==gate['candidate_links'];rep['native_links']=na['joined_links'];save(out,'portfolio-report',trials);return True
        except ValueError as e:rep['error']=str(e)
        finally:save(out,'portfolio-report',trials)
    return False

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('out',type=Path);p.add_argument('alternatives',type=Path,nargs='+');p.add_argument('--attempts',type=int,default=5);a=p.parse_args();raise SystemExit(0 if run(a.source,a.out,a.alternatives,a.attempts) else 2)
