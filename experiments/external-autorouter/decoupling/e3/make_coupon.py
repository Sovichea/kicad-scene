"""Build a small native coupon, no user PCB changes. Uses native pcbnew."""
import pcbnew as p
import sys,uuid
from pathlib import Path
b=p.BOARD();b.SetCopperLayerCount(2)
mm=p.FromMM; v=lambda x,y:p.VECTOR2I(mm(x),mm(y))
def net(name):
    n=p.NETINFO_ITEM(b,name);b.Add(n);return n
A=net('STRIP');B=net('BARREL');G=net('GAP')
def pad(ref,x,y,n,layer,sx,sy):
    f=p.FOOTPRINT(b);f.SetReference(ref);f.SetLayer(layer);f.SetPosition(v(x,y));b.Add(f)
    q=p.PAD(f);q.SetNumber('1');q.SetAttribute(p.PAD_ATTRIB_SMD);q.SetShape(p.PAD_SHAPE_RECT);q.SetSize(v(sx,sy));q.SetPosition(v(x,y));ls=p.LSET();ls.AddLayer(layer);q.SetLayerSet(ls);q.SetNet(n);f.Add(q)
    return q
def track(x1,y1,x2,y2,n,layer,w=.102):
    t=p.PCB_TRACK(b);t.SetStart(v(x1,y1));t.SetEnd(v(x2,y2));t.SetWidth(mm(w));t.SetLayer(layer);t.SetNet(n);b.Add(t)
def via(x,y,n):
    t=p.PCB_VIA(b);t.SetPosition(v(x,y));t.SetWidth(mm(.4064));t.SetDrill(mm(.2032));t.SetViaType(p.VIATYPE_THROUGH);t.SetLayerPair(p.F_Cu,p.B_Cu);t.SetNet(n);b.Add(t)
# 4 mm between pad edges. Identical-width track, ideal pad electrodes.
pad('P1',2,2,A,p.F_Cu,1,.102);pad('P2',7,2,A,p.F_Cu,1,.102);track(2,2,7,2,A,p.F_Cu)
# Through-via coupon with actual pad, narrow track and drill geometry.
pad('P3',2,5,B,p.F_Cu,1,.5);pad('P4',7,5,B,p.B_Cu,1,.5);track(2,5,4.5,5,B,p.F_Cu);track(4.5,5,7,5,B,p.B_Cu);via(4.5,5,B)
# Explicit same-net gap, must remain disconnected. End caps separated 30 um.
pad('P5',2,8,G,p.F_Cu,1,.102);pad('P6',7,8,G,p.F_Cu,1,.102);track(2,8,4.434,8,G,p.F_Cu);track(4.566,8,7,8,G,p.F_Cu)
for a,c in [((0,0),(10,0)),((10,0),(10,10)),((10,10),(0,10)),((0,10),(0,0))]:
    s=p.PCB_SHAPE(b);s.SetShape(p.SHAPE_T_SEGMENT);s.SetStart(v(*a));s.SetEnd(v(*c));s.SetLayer(p.Edge_Cuts);s.SetWidth(mm(.05));b.Add(s)
# Deterministic native fixture identities.
for i,o in enumerate(list(b.GetFootprints())+[q for f in b.GetFootprints() for q in f.Pads()]+list(b.GetTracks())+list(b.GetDrawings())):o.SetUuidDirect(p.KIID(str(uuid.uuid5(uuid.NAMESPACE_URL,'e3-native-coupon-'+str(i)))))
p.SaveBoard(sys.argv[1],b)
