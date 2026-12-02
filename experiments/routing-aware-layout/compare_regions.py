"""Render the actual front copper around the output inductor and bypass bank."""
import json,sys
from pathlib import Path
from html import escape
from power_shape import padshape,geom
from shapely.geometry import box
D=Path(__file__).resolve().parent
# V6 source is a measured comparison fixture, not required to generate V6.1.
old=Path(sys.argv[1]);new=D/'candidate.json';x0,y0,w,h=82.5,70.6,11.5,12.8
scale=36;panel=w*scale;ph=h*scale
s=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {2*panel+32} {ph+82}" width="{2*panel+32}" height="{ph+82}"><rect width="100%" height="100%" fill="#17231f"/>']
def path(p):
 return ' '.join('M'+'L'.join(f'{x:.5f},{y:.5f}' for x,y in r.coords)+'Z' for r in (p.exterior,*p.interiors))
for i,(fn,title) in enumerate([(old,'V6 · sampled expansion'),(new,'V6.1 · straight-sided regions')]):
 c=json.loads(fn.read_text());ox=8+i*(panel+16);s.append(f'<text x="{ox+panel/2}" y="25" font-size="16" text-anchor="middle" font-family="sans-serif" fill="white">{title}</text><defs><clipPath id="clip{i}"><rect x="{x0}" y="{y0}" width="{w}" height="{h}"/></clipPath></defs><g transform="translate({ox},{40}) scale({scale}) translate({-x0},{-y0})" clip-path="url(#clip{i})"><rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="#253b32"/>')
 for t in c['traces']:
  if t['layer']=='In2.Cu':continue
  a,b=t['a'],t['b'];color='#6b8da7' if t['layer']=='B.Cu' else '#ffc56c' if t['net']==1 else '#c5a269'
  s.append(f'<path d="M{a[0]} {a[1]}L{b[0]} {b[1]}" stroke="{color}" stroke-opacity="{.35 if t["layer"]=="B.Cu" else 1}" stroke-width="{t["width"]}" stroke-linecap="round"/>')
 for p in c['power_polygons']:
  if p['layer']=='F.Cu':s.append(f'<path d="{path(geom(p))}" fill="#ffc56c" fill-rule="evenodd"/>')
 for f in c['parts']:
  b=f['world_box'];s.append(f'<rect x="{b[0]}" y="{b[1]}" width="{b[2]-b[0]}" height="{b[3]-b[1]}" fill="none" stroke="#8ba69b" stroke-opacity=".65" stroke-width=".045"/>')
  for p in f['world_pads']:
   if p['shape'] in ('p','b'):continue
   color='#ffc56c' if p['net']==1 else '#96cfb6' if p['net']==39 else '#cbb17c';s.append(f'<path d="{path(padshape(p))}" fill="{color}" stroke="#23382e" stroke-width=".026"/>')
  if f['ref'] not in ('U9',):s.append(f'<text x="{f["origin"][0]}" y="{f["origin"][1]}" font-family="sans-serif" font-size=".34" font-weight="bold" text-anchor="middle" fill="#f4f8ee" stroke="#24372f" stroke-width=".10" paint-order="stroke">{escape(f["ref"])}</text>')
 for v in c['vias']:
  x,y=v['at'];s.append(f'<circle cx="{x}" cy="{y}" r="{v["diameter"]/2}" fill="{"#96cfb6" if v["net"]==39 else "#cbb17c"}" stroke="#23382e" stroke-width=".025"/><circle cx="{x}" cy="{y}" r="{v["drill"]/2}" fill="#20322a"/>')
 s.append('</g>')
s.append(f'<text x="{panel+16}" y="{ph+65}" text-anchor="middle" font-size="12" font-family="sans-serif" fill="#c5d6cb">Actual CT200h geometry · front copper; bottom routes dimmed · identical scale and placement</text></svg>')
(D/'polygon_comparison.svg').write_text(''.join(s))
