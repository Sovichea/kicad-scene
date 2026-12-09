"""Reopen current-equivalent catalog shards and record GPIO layer practice for F3."""
import collections,hashlib,json,sys
from pathlib import Path
from kicad_scene_reference.catalog import Catalog
cat,provenance,out=map(Path,sys.argv[1:]);pro=json.loads(provenance.read_text());base=cat/Path(json.loads((cat/'latest.json').read_text())['catalog']).parent
for x in pro['matches']:
 b=(base/x['path']).read_bytes();assert hashlib.sha256(b).hexdigest()==x['sha256'];assert hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()==x['git_blob']
c=Catalog(cat);r=c.routing('olimex-rp2350-pico2-bb48');pl=c.placement('olimex-rp2350-pico2-bb48');comp={x['reference']:x for x in pl['components']};u={x['net']:x for x in comp['U3']['pads']};h={x['net']:x for k in ['EXT1','EXT2'] for x in comp[k]['pads']};ns=sorted(n for n in u.keys()&h.keys() if 'GPIO' in n);rows=[]
for n in ns:
 ts=[t for t in r['tracks'] if t['net']==n];vs=[v for v in r['vias'] if v['net']==n];rows.append({'net':n,'u_pad':u[n]['number'],'header_pad':h[n]['number'],'layers':dict(collections.Counter(t['layer'] for t in ts)),'via_count':len(vs),'track_length_mm':sum(t['length_mm'] for t in ts),'vias':vs})
a=c.routing('antmicro-environment-sensor');report={'reference_revision':pro.get('reference_commit',pro.get('commit','2d8bf94ee2e8ce9b8dffe72c4ff7414b171726e2')),'catalog_id':pro['catalog_id'],'package_id':pro['package_id'],'searches':{q:c.search(q,limit=10) for q in ['RP2350','environment sensor','ESP32 C5','QFN RF']},'rp2350_source':pl['source'],'gpio_routes':rows,'sensor_zones':[{'net':z['net'],'layers':z['layers'],'area_mm2':sum(f['area_mm2'] for f in z['fills'])} for z in a['zones']],'target_decision':'Retain compatible staggered escape vias, preserve target dedicated In1 GND and +3V3 B.Cu spine; allocate four ordered In2 trunks; no transfer of different reference layer policy. B.Cu pinch between J3.4 trace center x140.78 and U1C via x141.25 at y104.75 is 0.47 mm; nominal copper + clearance need 0.675 mm. Not proof every backside alternative infeasible.'};out.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
