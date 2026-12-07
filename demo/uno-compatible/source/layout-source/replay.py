import json,re,sys,uuid,shutil
from pathlib import Path
src, candidate, dest = map(Path,sys.argv[1:])
data=json.loads(candidate.read_text())
from hashlib import sha256
if sha256((src/'uno-compatible.kicad_pcb').read_bytes()).hexdigest()!=data['native_parent_sha256']:
    raise ValueError('native placement parent digest mismatch')
if dest.exists(): raise ValueError('destination must not exist')
shutil.copytree(src,dest)
path=dest/'uno-compatible.kicad_pcb'
text=path.read_text()
from kicad_scene.fill_io import _iter_nodes
from kicad_scene import zone_fill
from kicad_scene.routing.geometry import shape
# Preserve every nonrouting byte and all native identifiers for footprints.
for tag in ('segment','via','zone'):
    for a,b,node in reversed(list(_iter_nodes(text,tag))):
        # This source contains no footprint-local copper zones.
        text=text[:a]+text[b:]
nets={name:int(i) for i,name in re.findall(r'(?m)^  \(net (\d+) "([^"]*)"\)',text)}
# Native netlist names and authored logical names differ for local nets.
# Never guess a name: the explicit alias record is bound to the authored
# circuit intent and the replay is checked by strict parity and geometry DRC.
aliases = json.loads(Path(__file__).with_name("net-aliases.json").read_text())
for item in data["tracks"] + data["vias"] + data["regions"]:
    if item["net"] not in nets:
        name = aliases.get(item["net"])
        if name not in nets:
            raise ValueError(f"unmapped reviewed net: {item['net']}")
        item["net"] = name
def fmt(v):return f'{float(v):.6f}'.rstrip('0').rstrip('.') or '0'
def at(p):return ' '.join(map(fmt,p))
def uid(id):return str(uuid.uuid5(uuid.NAMESPACE_URL,'uno-route:'+str(id)))
def pts(p):return ' '.join(f'(xy {at(v)})' for v in p)
lines=[]
for t in data['tracks']:
    lines.append(f'  (segment (start {at(t["a"])}) (end {at(t["b"])}) (width {fmt(t["width_mm"])}) (layer "{t["layer"]}") (net {nets[t["net"]]}) (uuid "{uid(t["id"])}"))')
for v in data['vias']:
    lines.append(f'  (via (at {at(v["at"])}) (size {fmt(v["diameter_mm"])}) (drill {fmt(v["drill_mm"])}) (layers "F.Cu" "B.Cu") (net {nets[v["net"]]}) (uuid "{uid(v["id"])}"))')
# Regions from the planner are provisional polygons with clearance cutouts.
# Rather than importing their perforated outlines into native KiCad (which
# would lose holes), create a fresh continuous GND zone from the exact outline
# and independently fill in native project context.
for layer in ["In1.Cu","In2.Cu"]:
    outline=shape(data['outline']).buffer(-.30)
    if outline.geom_type!='Polygon':raise ValueError('nonpolygon outline')
    lines.append(f'  (zone (net {nets["GND"]}) (net_name "GND") (layer "{layer}") (uuid "{uid("plane:"+layer)}") (hatch edge 0.5)\n    (connect_pads yes (clearance 0.15)) (min_thickness 0.2) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3))\n    (polygon (pts {pts(list(outline.exterior.coords)[:-1])})))')
for r in data["regions"]:
    if r["net"]=="GND":continue
    g=shape(r["shape"])
    if g.interiors:raise ValueError("unexpected polygon hole")
    lines.append(f'  (zone (net {nets[r["net"]]}) (net_name "{r["net"]}") (layer "{r["layer"]}") (uuid "{uid(r["id"])}") (hatch edge 0.5) (priority 10) (connect_pads yes (clearance 0.15)) (min_thickness 0.15) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3)) (polygon (pts {pts(list(g.exterior.coords)[:-1])})))')
path.write_text(text.rstrip()[:-1]+'\n'+'\n'.join(lines)+'\n)\n')
