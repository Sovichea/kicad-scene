"""Read-only native KiCad geometry cross-check, run using bundled pcbnew."""
import pcbnew as p
import json,sys,hashlib
from pathlib import Path

def xy(v):return [p.ToMM(v.x),p.ToMM(v.y)]
def chain(c):return [xy(c.CPoint(i)) for i in range(c.PointCount())]
def poly(item,layer):
    s=p.SHAPE_POLY_SET();item.TransformShapeToPolygon(s,layer,0,p.FromMM(.0001),p.ERROR_INSIDE)
    return [{'outer':chain(s.COutline(i)),'holes':[chain(s.CHole(i,j)) for j in range(s.HoleCount(i))]} for i in range(s.OutlineCount())]
def main(path,out,selection=None):
    b=p.LoadBoard(str(path)); layers=[l for l in b.GetEnabledLayers().Seq() if p.LSET.Name(l).endswith('.Cu')]; names=lambda ls:[p.LSET.Name(l) for l in ls]
    pads=[]; tracks=[];vias=[]
    for f in b.GetFootprints():
        for q in f.Pads():
            ref=f.GetReference();num=q.GetNumber();ls=[l for l in layers if q.IsOnLayer(l)];flash=[l for l in ls if q.FlashLayer(l)]
            entry=dict(ref=ref,pin=num,id=q.m_Uuid.AsString(),net=q.GetNetname(),at=xy(q.GetPosition()),layers=names(ls),flashed=names(flash),size=xy(q.GetSize()),drill=xy(q.GetDrillSize()),shape=int(q.GetShape()),attribute=int(q.GetAttribute()))
            if selection is None or [ref,num] in selection['pads']:entry['polygons']={p.LSET.Name(l):poly(q,l) for l in flash}
            pads.append(entry)
    for t in b.GetTracks():
        id=t.m_Uuid.AsString();net=t.GetNetname()
        if isinstance(t,p.PCB_VIA):
            ls=[l for l in layers if t.IsOnLayer(l)];flash=[l for l in ls if t.FlashLayer(l)]
            entry=dict(id=id,net=net,at=xy(t.GetPosition()),layers=names(ls),flashed=names(flash),width_mm={p.LSET.Name(l):p.ToMM(t.GetWidth(l)) for l in ls},drill_mm=p.ToMM(t.GetDrillValue()),type=int(t.GetViaType()))
            if selection is None or id in selection['vias']:entry['polygons']={p.LSET.Name(l):poly(t,l) for l in flash}
            vias.append(entry)
        else:
            l=t.GetLayer();entry=dict(id=id,net=net,layer=p.LSET.Name(l),a=xy(t.GetStart()),b=xy(t.GetEnd()),width_mm=p.ToMM(t.GetWidth()))
            if selection is None or id in selection['tracks']:entry['polygons']={p.LSET.Name(l):poly(t,l)}
            tracks.append(entry)
    result=dict(board_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),kicad_version=p.GetBuildVersion(),layers=names(layers),pads=sorted(pads,key=lambda q:(q['ref'],q['pin'],q['id'])),tracks=sorted(tracks,key=lambda q:q['id']),vias=sorted(vias,key=lambda q:q['id']),zones=len(b.Zones()),polygon_error_mm=.0001)
    Path(out).write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
if __name__=='__main__':main(sys.argv[1],sys.argv[2],json.loads(Path(sys.argv[3]).read_text()) if len(sys.argv)>3 else None)
