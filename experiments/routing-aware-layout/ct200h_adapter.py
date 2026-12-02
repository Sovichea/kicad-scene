"""Legacy snapshot adapter. Project assumptions live in a data profile, not the engine."""
import argparse,json
from pathlib import Path
from geometry_model import validate

def convert(c,profile):
    ls=c['layers'];names=c['nets'];parts=[];pads=[]
    def rect(v):return {'kind':'rect','bounds':v}
    def circle(at,d):return {'kind':'circle','at':at,'diameter':d}
    for f in c['parts']:
        ref=f['ref'];parts.append(dict(id=ref,origin=f['origin'],fixed=f['fixed'],sheet_instance=f.get('sheet_instance'),envelope=rect(f['world_box'])))
        for i,p in enumerate(f['world_pads']):
            if p['shape']=='p':continue
            at=[p['x'],p['y']];n=names[p['net']] or None;dr=p['drill'];sh=p['shape']
            geom=circle(at,p['w']) if sh in ('c','n') else rect([at[0]-p['w']/2,at[1]-p['h']/2,at[0]+p['w']/2,at[1]+p['h']/2])
            pads.append(dict(id=f'{ref}:{i}',part=ref,pin=p['pin'],at=at,net=n,shape=geom,drill_mm=dr,plated=bool(dr and sh!='n'),layers=ls if dr else [ls[-1] if sh=='b' else ls[0]]))
    # Coincident same-net physical pad records are retained; generic audit counts
    # each record explicitly, rather than collapsing by coordinate as the old audit did.
    tracks=[dict(id=f't{i}',net=names[t['net']],layer=t['layer'],a=t['a'],b=t['b'],width_mm=t['width']) for i,t in enumerate(c['traces'])]
    vias=[dict(id=f'v{i}',net=names[v['net']],at=v['at'],diameter_mm=v['diameter'],drill_mm=v['drill'],layers=ls) for i,v in enumerate(c['vias'])]
    regions=[dict(id=f'power{i}',net=names[z['net']],layer=z['layer'],shape=dict(kind='polygon',outer=z['outer'],holes=z['holes'])) for i,z in enumerate(c.get('power_polygons',[]))]
    for l,ps in c.get('plane_fills',{}).items():
        for i,z in enumerate(ps):regions.append(dict(id=f'plane:{l}:{i}',net=profile['plane_nets'][l],layer=l,shape=dict(kind='polygon',outer=z['outer'],holes=z['holes'])))
    return validate(dict(schema='pcb-geometry/1',units='mm',source_revision=c['source_revision'],outline=rect(c['outline']),layers=ls,nets=[n for n in names if n],rules=profile['rules'],keepouts=profile['keepouts'],parts=parts,pads=pads,tracks=tracks,vias=vias,regions=regions))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('candidate',type=Path);p.add_argument('profile',type=Path);p.add_argument('-o',type=Path,required=True);a=p.parse_args();a.o.write_text(json.dumps(convert(json.loads(a.candidate.read_text()),json.loads(a.profile.read_text())),separators=(',',':'),allow_nan=False))
