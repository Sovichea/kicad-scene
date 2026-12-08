"""Synthetic interface schematic; exposed pins are the connected BGA balls."""
from pathlib import Path
from uuid import uuid5,NAMESPACE_URL
import json,sys,csv
from kicad_scene.netlist import build
out=Path(sys.argv[1]);b=json.loads((out/'baseline.json').read_text())
uid=lambda s:str(uuid5(NAMESPACE_URL,'kicad-scene-bga-fixture/'+s))
q=lambda s:json.dumps(str(s))
f=lambda x:f'{x:.6f}'.rstrip('0').rstrip('.') if x else '0'
root=uid('root');symbols=[];objects=[];pinmaps={};
for part in b['parts']:
    ref=part['id'];pads=[p for p in b['pads'] if p['part']==ref and p['net'] is not None]
    if not pads:continue
    is_ic=ref.startswith('U');is_cap=ref.startswith('C')
    libname='BGA_Interface_'+ref if is_ic else 'Capacitor_'+ref if is_cap else 'Resistor_'+ref
    lib='Test:'+libname
    if is_ic:
        pads.sort(key=lambda p:(p['net'].startswith(('GND','VDD')),p['net'],p['pin']))
        half=(len(pads)+1)//2;body=20.32;height=max(10.16,(half+1)*1.27);pinlen=5.08
        x={'U1':105,'U2':350,'U3':595}[ref];y=170
        left,right=pads[:half],pads[half:];positions=[]
        for side,bank in [(-1,left),(1,right)]:
            for i,p in enumerate(bank):positions.append((p,side*(body+pinlen),(len(bank)-1)*1.27-i*2.54,0 if side==-1 else 180,pinlen))
        graphic=f'(rectangle (start {-body} {height}) (end {body} {-height}) (stroke (width 0.254) (type default)) (fill (type background)))'
    else:
        idx=int(ref[1:])-1 if is_cap else 8+int(ref[1:])-1;x=[80,230,380,530][idx%4];y=350+55*(idx//4);body=2.54;height=2.54;pinlen=5.08
        positions=[(pads[0],-7.62,0,0,5.08),(pads[1],7.62,0,180,5.08)]
        if is_cap:graphic='(polyline (pts (xy -1.27 -2.54) (xy -1.27 2.54)) (stroke (width 0.254) (type default)) (fill (type none))) (polyline (pts (xy 1.27 -2.54) (xy 1.27 2.54)) (stroke (width 0.254) (type default)) (fill (type none))) (polyline (pts (xy -2.54 0) (xy -1.27 0)) (stroke (width 0.254) (type default)) (fill (type none))) (polyline (pts (xy 1.27 0) (xy 2.54 0)) (stroke (width 0.254) (type default)) (fill (type none)))'
        else:graphic='(rectangle (start -2.54 1.27) (end 2.54 -1.27) (stroke (width 0.254) (type default)) (fill (type none)))'
    name=part['value'];pin_defs=[];pin_instances=[]
    for p,px,py,ang,plen in positions:
        pin=p['pin'];pname=p['net'] if is_ic else '~'
        pin_defs.append(f'(pin passive line (at {f(px)} {f(py)} {ang}) (length {f(plen)}) (name {q(pname)} (effects (font (size 1 1)))) (number {q(pin)} (effects (font (size 0.9 0.9)))))')
        pin_instances.append(f'(pin {q(pin)} (uuid {q(uid(ref+pin))}))')
        ax=x+px;ay=y-py;bx=ax+(-7.62 if px<0 else 7.62)
        objects.append(f'(wire (pts (xy {f(ax)} {f(ay)}) (xy {f(bx)} {f(ay)})) (stroke (width 0) (type default)) (uuid {q(uid(ref+pin+"wire"))}))')
        objects.append(f'(label {q(p["net"])} (at {f(bx)} {f(ay)} {180 if px<0 else 0}) (effects (font (size 1 1)) (justify left bottom)) (uuid {q(uid(ref+pin+"label"))}))')
    symbols.append(f'''(symbol {q(lib)} (pin_names (offset 0.6)) (in_bom yes) (on_board yes)
      (property "Reference" {q(ref[0])} (at 0 {f(height+3)} 0) (effects (font (size 1.27 1.27))))
      (property "Value" {q(name)} (at 0 {f(-height-3)} 0) (effects (font (size 1 1))))
      (property "Footprint" {q(part['footprint'])} (at 0 0 0) (effects (font (size 1 1)) (hide yes)))
      (symbol {q(libname+'_0_1')} {graphic})
      (symbol {q(libname+'_1_1')} {' '.join(pin_defs)}))''')
    objects.append(f'''(symbol (lib_id {q(lib)}) (at {f(x)} {f(y)} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid {q(uid(ref))})
      (property "Reference" {q(ref)} (at {f(x)} {f(y-height-3)} 0) (effects (font (size 1.27 1.27))))
      (property "Value" {q(name)} (at {f(x)} {f(y+height+3)} 0) (effects (font (size 1 1))))
      (property "Footprint" {q(part['footprint'])} (at {f(x)} {f(y)} 0) (effects (font (size 1 1)) (hide yes)))
      {' '.join(pin_instances)}
      (instances (project "baseline" (path {q('/'+root)} (reference {q(ref)}) (unit 1)))))''')
text='(kicad_sch (version 20231120) (generator "kicad_scene_test") (uuid '+q(root)+') (paper "A1")\n(title_block (title "Six-layer synthetic BGA timing and power stress fixture") (comment 1 "Interface connectivity only; unused physical balls omitted from symbols; not a production design"))\n(lib_symbols\n'+'\n'.join(symbols)+')\n'+'\n'.join(objects)+'\n)\n'
path=out/'baseline.kicad_sch';path.write_text(text)
netlist=build(path)
want={n:{(p['part'],p['pin']) for p in b['pads'] if p['net']==n} for n in b['nets']}
got={n['name']:{(p['reference'],p['pin']) for p in n['pins']} for n in netlist['nets'] if n['pins']}
assert got==want,(set(got)^set(want),[(n,want[n],got.get(n)) for n in want if want[n]!=got.get(n)])
(out/'schematic-netlist.json').write_text(json.dumps(netlist,indent=2))
with (out/'ball-map.csv').open('w',newline='') as h:
    w=csv.writer(h);w.writerow(['reference','ball_or_pin','net','x_mm','y_mm','diameter_or_shape']);
    for p in b['pads']:w.writerow([p['part'],p['pin'],p['net'] or 'UNASSIGNED',*p['at'],p['shape'].get('diameter','rect')])
print('schematic verified:',len(got),'named nets;',sum(map(len,got.values())),'assigned pins')
