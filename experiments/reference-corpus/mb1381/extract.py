"""Extract placement-only reference from user-supplied MB1381 manufacturing ZIP.
Usage: python extract.py mb1381-manufacturing.zip OUTPUT_DIR
Coordinates stay in the ODB++ board frame (+Y up); raw source angles preserved.
"""
import csv, hashlib, io, json, math, re, sys, tarfile, zipfile
from pathlib import Path
src, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(src) as z:
    odb_name=next(n for n in z.namelist() if n.endswith('/MB1381B.tgz'))
    pnp_name=next(n for n in z.namelist() if n.endswith('_PickandPlace.txt'))
    pnp_text=z.read(pnp_name).decode('latin1'); tar_bytes=z.read(odb_name)
with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tar:
    def read(n): return tar.extractfile('odb/steps/pcb/'+n).read().decode('latin1')
    eda=read('eda/data')
    names={int(i):n for i,n in re.findall(r'^#NET (\d+)\s*\nNET ([^\r\n]+)',eda,re.M)}
    snt={}; net=None
    for l in eda.splitlines():
        if l.startswith('#NET '): net=int(l.split()[1])
        elif l.startswith('SNT TOP '):
            a=l.split(); snt.setdefault((a[2],int(a[3]),int(a[4])),set()).add(net)
    components=[]; checks=[]
    def mm(v): return round(float(v)*25.4,6)
    for side,code in [('top','T'),('bottom','B')]:
        sub='top' if side=='top' else 'bot'; c=None; idx=None
        for l in read(f'layers/comp_+_{sub}/components').splitlines():
            if l.startswith('# CMP '): idx=int(l.split()[2])
            elif l.startswith('CMP '):
                a=l.split(); c={'ref':a[6],'side':side,'odb_component_index':idx,'package_index':int(a[1]),'origin_mm':[mm(a[2]),mm(a[3])],'odb_rotation_deg':float(a[4]),'odb_mirror':a[5],'properties':{},'pads':[]}; components.append(c)
            elif l.startswith('PRP '):
                a=l.split(' ',2); c['properties'][a[1]]=a[2].strip("'")
            elif l.startswith('TOP '):
                a=l.split(); ni=int(a[6]); pin=int(a[1]); xy=[mm(a[2]),mm(a[3])]; evidence=snt.get((code,idx,pin),set()); checks.append((ni,evidence)); c['pads'].append({'index':pin,'name':a[8],'position_mm':xy,'offset_from_origin_board_axes_mm':[round(x-y,6) for x,y in zip(xy,c['origin_mm'])],'odb_rotation_deg':float(a[4]),'odb_mirror':a[5],'net_index':ni,'net':names.get(ni),'eda_snt_net_indices':sorted(evidence)})
pnp={}
for line in pnp_text.splitlines():
    m=re.match(r'^(\S+)\s+(.+?)\s+(TopLayer|BottomLayer)\s+(\S+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+(?:\.\d+)?)\s+(.*)$',line)
    if m:
        ref,comment,side,foot,x,y,r,desc=m.groups(); pnp[ref]={'center_mm':[float(x),float(y)],'rotation_deg':float(r),'side':side,'footprint':foot,'comment':comment,'description':desc.strip()}
by_ref={c['ref']:c for c in components}; anchor=by_ref['U6']; origin=anchor['origin_mm']
for c in components:
    c['relative_to_U6_board_axes_mm']=[round(x-y,6) for x,y in zip(c['origin_mm'],origin)]
    c['pick_and_place']=pnp.get(c['ref'])
    if c['pick_and_place']:
        c['pnp_center_minus_odb_origin_mm']=[round(x-y,6) for x,y in zip(c['pick_and_place']['center_mm'],c['origin_mm'])]
# Observed group: only named SDRAM nets directly shared between the two footprints.
shared=[]
for p in anchor['pads']:
    if not (p['net'] or '').startswith('SDRAM_'): continue
    for q in by_ref['U7']['pads']:
        if p['net_index']==q['net_index']:
            shared.append({'net':p['net'],'anchor_pad':p['name'],'target_pad':q['name'],'distance_xy_mm':round(math.dist(p['position_mm'],q['position_mm']),6)})
# Electrical topology of the memory bus includes intervening series resistors.
anchor_nets={p['net_index']:p for p in anchor['pads'] if p['net']!='$NONE$'}
mem_nets={p['net_index']:p for p in by_ref['U7']['pads'] if (p['net'] or '').startswith('SDRAM_')}
series=[]
for c in components:
    if not c['ref'].startswith('R') or len(c['pads'])!=2: continue
    for a,b in [c['pads'],c['pads'][::-1]]:
        if a['net_index'] not in anchor_nets or b['net_index'] not in mem_nets: continue
        u,v=anchor_nets[a['net_index']],mem_nets[b['net_index']]
        series.append({'memory_net':v['net'],'anchor_pad':u['name'],'series_ref':c['ref'],'series_value':c['properties'].get('Value'),'series_input_pad':a['name'],'series_output_pad':b['name'],'memory_pad':v['name'],'anchor_to_series_pad_distance_xy_mm':round(math.dist(u['position_mm'],a['position_mm']),6),'series_to_memory_pad_distance_xy_mm':round(math.dist(b['position_mm'],v['position_mm']),6)})
summary={'component_records':len(components),'unique_refs':len(by_ref),'top_records':sum(c['side']=='top' for c in components),'bottom_records':sum(c['side']=='bottom' for c in components),'pad_records':sum(len(c['pads']) for c in components),'pnp_records':len(pnp),'pnp_matches':sum(c['pick_and_place'] is not None for c in components),'pad_net_indices_present_in_eda':sum(p['net'] is not None for c in components for p in c['pads']),'eda_snt_present':sum(bool(e) for _,e in checks),'eda_snt_matching':sum(n in e for n,e in checks),'eda_snt_conflicting':sum(bool(e) and n not in e for n,e in checks),'sdram_direct_pad_pairs':len(shared),'sdram_resistor_linked_paths':len(series)}
result={'schema':'placement-reference-poc/1','source':{'archive':src.name,'sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'odb_member':odb_name,'pnp_member':pnp_name,'variant':'H745XI'},'coordinate_frame':{'unit':'mm','axes':'ODB++ board axes, +Y up','rotation':'raw per-source rotation; not converted to KiCad convention','anchor':'U6','note':'Relative offsets in board axes, not anchor-local axes. No physical population status inferred.'},'summary':summary,'components':components,'observed_groups':[{'type':'sdram','anchor':'U6','target':'U7','relative_origin_board_axes_mm':by_ref['U7']['relative_to_U6_board_axes_mm'],'matched_pad_pairs':shared,'resistor_linked_paths':series}]}
(out/'placement.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
with (out/'components.csv').open('w',newline='') as f:
    w=csv.writer(f); w.writerow(['ref','side','value','package','origin_x_mm','origin_y_mm','odb_rotation_deg','dx_from_U6_mm','dy_from_U6_mm','pnp_x_mm','pnp_y_mm','pnp_rotation_deg','pad_count'])
    for c in components:
        p=c['pick_and_place']; w.writerow([c['ref'],c['side'],c['properties'].get('Value',''),c['properties'].get('Package',''),*c['origin_mm'],c['odb_rotation_deg'],*c['relative_to_U6_board_axes_mm'],*(p['center_mm']+[p['rotation_deg']] if p else ['','','']),len(c['pads'])])
print(json.dumps(summary,indent=2)); print('SDRAM',len(shared), 'pairs', 'distance range',min((p['distance_xy_mm'] for p in shared),default=0),max((p['distance_xy_mm'] for p in shared),default=0))
